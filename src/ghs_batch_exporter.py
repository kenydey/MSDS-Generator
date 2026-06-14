# -*- coding: utf-8 -*-
"""GHS 标签批量 PDF 导出（服务层，供交付包与标签设计器共用）。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Optional

from src.msds_database import record_to_form_data as msds_record_to_form_data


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


def _load_scene_from_template(template_id: str, form_data: Dict[str, Any]):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.template_manager import load_template
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict
    from gui_pyside6.label_designer.ghs_layout import ensure_missing_text_roles

    result = load_template(template_id)
    data = result.get("data") or {}
    template_dir = result.get("template_dir")
    canvas_data = data.get("canvas") or {}
    w_mm = float(canvas_data.get("width_mm", 105))
    h_mm = float(canvas_data.get("height_mm", 148))
    scene = LabelScene(label_width_mm=w_mm, label_height_mm=h_mm)
    load_scene_from_dict(scene, data, template_dir=template_dir, form_data=form_data)
    ensure_missing_text_roles(scene, form_data)
    return scene


def _build_fallback_scene(form_data: Dict[str, Any]):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.ghs_layout import apply_default_layout

    scene = LabelScene(label_width_mm=105, label_height_mm=148)
    apply_default_layout(scene, form_data)
    return scene


def render_batch_label_pdf(
    form_data: Dict[str, Any],
    template_id: str,
    output_path: str,
    element_visibility: Optional[Dict[str, bool]] = None,
) -> bool:
    """
    加载 GHS 标签模板 Scene，注入 MSDS form_data，导出 PDF。
    与设计器「导出 PDF」行为一致。
    """
    from gui_pyside6.label_designer.scene_msds_sync import (
        apply_element_visibility_to_scene,
        apply_form_data_to_scene,
    )

    _ensure_qt_app()
    form_data = form_data or {}
    tid = (template_id or "").strip()

    if tid:
        try:
            scene = _load_scene_from_template(tid, form_data)
        except Exception:
            scene = _build_fallback_scene(form_data)
    else:
        scene = _build_fallback_scene(form_data)

    apply_form_data_to_scene(scene, form_data, respect_custom_content=False)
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
) -> bool:
    """MSDS 数据库记录 → GHS 标签 PDF。"""
    form_data = msds_record_to_form_data(rec)
    tid = resolve_ghs_template_id(template_id)
    return render_batch_label_pdf(
        form_data,
        tid,
        str(output_path),
        element_visibility=element_visibility,
    )
