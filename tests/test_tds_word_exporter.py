# -*- coding: utf-8 -*-
"""TDS Word 导出测试"""

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from src.pdf_chinese_fonts import resolve_docx_font_name
from src.tds_document_layout import TDS_LAYOUT, TDS_SECTION_TITLES, format_version_line
from src.tds_word_exporter import export_tds_to_word
from src.tds_table_parser import parse_preformatted_to_table


def _mak101_usage_guidance_text() -> str:
    """从 tds_config.json 读取 MAK 101 使用指导样例。"""
    import json

    config_path = Path(__file__).resolve().parent.parent / "chemical_database" / "tds_config.json"
    with open(config_path, encoding="utf-8") as f:
        data = json.load(f)
    for product in data.get("tds_list", []):
        if product.get("产品名称") == "脱脂剂 MAK 101":
            for field in product.get("sections", {}).get("section4", []):
                if field.get("label") == "使用指导":
                    return field["value"]
    pytest.skip("未找到 MAK 101 使用指导样例")

_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def _sample_data() -> dict:
    return {
        "productName": "硅烷表面处理剂 MAO 502",
        "version": "1.0",
        "revisionDate": "2025-12-01",
        "sections": {
            "section1": [
                {
                    "label": "产品简介",
                    "value": "MAO 502 是基于氟锆酸盐和特殊聚合物技术的多用途液体薄膜前处理剂。",
                }
            ],
            "section2": [
                {"label": "产品应用", "value": "广泛应用于钢铁、镀锌钢及铝合金基材表面前处理。"},
            ],
        },
    }


def test_resolve_docx_font_name():
    name = resolve_docx_font_name()
    assert name in ("宋体", "微软雅黑", "黑体")


def test_word_layout_constants_match_pdf():
    from src.tds_document_layout import TDS_LAYOUT as shared_layout

    assert TDS_LAYOUT is shared_layout
    assert len(TDS_SECTION_TITLES) == 9
    assert TDS_LAYOUT["page_break_between_sections"] is False
    assert TDS_LAYOUT["logo_size_cm"] == 2.1


def test_format_version_line_fullwidth_colon():
    assert format_version_line("1.0", "2025-12-01") == "版本：1.0 | 修订日期：2025-12-01"


def test_no_forced_page_breaks_in_word(tmp_path: Path):
    pytest.importorskip("docx")
    out = tmp_path / "no_break.docx"
    export_tds_to_word(_sample_data(), out)

    with zipfile.ZipFile(out) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
    assert 'w:type="page"' not in xml


def test_generate_tds_word_chinese_in_output(tmp_path: Path):
    pytest.importorskip("docx")
    out = tmp_path / "test_tds.docx"
    export_tds_to_word(_sample_data(), out)
    assert out.exists()
    assert out.stat().st_size > 1024

    with zipfile.ZipFile(out) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
    assert "产品使用说明书" in xml
    assert "产品简介" in xml
    assert "硅烷" in xml or "MAO" in xml


def _bold_is_enabled(b_elem) -> bool:
    val = b_elem.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val")
    if val is None:
        return True
    return val.lower() not in ("0", "false", "off")


def test_word_paragraph_styles_no_bold_titles(tmp_path: Path):
    pytest.importorskip("docx")
    out = tmp_path / "no_bold.docx"
    export_tds_to_word(_sample_data(), out)

    with zipfile.ZipFile(out) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))

    bold_on = [e for e in root.findall(".//w:rPr/w:b", _NS) if _bold_is_enabled(e)]
    assert len(bold_on) == 0

    east_asia = [el.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia")
                 for el in root.findall(".//w:rFonts", _NS)]
    assert any(v == "宋体" or v == "微软雅黑" for v in east_asia if v)


def _cm_to_twips(cm: float) -> int:
    return int(round(cm / 2.54 * 1440))


def test_section_table_column_widths_match_pdf(tmp_path: Path):
    pytest.importorskip("docx")
    out = tmp_path / "col_width.docx"
    export_tds_to_word(_sample_data(), out)

    label_twips = _cm_to_twips(TDS_LAYOUT["col_label_cm"])
    content_twips = _cm_to_twips(TDS_LAYOUT["col_content_cm"])
    total_twips = _cm_to_twips(TDS_LAYOUT["content_width_cm"])

    with zipfile.ZipFile(out) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))

    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    section_grids = []
    for tbl in root.findall(f".//{w_ns}tbl"):
        grid_cols = tbl.find(f"{w_ns}tblGrid")
        if grid_cols is None:
            continue
        widths = [
            int(col.get(f"{w_ns}w"))
            for col in grid_cols.findall(f"{w_ns}gridCol")
            if col.get(f"{w_ns}w")
        ]
        if len(widths) == 2:
            section_grids.append(widths)

    matching = [
        (w0, w1) for w0, w1 in section_grids
        if abs(w0 - label_twips) <= 2 and abs(w1 - content_twips) <= 2
    ]
    assert matching, "分节表应为 4.5cm / 13.5cm 固定列宽"
    for w0, w1 in matching:
        assert abs(w0 + w1 - total_twips) <= 2
        assert abs(w1 / w0 - 3.0) < 0.05


def test_word_structured_table_has_nested_tbl(tmp_path: Path):
    pytest.importorskip("docx")
    usage = _mak101_usage_guidance_text()
    table_data = parse_preformatted_to_table(usage)
    assert table_data is not None
    from src.tds_table_model import make_table_field

    data = {
        "productName": "脱脂剂 MAK 101",
        "version": "1.0",
        "revisionDate": "2026-01-01",
        "sections": {
            "section4": [make_table_field("使用指导", table_data)],
            "section5": [{"label": "槽液控制", "value": "取10mL 槽液进行滴定。", "type": "text"}],
        },
    }
    out = tmp_path / "mak101_table.docx"
    export_tds_to_word(data, out)

    with zipfile.ZipFile(out) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
    assert xml.count("<w:tbl") >= 2
    assert "喷淋" in xml
    assert "取10mL" in xml


def test_word_usage_guidance_preserves_spaces(tmp_path: Path):
    pytest.importorskip("docx")
    usage = _mak101_usage_guidance_text()
    data = {
        "productName": "脱脂剂 MAK 101",
        "version": "1.0",
        "revisionDate": "2026-01-01",
        "sections": {
            "section4": [{"label": "使用指导", "value": usage}],
        },
    }
    out = tmp_path / "mak101_usage.docx"
    export_tds_to_word(data, out)
    assert out.exists()

    with zipfile.ZipFile(out) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
    assert 'space="preserve"' in xml
    assert "喷淋" in xml
    assert "浸渍" in xml
