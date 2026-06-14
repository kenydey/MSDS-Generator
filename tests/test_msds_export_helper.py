# -*- coding: utf-8
"""msds_export_helper 与 export_msds_record 集成测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.batch_document_export import export_msds_record
from src.msds_export_helper import (
    export_msds_pdf_from_form_data,
    form_data_to_pdf_msds_data,
    prepare_msds_pdf_export,
)


def _sample_form_data() -> dict:
    return {
        "productName": "脱脂剂 MAK 101",
        "version": "1.0",
        "revisionDate": "2026-01-01",
        "sections": {
            "section1": [
                {"label": "公司", "value": "连云港慕亿泓科技有限公司"},
                {"label": "产品名称", "value": "脱脂剂 MAK 101"},
            ],
            "section2": [
                {"label": "GHS危险性类别", "value": "测试类别"},
            ],
            "section3": [
                {"label": "成分行", "value": "氢氧化钠\tSodium hydroxide\t1310-73-2\t5%"},
            ],
        },
        "logo_path": "",
    }


def test_form_data_to_pdf_msds_data():
    msds_data = form_data_to_pdf_msds_data(_sample_form_data())
    assert msds_data["product_name"] == "脱脂剂 MAK 101"
    assert msds_data["version"] == "1.0"
    assert msds_data["revision_date"] == "2026-01-01"
    assert msds_data["section1"]["公司"] == "连云港慕亿泓科技有限公司"
    assert msds_data["section2"]["GHS危险性类别"] == "测试类别"
    assert "section3" in msds_data["sections_list"]
    assert msds_data["sections_list"]["section1"][0]["label"] == "公司"


def test_prepare_msds_pdf_export_returns_tuple():
    msds_data, template, logo = prepare_msds_pdf_export(_sample_form_data())
    assert msds_data["product_name"] == "脱脂剂 MAK 101"
    assert template is None or isinstance(template, dict)


def test_export_msds_record_pdf_has_content(tmp_path):
    try:
        from src.pdf_generator import NEW_PDF_EXPORTER_AVAILABLE
    except ImportError:
        pytest.skip("PDF 导出模块不可用")

    if not NEW_PDF_EXPORTER_AVAILABLE:
        pytest.skip("PDF 导出引擎不可用")

    rec = {
        "公司名称": "连云港慕亿泓科技有限公司",
        "产品名称": "脱脂剂 MAK 101",
        "产品ID": "10100",
        "版本号": "1.0",
        "修订日期": "2026-01-01",
        "sections": _sample_form_data()["sections"],
        "ingredients": [],
        "logo_path": "",
    }
    out = tmp_path / "test_msds.pdf"
    export_msds_record(rec, out, "pdf")
    assert out.exists()
    assert out.stat().st_size > 500

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        pytest.skip("PyPDF2 不可用，跳过 PDF 文本检查")

    reader = PdfReader(str(out))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "连云港慕亿泓科技有限公司" in text or "脱脂剂 MAK 101" in text
    assert text.count("无数据可用") < 16


def test_export_msds_pdf_from_form_data(tmp_path):
    try:
        from src.pdf_generator import NEW_PDF_EXPORTER_AVAILABLE
    except ImportError:
        pytest.skip("PDF 导出模块不可用")

    if not NEW_PDF_EXPORTER_AVAILABLE:
        pytest.skip("PDF 导出引擎不可用")

    out = tmp_path / "direct.pdf"
    ok = export_msds_pdf_from_form_data(_sample_form_data(), out)
    assert ok
    assert out.exists()
    assert out.stat().st_size > 500
