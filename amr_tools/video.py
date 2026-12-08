"""解碼影片（以 presentation timestamp 計時）與預覽影格。"""
from pathlib import Path

import numpy as np
import pandas as pd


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
