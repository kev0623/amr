"""檢查人工標記並依時間切出每次交接（Trial）。"""
import datetime
import json

import numpy as np
import pandas as pd

from .naming import ANNOTATION_COLUMNS, parse_video_name, read_annotations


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
