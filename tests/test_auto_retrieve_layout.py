# -*- coding: utf-8 -*-
"""自动检索/自动填写窗口两栏布局与非模态行为回归测试。"""

from types import SimpleNamespace
import sys

import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def _group_ancestors(widget):
    out = []
    p = widget.parentWidget()
    while p is not None:
        title = getattr(p, "title", lambda: "")()
        if title:
            out.append(title)
        p = p.parentWidget()
    return out


def test_auto_retrieve_two_column_layout_and_nonmodal(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QGroupBox
    from gui_pyside6.dialogs.auto_retrieve_dialog import AutoRetrieveDialog
    dlg = AutoRetrieveDialog(SimpleNamespace(_ingredient_manager=None))
    assert dlg._fill_all_btn.text() == "一键填写全部 MSDS"
    assert dlg._fill_btn.text() == "仅填入检索结果"
    assert dlg.isModal() is False
    assert dlg.windowModality() == Qt.NonModal
    # 审核、忽略缓存和检索按钮属于左栏“检索进度”
    for name in ("_progress_label", "_review_text", "_review_ack_cb",
                 "_review_confirm_btn", "_skip_cache_cb", "_retrieve_btn", "_fill_btn"):
        groups = _group_ancestors(getattr(dlg, name))
        assert "检索进度" in groups, (name, groups)
    assert "审核与签核" in _group_ancestors(dlg._review_text)
    # 结果区全部属于右栏，不放在检索进度/审核组内
    for name in ("_h_text", "_p_text", "_mix_h_text", "_mix_p_text", "_oel_table",
                 "_exposure_table", "_ghs_text", "_tox_text", "_eco_text", "_transport_text"):
        groups = _group_ancestors(getattr(dlg, name))
        assert groups and groups[0] != "检索进度", (name, groups)
        assert "审核与签核" not in groups
    assert "第一步：检索步骤" in [g.title() for g in dlg.findChildren(QGroupBox)]
    # 窗口默认尺寸不超过屏幕可用工作区
    avail = qapp.primaryScreen().availableGeometry()
    dlg.show()
    qapp.processEvents()
    assert dlg.width() <= avail.width()
    assert dlg.height() <= avail.height()
    assert dlg.isModal() is False
    dlg.close()


def test_open_auto_retrieve_shows_modeless_and_raises(qapp):
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    from PySide6.QtWidgets import QWidget
    main = QWidget()
    main._ingredient_manager = SimpleNamespace(get_all=lambda: [
        {"chinese_name": "X", "cas_number": "1", "concentration": "100%"},
    ])
    main._check_concentration_sum_100 = lambda ingredients: True
    main._auto_retrieve_dialog = None
    main._data_revision = 0
    fake = SimpleNamespace(
        _ingredient_manager=main._ingredient_manager,
        _main=main,
        _raise_auto_retrieve_window=lambda dlg: None,
    )
    IngredientDialog._on_show_auto_retrieve(fake)
    qapp.processEvents()
    dlg = main._auto_retrieve_dialog
    assert dlg is not None
    assert dlg.isModal() is False
    assert dlg.isVisible()
    dlg.close()
    main.close()
    qapp.processEvents()


def test_auto_retrieve_default_split_gives_left_panel_full_width(qapp):
    from gui_pyside6.dialogs.auto_retrieve_dialog import AutoRetrieveDialog
    dlg = AutoRetrieveDialog(SimpleNamespace(_ingredient_manager=None))
    dlg.resize(1464, 915)
    dlg.show()
    for _ in range(5):
        qapp.processEvents()
    left = dlg._splitter.widget(0)
    right = dlg._splitter.widget(1)
    assert dlg._splitter.sizes()[0] >= 520
    assert right.width() >= 600
    assert left.width() >= 520
    # 左栏审核提示、进度说明无需横向滚动即可完整显示
    assert not left.horizontalScrollBar().isVisible()
    assert dlg._review_ack_cb.width() >= dlg._review_ack_cb.sizeHint().width()
    dlg.close()


def test_main_ingredient_manager_uses_modeless_show(qapp, monkeypatch):
    from gui_pyside6.main_window import MSDSMainWindow

    class FakeDialog:
        def __init__(self, main, parent):
            self.shown = False
            self.exec_called = False
            self.modal = True
            self.finished = SimpleNamespace(connect=lambda fn: None)

        def setModal(self, value):
            self.modal = value

        def setWindowModality(self, value):
            self.modality = value

        def setAttribute(self, *args):
            pass

        def show(self):
            self.shown = True

        def raise_(self):
            pass

        def activateWindow(self):
            pass

        def load_formula_data(self, data):
            pass

        def exec(self):
            self.exec_called = True

    import gui_pyside6.dialogs.ingredient_dialog as ingredient_module
    monkeypatch.setattr(ingredient_module, "IngredientDialog", FakeDialog)
    fake_main = SimpleNamespace(
        _ingredient_manager=object(),
        _pending_formula_load=None,
        _ingredient_dialog=None,
        _on_ingredient_dialog_finished=lambda d: None,
    )
    MSDSMainWindow._show_ingredient_manager(fake_main)
    dlg = fake_main._ingredient_dialog
    assert isinstance(dlg, FakeDialog)
    assert dlg.shown and not dlg.exec_called
    assert dlg.modal is False
