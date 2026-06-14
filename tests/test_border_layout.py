# -*- coding: utf-8 -*-
"""border_layout 单元测试（纯数学，不依赖 Qt GUI）。"""

from gui_pyside6.label_designer.border_layout import (
    CONTENT_PADDING_MM,
    clamp_content_size_mm,
    compute_centered_position_mm,
    compute_clamp_delta,
    inner_width_mm,
)


def test_compute_centered_position_mm():
    left, top = compute_centered_position_mm(210, 148, 180, 120)
    assert abs(left - 15.0) < 0.001
    assert abs(top - 14.0) < 0.001


def test_clamp_content_size_to_canvas():
    w, h = clamp_content_size_mm(300, 200, 210, 148)
    assert w == 210
    assert h == 148


def test_clamp_content_size_min():
    w, h = clamp_content_size_mm(10, 10, 210, 148, min_mm=20.0)
    assert w == 20.0
    assert h == 20.0


def test_inner_width_mm():
    assert inner_width_mm(100, CONTENT_PADDING_MM) == 90.0


def test_compute_clamp_delta_left_top():
    dx, dy = compute_clamp_delta(0, 0, 10, 10, 5, 5, 95, 95)
    assert dx == 5
    assert dy == 5


def test_compute_clamp_delta_right_bottom():
    dx, dy = compute_clamp_delta(90, 90, 100, 100, 5, 5, 95, 95)
    assert dx == -5
    assert dy == -5


def test_compute_clamp_delta_inside():
    dx, dy = compute_clamp_delta(10, 10, 20, 20, 5, 5, 95, 95)
    assert dx == 0
    assert dy == 0
