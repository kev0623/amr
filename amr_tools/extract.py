"""MediaPipe 手部（21 點）與姿勢（肩、肘、腕）提取。"""
from pathlib import Path
import csv
import hashlib
import importlib.metadata
import json
import urllib.request

import numpy as np

from .video import video_frames

MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/'
             'hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task')
LANDMARK_COLUMNS = ['video', 'frame', 'time_s', 'hand', 'hand_index',
                    'handedness_score', 'landmark_id', 'x', 'y', 'z', 'x_px', 'y_px']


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


POSE_MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/'
                  'pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task')
POSE_COLUMNS = ['video', 'frame', 'time_s', 'pose_index', 'landmark_id', 'landmark',
                'x', 'y', 'z', 'visibility', 'presence', 'x_px', 'y_px']
# MediaPipe Pose 編號：左右是「受試者本人」的左右，不是畫面左右。
ARM_LANDMARKS = {11: 'left_shoulder', 12: 'right_shoulder', 13: 'left_elbow',
                 14: 'right_elbow', 15: 'left_wrist', 16: 'right_wrist'}


def get_pose_model(folder):
    target = Path(folder) / 'pose_landmarker_full.task'
    if not target.exists():
        temporary = target.with_suffix('.download')
        urllib.request.urlretrieve(POSE_MODEL_URL, temporary)
        temporary.replace(target)
    return target


def extract_pose(path, output, model, overwrite=False, rotate_cw=0):
    """把肩、肘、腕存成 *_pose.csv，不影響手部 CSV。

    畫面要拍得到受試者的臉、肩、肘。2026-12 用俯拍測試影片實測：偵測到的格數很少，
    位置也都錯（落在頭髮或背上），所以俯拍影片不要用這個結果。
    """
    import mediapipe as mp
    from tqdm.auto import tqdm
    path, output, model = Path(path), Path(output), Path(model)
    if rotate_cw not in (0, 90, 180, 270):
        raise ValueError('rotate_cw 只能是 0、90、180、270。')
    target = output / f'{path.stem}_pose.csv'
    if target.exists() and not overwrite:
        print(f'已有姿勢結果，略過：{path.name}；要重跑請設 OVERWRITE=True')
        return target
    temporary = target.with_suffix('.csv.partial')
    opts = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5)
    previous_ms, count, missed = -1, 0, 0
    with temporary.open('w', newline='', encoding='utf-8-sig') as f, \
            mp.tasks.vision.PoseLandmarker.create_from_options(opts) as detector:
        writer = csv.DictWriter(f, fieldnames=POSE_COLUMNS)
        writer.writeheader()
        for frame_no, t, frame, origin in tqdm(video_frames(path), desc=f'{path.name} pose', unit='frame'):
            rgb = np.ascontiguousarray(np.rot90(frame.to_ndarray(format='rgb24'), k=-(rotate_cw // 90)))
            height, width = rgb.shape[:2]
            ms = max(int(round(t * 1000)), previous_ms + 1)
            previous_ms = ms
            result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
            count += 1
            missed += int(not result.pose_landmarks)
            for pidx, points in enumerate(result.pose_landmarks):
                for lid, name in ARM_LANDMARKS.items():
                    lm = points[lid]
                    writer.writerow(dict(video=path.name, frame=frame_no, time_s=t, pose_index=pidx,
                        landmark_id=lid, landmark=name, x=lm.x, y=lm.y, z=lm.z,
                        visibility=lm.visibility, presence=lm.presence,
                        x_px=lm.x * width, y_px=lm.y * height))
    temporary.replace(target)
    print(f'{path.name}：{count} 格，{missed} 格沒抓到人體姿勢 → {target}')
    return target
