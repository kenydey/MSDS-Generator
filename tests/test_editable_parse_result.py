# -*- coding: utf-8 -*-
"""EditableParseResult 与 preview_dict 互转测试。"""

from __future__ import annotations

from src.pdf_parse_result_editor import EditableParseResult, build_editable_from_preview_dict


def test_from_preview_dict_and_high_confidence_filter():
    preview = {
        "success": True,
        "form_data": {
            "产品名称": "MAK 101",
            "公司": "测试公司",
            "地址": "模糊地址",
        },
        "raw_text": "全文",
        "meta": {
            "sections_raw": {1: "第一部分\n产品名称：MAK 101\n公司：测试公司"},
            "sections": {},
            "field_sources": {
                1: {
                    "产品名称": "产品名称：MAK 101",
                    "公司": "公司：测试公司",
                }
            },
            "ingredients": [],
            "oel_rows": [],
        },
    }
    editable = build_editable_from_preview_dict(preview, score=True)
    assert editable.get_field(1, "产品名称") is not None
    high_only = editable.to_form_data(tier_filter={"high"})
    # 至少高置信字段会被保留（具体数量依赖评分规则）
    assert "产品名称" in high_only or "公司" in high_only


def test_to_preview_dict_sections_raw():
    editable = EditableParseResult()
    editable.add_field(1, "产品名称", "X", raw_text="产品名称：X")
    editable.sections[1].raw_content = "第一部分原文"
    out = editable.to_preview_dict()
    assert out["meta"]["sections_raw"].get(1) == "第一部分原文"
