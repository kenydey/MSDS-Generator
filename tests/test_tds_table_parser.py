# -*- coding: utf-8 -*-
"""TDS 参数表文本解析测试"""

import pytest

from src.tds_table_parser import parse_preformatted_to_table
from src.tds_table_model import normalize_table_data
from tests.fixture_helpers import load_usage_guidance_table_text


def test_parse_mak101_two_blocks():
    text = load_usage_guidance_table_text()
    table = parse_preformatted_to_table(text)
    assert table is not None
    normalized = normalize_table_data(table)
    assert len(normalized["blocks"]) == 2
    for block in normalized["blocks"]:
        assert block["columns"][:2] == ["喷淋", "浸渍"]
        assert len(block["rows"]) >= 5
        assert block["rows"][0]["label"] == "槽液温度"


def test_parse_plain_text_returns_none():
    assert parse_preformatted_to_table("普通段落，无表格。") is None
