# -*- coding: utf-8
"""tds_export_helper 与 export_tds_record 集成测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.batch_document_export import export_tds_record
from src.tds_export_helper import (
    export_tds_pdf_from_form_data,
    prepare_tds_export,
    resolve_tds_export_template,
)
from src.tds_template_utils import margins_cm_from_template


def _sample_tds_form_data() -> dict:
    return {
        "companyName": "连云港慕亿泓科技有限公司",
        "productName": "脱脂剂 MAK 101",
        "version": "1.0",
        "revisionDate": "2026-01-01",
        "sections": {
            "section1": [
                {"label": "产品简介", "value": "碱性脱脂剂，用于金属清洗。"},
            ],
            "section2": [
                {"label": "产品应用", "value": "喷淋或浸渍脱脂。"},
            ],
        },
        "logo_path": "",
    }


def test_prepare_tds_export_returns_tuple():
    form_data, template, logo = prepare_tds_export(_sample_tds_form_data())
    assert form_data["productName"] == "脱脂剂 MAK 101"
    assert template is None or isinstance(template, dict)


def test_resolve_tds_export_template():
    tpl = resolve_tds_export_template(_sample_tds_form_data())
    assert tpl is None or isinstance(tpl, dict)


def test_margins_cm_from_template_defaults():
    m = margins_cm_from_template(None)
    assert m["top"] > 0
    assert m["left"] == m["right"]


def test_margins_cm_from_template_override():
    m = margins_cm_from_template({
        "page_margin_top": "2.0",
        "page_margin_left": "1.8",
    })
    assert m["top"] == 2.0
    assert m["left"] == 1.8


def test_export_tds_record_pdf_has_content(tmp_path):
    try:
        from reportlab.platypus import SimpleDocTemplate  # noqa: F401
    except ImportError:
        pytest.skip("reportlab 不可用")

    rec = {
        "公司名称": "连云港慕亿泓科技有限公司",
        "产品名称": "脱脂剂 MAK 101",
        "产品ID": "10100",
        "版本号": "1.0",
        "修订日期": "2026-01-01",
        "sections": _sample_tds_form_data()["sections"],
        "logo_path": "",
    }
    out = tmp_path / "test_tds.pdf"
    export_tds_record(rec, out, "pdf")
    assert out.exists()
    assert out.stat().st_size > 500

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        pytest.skip("PyPDF2 不可用")

    reader = PdfReader(str(out))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "脱脂剂 MAK 101" in text or "产品简介" in text


def test_export_tds_pdf_helper_vs_direct_same_pages(tmp_path):
    try:
        from reportlab.platypus import SimpleDocTemplate  # noqa: F401
        from PyPDF2 import PdfReader
    except ImportError:
        pytest.skip("reportlab 或 PyPDF2 不可用")

    form_data = _sample_tds_form_data()
    path_helper = tmp_path / "via_helper.pdf"
    path_direct = tmp_path / "via_direct.pdf"

    assert export_tds_pdf_from_form_data(form_data, path_helper)

    from src.tds_pdf_generator import generate_tds_pdf
    from src.tds_export_helper import prepare_tds_export

    _, template, logo = prepare_tds_export(form_data)
    assert generate_tds_pdf(form_data, path_direct, logo_path=logo, template=template)

    pages_h = len(PdfReader(str(path_helper)).pages)
    pages_d = len(PdfReader(str(path_direct)).pages)
    assert pages_h == pages_d
    assert path_helper.stat().st_size > 500
