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
    MSDS_AUTO_SYNC_ROLES,
    get_display_value_for_role,
    refresh_labeled_item_html,
    extract_body_text_from_item,
    _get_section_value,
    _parse_ghs_pictograms,
    sync_pictogram_items_to_scene,
)
from .item_display_panel import MANUAL_INPUT_ROLES


def _resolve_sync_value(
    item: GHSTextItem,
    role: str,
    form_data: Dict[str, Any],
    *,
    respect_custom_content: bool,
) -> str:
    """按 role 类型决定同步用 MSDS 值、保留手动内容或 custom_content。"""
    if role in MSDS_AUTO_SYNC_ROLES:
        return get_display_value_for_role(form_data, role)

    msds_value = get_display_value_for_role(form_data, role)

    if role in MANUAL_INPUT_ROLES:
        if not str(msds_value or "").strip():
            return extract_body_text_from_item(item)
        return msds_value

    if respect_custom_content:
        custom = getattr(item, "_custom_content", None)
        if custom is not None:
            return str(custom)
    return msds_value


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
        value = _resolve_sync_value(
            item,
            role,
            form_data,
            respect_custom_content=respect_custom_content,
        )
        refresh_labeled_item_html(item, value, scene)
        if role in MSDS_AUTO_SYNC_ROLES:
            item._custom_content = None
        reapply_user_font_if_set(item)
        item.update()

    from .border_layout import reflow_border_only
    reflow_border_only(scene)

    logo_path = form_data.get("logo_path") or ""
    for item in scene.items():
        if isinstance(item, GHSLogoItem):
            item.set_logo_path(logo_path)

    sections = form_data.get("sections") or {}
    ghs_text = _get_section_value(sections, "section2", ["GHS象形图"]) or ""
    pictogram_codes = _parse_ghs_pictograms(ghs_text) or ["GHS07"]

    pictogram_items = [i for i in scene.items() if isinstance(i, GHSPictogramItem)]
    target_visible = pictogram_items[0].isVisible() if pictogram_items else True
    sync_pictogram_items_to_scene(
        scene,
        pictogram_codes,
        target_visible=target_visible,
    )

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
