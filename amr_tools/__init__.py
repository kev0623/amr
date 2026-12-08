"""AMR 手部分析：本機影片 → 影格時間戳 → 關鍵點 CSV → 人工 Trial 切分 → 指標。

筆記本用 `from amr_tools import ...` 即可，各功能分在下列模組：
- naming：影片命名、資料夾、人工標記表
- video：解碼影片與預覽影格
- extract：MediaPipe 手部 21 點與姿勢（肩、肘、腕）提取
- trials：檢查標記並切出 Trial
- metrics：手腕速度與手掌朝向
"""
from .naming import (ANNOTATION_COLUMNS, list_videos, make_annotations, parse_video_name,
                     read_annotations, setup)
from .video import preview_frame, video_frames
from .extract import (ARM_LANDMARKS, LANDMARK_COLUMNS, MODEL_URL, POSE_COLUMNS, POSE_MODEL_URL,
                      extract_pose, extract_video, get_model, get_pose_model)
from .trials import split_trials, validate_annotations
from .metrics import hand_metrics, load_hand, palm_orientation, plot_hand_metrics, wrist_speed

__all__ = [
    'ANNOTATION_COLUMNS', 'list_videos', 'make_annotations', 'parse_video_name', 'read_annotations', 'setup',
    'preview_frame', 'video_frames',
    'ARM_LANDMARKS', 'LANDMARK_COLUMNS', 'MODEL_URL', 'POSE_COLUMNS', 'POSE_MODEL_URL',
    'extract_pose', 'extract_video', 'get_model', 'get_pose_model',
    'split_trials', 'validate_annotations',
    'hand_metrics', 'load_hand', 'palm_orientation', 'plot_hand_metrics', 'wrist_speed',
]
