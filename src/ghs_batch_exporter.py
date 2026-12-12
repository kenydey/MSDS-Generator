# -*- coding: utf-8 -*-
"""GHS 标签批量 PDF 导出（服务层，供交付包与标签设计器共用）。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, TYPE_CHECKING

from src.msds_database import record_to_form_data as msds_record_to_form_data

if TYPE_CHECKING:
    from src.label_database import LabelDatabase


def resolve_ghs_template_id(template_id: Optional[str] = None) -> str:
    """解析 GHS 标签模板 ID（参数优先，否则默认模板）。"""
    tid = (template_id or "").strip()
    if tid:
        return tid
    try:
        from gui_pyside6.label_designer.template_manager import get_default_template_id

        return get_default_template_id() or ""
    except Exception:
        return ""


def _ensure_qt_app():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def _apply_template_manual_fields(scene, manual_fields: Dict[str, str]) -> None:
    """批量导出：以模板内手动录入值为准，覆盖 MSDS 同名字段。"""
    if not manual_fields:
        return
    from gui_pyside6.label_designer.items import GHSTextItem, reapply_user_font_if_set
    from gui_pyside6.label_designer.ghs_layout import refresh_labeled_item_html

    fd = getattr(scene, "_form_data", None) or {}
    for key, val in manual_fields.items():
        fd[key] = val
    if hasattr(scene, "set_form_data"):
        scene.set_form_data(fd)
    for item in scene.items():
        if not isinstance(item, GHSTextItem):
            continue
        role = item.role or ""
        if role not in manual_fields:
            continue
        val = manual_fields[role]
        item._custom_content = val
        refresh_labeled_item_html(item, val, scene)
        reapply_user_font_if_set(item)
        item.update()


def _load_scene_from_template(template_id: str, form_data: Dict[str, Any]):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.template_manager import load_template
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict
    from gui_pyside6.label_designer.ghs_layout import ensure_missing_text_roles

    result = load_template(template_id)
    data = result.get("data") or {}
    template_dir = result.get("template_dir")
    manual_fields = dict(data.get("manual_fields") or {})
    merged_fd = dict(form_data or {})
    merged_fd.update(manual_fields)
    canvas_data = data.get("canvas") or {}
    w_mm = float(canvas_data.get("width_mm", 105))
    h_mm = float(canvas_data.get("height_mm", 148))
    scene = LabelScene(label_width_mm=w_mm, label_height_mm=h_mm)
    load_scene_from_dict(scene, data, template_dir=template_dir, form_data=merged_fd)
    ensure_missing_text_roles(scene, merged_fd)
    if not manual_fields:
        manual_fields = dict(getattr(scene, "_template_manual_fields", None) or {})
    return scene, manual_fields


def _build_fallback_scene(form_data: Dict[str, Any]):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.ghs_layout import apply_default_layout

    scene = LabelScene(label_width_mm=105, label_height_mm=148)
    apply_default_layout(scene, form_data)
    return scene


def _form_data_from_label_record(label_record: Dict[str, Any]) -> Dict[str, Any]:
    """从标签库记录构建 PDF 导出所需的 form_data（不覆盖 scene 内容）。"""
    rec = label_record or {}
    data = rec.get("scene") or {}
    manual = dict(data.get("manual_fields") or {})
    fd: Dict[str, Any] = {
        "productName": rec.get("产品名称") or "",
        "productNameEn": rec.get("产品英文名称") or "",
        "version": rec.get("版本号") or "1.0",
        "revisionDate": rec.get("修订日期") or "",
        "产品ID": rec.get("产品ID") or "",
        "产品类别": rec.get("产品类别") or "",
        "MYH产品编号": rec.get("MYH产品编号") or "",
        "产品编号前缀": rec.get("产品编号前缀") or "",
        "产品型号": rec.get("产品型号") or "",
        "版本后缀": rec.get("版本后缀") or "",
    }
    fd.update(manual)
    company = str(rec.get("公司名称") or "").strip()
    if company:
        fd["sections"] = {"section1": [{"label": "公司", "value": company}]}
    return fd


def _load_scene_from_label_record(label_record: Dict[str, Any]):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict
    from gui_pyside6.label_designer.ghs_layout import ensure_missing_text_roles
    from src.label_database import label_record_assets_dir

    data = label_record.get("scene") or {}
    if not data:
        raise ValueError("标签记录缺少 scene 数据")
    assets_dir = label_record_assets_dir(label_record)
    fd = _form_data_from_label_record(label_record)
    canvas_data = data.get("canvas") or {}
    w_mm = float(canvas_data.get("width_mm", 105))
    h_mm = float(canvas_data.get("height_mm", 148))
    scene = LabelScene(label_width_mm=w_mm, label_height_mm=h_mm)
    load_scene_from_dict(
        scene,
        data,
        template_dir=assets_dir if assets_dir.exists() else None,
        form_data=fd,
    )
    ensure_missing_text_roles(scene, fd)
    return scene, fd


def render_batch_label_pdf_from_label_record(
    label_record: Dict[str, Any],
    output_path: str,
) -> bool:
    """从标签库记录直接导出 PDF（不注入 MSDS、不应用批量元素选择）。"""
    _ensure_qt_app()
    scene, fd = _load_scene_from_label_record(label_record)
    from gui_pyside6.label_designer.scene_reportlab_exporter import export_scene_to_pdf

    if export_scene_to_pdf(scene, fd, output_path):
        return True
    from gui_pyside6.label_designer.exporter import LabelExporter

    return bool(LabelExporter().export_pdf(scene, output_path))


def render_ghs_label_pdf_for_msds(
    rec: Dict[str, Any],
    output_path: str | Path,
    template_id: Optional[str] = None,
    element_visibility: Optional[Dict[str, bool]] = None,
    label_db: Optional["LabelDatabase"] = None,
) -> Tuple[bool, str]:
    """
    MSDS 记录 → GHS 标签 PDF。
    标签库有记录时优先导出最新标签；否则模板 + MSDS。
    返回 (success, source)，source 为 label_db 或 template。
    """
    if label_db is None:
        from src.label_database import LabelDatabase, resolve_latest_label_for_msds

        label_db = LabelDatabase()
    else:
        from src.label_database import resolve_latest_label_for_msds

    label_rec = resolve_latest_label_for_msds(rec, label_db)
    out = str(output_path)
    if label_rec:
        try:
            ok = render_batch_label_pdf_from_label_record(label_rec, out)
            if ok:
                return True, "label_db"
        except Exception:
            pass

    form_data = msds_record_to_form_data(rec)
    tid = resolve_ghs_template_id(template_id)
    ok = render_batch_label_pdf(
        form_data,
        tid,
        out,
        element_visibility=element_visibility,
    )
    return ok, "template"


def render_batch_label_pdf(
    form_data: Dict[str, Any],
    template_id: str,
    output_path: str,
    element_visibility: Optional[Dict[str, bool]] = None,
) -> bool:
    """
    加载 GHS 标签模板 Scene，注入 MSDS form_data，导出 PDF。
    手动录入字段（生产批号、保质期等）以模板保存值为准。
    """
    from gui_pyside6.label_designer.scene_msds_sync import (
        apply_element_visibility_to_scene,
        apply_form_data_to_scene,
    )

    _ensure_qt_app()
    form_data = form_data or {}
    tid = (template_id or "").strip()
    manual_fields: Dict[str, str] = {}

    if tid:
        try:
            scene, manual_fields = _load_scene_from_template(tid, form_data)
        except Exception:
            scene = _build_fallback_scene(form_data)
    else:
        scene = _build_fallback_scene(form_data)

    apply_form_data_to_scene(scene, form_data, respect_custom_content=True)
    _apply_template_manual_fields(scene, manual_fields)
    apply_element_visibility_to_scene(scene, element_visibility)

    from gui_pyside6.label_designer.scene_reportlab_exporter import export_scene_to_pdf

    if export_scene_to_pdf(scene, form_data, output_path):
        return True

    from gui_pyside6.label_designer.exporter import LabelExporter

    return bool(LabelExporter().export_pdf(scene, output_path))


def render_ghs_label_pdf_from_msds_record(
    rec: Dict[str, Any],
    output_path: str | Path,
    template_id: Optional[str] = None,
    element_visibility: Optional[Dict[str, bool]] = None,
    label_db: Optional["LabelDatabase"] = None,
) -> bool:
    """MSDS 数据库记录 → GHS 标签 PDF（标签库优先）。"""
    ok, _source = render_ghs_label_pdf_for_msds(
        rec,
        output_path,
        template_id=template_id,
        element_visibility=element_visibility,
        label_db=label_db,
    )
    return ok
