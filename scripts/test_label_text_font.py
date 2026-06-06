# -*- coding: utf-8 -*-
"""GHSTextItem 字体应用单元测试（需 Qt GUI）"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from gui_pyside6.label_designer.items import GHSTextItem, apply_text_item_font
from gui_pyside6.label_designer.ghs_layout import _format_labeled_html


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    item = GHSTextItem(role="h_statement")
    item.setHtml(_format_labeled_html("h_statement", "H302 吞咽有害。", show_label=True))
    target = QFont("黑体", 18)
    apply_text_item_font(item, target)
    f = item.font()
    assert f.pointSize() == 18, f"pointSize={f.pointSize()}"
    assert "黑体" in f.family() or "SimHei" in f.family(), f"family={f.family()}"
    from PySide6.QtGui import QTextCursor

    cursor = QTextCursor(item.document())
    cursor.select(QTextCursor.SelectionType.Document)
    fmt = cursor.charFormat()
    assert fmt.fontPointSize() == 18 or abs(fmt.fontPointSize() - 18) < 0.5
    print("LABEL TEXT FONT TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
