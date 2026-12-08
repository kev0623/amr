"""從 21 點手部座標算伸手（手腕速度）與翻掌（手掌朝向）。

兩個指標都在影像平面上計算，單位是像素，不是公尺。
動作起點門檻、平滑方式等正式分析規則，要看過實際資料後再決定，這裡不做。
"""
from pathlib import Path

import numpy as np
import pandas as pd

WRIST, INDEX_MCP, PINKY_MCP = 0, 5, 17


def load_hand(landmarks_file, hand, start_s=None, end_s=None):
    """讀出指定左右手標籤，每格一列：frame、time_s、x_0…x_20、y_0…y_20（像素）。

    同一格出現兩隻以上同標籤的手時，無法確定哪一隻才對，整格排除，
    排除的格數記在 result.attrs['ambiguous_frames']。
    """
    if hand not in ('Left', 'Right'):
        raise ValueError('hand 請填 Left 或 Right。')
    parts = []
    for chunk in pd.read_csv(landmarks_file, chunksize=200_000):
        keep = chunk.hand.eq(hand)
        if start_s is not None:
            keep &= chunk.time_s >= start_s
        if end_s is not None:
            keep &= chunk.time_s < end_s
        parts.append(chunk.loc[keep, ['frame', 'time_s', 'hand_index', 'landmark_id', 'x_px', 'y_px']])
    d = pd.concat(parts, ignore_index=True)
    per_frame = d[d.landmark_id.eq(WRIST)].groupby('frame').size()
    ambiguous = per_frame.index[per_frame > 1]
    d = d[~d.frame.isin(ambiguous)]
    wide = d.pivot(index=['frame', 'time_s'], columns='landmark_id', values=['x_px', 'y_px'])
    wide.columns = [f"{'x' if axis == 'x_px' else 'y'}_{lid}" for axis, lid in wide.columns]
    wide = wide.reset_index().sort_values('frame', ignore_index=True)
    wide.attrs['ambiguous_frames'] = int(len(ambiguous))
    return wide


def wrist_speed(wide):
    """手腕在相鄰兩格之間的速度（像素/秒）。中間有漏抓的格，速度留空，不跨格估算。"""
    dx, dy = wide.x_0.diff(), wide.y_0.diff()
    dt = wide.time_s.diff()
    speed = np.hypot(dx, dy) / dt
    return speed.where(wide.frame.diff().eq(1))


def palm_orientation(wide):
    """手掌三角形（0 手腕、5 食指根、17 小指根）的朝向，範圍 -1 到 1。

    值是 0→5 與 0→17 兩向量的 2D 叉積除以兩向量長度。手心、手背對相機時正負號相反，
    所以正負號反轉代表翻掌。哪個正負號對應哪一面，要先對照畫面確認一次。
    """
    ax, ay = wide[f'x_{INDEX_MCP}'] - wide.x_0, wide[f'y_{INDEX_MCP}'] - wide.y_0
    bx, by = wide[f'x_{PINKY_MCP}'] - wide.x_0, wide[f'y_{PINKY_MCP}'] - wide.y_0
    return (ax * by - ay * bx) / (np.hypot(ax, ay) * np.hypot(bx, by))


def hand_metrics(landmarks_file, hand, start_s=None, end_s=None, cue_s=None):
    """一次算出每格的手腕速度與手掌朝向；給 cue_s 時加上相對提示的時間。"""
    wide = load_hand(landmarks_file, hand, start_s, end_s)
    result = wide[['frame', 'time_s']].copy()
    if cue_s is not None:
        result['relative_cue_s'] = result.time_s - cue_s
    result['wrist_speed_px_s'] = wrist_speed(wide)
    result['palm_orientation'] = palm_orientation(wide)
    result.attrs = dict(wide.attrs, source=Path(landmarks_file).name, hand=hand)
    print(f"{hand}：{len(result)} 格可用；同標籤兩隻手而排除 {wide.attrs['ambiguous_frames']} 格")
    return result


def plot_hand_metrics(result, title=''):
    """上下兩張圖：手腕速度、手掌朝向。橫軸優先用相對提示時間。"""
    import matplotlib.pyplot as plt
    x = 'relative_cue_s' if 'relative_cue_s' in result else 'time_s'
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    top.plot(result[x], result.wrist_speed_px_s, color='tab:orange')
    top.set_ylabel('wrist speed (px/s)')
    bottom.plot(result[x], result.palm_orientation, '.-', color='tab:cyan', ms=3)
    bottom.axhline(0, color='grey', lw=0.8)
    bottom.set_ylim(-1.05, 1.05)
    bottom.set_ylabel('palm orientation')
    bottom.set_xlabel('time from cue (s)' if x == 'relative_cue_s' else 'time (s)')
    if x == 'relative_cue_s':
        for ax in (top, bottom):
            ax.axvline(0, color='red', lw=0.8, ls='--')
    top.set_title(title)
    fig.tight_layout()
    plt.show()
    return fig
