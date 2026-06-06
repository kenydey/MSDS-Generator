# -*- coding: utf-8 -*-
"""TDS 文件导入解析单元测试"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.tds_importer import parse_tds_file, merge_import_into_form_data, TdsImportResult
from src.tds_section_aliases import get_canonical_title
from gui_pyside6.tds_generator.constants import empty_form_data


def test_merge_import_fill_empty_only():
    current = empty_form_data()
    imported = TdsImportResult(
        success=True,
        product_name="测试产品",
        version="2.0",
        revision_date="2025-01-01",
        sections={
            "section1": [{"label": "产品简介", "value": "简介文本"}],
        },
        matched_sections=["section1"],
    )
    merged = merge_import_into_form_data(current, imported, overwrite=False)
    assert merged["productName"] == "测试产品"
    assert merged["sections"]["section1"][0]["value"] == "简介文本"


def test_merge_import_no_overwrite_existing():
    current = empty_form_data()
    current["sections"]["section1"] = [{"label": "产品简介", "value": "已有"}]
    imported = TdsImportResult(
        success=True,
        sections={
            "section1": [{"label": "产品简介", "value": "新内容"}],
        },
        matched_sections=["section1"],
    )
    merged = merge_import_into_form_data(
        current, imported, overwrite=False, selected_section_keys=["section1"]
    )
    assert merged["sections"]["section1"][0]["value"] == "已有"


@pytest.mark.skipif(
    not Path(__file__).resolve().parent.parent.joinpath(
        "TDS_硅烷表面处理剂MAO_502_v1.0_2025-12-01.pdf"
    ).exists(),
    reason="reference PDF not present",
)
def test_parse_reference_pdf():
    root = Path(__file__).resolve().parent.parent
    pdf = root / "TDS_硅烷表面处理剂MAO_502_v1.0_2025-12-01.pdf"
    result = parse_tds_file(pdf)
    assert result.success or len(result.matched_sections) >= 1
    if result.success:
        assert len(result.matched_sections) >= 5


def test_docx_round_trip():
    pytest.importorskip("docx")
    from src.tds_word_exporter import export_tds_to_word

    data = empty_form_data()
    data["productName"] = "RoundTrip产品"
    data["version"] = "1.0"
    data["revisionDate"] = "2025-06-01"
    for i in range(1, 10):
        key = f"section{i}"
        title = get_canonical_title(key)
        data["sections"][key] = [{"label": title, "value": f"{title}内容{i}"}]

    with tempfile.TemporaryDirectory() as td:
        docx_path = Path(td) / "roundtrip.docx"
        export_tds_to_word(data, docx_path)
        result = parse_tds_file(docx_path)
        assert result.success
        assert len(result.matched_sections) >= 8
        assert result.sections.get("section1")
