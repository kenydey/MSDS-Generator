# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 模板序列化
将 Scene 与元素序列化为 JSON 字典，支持反序列化加载
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont

from .canvas import LabelScene, MM_TO_PX
from .items import (
    GHSTextItem,
    GHSPictogramItem,
    GHSQRCodeItem,
    GHSLogoItem,
    GHSImageItem,
    GHSDividerItem,
    GHSBorderItem,
)

TEMPLATE_VERSION = 2


def collect_manual_fields_from_scene(scene: LabelScene) -> Dict[str, str]:
    """从场景收集手动录入字段（生产批号、保质期等）。"""
    from .item_display_panel import MANUAL_INPUT_ROLES
    from .ghs_layout import extract_body_text_from_item

    out: Dict[str, str] = {}
    fd = getattr(scene, "_form_data", None) or {}
    for role in MANUAL_INPUT_ROLES:
        for item in scene.items():
            if isinstance(item, GHSTextItem) and (item.role or "") == role:
                custom = getattr(item, "_custom_content", None)
                if custom is not None:
                    out[role] = str(custom)
                elif role in fd and fd[role]:
                    out[role] = str(fd[role])
                else:
                    body = extract_body_text_from_item(item)
                    if body:
                        out[role] = body
                break
    return out


def collect_toolbox_visibility_from_scene(scene: LabelScene) -> Dict[str, bool]:
    """从场景图元可见性推断工具箱勾选状态。"""
    vis: Dict[str, bool] = {}
    for item in scene.items():
        if isinstance(item, GHSTextItem):
            role = item.role or ""
            if role:
                vis[role] = item.isVisible()
        elif isinstance(item, GHSLogoItem):
            vis["logo"] = item.isVisible()
        elif isinstance(item, GHSPictogramItem):
            vis["pictogram"] = item.isVisible()
        elif isinstance(item, GHSQRCodeItem):
            vis["qr"] = item.isVisible()
    return vis


def _color_to_hex(color: QColor) -> str:
    return f"#{color.red():02x}{color.green():02x}{color.blue():02x}"


def _hex_to_color(hex_str: str) -> QColor:
    s = (hex_str or "#000000").lstrip("#")
    if len(s) >= 6:
        return QColor(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    return QColor(0, 0, 0)


def _item_to_dict(item: Any, images_base: Optional[Path] = None) -> Optional[Dict]:
    """将单个图元转为可序列化字典。images_base 为模板目录，用于复制图片时记录相对路径。"""
    pos = item.pos()
    pos_list = [round(pos.x(), 2), round(pos.y(), 2)]
    z = item.zValue()
    visible = item.isVisible()

    if isinstance(item, GHSTextItem):
        f = item.font()
        custom = getattr(item, "_custom_content", None)
        return {
            "type": "text",
            "role": item._role or "",
            "pos": pos_list,
            "z": z,
            "visible": visible,
            "font": {"family": f.family(), "size": f.pointSize()},
            "html": item.toHtml() or "",
            "text_pos_align": item._text_pos_align or "居左(靠左边框5mm)",
            "text_width": item.textWidth() if item.textWidth() > 0 else -1,
            "show_role_label": getattr(item, "_show_role_label", True),
            "custom_content": custom,
            "layout_mode": getattr(item, "_layout_mode", None),
        }

    if isinstance(item, GHSPictogramItem):
        size_mm = getattr(item, "_size_mm", 25.0)
        return {
            "type": "pictogram",
            "pictogram_code": item._pictogram_code or "GHS02",
            "size_mm": size_mm,
            "pos": pos_list,
            "z": z,
            "visible": visible,
        }

    if isinstance(item, GHSQRCodeItem):
        return {
            "type": "qr",
            "qr_size_mm": item._qr_size_mm,
            "qr_content": item._qr_content or "",
            "pos": pos_list,
            "z": z,
            "visible": visible,
        }

    if isinstance(item, GHSLogoItem):
        logo_path = item._logo_path or ""
        rel_path = ""
        if logo_path and Path(logo_path).exists() and images_base:
            target = images_base / "images" / "logo.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(logo_path, str(target))
            rel_path = "images/logo.png"
        return {
            "type": "logo",
            "logo_path": rel_path,
            "logo_size_mm": item._logo_size_mm,
            "pos": pos_list,
            "z": z,
            "visible": visible,
        }

    if isinstance(item, GHSImageItem):
        img_path = item._image_path or ""
        rel_path = ""
        if img_path and Path(img_path).exists() and images_base:
            idx = 0
            while (images_base / "images" / f"img_{idx}.png").exists():
                idx += 1
            target = images_base / "images" / f"img_{idx}.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy2(img_path, str(target))
            rel_path = f"images/img_{idx}.png"
        return {
            "type": "image",
            "image_path": rel_path,
            "size_mm": item._size_mm,
            "pos": pos_list,
            "z": z,
            "visible": visible,
        }

    if isinstance(item, GHSDividerItem):
        return {
            "type": "divider",
            "thickness_mm": item._thickness_mm,
            "length_mm": item._length_mm,
            "is_horizontal": item._is_horizontal,
            "pos": pos_list,
            "z": z,
            "visible": visible,
        }

    if isinstance(item, GHSBorderItem):
        r = item.rect()
        return {
            "type": "border",
            "rect": [r.x(), r.y(), r.width(), r.height()],
            "pos": pos_list,
            "content_width_mm": item.content_width_mm,
            "content_height_mm": item.content_height_mm,
            "border_color": _color_to_hex(item._border_color),
            "border_width_mm": item._border_width_mm,
            "line_style": getattr(item, "line_style", "solid"),
            "z": z,
            "visible": visible,
        }

    return None


def _item_from_dict(d: Dict, template_dir: Optional[Path] = None, form_data: Optional[Dict] = None) -> Optional[Any]:
    """从字典创建图元。template_dir 为模板目录，用于解析图片相对路径。"""
    typ = d.get("type") or ""
    pos_list = d.get("pos") or [0, 0]
    pos_x = float(pos_list[0]) if len(pos_list) > 0 else 0
    pos_y = float(pos_list[1]) if len(pos_list) > 1 else 0
    z = d.get("z", 0)
    visible = d.get("visible", True)

    if typ == "text":
        from .items import apply_text_item_font
        from .border_layout import infer_layout_mode

        item = GHSTextItem(role=d.get("role") or "")
        font_data = d.get("font") or {}
        fam = font_data.get("family") or "微软雅黑"
        sz = font_data.get("size") or 10
        saved_font = QFont(fam, int(sz) if sz else 10)
        html = d.get("html") or ""
        if html:
            item.setHtml(html)
        item._user_font = saved_font
        apply_text_item_font(item, saved_font)
        item.set_text_pos_align(d.get("text_pos_align") or "居左(靠左边框5mm)")
        item._show_role_label = d.get("show_role_label", True) is not False
        role = d.get("role") or ""
        item._layout_mode = infer_layout_mode(role, d.get("layout_mode"))
        custom = d.get("custom_content")
        if custom is not None:
            item._custom_content = str(custom)
        tw = d.get("text_width", -1)
        if tw is not None and tw > 0:
            item.setTextWidth(tw)
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "pictogram":
        item = GHSPictogramItem(pictogram_code=d.get("pictogram_code") or "GHS02")
        size_mm = d.get("size_mm", 25.0)
        item._size_mm = size_mm
        item._load_pixmap()
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "qr":
        item = GHSQRCodeItem()
        item.set_qr_size_mm(d.get("qr_size_mm", 15.0))
        content = d.get("qr_content") or ""
        if content:
            item.set_content(content)
        else:
            item.set_content(" ")
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "logo":
        item = GHSLogoItem()
        item._logo_size_mm = d.get("logo_size_mm", 14.0)
        rel_path = d.get("logo_path") or ""
        abs_path = ""
        if rel_path and template_dir:
            abs_path = str(template_dir / rel_path)
        if abs_path and Path(abs_path).exists():
            item._logo_path = abs_path
        item._load_logo()
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "image":
        item = GHSImageItem()
        rel_path = d.get("image_path") or ""
        abs_path = ""
        if rel_path and template_dir:
            abs_path = str(template_dir / rel_path)
        if abs_path and Path(abs_path).exists():
            item._image_path = abs_path
        item._size_mm = d.get("size_mm", 30.0)
        item._load_pixmap()
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "divider":
        item = GHSDividerItem(
            thickness_mm=d.get("thickness_mm", 0.5),
            length_mm=d.get("length_mm", 30.0),
            is_horizontal=d.get("is_horizontal", True),
        )
        item.setPos(pos_x, pos_y)
        item.setZValue(z)
        item.setVisible(visible)
        return item

    if typ == "border":
        from .canvas import MM_TO_PX
        mm_px = MM_TO_PX
        cw = float(d.get("content_width_mm") or 0)
        ch = float(d.get("content_height_mm") or 0)
        if cw <= 0 or ch <= 0:
            rect_data = d.get("rect") or [0, 0, 100, 100]
            cw = float(rect_data[2]) / mm_px if len(rect_data) > 2 else 100.0
            ch = float(rect_data[3]) / mm_px if len(rect_data) > 3 else 150.0
        item = GHSBorderItem(
            QRectF(0, 0, cw * mm_px, ch * mm_px),
            content_width_mm=cw,
            content_height_mm=ch,
        )
        item.set_border_color(_hex_to_color(d.get("border_color") or "#e74c3c"))
        item.set_border_width_mm(float(d.get("border_width_mm", 1.0)))
        item.set_border_line_style(str(d.get("line_style") or "solid"))
        item.setZValue(z)
        item.setVisible(visible)
        return item

    return None


def save_scene_to_dict(scene: LabelScene, images_base: Optional[Path] = None) -> Dict:
    """将场景序列化为字典。images_base 为模板目录，用于复制图片。"""
    items_list: List[Dict] = []
    for item in scene.items():
        d = _item_to_dict(item, images_base)
        if d:
            items_list.append(d)

    return {
        "version": TEMPLATE_VERSION,
        "canvas": {
            "width_mm": scene.label_width_mm,
            "height_mm": scene.label_height_mm,
            "show_field_names": getattr(scene, "show_field_names", True),
        },
        "manual_fields": collect_manual_fields_from_scene(scene),
        "toolbox_visibility": collect_toolbox_visibility_from_scene(scene),
        "items": items_list,
    }


def load_scene_from_dict(
    scene: LabelScene,
    data: Dict,
    template_dir: Optional[Path] = None,
    form_data: Optional[Dict] = None,
) -> None:
    """从字典加载到场景。清空画布后按 item 重建。"""
    version = data.get("version", 1)
    if version > TEMPLATE_VERSION:
        raise ValueError(f"模板版本 {version} 不支持，当前支持至 v{TEMPLATE_VERSION}")

    canvas_data = data.get("canvas") or {}
    w_mm = float(canvas_data.get("width_mm", 105))
    h_mm = float(canvas_data.get("height_mm", 148))

    scene.clear()
    scene.label_width_mm = w_mm
    scene.label_height_mm = h_mm
    scene.show_field_names = canvas_data.get("show_field_names", True)
    margin_px = 20
    scene.setSceneRect(
        -margin_px, -margin_px,
        w_mm * scene.mm_to_px + margin_px * 2,
        h_mm * scene.mm_to_px + margin_px * 2,
    )
    if form_data:
        scene.set_form_data(form_data)

    manual_fields = data.get("manual_fields") or {}
    if manual_fields and hasattr(scene, "_form_data"):
        merged = dict(getattr(scene, "_form_data", None) or form_data or {})
        merged.update(manual_fields)
        scene.set_form_data(merged)

    items_data = data.get("items") or []
    for d in items_data:
        item = _item_from_dict(d, template_dir, form_data)
        if item:
            scene.addItem(item)

    scene._template_manual_fields = dict(manual_fields)
    scene._template_toolbox_visibility = dict(data.get("toolbox_visibility") or {})

    from .border_layout import reflow_border_only
    reflow_border_only(scene)
