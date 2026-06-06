# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - Scene 与 MSDS 数据同步
供设计器「同步当前 MSDS」与批量生成共用。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .canvas import LabelScene
from .items import (
    GHSTextItem,
    GHSPictogramItem,
    GHSQRCodeItem,
    GHSLogoItem,
    reapply_user_font_if_set,
)
from .ghs_layout import (
    get_display_value_for_role,
    refresh_labeled_item_html,
    _get_section_value,
    _parse_ghs_pictograms,
    MARGIN_MM,
    PICTOGRAM_SIZE_MM,
)


def apply_form_data_to_scene(
    scene: LabelScene,
    form_data: Dict[str, Any],
    *,
    respect_custom_content: bool = True,
) -> None:
    """将 MSDS form_data 写入场景图元内容，保留模板布局/位置。"""
    form_data = form_data or {}
    scene.set_form_data(form_data)

    for item in scene.items():
        if not isinstance(item, GHSTextItem):
            continue
        role = getattr(item, "role", "") or ""
        if not role or role == "free_text":
            continue
        if respect_custom_content:
            custom = getattr(item, "_custom_content", None)
            value = custom if custom is not None else get_display_value_for_role(form_data, role)
        else:
            value = get_display_value_for_role(form_data, role)
        try:
            tw = item.textWidth()
        except Exception:
            tw = 0
        refresh_labeled_item_html(item, value, scene)
        reapply_user_font_if_set(item)
        if tw:
            try:
                item.setTextWidth(tw)
            except Exception:
                pass
        item.update()

    logo_path = form_data.get("logo_path") or ""
    for item in scene.items():
        if isinstance(item, GHSLogoItem):
            item.set_logo_path(logo_path)

    sections = form_data.get("sections") or {}
    ghs_text = _get_section_value(sections, "section2", ["GHS象形图"]) or ""
    pictogram_codes = _parse_ghs_pictograms(ghs_text) or ["GHS07"]

    pictogram_items = [i for i in scene.items() if isinstance(i, GHSPictogramItem)]
    pictogram_items.sort(key=lambda it: float(it.pos().y()))
    target_visible = pictogram_items[0].isVisible() if pictogram_items else True

    mm = scene.mm_to_px
    default_step_px = (PICTOGRAM_SIZE_MM + 2.0) * mm
    step_px = default_step_px
    if len(pictogram_items) >= 2:
        candidate = float(pictogram_items[1].pos().y() - pictogram_items[0].pos().y())
        if abs(candidate) > 0.5:
            step_px = abs(candidate)

    for idx, code in enumerate(pictogram_codes):
        if idx < len(pictogram_items):
            pictogram_items[idx].set_pictogram_code(code)
        else:
            break

    if len(pictogram_items) > len(pictogram_codes):
        for item in pictogram_items[len(pictogram_codes):]:
            try:
                scene.removeItem(item)
            except Exception:
                pass

    if len(pictogram_items) < len(pictogram_codes):
        w_mm, h_mm = scene.label_width_mm, scene.label_height_mm
        x_default = (w_mm - MARGIN_MM - PICTOGRAM_SIZE_MM) * mm
        n_existing = len(pictogram_items)
        if n_existing > 0:
            x = float(pictogram_items[0].pos().x())
            y_last = float(pictogram_items[-1].pos().y())
            for idx in range(n_existing, len(pictogram_codes)):
                code = pictogram_codes[idx]
                y = y_last + step_px * (idx - (n_existing - 1))
                new_item = GHSPictogramItem(code)
                new_item.setPos(x, y)
                new_item.setVisible(target_visible)
                scene.addItem(new_item)
        else:
            y_bottom = (h_mm - MARGIN_MM - PICTOGRAM_SIZE_MM) * mm
            y_top = y_bottom - step_px * (len(pictogram_codes) - 1)
            x = x_default
            for idx, code in enumerate(pictogram_codes):
                y = y_top + step_px * idx
                new_item = GHSPictogramItem(code)
                new_item.setPos(x, y)
                new_item.setVisible(target_visible)
                scene.addItem(new_item)

    try:
        from .qr_content import build_msds_summary_text

        qr_text = build_msds_summary_text(form_data)
        for item in scene.items():
            if isinstance(item, GHSQRCodeItem):
                item.set_content(qr_text)
    except Exception:
        pass

    scene.update()


def apply_element_visibility_to_scene(
    scene: LabelScene,
    element_visibility: Optional[Dict[str, bool]] = None,
) -> None:
    """按批量「元素选择」节点配置设置图元可见性。"""
    if not element_visibility:
        return

    for item in scene.items():
        if isinstance(item, GHSLogoItem):
            visible = element_visibility.get("logo", True)
            item.setVisible(bool(visible))
        elif isinstance(item, GHSPictogramItem):
            visible = element_visibility.get("pictogram", True)
            item.setVisible(bool(visible))
        elif isinstance(item, GHSQRCodeItem):
            visible = element_visibility.get("qr", True)
            item.setVisible(bool(visible))
        elif isinstance(item, GHSTextItem):
            role = getattr(item, "role", "") or ""
            if role and role != "free_text":
                visible = element_visibility.get(role, True)
                item.setVisible(bool(visible))

    scene.update()
