"""影片命名、資料夾與人工標記表。"""
from pathlib import Path
import datetime
import re

import numpy as np
import pandas as pd

PATTERN = re.compile(r'^(\d{3,})_?(N0[12](?:_(?:up|down|all))?|E0[1-6])$', re.I)
LEGACY_PATTERN = re.compile(r'^(P\d+)_(C\d+)$', re.I)
ANNOTATION_COLUMNS = ['participant', 'condition', 'video', 'trial', 'cue_type',
                      'start_s', 'cue_s', 'end_s', 'hand', 'hand_move_s', 'complete_s', 'notes']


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
        'test_videos': '05_Test_Videos', 'test_results': '06_Test_Results',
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
            stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            destination.with_name(f'{destination.stem}_backup_{stamp}.csv').write_bytes(destination.read_bytes())
        old = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
        old.to_csv(destination, index=False, encoding='utf-8-sig')
    return old
