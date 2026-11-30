"""单元测试：只覆盖纯函数，不碰 Photoshop / ffmpeg。"""
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from tlflow import cli  # noqa: E402


def test_parse_ev_both():
    assert cli.parse_ev("0.05:-0.10") == (0.05, -0.10)


def test_parse_ev_single():
    assert cli.parse_ev("0.2") == (0.2, 0.2)


def test_parse_ev_empty():
    assert cli.parse_ev("") == (None, None)


def test_signature_changes_with_grade():
    a = cli.signature("xmp", 0.0, 0.0, 1, 10, {"highlights": -60})
    b = cli.signature("xmp", 0.0, 0.0, 1, 10, {"highlights": -70})
    assert a != b, "改调色必须产生新签名，否则旧帧会被误当成已完成"


def test_signature_stable():
    a = cli.signature("xmp", 0.1, -0.1, 1, 10, {"shadows": 40})
    b = cli.signature("xmp", 0.1, -0.1, 1, 10, {"shadows": 40})
    assert a == b


def test_frames_in_filters_raf(tmp_path):
    for name in ("a.RAF", "b.raf", "c.JPG", "d.txt"):
        (tmp_path / name).write_bytes(b"x")
    names = [os.path.basename(p).lower() for p in cli.frames_in(str(tmp_path))]
    assert names == ["a.raf"]
    # 注意：Windows 下 *.raf 通配符大小写不敏感，这里只断言结果去重且唯一


def test_smooth_preserves_length():
    import numpy as np
    y = np.array([0.1, 0.2, 0.5, 0.4, 0.3], dtype=float)
    assert len(cli.smooth(y, 1.0)) == len(y)
