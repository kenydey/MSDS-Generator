# -*- coding: utf-8 -*-
"""scene_msds_sync 单元测试。"""

import sys

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_ingredient_info_updates_despite_custom_content(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem
    from gui_pyside6.label_designer.scene_msds_sync import apply_form_data_to_scene

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    item = GHSTextItem(role="ingredient_info")
    item._custom_content = "硝酸 45 - 60%"
    item.setPlainText("【主要成分】硝酸 45 - 60%")
    scene.addItem(item)

    form_data = {
        "ingredients": [
            {"chinese_name": "表面活性剂", "concentration": "30", "cas": "123-45-6"},
        ],
        "sections": {
            "section3": [
                {"label": "成分行", "value": "硝酸\t\t7732-18-5\t60"},
            ],
        },
    }
    apply_form_data_to_scene(scene, form_data)
    text = item.toPlainText()
    assert "表面活性剂" in text
    assert "硝酸" not in text
    assert item._custom_content is None


def test_production_date_preserved_when_msds_empty(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem
    from gui_pyside6.label_designer.scene_msds_sync import apply_form_data_to_scene

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    item = GHSTextItem(role="production_date")
    item.setPlainText("【生产日期】2026/06/03")
    scene.addItem(item)

    apply_form_data_to_scene(scene, {"production_date": ""})
    assert "2026/06/03" in item.toPlainText()


def test_qr_updates_on_sync(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSQRCodeItem
    from gui_pyside6.label_designer.scene_msds_sync import apply_form_data_to_scene

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    qr = GHSQRCodeItem()
    qr.set_content("old-content")
    scene.addItem(qr)

    form_data = {
        "productName": "测试产品XYZ",
        "sections": {
            "section2": [
                {"label": "信号词", "value": "危险"},
                {"label": "危险性说明", "value": "H302"},
            ],
            "section1": [{"label": "公司", "value": "测试公司"}],
        },
    }
    apply_form_data_to_scene(scene, form_data)
    assert qr.qr_content != "old-content"
    assert "测试产品XYZ" in (qr.qr_content or "")
