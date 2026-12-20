# -*- coding: utf-8 -*-
"""OEL与数据版本统一弹窗测试。"""

import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_oel_data_dialog_tabs_nonmodal_and_dynamic_contents(qapp):
    from gui_pyside6.dialogs.oel_data_dialog import OelDataInfoDialog
    rows = [{
        "组分名称": "丙酮", "CAS No.": "67-64-1", "标准来源": "ACGIH TLV",
        "区域": "美国", "标准版本": "ACGIH TLV", "类型": "TWA", "限值": "500 ppm",
        "临界效应": "刺激", "备注": "",
    }]
    updated = []
    fake_main = SimpleNamespace(
        _last_assessment=SimpleNamespace(oel_rows=rows),
        _update_osha_oel=lambda: updated.append(True),
    )
    dlg = OelDataInfoDialog(fake_main)
    assert dlg.isModal() is False
    assert [dlg._tabs.tabText(i) for i in range(dlg._tabs.count())] == [
        "OEL多来源差异", "更新 OSHA/NIOSH OEL", "数据版本检查",
    ]
    assert dlg._oel_text.toPlainText().strip()
    assert dlg._version_text.toPlainText().strip()
    dlg._osha_update_btn.click()
    qapp.processEvents()
    assert updated == [True]
    # 没有评估行时给出明确提示
    fake_main._last_assessment = None
    dlg.reload_contents()
    assert "没有 OEL 评估行" in dlg._oel_text.toPlainText()
    dlg.close()
