# -*- coding: utf-8 -*-
"""标签库打开到设计器：画布应显示库内产品，不被当前 MSDS 覆盖。"""

import sys

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


class _FakeMainWindow:
    def __init__(self, product_name: str = "当前MSDS产品"):
        self._label_designer_window = None
        self._product_name = product_name

    def get_label_designer_form_data(self):
        return {
            "productName": self._product_name,
            "version": "1.0",
            "sections": {
                "section1": [{"label": "产品名称", "value": self._product_name}],
                "section2": [{"label": "信号词", "value": "危险"}],
            },
        }


def _label_record(product_text: str) -> dict:
    return {
        "id": "rec-open-test",
        "公司名称": "测试公司",
        "产品名称": product_text,
        "scene": {
            "version": 2,
            "canvas": {"width_mm": 105, "height_mm": 148},
            "items": [
                {
                    "type": "text",
                    "role": "product_name",
                    "x": 20.0,
                    "y": 30.0,
                    "html": f"<p>{product_text}</p>",
                    "custom_content": product_text,
                }
            ],
        },
    }


def test_load_label_record_not_overwritten_by_msds_sync(qapp):
    from gui_pyside6.label_designer.editor_window import LabelDesignerWindow
    from gui_pyside6.label_designer.items import GHSTextItem

    main = _FakeMainWindow("当前MSDS产品")
    editor = LabelDesignerWindow(main.get_label_designer_form_data(), None)
    editor._msds_main_window = main
    main._label_designer_window = editor

    record = _label_record("库内产品XYZ")
    editor.load_label_record(record)

    assert editor._form_data.get("productName") == "库内产品XYZ"
    found = False
    for it in editor._scene.items():
        if isinstance(it, GHSTextItem) and it.role == "product_name":
            text = it.toPlainText() or it.toHtml() or ""
            assert "库内产品XYZ" in text
            assert "当前MSDS产品" not in text
            found = True
    assert found


def test_open_label_record_in_editor_reuses_main_window_editor(qapp):
    from gui_pyside6.label_designer.editor_window import LabelDesignerWindow
    from gui_pyside6.label_designer.label_db_loader import open_label_record_in_editor
    from gui_pyside6.label_designer.items import GHSTextItem

    main = _FakeMainWindow("MSDS-A")
    editor = LabelDesignerWindow(main.get_label_designer_form_data(), None)
    editor._msds_main_window = main
    main._label_designer_window = editor

    record = _label_record("库内产品B")
    result = open_label_record_in_editor(main, None, record)
    assert result is editor

    for it in editor._scene.items():
        if isinstance(it, GHSTextItem) and it.role == "product_name":
            assert "库内产品B" in (it.toPlainText() or it.toHtml() or "")
