# -*- coding: utf-8 -*-
"""TDS 参数表模型测试"""

import json
from pathlib import Path

import pytest

from src.tds_table_model import (
    DEFAULT_COLUMNS,
    empty_table_data,
    is_table_field,
    make_table_field,
    normalize_table_field,
    validate_table_field,
)


def test_is_table_field():
    assert is_table_field(make_table_field("使用指导"))
    assert not is_table_field({"label": "x", "value": "y"})


def test_normalize_table_field_pads_values():
    field = normalize_table_field({
        "label": "使用指导",
        "type": "table",
        "table": {
            "blocks": [{
                "columns": ["喷淋", "浸渍"],
                "rows": [{"label": "槽液温度", "values": ["45°C"]}],
            }],
            "footer_text": "",
        },
    })
    assert field["table"]["blocks"][0]["rows"][0]["values"] == ["45°C", ""]


def test_validate_table_field():
    assert validate_table_field(make_table_field("使用指导", empty_table_data()))
