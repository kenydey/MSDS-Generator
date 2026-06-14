# -*- coding: utf-8 -*-
"""TDS 参数表文本解析测试"""

import json
from pathlib import Path

import pytest

from src.tds_table_parser import parse_preformatted_to_table
from src.tds_table_model import normalize_table_data


def _mak101_usage_text() -> str:
    config_path = Path(__file__).resolve().parent.parent / "chemical_database" / "tds_config.json"
    with open(config_path, encoding="utf-8") as f:
        data = json.load(f)
    for product in data.get("tds_list", []):
        if product.get("产品名称") == "脱脂剂 MAK 101":
            for field in product.get("sections", {}).get("section4", []):
                if field.get("label") == "使用指导":
                    return field["value"]
    pytest.skip("未找到 MAK 101 使用指导样例")


def test_parse_mak101_two_blocks():
    text = _mak101_usage_text()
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
