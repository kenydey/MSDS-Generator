# -*- coding: utf-8 -*-
"""测试夹具加载（不依赖 gitignore 的本地业务数据库）。"""

from __future__ import annotations

from pathlib import Path

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_usage_guidance_table_text() -> str:
    path = _FIXTURES / "mak101_usage_guidance.txt"
    return path.read_text(encoding="utf-8")


def sample_msds_tds_pair() -> tuple[dict, dict]:
    """返回可互相匹配的 MSDS / TDS 测试记录。"""
    msds = {
        "公司名称": "测试公司",
        "产品名称": "测试脱脂剂 A101",
        "产品ID": "10100",
        "版本号": "1.0",
        "修订日期": "2025-01-01",
        "sections": {},
        "ingredients": [],
    }
    tds = {
        "公司名称": "测试公司",
        "产品名称": "测试脱脂剂 A101",
        "产品ID": "10100",
        "版本号": "1.0",
        "修订日期": "2025-01-01",
        "sections": {},
    }
    return msds, tds
