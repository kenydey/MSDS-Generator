# -*- coding: utf-8 -*-
"""GHS 标签边框区域：居中、内边距、元素约束与重排。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF

if TYPE_CHECKING:
    from .canvas import LabelScene
    from .items import GHSBorderItem, GHSTextItem

CONTENT_PADDING_MM = 5.0
MIN_BORDER_CONTENT_MM = 20.0
ALIGN_MARGIN_MM = 5.0

# 并排短文本字段：reflow 时不强制拉成全宽
COMPACT_TEXT_ROLES = frozenset({
    "signal_word",
    "shelf_life",
    "net_weight",
    "gross_weight",
    "production_date",
    "production_batch",
})


def infer_layout_mode(role: str, explicit: Optional[str] = None) -> str:
    if explicit in ("compact", "full"):
        return explicit
    if (role or "") in COMPACT_TEXT_ROLES:
        return "compact"
    return "full"


def is_compact_text_item(item: "GHSTextItem") -> bool:
    role = getattr(item, "role", "") or ""
    explicit = getattr(item, "_layout_mode", None)
    return infer_layout_mode(role, explicit) == "compact"


def compute_alignment_x_px(
    inner_left_px: float,
    inner_width_px: float,
    text_width_px: float,
    align: str,
    margin_mm: float,
    mm_to_px: float,
) -> float:
    """按对齐方式计算文本块左上角 X（scene 坐标）。"""
    margin_px = float(margin_mm) * float(mm_to_px)
    tw = max(0.0, float(text_width_px))
    inner_w = max(0.0, float(inner_width_px))
    left = float(inner_left_px)
    pos_text = align or "居左(靠左边框5mm)"
    if "居左" in pos_text:
        x = left + margin_px
    elif "居右" in pos_text:
        x = left + inner_w - margin_px - tw
    else:
        x = left + (inner_w - tw) / 2.0
    right_limit = left + inner_w - tw
    if right_limit < left:
        return left
    return max(left, min(x, right_limit))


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


def _compute_item_clamp_delta(item, inner: QRectF) -> Tuple[float, float]:
    """
    计算图元移入内边界所需的平移量。
    文本图元若 setTextWidth 为内区全宽，sceneBoundingRect 宽度≈内区宽度，
    按包围盒钳制会导致无法水平拖动；文本仅约束锚点 X，Y 仍按包围盒高度。
    """
    from .items import GHSTextItem

    br = item.sceneBoundingRect()
    if isinstance(item, GHSTextItem):
        anchor_x = float(item.pos().x())
        dx = 0.0
        if anchor_x < inner.left():
            dx = inner.left() - anchor_x
        elif anchor_x > inner.right():
            dx = inner.right() - anchor_x
        _, dy = compute_clamp_delta(
            br.left(), br.top(), br.right(), br.bottom(),
            inner.left(), inner.top(), inner.right(), inner.bottom(),
        )
        return dx, dy

    return compute_clamp_delta(
        br.left(), br.top(), br.right(), br.bottom(),
        inner.left(), inner.top(), inner.right(), inner.bottom(),
    )


def clamp_selected_items_to_border(scene, padding_mm: float = CONTENT_PADDING_MM) -> None:
    """将当前选中的可移动图元约束在边框内（拖拽结束后调用）。"""
    from .items import GHSBorderItem

    for item in scene.selectedItems():
        if isinstance(item, GHSBorderItem):
            continue
        clamp_item_to_border(item, padding_mm)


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
    # 防止递归：itemChange -> setPos -> itemChange
    if getattr(item, "_ghs_clamping", False):
        return new_pos
    inner = inner_content_rect_scene(scene, padding_mm)
    if inner.width() <= 0 or inner.height() <= 0:
        return new_pos

    item._ghs_clamping = True
    try:
        old = item.pos()
        item.setPos(new_pos)
        dx, dy = _compute_item_clamp_delta(item, inner)
        item.setPos(old)
    finally:
        item._ghs_clamping = False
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
    dx, dy = _compute_item_clamp_delta(item, inner)
    if dx or dy:
        item.setPos(item.pos().x() + dx, item.pos().y() + dy)


def _effective_content_width_px(item: "GHSTextItem", inner_right_px: float) -> float:
    """紧凑字段用实际内容宽度；全宽字段用 textWidth 与可用区域较小值。"""
    try:
        content_w = float(item.boundingRect().width())
    except Exception:
        content_w = 0.0
    try:
        tw = float(item.textWidth() or 0)
    except Exception:
        tw = 0.0
    available = max(0.0, inner_right_px - float(item.pos().x()))
    align = getattr(item, "_text_pos_align", "") or ""
    if is_compact_text_item(item):
        w = content_w if content_w > 0.1 else tw
        eff = max(1.0, min(w, available if available > 0 else w))
        # 居右/居中紧凑字段若 textWidth 远大于实际文字，用文档理想宽度避免 PDF 框过宽
        if tw > 0.1 and ("居中" in align or "居右" in align or "靠右" in align):
            try:
                doc = item.document()
                ideal = float(doc.idealWidth()) if doc is not None else 0.0
                if ideal > 0.1:
                    eff = max(1.0, min(ideal, available if available > 0 else ideal))
            except Exception:
                pass
    elif tw > 0.1:
        eff = min(tw, available if available > 0 else tw)
    else:
        eff = min(content_w, available) if available > 0 else content_w
    return eff


def reflow_border_only(scene: "LabelScene") -> None:
    """仅居中边框并约束非文本图元（不修改文本 textWidth/位置）。"""
    from .items import (
        GHSLogoItem,
        GHSPictogramItem,
        GHSQRCodeItem,
        GHSImageItem,
        GHSDividerItem,
    )

    border = find_border_item(scene)
    if border is not None:
        border.apply_centered_on_scene(scene)

    for item in scene.items():
        if isinstance(item, (GHSLogoItem, GHSPictogramItem, GHSQRCodeItem, GHSImageItem, GHSDividerItem)):
            clamp_item_to_border(item)

    scene.update()


def reflow_scene_after_border_change(
    scene: "LabelScene",
    *,
    reflow_text_widths: bool = False,
) -> None:
    """边框尺寸/画布变化后：居中边框，可选重算全宽文本宽度，约束越界元素。"""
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

    inner = inner_content_rect_scene(scene)
    inner_w = inner.width()

    for item in scene.items():
        if isinstance(item, GHSTextItem):
            if reflow_text_widths and inner_w > 0 and not is_compact_text_item(item):
                try:
                    item.setTextWidth(inner_w)
                except Exception:
                    pass
            if reflow_text_widths or not is_compact_text_item(item):
                clamp_item_to_border(item)
            else:
                dx, dy = _compute_item_clamp_delta(item, inner)
                if dx or dy:
                    item.setPos(item.pos().x() + dx, item.pos().y() + dy)
        elif isinstance(item, (GHSLogoItem, GHSPictogramItem, GHSQRCodeItem, GHSImageItem, GHSDividerItem)):
            clamp_item_to_border(item)

    scene.update()


def prepare_scene_for_export(scene: "LabelScene") -> Dict[int, Dict[str, float]]:
    """
    计算 PDF 导出用的文本位置与宽度（不修改 scene 图元）。
    WYSIWYG：X/Y 与画布 item.pos() 一致，仅截断宽度防止越界。
    返回 {id(item): {"x_px", "width_px", "y_px"}}
    """
    from .items import GHSTextItem

    inner = inner_content_rect_scene(scene)
    metrics: Dict[int, Dict[str, float]] = {}

    for item in scene.items():
        if not isinstance(item, GHSTextItem) or not item.isVisible():
            continue
        eff_w = _effective_content_width_px(item, inner.right())
        metrics[id(item)] = {
            "x_px": float(item.pos().x()),
            "width_px": eff_w,
            "y_px": float(item.pos().y()),
        }

    scene._export_text_metrics = metrics
    return metrics
