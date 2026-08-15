# -*- coding: utf-8 -*-
"""标签数据库单元测试。"""

import json
import sys
import tempfile
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_label_database_roundtrip(qapp, tmp_path):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem, GHSBorderItem
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict
    from src.label_database import LabelDatabase, build_label_record_from_scene, label_record_assets_dir

    db_folder = tmp_path / "chemical_database"
    db_folder.mkdir()
    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    item = GHSTextItem(role="product_name")
    item.setPlainText("【产品名称】测试产品")
    item.setPos(20.0, 30.0)
    scene.addItem(item)

    form_data = {
        "productName": "测试产品",
        "version": "1.0",
        "revisionDate": "2026-06-03",
        "sections": {
            "section1": [{"label": "公司", "value": "测试公司"}],
        },
    }
    rec = build_label_record_from_scene(scene, form_data, label_name="测试标签", db_folder=db_folder)
    rec["产品ID"] = "60400"

    db = LabelDatabase(db_folder=db_folder)
    rid = db.add_record(rec)
    assert rid

    loaded = db.get_by_company_product("测试公司", "测试产品")
    assert len(loaded) == 1
    assert loaded[0]["scene"]["canvas"]["width_mm"] == 210

    scene2 = LabelScene(label_width_mm=105, label_height_mm=148)
    data = loaded[0]["scene"]
    assets = label_record_assets_dir(loaded[0], db_folder=db_folder)
    load_scene_from_dict(scene2, data, template_dir=assets if assets.exists() else None)
    found = False
    for it in scene2.items():
        if isinstance(it, GHSTextItem) and it.role == "product_name":
            assert "测试产品" in it.toPlainText()
            assert abs(it.pos().x() - 20.0) < 0.01
            found = True
    assert found


def test_label_database_import_export_json(qapp, tmp_path):
    from src.label_database import LabelDatabase

    db_folder = tmp_path / "db"
    db = LabelDatabase(db_folder=db_folder)
    db.add_record({
        "公司名称": "A公司",
        "产品名称": "B产品",
        "版本号": "1.0",
        "scene": {"version": 2, "canvas": {"width_mm": 100, "height_mm": 100}, "items": []},
    })
    export_path = tmp_path / "export.json"
    with open(export_path, "w", encoding="utf-8") as f:
        json.dump({"label_list": db.rows}, f, ensure_ascii=False)

    db2_folder = tmp_path / "db2"
    db2 = LabelDatabase(db_folder=db2_folder)
    n = db2.import_from_json(export_path)
    assert n == 1
    assert len(db2.get_by_company_product("A公司", "B产品")) == 1


def test_label_version_dialog_opens_with_versions(qapp):
    from gui_pyside6.dialogs.label_version_dialog import LabelVersionSelectDialog

    versions = [{
        "公司名称": "测试公司",
        "产品名称": "测试产品",
        "版本号": "1.0",
        "修订日期": "2026-06-03",
        "label_name": "测试标签",
        "scene": {"version": 2, "canvas": {"width_mm": 210, "height_mm": 148}, "items": []},
    }]
    dlg = LabelVersionSelectDialog(
        company_name="测试公司",
        product_name="测试产品",
        versions=versions,
    )
    assert dlg._list.count() == 1
    assert dlg._open_btn.isEnabled()
