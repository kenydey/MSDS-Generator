# -*- coding: utf-8 -*-
"""table_field_to_text 测试"""

from src.tds_table_model import make_table_field, table_field_to_text


def test_table_field_to_text_includes_columns_and_rows():
    field = make_table_field("槽液控制", {
        "blocks": [{
            "title": "中温",
            "columns": ["喷淋", "浸渍"],
            "rows": [{"label": "槽液温度", "values": ["45°C", "50°C"]}],
        }],
        "footer_text": "备注",
    })
    text = table_field_to_text(field)
    assert "中温" in text
    assert "喷淋" in text
    assert "槽液温度" in text
    assert "45°C" in text
    assert "备注" in text
