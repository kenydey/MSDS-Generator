# -*- coding: utf-8 -*-
"""TDS 数据库产品名模糊检索测试"""

from pathlib import Path

import pytest

from src.tds_database import (
    TDSDatabase,
    normalize_product_name,
    product_names_match,
)


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("硅烷 MAO 502", "硅烷 MAO 502", True),
        ("硅烷 MAO 502", "硅烷表面处理剂 MAO 502", True),
        ("产品A", "产品B", False),
        ("", "硅烷 MAO 502", False),
        ("AB", "ABCD", False),
    ],
)
def test_product_names_match(a, b, expected):
    assert product_names_match(a, b) == expected


def test_normalize_product_name_strips_separators():
    assert normalize_product_name("硅烷-MAO_502") == normalize_product_name("硅烷 MAO 502")


def test_get_latest_by_product_name_exact(tmp_path: Path):
    db = TDSDatabase(db_folder=tmp_path)
    db.rows = [
        {
            "公司名称": "公司A",
            "产品名称": "硅烷 MAO 502",
            "版本号": "1.0",
            "修订日期": "2025-01-01",
            "sections": {"section1": [{"label": "产品简介", "value": "旧"}]},
            "logo_path": "",
        },
        {
            "公司名称": "公司A",
            "产品名称": "硅烷 MAO 502",
            "版本号": "2.0",
            "修订日期": "2025-12-01",
            "sections": {"section1": [{"label": "产品简介", "value": "新"}]},
            "logo_path": "",
        },
    ]
    latest = db.get_latest_by_product_name("硅烷 MAO 502")
    assert latest is not None
    assert latest["版本号"] == "2.0"
    assert latest["sections"]["section1"][0]["value"] == "新"


def test_get_latest_by_product_name_fuzzy(tmp_path: Path):
    db = TDSDatabase(db_folder=tmp_path)
    db.rows = [
        {
            "公司名称": "连云港慕亿泓科技有限公司",
            "产品名称": "硅烷 MAO 502",
            "版本号": "1.0",
            "修订日期": "2025-12-01",
            "sections": {},
            "logo_path": "",
        },
    ]
    latest = db.get_latest_by_product_name("硅烷表面处理剂 MAO 502")
    assert latest is not None
    assert latest["产品名称"] == "硅烷 MAO 502"


def test_get_latest_by_product_name_multi_company_latest_date(tmp_path: Path):
    db = TDSDatabase(db_folder=tmp_path)
    db.rows = [
        {
            "公司名称": "公司A",
            "产品名称": "测试产品X",
            "版本号": "1.0",
            "修订日期": "2024-06-01",
            "sections": {},
            "logo_path": "",
        },
        {
            "公司名称": "公司B",
            "产品名称": "测试产品 X",
            "版本号": "1.0",
            "修订日期": "2025-06-01",
            "sections": {},
            "logo_path": "",
        },
    ]
    latest = db.get_latest_by_product_name("测试产品X")
    assert latest is not None
    assert latest["公司名称"] == "公司B"


def test_get_latest_by_product_name_no_match(tmp_path: Path):
    db = TDSDatabase(db_folder=tmp_path)
    db.rows = [
        {
            "公司名称": "公司A",
            "产品名称": "其他产品",
            "版本号": "1.0",
            "修订日期": "2025-01-01",
            "sections": {},
            "logo_path": "",
        },
    ]
    assert db.get_latest_by_product_name("不存在的产品") is None
