# -*- coding: utf-8 -*-
"""TDS PDF 导出测试"""

from pathlib import Path
from unittest.mock import patch

import pytest

from src.pdf_chinese_fonts import (
    is_valid_font_file,
    register_reportlab_chinese_fonts,
    resolve_chinese_font_path,
)
from src.tds_document_layout import TDS_SECTION_TITLES, is_preformatted_field_value
from src.tds_table_parser import parse_preformatted_to_table
from src.tds_table_model import make_table_field
from src.tds_pdf_generator import (
    _build_all_sections_continuous,
    _build_section_table,
    _make_paragraph_styles,
    generate_tds_pdf,
)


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


def test_register_chinese_fonts_finds_font():
    resolved = resolve_chinese_font_path()
    assert resolved is not None, "需要项目 fonts 或 Windows 系统字体"
    path, _is_ttc = resolved
    assert path.exists()
    assert is_valid_font_file(path)
    regular, bold = register_reportlab_chinese_fonts()
    assert regular == "SimSun"
    assert bold in ("SimSun", "SimSun-Bold")


def test_register_fonts_same_name_when_no_separate_bold():
    regular, bold = register_reportlab_chinese_fonts()
    if bold == regular:
        assert regular == "SimSun"


def test_paragraph_styles_use_single_font():
    styles = _make_paragraph_styles("SimSun")
    names = {s.fontName for s in styles.values()}
    assert names == {"SimSun"}


def test_no_forced_page_breaks_in_sections():
    from reportlab.platypus import PageBreak

    styles = _make_paragraph_styles("Helvetica")
    sections = {
        f"section{i}": [{"label": TDS_SECTION_TITLES[i - 1], "value": "测试内容"}]
        for i in range(1, 10)
    }
    story = _build_all_sections_continuous(sections, styles)
    assert not any(isinstance(item, PageBreak) for item in story)


def test_generate_tds_pdf_chinese_in_output(tmp_path: Path):
    data = {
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
    out = tmp_path / "test_tds.pdf"
    generate_tds_pdf(data, out)
    assert out.exists()
    assert out.stat().st_size > 1024

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        pytest.skip("PyPDF2 不可用")

    reader = PdfReader(str(out))
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    assert "产品使用说明书" in text or "产品简介" in text
    assert "硅烷" in text or "MAO" in text


def test_generate_tds_pdf_without_font_raises(tmp_path: Path):
    data = {
        "productName": "测试产品",
        "version": "1.0",
        "revisionDate": "2025-01-01",
        "sections": {},
    }
    out = tmp_path / "no_font.pdf"
    with patch("src.tds_pdf_generator.register_reportlab_chinese_fonts") as mock_reg:
        mock_reg.side_effect = RuntimeError("未找到可用的中文字体")
        with pytest.raises(RuntimeError, match="未找到可用的中文字体"):
            generate_tds_pdf(data, out)


def test_is_preformatted_detects_usage_guidance():
    usage = _mak101_usage_guidance_text()
    assert is_preformatted_field_value(usage) is True
    assert is_preformatted_field_value("普通段落，无连续空格。") is False


def test_pdf_structured_table_uses_nested_table():
    from reportlab.platypus import Table as RLTable

    usage = _mak101_usage_guidance_text()
    table_data = parse_preformatted_to_table(usage)
    assert table_data is not None
    field = make_table_field("使用指导", table_data)
    styles = _make_paragraph_styles("Helvetica")
    flowables = _build_section_table("使用指导", [field], styles)
    tbl = flowables[0]
    value_cell = tbl._cellvalues[1][1]
    assert isinstance(value_cell, RLTable)


def test_pdf_usage_guidance_uses_preformatted():
    from reportlab.platypus import Preformatted

    usage = _mak101_usage_guidance_text()
    styles = _make_paragraph_styles("Helvetica")
    flowables = _build_section_table("使用指导", [{"label": "使用指导", "value": usage}], styles)
    tbl = flowables[0]
    value_cell = tbl._cellvalues[1][1]
    assert isinstance(value_cell, Preformatted)


def test_pdf_usage_guidance_preserves_column_spacing(tmp_path: Path):
    usage = _mak101_usage_guidance_text()
    data = {
        "productName": "脱脂剂 MAK 101",
        "version": "1.0",
        "revisionDate": "2026-01-01",
        "sections": {
            "section4": [{"label": "使用指导", "value": usage}],
        },
    }
    out = tmp_path / "mak101_usage.pdf"
    generate_tds_pdf(data, out)
    assert out.exists()

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        pytest.skip("PyPDF2 不可用")

    reader = PdfReader(str(out))
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    assert "喷淋" in text
    assert "浸渍" in text
    assert "槽液温度" in text
    # 预格式化后两列温度不应被折叠为无空格粘连（旧 bug 特征）
    assert "45 - 55 °C45 - 55 °C" not in text.replace(" ", "")
    assert usage.count("45 - 55 °C") >= 2
