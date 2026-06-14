# -*- coding: utf-8 -*-
"""GHS 标签边框区域：居中、内边距、元素约束与重排。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF

if TYPE_CHECKING:
    from .canvas import LabelScene
    from .items import GHSBorderItem

CONTENT_PADDING_MM = 5.0
MIN_BORDER_CONTENT_MM = 20.0


def compute_centered_position_mm(
    canvas_w_mm: float,
    canvas_h_mm: float,
    content_w_mm: float,
    content_h_mm: float,
) -> Tuple[float, float]:
    """边框区域在画布内的居中偏移 (left_mm, top_mm)。"""
    return (
        (float(canvas_w_mm) - float(content_w_mm)) / 2.0,
        (float(canvas_h_mm) - float(content_h_mm)) / 2.0,
    )


def clamp_content_size_mm(
    content_w_mm: float,
    content_h_mm: float,
    canvas_w_mm: float,
    canvas_h_mm: float,
    min_mm: float = MIN_BORDER_CONTENT_MM,
) -> Tuple[float, float]:
    """将边框区域尺寸限制在画布范围内。"""
    cw = max(min_mm, min(float(content_w_mm), float(canvas_w_mm)))
    ch = max(min_mm, min(float(content_h_mm), float(canvas_h_mm)))
    return cw, ch


def inner_width_mm(content_w_mm: float, padding_mm: float = CONTENT_PADDING_MM) -> float:
    return max(0.0, float(content_w_mm) - 2.0 * float(padding_mm))


def compute_clamp_delta(
    rect_left: float,
    rect_top: float,
    rect_right: float,
    rect_bottom: float,
    inner_left: float,
    inner_top: float,
    inner_right: float,
    inner_bottom: float,
) -> Tuple[float, float]:
    """计算将矩形移入内边界所需的最小平移量。"""
    dx = dy = 0.0
    if rect_left < inner_left:
        dx = inner_left - rect_left
    elif rect_right > inner_right:
        dx = inner_right - rect_right
    if rect_top < inner_top:
        dy = inner_top - rect_top
    elif rect_bottom > inner_bottom:
        dy = inner_bottom - rect_bottom
    return dx, dy


def find_border_item(scene) -> Optional["GHSBorderItem"]:
    from .items import GHSBorderItem

    for item in scene.items():
        if isinstance(item, GHSBorderItem):
            return item
    return None


def border_content_rect_scene(scene: "LabelScene") -> QRectF:
    """边框外接矩形（scene 坐标）。"""
    border = find_border_item(scene)
    if border is not None:
        return border.sceneBoundingRect()
    mm = scene.mm_to_px
    return QRectF(0, 0, scene.label_width_mm * mm, scene.label_height_mm * mm)


def border_content_rect_mm(scene: "LabelScene") -> Tuple[float, float, float, float]:
    """(left_mm, top_mm, width_mm, height_mm)。"""
    r = border_content_rect_scene(scene)
    mm = scene.mm_to_px
    return r.left() / mm, r.top() / mm, r.width() / mm, r.height() / mm


def inner_content_rect_scene(
    scene: "LabelScene",
    padding_mm: float = CONTENT_PADDING_MM,
) -> QRectF:
    """边框内缩 padding 后的可放置区域（scene 坐标）。"""
    outer = border_content_rect_scene(scene)
    pad = padding_mm * scene.mm_to_px
    return outer.adjusted(pad, pad, -pad, -pad)


def border_inner_width_px(
    scene: "LabelScene",
    padding_mm: float = CONTENT_PADDING_MM,
) -> float:
    inner = inner_content_rect_scene(scene, padding_mm)
    return max(0.0, inner.width())


def border_inner_origin_px(scene: "LabelScene") -> Tuple[float, float]:
    inner = inner_content_rect_scene(scene)
    return inner.left(), inner.top()


def clamp_position_to_border(item, new_pos: QPointF, padding_mm: float = CONTENT_PADDING_MM) -> QPointF:
    """itemChange 用：返回约束后的新位置。"""
    scene = item.scene()
    if scene is None:
        return new_pos
    inner = inner_content_rect_scene(scene, padding_mm)
    if inner.width() <= 0 or inner.height() <= 0:
        return new_pos

    old = item.pos()
    item.setPos(new_pos)
    br = item.sceneBoundingRect()
    dx, dy = compute_clamp_delta(
        br.left(), br.top(), br.right(), br.bottom(),
        inner.left(), inner.top(), inner.right(), inner.bottom(),
    )
    item.setPos(old)
    if dx or dy:
        return QPointF(new_pos.x() + dx, new_pos.y() + dy)
    return new_pos


def clamp_item_to_border(item, padding_mm: float = CONTENT_PADDING_MM) -> None:
    """将元素当前位置约束在边框内。"""
    scene = item.scene()
    if scene is None:
        return
    inner = inner_content_rect_scene(scene, padding_mm)
    if inner.width() <= 0 or inner.height() <= 0:
        return
    br = item.sceneBoundingRect()
    dx, dy = compute_clamp_delta(
        br.left(), br.top(), br.right(), br.bottom(),
        inner.left(), inner.top(), inner.right(), inner.bottom(),
    )
    if dx or dy:
        item.setPos(item.pos().x() + dx, item.pos().y() + dy)


def reflow_scene_after_border_change(scene: "LabelScene") -> None:
    """边框尺寸/画布变化后：居中边框、重算文本宽度、约束所有可移动元素。"""
    from .items import (
        GHSTextItem,
        GHSLogoItem,
        GHSPictogramItem,
        GHSQRCodeItem,
        GHSImageItem,
        GHSDividerItem,
    )

    border = find_border_item(scene)
    if border is not None:
        border.apply_centered_on_scene(scene)

    inner_w = border_inner_width_px(scene)

    for item in scene.items():
        if isinstance(item, GHSTextItem):
            if inner_w > 0:
                try:
                    item.setTextWidth(inner_w)
                except Exception:
                    pass
            clamp_item_to_border(item)
        elif isinstance(item, (GHSLogoItem, GHSPictogramItem, GHSQRCodeItem, GHSImageItem, GHSDividerItem)):
            clamp_item_to_border(item)

    scene.update()
