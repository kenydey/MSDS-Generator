# -*- coding: utf-8 -*-
"""TDS 表格控件 Signal 连接回归测试"""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_block_editor_title_text_changed_no_error(qapp):
    from gui_pyside6.tds_generator.table_field_widget import _BlockEditor

    editor = _BlockEditor()
    editor._title_edit.setText("中温")
    editor._title_edit.setText("中温 / 常温")


def test_table_field_widget_label_and_footer_no_error(qapp):
    from gui_pyside6.tds_generator.table_field_widget import TDSTableFieldWidget

    widget = TDSTableFieldWidget(default_label="使用指导")
    widget._label_edit.setText("使用指导-修订")
    widget._footer_edit.setPlainText("补充说明")


def test_text_field_widget_label_no_error(qapp):
    from gui_pyside6.tds_generator.text_field_widget import TDSTextFieldWidget

    widget = TDSTextFieldWidget(default_label="槽液控制")
    widget._label_edit.setText("槽液控制说明")
