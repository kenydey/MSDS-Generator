# -*- coding: utf-8 -*-
"""TDS 生成器常量"""

from __future__ import annotations

from typing import List, Tuple

TDS_SECTION_TITLES: List[str] = [
    "产品简介",
    "产品应用",
    "所需化学品",
    "使用指导",
    "槽液控制",
    "设备材料",
    "储存",
    "劳动防护及环境保护",
    "废水处理",
]

TDS_SECTION_PLACEHOLDERS: List[str] = [
    "输入产品简介...",
    "输入产品应用...",
    "输入所需化学品...",
    "输入使用指导...",
    "输入槽液控制...",
    "输入设备材料...",
    "输入储存...",
    "输入劳动防护及环境保护...",
    "输入废水处理...",
]

# 解析别名 re-export（导入模块使用 src/tds_section_aliases.py）
try:
    from src.tds_section_aliases import TDS_SECTION_ALIASES
except ImportError:
    TDS_SECTION_ALIASES = {}


def default_sections() -> dict:
    """返回 9 节各含一个默认字段的空结构"""
    sections = {}
    for i, title in enumerate(TDS_SECTION_TITLES, start=1):
        key = f"section{i}"
        sections[key] = [{"label": title, "value": ""}]
    return sections


def empty_form_data() -> dict:
    return {
        "companyName": "",
        "productName": "产品名称",
        "version": "1.0",
        "revisionDate": "",
        "logo_path": None,
        "sections": default_sections(),
    }
