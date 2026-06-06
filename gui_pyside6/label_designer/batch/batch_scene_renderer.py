# -*- coding: utf-8 -*-
"""
GHS 批量生成 - 基于模板 Scene 的 PDF 渲染
与设计器「导出 PDF」使用相同管线（export_scene_to_pdf）。
"""

from __future__ import annotations

import sys
from typing import Any, Dict, Optional

from ..canvas import LabelScene
from ..ghs_layout import apply_default_layout, ensure_missing_text_roles
from ..scene_msds_sync import apply_element_visibility_to_scene, apply_form_data_to_scene


def _ensure_qt_app():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def _load_scene_from_template(
    template_id: str,
    form_data: Dict[str, Any],
) -> LabelScene:
    from ..template_manager import load_template
    from ..template_serializer import load_scene_from_dict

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


def _build_fallback_scene(form_data: Dict[str, Any]) -> LabelScene:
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
    加载模板 Scene，注入 MSDS 数据，按元素可见性导出 PDF。
    与设计器 export_scene_to_pdf 行为一致。
    """
    _ensure_qt_app()
    form_data = form_data or {}
    tid = (template_id or "").strip()

    scene: LabelScene
    if tid:
        try:
            scene = _load_scene_from_template(tid, form_data)
        except Exception:
            scene = _build_fallback_scene(form_data)
    else:
        scene = _build_fallback_scene(form_data)

    apply_form_data_to_scene(scene, form_data, respect_custom_content=False)
    apply_element_visibility_to_scene(scene, element_visibility)

    from ..scene_reportlab_exporter import export_scene_to_pdf

    if export_scene_to_pdf(scene, form_data, output_path):
        return True

    from ..exporter import LabelExporter

    return bool(LabelExporter().export_pdf(scene, output_path))
