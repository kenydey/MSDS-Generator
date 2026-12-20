# -*- coding: utf-8 -*-
"""工具菜单运输功能合并弹窗测试。"""

import sys

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_transport_info_dialog_has_merged_tabs_and_nonempty_contents(qapp):
    from gui_pyside6.dialogs.transport_info_dialog import TransportInfoDialog
    dlg = TransportInfoDialog()
    assert dlg.isModal() is False
    titles = [dlg._tabs.tabText(i) for i in range(dlg._tabs.count())]
    assert titles == [
        "运输数据缺口", "ADR 2025 运输规则", "ADR 2025 类别阈值",
        "ADR 2025 Part 2", "JT/T 617 规则表",
    ]
    for editor in dlg._editors:
        text = editor.toPlainText()
        assert text.strip()
        assert "读取 " not in text[:20]
    avail = qapp.primaryScreen().availableGeometry()
    assert dlg.width() <= avail.width()
    assert dlg.height() <= avail.height()
    dlg.close()
