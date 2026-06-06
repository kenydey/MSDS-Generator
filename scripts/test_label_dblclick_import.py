# -*- coding: utf-8 -*-
"""验证 GHSTextItem 双击路径可解析 extract_body_text_from_item（需 Qt GUI）"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication

from gui_pyside6.label_designer.canvas import LabelScene
from gui_pyside6.label_designer.items import GHSTextItem
from gui_pyside6.label_designer.ghs_layout import (
    _format_labeled_html,
    extract_body_text_from_item,
    ensure_missing_text_roles,
)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    scene.set_form_data({"production_date": "2024-06-01", "production_batch": "B20240601"})

    pd = GHSTextItem(role="production_date")
    pd.setHtml(_format_labeled_html("production_date", "2024-06-01", show_label=True))
    pd.setPos(20, 400)
    scene.addItem(pd)

    created = ensure_missing_text_roles(scene, scene._form_data)
    assert len(created) == 1
    assert created[0].role == "production_batch"
    assert created[0].pos().x() > pd.pos().x()

    item = GHSTextItem(role="production_batch")
    item.setHtml(_format_labeled_html("production_batch", "B001", show_label=True))
    item._custom_content = "B001"
    assert extract_body_text_from_item(item) == "B001"

    from gui_pyside6.label_designer.ghs_layout import apply_display_content_to_item

    scene.addItem(item)
    item._custom_content = None
    apply_display_content_to_item(item, "B002")
    assert extract_body_text_from_item(item) == "B002"

    print("LABEL DBLCLICK IMPORT TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
