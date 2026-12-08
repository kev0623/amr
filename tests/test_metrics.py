import numpy as np
import pandas as pd
import pytest

from amr_tools import LANDMARK_COLUMNS, hand_metrics, load_hand

FPS = 60


def hand_rows(frame, hand, index, wrist, flipped=False):
    """21 points; only 0, 5, 17 matter. flipped mirrors the palm (5 and 17 swap sides)."""
    t = frame / FPS
    side = -1 if flipped else 1
    pts = {lid: (wrist[0] + 50, wrist[1]) for lid in range(21)}
    pts[0] = wrist
    pts[5] = (wrist[0] + 80, wrist[1] - 30 * side)
    pts[17] = (wrist[0] + 70, wrist[1] + 30 * side)
    return [dict(video='t.mp4', frame=frame, time_s=t, hand=hand, hand_index=index, handedness_score=0.9,
                 landmark_id=lid, x=0, y=0, z=0, x_px=x, y_px=y) for lid, (x, y) in pts.items()]


@pytest.fixture
def csv_file(tmp_path):
    rows = []
    for f in range(10):
        if f == 4:
            continue  # missed frame
        rows += hand_rows(f, 'Right', 0, (100 + 6 * f, 200), flipped=f >= 6)
        if f == 8:
            rows += hand_rows(f, 'Right', 1, (400, 400))  # second "Right": ambiguous
        else:
            rows += hand_rows(f, 'Left', 1, (400, 400))
    path = tmp_path / 'x_landmarks.csv'
    pd.DataFrame(rows, columns=LANDMARK_COLUMNS).to_csv(path, index=False)
    return path


def test_ambiguous_frames_are_dropped(csv_file):
    wide = load_hand(csv_file, 'Right')
    assert wide.attrs['ambiguous_frames'] == 1
    assert 8 not in set(wide.frame)
    assert len(wide) == 8


def test_speed_and_palm(csv_file):
    m = hand_metrics(csv_file, 'Right', cue_s=0.05)
    speed = m.set_index('frame').wrist_speed_px_s
    assert speed[1] == pytest.approx(6 * FPS)      # 6 px per frame at 60 fps
    assert np.isnan(speed[5])                      # after missed frame 4: not bridged
    assert np.isnan(speed[9])                      # after dropped frame 8
    palm = m.set_index('frame').palm_orientation
    assert (np.sign(palm[[0, 1, 2, 3, 5]]) == np.sign(palm[0])).all()
    assert (np.sign(palm[[6, 7, 9]]) == -np.sign(palm[0])).all()  # flip changes sign
    assert palm.abs().max() <= 1
    assert m.relative_cue_s.iloc[0] == pytest.approx(-0.05)


def test_time_window(csv_file):
    wide = load_hand(csv_file, 'Right', start_s=2 / FPS, end_s=6 / FPS)
    assert list(wide.frame) == [2, 3, 5]
