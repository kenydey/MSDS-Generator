# -*- coding: utf-8 -*-
"""TDS 节标题别名匹配单元测试"""

from __future__ import annotations

import pytest

from src.tds_section_aliases import (
    TDS_SECTION_ALIASES,
    match_section_key,
    normalize_section_heading,
    find_section_positions,
    get_canonical_title,
)


@pytest.mark.parametrize(
    "heading,expected",
    [
        ("产品简介", "section1"),
        ("1. 产品简介", "section1"),
        ("一、产品简介", "section1"),
        ("产品概述", "section1"),
        ("产品应用", "section2"),
        ("2、产品应用", "section2"),
        ("所需化学品", "section3"),
        ("配套化学品", "section3"),
        ("使用指导", "section4"),
        ("使用指南", "section4"),
        ("操作说明", "section4"),
        ("槽液控制", "section5"),
        ("浴液控制", "section5"),
        ("设备材料", "section6"),
        ("设备与材料", "section6"),
        ("储存", "section7"),
        ("存储", "section7"),
        ("包装与储存", "section7"),
        ("劳动防护及环境保护", "section8"),
        ("劳动及环境保护", "section8"),
        ("劳保及环保", "section8"),
        ("废水处理", "section9"),
        ("污水处理", "section9"),
    ],
)
def test_match_section_key_variants(heading: str, expected: str):
    assert match_section_key(heading) == expected


def test_normalize_strips_prefix_and_colon():
    assert normalize_section_heading("四、使用指导：") == "使用指导"
    assert normalize_section_heading("  8. 劳动防护  ") == "劳动防护"


def test_each_section_has_at_least_three_aliases():
    for key, aliases in TDS_SECTION_ALIASES.items():
        assert len(aliases) >= 3, f"{key} needs more aliases"
        assert match_section_key(get_canonical_title(key)) == key


def test_text_split_sample():
    text = """
产品使用说明书 (TDS)
硅烷 MAO 502
版本: 1.0 | 修订日期: 2025-12-01

产品简介
这是简介内容。

产品应用
应用内容在这里。

使用指南
指导说明文字。
"""
    positions = find_section_positions(text)
    keys = [p[1] for p in positions]
    assert "section1" in keys
    assert "section2" in keys
    assert "section4" in keys
