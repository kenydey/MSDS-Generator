# -*- coding: utf-8 -*-
"""批量 GHS 标签：标签库优先导出测试。"""

import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def _sample_scene_data(product_text: str = "库内产品A") -> dict:
    return {
        "version": 2,
        "canvas": {"width_mm": 105, "height_mm": 148},
        "manual_fields": {"production_batch": "BATCH-001"},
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
    }


def test_resolve_latest_label_for_msds_by_product_id(qapp, tmp_path):
    from src.label_database import LabelDatabase, resolve_latest_label_for_msds

    db_folder = tmp_path / "db"
    db = LabelDatabase(db_folder=db_folder)
    db.add_record({
        "公司名称": "测试公司",
        "产品名称": "旧名产品",
        "产品ID": "60400",
        "版本号": "1.0",
        "saved_at": "2026-01-01T10:00:00",
        "scene": _sample_scene_data("旧版本"),
    })
    db.add_record({
        "公司名称": "测试公司",
        "产品名称": "新名产品",
        "产品ID": "60400",
        "版本号": "2.0",
        "saved_at": "2026-06-01T10:00:00",
        "scene": _sample_scene_data("最新版本"),
    })

    msds_rec = {
        "公司名称": "测试公司",
        "产品名称": "MSDS产品名",
        "产品ID": "60400",
        "版本号": "9.9",
        "修订日期": "2020-01-01",
    }
    picked = resolve_latest_label_for_msds(msds_rec, db)
    assert picked is not None
    assert picked["scene"]["items"][0]["custom_content"] == "最新版本"

    # 产品 ID 按公司隔离：其他公司即使 ID 相同也不应匹配
    other = dict(msds_rec, 公司名称="其他公司")
    assert resolve_latest_label_for_msds(other, db) is None


def test_resolve_latest_label_for_msds_by_company_product(qapp, tmp_path):
    from src.label_database import LabelDatabase, resolve_latest_label_for_msds

    db_folder = tmp_path / "db2"
    db = LabelDatabase(db_folder=db_folder)
    db.add_record({
        "公司名称": "A公司",
        "产品名称": "B产品",
        "版本号": "1.0",
        "saved_at": "2026-02-01T10:00:00",
        "scene": _sample_scene_data("较早"),
    })
    db.add_record({
        "公司名称": "A公司",
        "产品名称": "B产品",
        "版本号": "2.0",
        "saved_at": "2026-06-03T10:00:00",
        "scene": _sample_scene_data("最新保存"),
    })

    msds_rec = {"公司名称": "A公司", "产品名称": "B产品", "版本号": "1.0"}
    picked = resolve_latest_label_for_msds(msds_rec, db)
    assert picked is not None
    assert picked["scene"]["items"][0]["custom_content"] == "最新保存"


def test_render_batch_label_pdf_from_label_record(qapp, tmp_path):
    from src.ghs_batch_exporter import render_batch_label_pdf_from_label_record
    from gui_pyside6.label_designer.items import GHSTextItem

    record = {
        "id": "test-rec-1",
        "公司名称": "测试公司",
        "产品名称": "库内产品",
        "版本号": "1.0",
        "scene": _sample_scene_data("库内专用文本"),
    }
    out = tmp_path / "label_db_export.pdf"
    ok = render_batch_label_pdf_from_label_record(record, str(out))
    assert ok
    assert out.exists() and out.stat().st_size > 100

    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.template_serializer import load_scene_from_dict
    from src.ghs_batch_exporter import _load_scene_from_label_record

    scene, _fd = _load_scene_from_label_record(record)
    found = False
    for it in scene.items():
        if isinstance(it, GHSTextItem) and it.role == "product_name":
            assert "库内专用文本" in (it.toPlainText() or it.toHtml() or "")
            found = True
    assert found


def test_render_ghs_label_pdf_for_msds_fallback_template(qapp, tmp_path, monkeypatch):
    from src.label_database import LabelDatabase
    from src.ghs_batch_exporter import render_ghs_label_pdf_for_msds

    db_folder = tmp_path / "empty_db"
    label_db = LabelDatabase(db_folder=db_folder)

    msds_rec = {
        "公司名称": "无标签公司",
        "产品名称": "无标签产品",
        "版本号": "1.0",
        "修订日期": "2026-06-03",
        "sections": {
            "section1": [{"label": "产品名称", "value": "无标签产品"}],
            "section2": [
                {"label": "信号词", "value": "警告"},
                {"label": "GHS象形图", "value": "GHS07"},
            ],
        },
    }

    template_called = {"count": 0}
    label_called = {"count": 0}

    def fake_label_export(record, output_path):
        label_called["count"] += 1
        Path(output_path).write_bytes(b"%PDF-fake-label")
        return True

    def fake_template_export(form_data, template_id, output_path, element_visibility=None):
        template_called["count"] += 1
        Path(output_path).write_bytes(b"%PDF-fake-template")
        return True

    monkeypatch.setattr(
        "src.ghs_batch_exporter.render_batch_label_pdf_from_label_record",
        fake_label_export,
    )
    monkeypatch.setattr(
        "src.ghs_batch_exporter.render_batch_label_pdf",
        fake_template_export,
    )

    out = tmp_path / "fallback.pdf"
    ok, source = render_ghs_label_pdf_for_msds(
        msds_rec,
        out,
        template_id="",
        label_db=label_db,
    )
    assert ok
    assert source == "template"
    assert template_called["count"] == 1
    assert label_called["count"] == 0


def test_render_ghs_label_pdf_for_msds_uses_label_db(qapp, tmp_path, monkeypatch):
    from src.label_database import LabelDatabase
    from src.ghs_batch_exporter import render_ghs_label_pdf_for_msds

    db_folder = tmp_path / "db3"
    label_db = LabelDatabase(db_folder=db_folder)
    label_db.add_record({
        "公司名称": "C公司",
        "产品名称": "D产品",
        "产品ID": "99999",
        "scene": _sample_scene_data("来自标签库"),
    })

    msds_rec = {
        "公司名称": "C公司",
        "产品名称": "D产品",
        "产品ID": "99999",
        "版本号": "1.0",
    }

    template_called = {"count": 0}

    def fake_template_export(form_data, template_id, output_path, element_visibility=None):
        template_called["count"] += 1
        return False

    monkeypatch.setattr(
        "src.ghs_batch_exporter.render_batch_label_pdf",
        fake_template_export,
    )

    out = tmp_path / "from_db.pdf"
    ok, source = render_ghs_label_pdf_for_msds(
        msds_rec,
        out,
        template_id="fake-template",
        label_db=label_db,
    )
    assert ok
    assert source == "label_db"
    assert template_called["count"] == 0
    assert out.exists() and out.stat().st_size > 50
