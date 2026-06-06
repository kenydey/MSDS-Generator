# -*- coding: utf-8 -*-
"""批量 Scene 渲染：模板 show_field_names 与 PDF markup 回归测试"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication

from gui_pyside6.label_designer.batch.batch_scene_renderer import (
    _load_scene_from_template,
    render_batch_label_pdf,
)
from gui_pyside6.label_designer.ghs_layout import effective_show_role_label
from gui_pyside6.label_designer.items import GHSTextItem
from gui_pyside6.label_designer.scene_reportlab_exporter import _get_paragraph_markup
from gui_pyside6.label_designer.scene_msds_sync import (
    apply_element_visibility_to_scene,
    apply_form_data_to_scene,
)


def _sample_form_data() -> dict:
    return {
        "productName": "测试产品",
        "version": "1.0",
        "sections": {
            "section1": [
                {"label": "产品名称", "value": "测试产品"},
                {"label": "公司", "value": "测试公司"},
            ],
            "section2": [
                {"label": "信号词", "value": "警告"},
                {"label": "GHS象形图", "value": "GHS07"},
                {"label": "危险性说明", "value": "H302"},
                {"label": "防范说明", "value": "P264"},
            ],
        },
        "net_weight": "",
        "gross_weight": "",
        "production_date": "",
        "production_batch": "",
    }


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    template_id = "a6eb8764"
    form_data = _sample_form_data()

    scene = _load_scene_from_template(template_id, form_data)
    assert scene.show_field_names is False, "a6eb8764 模板应 show_field_names=false"

    apply_form_data_to_scene(scene, form_data, respect_custom_content=False)
    apply_element_visibility_to_scene(scene, {"supplier_info": False, "logo": False})

    product_items = [
        i for i in scene.items()
        if isinstance(i, GHSTextItem) and i.role == "product_name"
    ]
    assert product_items, "模板应含 product_name 图元"
    item = product_items[0]
    assert effective_show_role_label(item, scene) is False

    markup = _get_paragraph_markup(item)
    assert "<b>【产品名称】</b>" not in markup
    assert "#FFFFFF" in markup or "transparent" in (item.toHtml() or "").lower()
    assert "测试产品" in markup

    with tempfile.TemporaryDirectory() as tmp:
        out = str(Path(tmp) / "batch_test.pdf")
        ok = render_batch_label_pdf(form_data, template_id, out, {"supplier_info": False})
        assert ok, "render_batch_label_pdf 应成功"
        assert Path(out).exists() and Path(out).stat().st_size > 100

    print("BATCH SCENE RENDERER TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
