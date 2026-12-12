# -*- coding: utf-8 -*-
"""产品编号解析与产品 ID 生成测试（配置驱动、无业务硬编码）。"""

import pytest

from src.product_id_generator import (
    extract_myh_from_product_name,
    generate_product_id,
    parse_myh_code,
    suffix_to_version,
)

CFG3 = {"产品编号": "MAK", "识别码": "1", "型号位数": 3}
CFG4 = {"产品编号": "MTS", "识别码": "1", "型号位数": 4}
CFG5 = {"产品编号": "MAP", "识别码": "1", "型号位数": 5}


@pytest.mark.parametrize(
    "code,prefix,core,suffix",
    [
        ("MAK 101", "MAK", "101", ""),
        ("MAK 102/1", "MAK", "102", "/1"),
        ("mak 102/1", "mak", "102", "/1"),
        ("M-1 1004", "M-1", "1004", ""),
        ("产品A 10001", "产品A", "10001", ""),
        ("MAE 692 E1", "MAE", "692", "E1"),
        ("MPV 904E", "MPV", "904", "E"),
    ],
)
def test_parse_arbitrary_prefix(code, prefix, core, suffix):
    parsed = parse_myh_code(code)
    assert parsed is not None
    assert parsed.prefix == prefix
    assert parsed.core == core
    assert parsed.suffix == suffix


def test_parse_with_known_prefix_case_insensitive():
    parsed = parse_myh_code("mak 102/1", ["MAK"])
    assert parsed is not None
    assert parsed.prefix_key == "mak"
    assert parsed.code_key == ("mak", "102", "/1")


@pytest.mark.parametrize(
    "code,cfg,expected_id",
    [
        ("MAK 101", CFG3, "10100"),
        ("MAK 102/1", CFG3, "10201"),
        ("MAK 102/9", CFG3, "10209"),
        ("MTS 1004", CFG4, "100400"),
        ("MAP 10001", CFG5, "1000100"),
    ],
)
def test_generate_product_id(code, cfg, expected_id):
    result = generate_product_id(code, cfg)
    assert result.ok, result.error
    assert result.product_id == expected_id


def test_config_mismatch_blocks_prefix():
    result = generate_product_id("MTS 101", CFG3)
    assert not result.ok
    assert "前缀" in result.error


def test_config_mismatch_blocks_width():
    result = generate_product_id("MAK 1004", CFG3)
    assert not result.ok
    assert "位数" in result.error


def test_config_mismatch_blocks_identification():
    result = generate_product_id("MAK 201", CFG3)
    assert not result.ok
    assert "识别码" in result.error


def test_suffix_variants_share_core_but_distinct_ids():
    r1 = generate_product_id("MAK 102", CFG3)
    r2 = generate_product_id("MAK 102/1", CFG3)
    r3 = generate_product_id("MAK 102/2", CFG3)
    assert r1.ok and r2.ok and r3.ok
    assert {r1.product_id, r2.product_id, r3.product_id} == {"10200", "10201", "10202"}


def test_five_digit_model_still_uses_core_width():
    parsed = parse_myh_code("MAP 10001/1")
    assert parsed is not None
    assert parsed.core == "10001"
    assert len(parsed.core) == 5
    assert parsed.suffix == "/1"


def test_extract_myh_from_product_name():
    assert extract_myh_from_product_name("脱脂剂 MAK 101") == "MAK 101"
    assert extract_myh_from_product_name("表面活性剂 MTS 359/1") == "MTS 359/1"
    assert extract_myh_from_product_name("硅烷添加剂 MAE 692 E1") == "MAE 692 E1"
    assert extract_myh_from_product_name("任意名称 M-1 1004") == "M-1 1004"


def test_suffix_to_version_uses_registry():
    registry = {}
    v, err = suffix_to_version("101", "/1", registry, mutate_registry=True)
    assert err is None
    assert v == "01"
    assert registry["101"]["/1"] == "01"
    v2, err2 = suffix_to_version("101", "/2", registry, mutate_registry=True)
    assert err2 is None
    assert v2 == "02"
