# -*- coding: utf-8 -*-
"""import_confidence_scorer 单元测试。"""

from __future__ import annotations

from src.import_confidence_scorer import (
    ParseMeta,
    score_field,
    score_parse_result,
    tier_from_score,
)
from src.pdf_parse_result_editor import EditableParseResult


def test_tier_from_score():
    assert tier_from_score(0.90) == "high"
    assert tier_from_score(0.70) == "medium"
    assert tier_from_score(0.40) == "low"


def test_keyword_match_high_confidence():
    fc = score_field(
        "产品名称",
        "测试产品",
        source_text="产品名称：测试产品",
        meta=ParseMeta(matched_keyword="产品名称"),
    )
    assert fc.tier == "high"
    assert "keyword_match" in fc.reasons


def test_ocr_and_regex_fallback_lower_score():
    fc = score_field(
        "地址",
        "某地址",
        source_text="",
        meta=ParseMeta(used_ocr=True, regex_fallback=True),
    )
    assert fc.tier in ("medium", "low")
    assert fc.score < 0.85


def test_cas_format_boost():
    fc = score_field(
        "CAS号",
        "64-17-5",
        source_text="CAS号：64-17-5",
        meta=ParseMeta(matched_keyword="CAS号"),
    )
    assert fc.score >= 0.85


def test_score_parse_result_updates_fields():
    editable = EditableParseResult()
    editable.add_field(1, "产品名称", "A", raw_text="产品名称：A")
    score_parse_result(editable, parse_meta={"engine_used": "test"})
    f = editable.get_field(1, "产品名称")
    assert f is not None
    assert f.confidence_tier in ("high", "medium", "low")
    assert f.confidence > 0
