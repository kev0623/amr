import pytest

from amr_tools import parse_video_name


@pytest.mark.parametrize('name, expected', [
    ('001_N01.mp4', ('001', 'N01')),
    ('001N01_up.MOV', ('001', 'N01_up')),
    ('001_n02_DOWN.mov', ('001', 'N02_down')),
    ('012_E06.mkv', ('012', 'E06')),
    ('P01_C01.mp4', ('P01', 'C01')),
])
def test_parse_video_name(name, expected):
    assert parse_video_name(name) == expected


@pytest.mark.parametrize('name', ['01_N01.mp4', '001_E07.mp4', '001_N01_side.mp4'])
def test_parse_video_name_rejects(name):
    with pytest.raises(ValueError):
        parse_video_name(name)
