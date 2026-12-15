# -*- coding: utf-8 -*-
"""标签 JSON 文件 IO 与打印测试。"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_label_file_io_roundtrip(qapp, tmp_path):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem
    from gui_pyside6.label_designer.label_file_io import (
        export_label_record_to_path,
        load_label_record_from_path,
        resolve_assets_dir,
    )
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict

    scene = LabelScene(label_width_mm=105, label_height_mm=148)
    item = GHSTextItem(role="product_name")
    item.setPlainText("文件导出产品")
    item.setPos(20.0, 30.0)
    scene.addItem(item)

    form_data = {
        "productName": "文件导出产品",
        "version": "1.0",
        "revisionDate": "2026-06-21",
        "sections": {"section1": [{"label": "公司", "value": "测试公司"}]},
    }
    json_path = tmp_path / "my_label.json"
    export_label_record_to_path(scene, form_data, json_path)

    assert json_path.exists()
    assets_dir = resolve_assets_dir(json_path, json.loads(json_path.read_text(encoding="utf-8")))
    assert assets_dir.name == "my_label_assets"

    record = load_label_record_from_path(json_path)
    assert record["产品名称"] == "文件导出产品"
    assert record.get("assets_rel") == "my_label_assets"
    assert Path(record["_resolved_assets_dir"]).exists()

    scene2 = LabelScene(label_width_mm=105, label_height_mm=148)
    data = record["scene"]
    load_scene_from_dict(
        scene2,
        data,
        template_dir=Path(record["_resolved_assets_dir"]),
    )
    found = False
    for it in scene2.items():
        if isinstance(it, GHSTextItem) and it.role == "product_name":
            assert "文件导出产品" in (it.toPlainText() or "")
            found = True
    assert found


def test_load_label_record_from_label_list_wrapper(qapp, tmp_path):
    from gui_pyside6.label_designer.label_file_io import load_label_record_from_path

    rec = {
        "公司名称": "A",
        "产品名称": "B",
        "scene": {"version": 2, "canvas": {"width_mm": 100, "height_mm": 100}, "items": []},
        "assets_rel": "wrap_assets",
    }
    path = tmp_path / "wrap.json"
    (tmp_path / "wrap_assets").mkdir()
    path.write_text(json.dumps({"label_list": [rec]}), encoding="utf-8")

    loaded = load_label_record_from_path(path)
    assert loaded["产品名称"] == "B"
    assert loaded["_resolved_assets_dir"].endswith("wrap_assets")


def test_new_blank_label_clears_canvas(qapp):
    from gui_pyside6.label_designer.editor_window import LabelDesignerWindow
    from gui_pyside6.label_designer.items import GHSTextItem, GHSBorderItem

    editor = LabelDesignerWindow({"productName": "旧产品"}, None)
    editor._mark_clean()
    editor._on_new_blank_label()

    assert editor._form_data.get("productName") == ""
    assert editor._current_label_file is None
    assert editor._is_label_dirty()
    items = [
        i for i in editor._scene.items()
        if not isinstance(i, GHSBorderItem)
    ]
    assert len(items) == 0


def test_configure_printer_margins(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.label_printer import _configure_printer
    from PySide6.QtPrintSupport import QPrinter

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    _configure_printer(printer, scene)
    layout = printer.pageLayout()
    m = layout.margins()
    # 部分平台（如 Windows 的 QPrinter）会把 0 边距钳制到物理最小边距；
    # 这里验证没有额外用户边距，而不是假设所有平台都能返回 0。
    minimum = layout.minimumMargins()
    assert m.left() <= minimum.left() + 0.01
    assert m.top() <= minimum.top() + 0.01
    assert m.right() <= minimum.right() + 0.01
    assert m.bottom() <= minimum.bottom() + 0.01


def test_print_scene_invokes_render(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.label_printer import print_scene
    from PySide6.QtWidgets import QDialog

    scene = LabelScene(label_width_mm=105, label_height_mm=148)

    mock_printer = MagicMock()
    mock_dialog = MagicMock()
    mock_dialog.exec.return_value = QDialog.DialogCode.Accepted

    with patch("PySide6.QtPrintSupport.QPrinter", return_value=mock_printer), \
         patch("PySide6.QtPrintSupport.QPrintDialog", return_value=mock_dialog), \
         patch("gui_pyside6.label_designer.label_printer.render_scene_to_printer") as mock_render:
        ok = print_scene(scene, None, preview=False)

    assert ok is True
    mock_render.assert_called_once()
