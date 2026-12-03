"""Beginner AMR workflow: local videos, frame timestamps, CSV, manual trials."""
from pathlib import Path
import csv
import hashlib
import importlib.metadata
import json
import re
import urllib.request

import numpy as np
import pandas as pd

MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/'
             'hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task')
PATTERN = re.compile(r'^(\d{3,})_?(N0[12](?:_(?:up|down|all))?|E0[1-6])$', re.I)
LEGACY_PATTERN = re.compile(r'^(P\d+)_(C\d+)$', re.I)
ANNOTATION_COLUMNS = ['participant', 'condition', 'video', 'trial', 'cue_type',
                      'start_s', 'cue_s', 'end_s', 'hand', 'hand_move_s', 'complete_s', 'notes']
LANDMARK_COLUMNS = ['video', 'frame', 'time_s', 'hand', 'hand_index',
                    'handedness_score', 'landmark_id', 'x', 'y', 'z', 'x_px', 'y_px']


def parse_video_name(path):
    """Keep participant IDs as text; accept 001_N01_up and 001N01_up."""
    stem = Path(path).stem
    match = PATTERN.fullmatch(stem)
    if match:
        participant, condition = match.groups()
        base, separator, light = condition.partition('_')
        return participant, base.upper() + (separator + light.lower() if separator else '')
    legacy = LEGACY_PATTERN.fullmatch(stem)
    if legacy:
        return tuple(value.upper() for value in legacy.groups())
    raise ValueError(f'檔名無法辨識：{Path(path).name}。請用 001_N01.mp4、001_E01.mp4、001_N01_up.mp4；保留原副檔名。')


def read_annotations(path):
    """Preserve zero padding, including recovery after Excel strips numeric ID zeros."""
    table = pd.read_csv(path, dtype={'participant': str, 'condition': str, 'video': str, 'hand': str})
    recovered = 0
    if {'participant', 'video'}.issubset(table.columns):
        for i, row in table.iterrows():
            if pd.isna(row.participant) or pd.isna(row.video):
                continue
            participant = str(row.participant).strip()
            try:
                expected, _ = parse_video_name(row.video)
            except ValueError:
                continue
            if participant.isdigit() and expected.isdigit() and int(participant) == int(expected):
                recovered += int(participant != expected)
                table.at[i, 'participant'] = expected
    if recovered:
        print(f'已依影片檔名補回 {recovered} 列受試者編號的前導零；例如 1 → 001。')
    return table


def setup(root):
    root = Path(root).resolve()
    folders = {k: root / name for k, name in {
        'raw': '01_Raw_Videos', 'land': '02_Landmarks_CSV',
        'ann': '03_Trial_Annotations', 'features': '04_Trial_Features',
        'models': 'models'}.items()}
    for p in folders.values():
        p.mkdir(parents=True, exist_ok=True)
    return folders


def list_videos(raw):
    videos = sorted(p for p in Path(raw).iterdir()
                    if p.is_file() and p.suffix.lower() in {'.mp4', '.mov', '.avi', '.mkv'})
    identities = [parse_video_name(p) for p in videos]
    if len(set(identities)) != len(identities):
        raise ValueError('同一受試者／情境有重複影片，例如 001_N01_up 與 001N01_up；請只保留要分析的那一部。')
    if not videos:
        raise ValueError(f'沒有找到影片，請把影片放進：{raw}')
    return videos


def make_annotations(videos, destination):
    """Append only new videos. Keep all existing annotations and extra columns."""
    destination = Path(destination)
    old = read_annotations(destination) if destination.exists() else pd.DataFrame(columns=ANNOTATION_COLUMNS)
    if not {'video', 'trial'}.issubset(old.columns):
        raise ValueError('舊標記表缺少 video 或 trial 欄位，請先確認檔案。')
    known = set(old.video.astype(str))
    rows = []
    for p in videos:
        if p.name in known:
            continue
        participant, condition = parse_video_name(p)
        for trial in (1, 2, 3):
            row = dict.fromkeys(ANNOTATION_COLUMNS, np.nan)
            row.update(participant=participant, condition=condition,
                       video=p.name, trial=trial, cue_type='', hand='Right', notes='')
            rows.append(row)
    if rows or not destination.exists():
        if destination.exists():
            import datetime
            stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            destination.with_name(f'{destination.stem}_backup_{stamp}.csv').write_bytes(destination.read_bytes())
        old = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
        old.to_csv(destination, index=False, encoding='utf-8-sig')
    return old


def video_frames(path):
    """Use presentation timestamps, with the first decoded video frame at t=0."""
    import av
    with av.open(str(path)) as container:
        if not container.streams.video:
            raise ValueError(f'找不到視訊軌：{path}')
        stream = container.streams.video[0]
        origin = previous = None
        for frame_no, frame in enumerate(container.decode(stream)):
            if frame.time is None or not np.isfinite(frame.time):
                raise ValueError('影格缺少有效時間戳，請先檢查影片，不會以 FPS 猜測時間。')
            if origin is None:
                origin = float(frame.time)
            t = float(frame.time) - origin
            if previous is not None and t <= previous:
                raise ValueError('影片時間戳沒有嚴格遞增，請先檢查原檔。')
            previous = t
            yield frame_no, t, frame, origin


def preview_frame(video, second=0.0, landmarks_file=None, rotate_cw=0):
    """Display the first decoded frame at/after second, optionally with saved points."""
    import matplotlib.pyplot as plt
    if second < 0 or rotate_cw not in (0, 90, 180, 270):
        raise ValueError('秒數需 >= 0；rotate_cw 只能是 0、90、180、270。')
    reader = video_frames(video)
    try:
        for frame_no, t, frame, origin in reader:
            if t + 1e-9 < second:
                continue
            rgb = np.rot90(frame.to_ndarray(format='rgb24'), k=-(rotate_cw // 90))
            fig, ax = plt.subplots(figsize=(11, 6))
            ax.imshow(rgb)
            if landmarks_file is not None and Path(landmarks_file).exists():
                for chunk in pd.read_csv(landmarks_file, chunksize=100_000):
                    points = chunk[chunk.frame.eq(frame_no)]
                    for hand_index, group in points.groupby('hand_index'):
                        ax.scatter(group.x_px, group.y_px, s=16,
                                   label=f'{group.hand.iloc[0]} (index {hand_index})')
                    if len(points):
                        ax.legend()
                    if len(chunk) and chunk.frame.max() > frame_no:
                        break
            ax.set_title(f'{Path(video).name} | frame={frame_no} | time={t:.6f} s')
            ax.axis('off')
            plt.show()
            print(f'可填入標記表的時間：{t:.6f} 秒；原始第一格時間戳：{origin:.6f} 秒')
            return frame_no, t
    finally:
        reader.close()
    raise ValueError('指定時間超出影片長度。')


def get_model(folder):
    target = Path(folder) / 'hand_landmarker.task'
    if not target.exists():
        temporary = target.with_suffix('.download')
        urllib.request.urlretrieve(MODEL_URL, temporary)
        temporary.replace(target)
    return target


def extract_video(path, output, model, overwrite=False, rotate_cw=0):
    import mediapipe as mp
    from tqdm.auto import tqdm
    path, output, model = Path(path), Path(output), Path(model)
    if rotate_cw not in (0, 90, 180, 270):
        raise ValueError('rotate_cw 只能是 0、90、180、270。')
    target = output / f'{path.stem}_landmarks.csv'
    status_target = output / f'{path.stem}_frame_status.csv'
    meta_target = output / f'{path.stem}_metadata.json'
    stat = path.stat()
    source = {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}
    if any(p.exists() for p in (target, status_target, meta_target)) and not overwrite:
        if all(p.exists() for p in (target, status_target, meta_target)):
            old = json.loads(meta_target.read_text(encoding='utf-8'))
            if old.get('source') == source and old.get('rotate_cw') == rotate_cw:
                print(f'已完成，略過：{path.name}；要重跑請設 OVERWRITE=True')
                return old
        raise ValueError(f'{path.name} 已有不同或不完整的結果；確認後設 OVERWRITE=True 重跑。')
    # A metadata file is a completion marker; remove it before an explicit overwrite.
    if overwrite:
        meta_target.unlink(missing_ok=True)
    temporary = target.with_suffix('.csv.partial')
    status_temporary = status_target.with_suffix('.csv.partial')
    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5)
    previous_ms, previous_t, dt, count, missed, adjusted = -1, None, None, 0, 0, 0
    with temporary.open('w', newline='', encoding='utf-8-sig') as f, \
            status_temporary.open('w', newline='', encoding='utf-8-sig') as s, \
            mp.tasks.vision.HandLandmarker.create_from_options(opts) as detector:
        writer = csv.DictWriter(f, fieldnames=LANDMARK_COLUMNS)
        writer.writeheader()
        status_writer = csv.DictWriter(s, fieldnames=['frame', 'time_s', 'n_hands', 'task_timestamp_ms'])
        status_writer.writeheader()
        for frame_no, t, frame, origin in tqdm(video_frames(path), desc=path.name, unit='frame'):
            if previous_t is not None:
                dt = t - previous_t
            previous_t = t
            rgb = np.ascontiguousarray(np.rot90(frame.to_ndarray(format='rgb24'), k=-(rotate_cw // 90)))
            height, width = rgb.shape[:2]
            rounded = int(round(t * 1000))
            ms = max(rounded, previous_ms + 1)
            adjusted += int(ms != rounded)
            previous_ms = ms
            result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
            n_hands = len(result.hand_landmarks)
            status_writer.writerow(dict(frame=frame_no, time_s=t, n_hands=n_hands, task_timestamp_ms=ms))
            count += 1
            missed += int(n_hands == 0)
            for hidx, points in enumerate(result.hand_landmarks):
                category = result.handedness[hidx][0]
                for lid, lm in enumerate(points):
                    writer.writerow(dict(video=path.name, frame=frame_no, time_s=t,
                        hand=category.category_name, hand_index=hidx, handedness_score=category.score,
                        landmark_id=lid, x=lm.x, y=lm.y, z=lm.z, x_px=lm.x * width, y_px=lm.y * height))
        if count == 0:
            raise ValueError('影片沒有可解碼的影格。')
    metadata = dict(video=path.name, source=source, frames=count, frames_without_hands=missed,
                    last_time_s=previous_t, end_estimate_s=previous_t + (dt or 0),
                    timestamp_origin_s=origin, timestamp_basis='video presentation time minus first frame time',
                    task_timestamp_adjustments=adjusted, rotate_cw=rotate_cw, width=width, height=height,
                    model_url=MODEL_URL, model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),
                    options={'num_hands': 2, 'detection': 0.5, 'presence': 0.5, 'tracking': 0.5},
                    versions={p: importlib.metadata.version(p) for p in ['mediapipe', 'av', 'pandas', 'numpy']})
    temporary.replace(target)
    status_temporary.replace(status_target)
    meta_target.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding='utf-8')
    return metadata


def validate_annotations(annotations, video_names, metadata):
    required = set(ANNOTATION_COLUMNS[:9])
    if not required.issubset(annotations.columns):
        raise ValueError(f'標記表缺少欄位：{sorted(required - set(annotations.columns))}')
    ann = annotations[annotations.video.isin(video_names)].copy()
    for column in ['start_s', 'cue_s', 'end_s', 'trial', 'hand_move_s', 'complete_s']:
        if column in ann:
            original = ann[column]
            ann[column] = pd.to_numeric(original, errors='coerce')
            if (original.notna() & ann[column].isna()).any():
                raise ValueError(f'{column} 必須填秒數數字，不能填 00:05 或文字。')
    if set(ann.video) != set(video_names):
        raise ValueError('部分影片沒有出現在標記表，請重新執行建立標記表那格。')
    for name, g in ann.groupby('video'):
        if len(g) != 3 or sorted(g.trial.tolist()) != [1, 2, 3]:
            raise ValueError(f'{name} 必須有 Trial 1、2、3 各一列。')
        if not np.isfinite(g[['start_s', 'cue_s', 'end_s']].to_numpy()).all():
            raise ValueError(f'{name} 的三次 start_s、cue_s、end_s 尚未填完。')
        participant, condition = parse_video_name(name)
        if not (g.participant.eq(participant) & g.condition.eq(condition)).all():
            raise ValueError(f'{name} 的受試者或情境欄位與檔名不一致。')
        if not ((g.start_s >= 0) & (g.start_s <= g.cue_s) & (g.cue_s < g.end_s)).all():
            raise ValueError(f'{name} 必須滿足 0 ≤ start_s ≤ cue_s < end_s。')
        g = g.sort_values('trial')
        if (g.start_s.to_numpy()[1:] < g.end_s.to_numpy()[:-1]).any():
            raise ValueError(f'{name} 的 Trial 時間重疊或順序顛倒。')
        if g.end_s.max() > metadata[name]['end_estimate_s'] + 0.001:
            raise ValueError(f'{name} 的 end_s 超過影片長度。')
        if not g.hand.isin(['Left', 'Right']).all():
            raise ValueError(f'{name} 的 hand 請填 Left 或 Right，並用畫面核對。')
        for column in ['hand_move_s', 'complete_s']:
            if column in g:
                v = g[column].dropna()
                if not np.isfinite(v).all() or not ((v >= g.loc[v.index, 'start_s']) & (v < g.loc[v.index, 'end_s'])).all():
                    raise ValueError(f'{name} 的 {column} 必須位於保留範圍內。')
        if 'complete_s' in g:
            v = g.complete_s.dropna()
            if (v < g.loc[v.index, 'cue_s']).any():
                raise ValueError(f'{name} 的交接完成時間早於提示。')
        if {'hand_move_s', 'complete_s'}.issubset(g.columns):
            if (g.hand_move_s > g.complete_s).any():
                raise ValueError(f'{name} 的手開始移動時間晚於交接完成時間。')
    return ann


def split_trials(annotation_file, videos, folders):
    names = [p.name for p in videos]
    metadata = {}
    for p in videos:
        receipt = folders['land'] / f'{p.stem}_metadata.json'
        if not receipt.exists():
            raise ValueError(f'{p.name} 尚未完整匯出，請先執行 MediaPipe。')
        metadata[p.name] = json.loads(receipt.read_text(encoding='utf-8'))
        source = {'size': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns}
        if metadata[p.name]['source'] != source:
            raise ValueError(f'{p.name} 原影片已改變，請重新匯出。')
    ann = validate_annotations(read_annotations(annotation_file), names, metadata)
    import datetime
    run = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    trial_dir = folders['land'] / 'Trials' / run
    trial_dir.mkdir(parents=True)
    ann.to_csv(trial_dir / 'annotations_used.csv', index=False, encoding='utf-8-sig')
    summary = []
    for p in videos:
        frame_status = pd.read_csv(folders['land'] / f'{p.stem}_frame_status.csv')
        for r in ann[ann.video.eq(p.name)].itertuples(index=False):
            status = frame_status[(frame_status.time_s >= r.start_s) & (frame_status.time_s < r.end_s)].copy()
            if status.empty:
                raise ValueError(f'{p.name} Trial {r.trial} 的時間範圍沒有影格。')
            status['relative_cue_s'] = status.time_s - r.cue_s
            basename = f'{r.participant}_{r.condition}_T{int(r.trial)}'
            status.to_csv(trial_dir / f'{basename}_frame_status.csv', index=False, encoding='utf-8-sig')
            target = trial_dir / f'{basename}_landmarks.csv'
            wrist_counts = {}
            with target.open('w', newline='', encoding='utf-8-sig') as out:
                first = True
                for chunk in pd.read_csv(folders['land'] / f'{p.stem}_landmarks.csv', chunksize=100_000):
                    d = chunk[(chunk.time_s >= r.start_s) & (chunk.time_s < r.end_s)].copy()
                    d['participant'], d['condition'], d['trial'] = r.participant, r.condition, int(r.trial)
                    d['relative_cue_s'] = d.time_s - r.cue_s
                    d.to_csv(out, index=False, header=first)
                    first = False
                    for f, n in d[d.landmark_id.eq(0) & d.hand.eq(r.hand)].groupby('frame').size().items():
                        wrist_counts[f] = wrist_counts.get(f, 0) + int(n)
            good = sum(n == 1 for n in wrist_counts.values())
            ambiguous = sum(n > 1 for n in wrist_counts.values())
            onset = getattr(r, 'hand_move_s', np.nan)
            completed = getattr(r, 'complete_s', np.nan)
            summary.append(dict(participant=r.participant, condition=r.condition, trial=int(r.trial),
                video=p.name, hand=r.hand, start_s=r.start_s, cue_s=r.cue_s, end_s=r.end_s,
                hand_move_s=onset, complete_s=completed,
                manual_reaction_time_s=onset - r.cue_s,
                manual_cue_to_completion_s=completed - r.cue_s,
                frames_in_window=len(status), selected_hand_single_detection_frames=good,
                selected_hand_coverage=good / len(status), ambiguous_same_label_frames=ambiguous,
                review_status='pending_visual_review'))
    summary = pd.DataFrame(summary)
    summary_file = folders['features'] / f'trial_summary_{run}.csv'
    summary.to_csv(summary_file, index=False, encoding='utf-8-sig')
    print(f'Trial 資料：{trial_dir}\n摘要表：{summary_file}')
    return summary
