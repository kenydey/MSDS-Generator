# -*- coding: utf-8 -*-
"""项名称显示/透明占位单元测试（需 Qt GUI）"""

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
    effective_show_role_label,
    refresh_labeled_item_html,
    ROLE_LABELS,
)
from gui_pyside6.label_designer.scene_reportlab_exporter import _get_paragraph_markup


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    label = ROLE_LABELS["supplier_info"]
    hidden_html = _format_labeled_html("supplier_info", "地址A", show_label=False)
    assert label in hidden_html
    assert "transparent" in hidden_html
    assert hidden_html.endswith("地址A")

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    scene.show_field_names = True
    item = GHSTextItem(role="supplier_info")
    item._show_role_label = False
    item._custom_content = "地址B"
    scene.addItem(item)
    refresh_labeled_item_html(item, "地址B", scene)
    assert effective_show_role_label(item, scene) is False
    plain = item.toPlainText() or ""
    assert plain.startswith(label)
    assert "地址B" in plain

    markup = _get_paragraph_markup(item)
    assert "#FFFFFF" in markup or label in markup
    assert "地址B" in markup

    scene.show_field_names = False
    assert effective_show_role_label(item, scene) is False
    refresh_labeled_item_html(item, "地址B", scene)
    assert "transparent" in (item.toHtml() or "")

    scene.show_field_names = True
    item._show_role_label = True
    refresh_labeled_item_html(item, "地址B", scene)
    assert f"<b>{label}</b>" in (item.toHtml() or "") or label in (item.toPlainText() or "")

    print("LABEL ROLE LABEL VISIBILITY TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
