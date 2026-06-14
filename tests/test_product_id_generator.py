# -*- coding: utf-8 -*-
"""产品 ID 生成器测试"""

import pytest

from src.product_id_generator import (
    extract_myh_from_product_name,
    generate_product_id,
    infer_category_from_product_name,
    parse_myh_code,
    suggest_display_name,
    validate_category_match,
)


@pytest.mark.parametrize(
    "myh,number_core,suffix",
    [
        ("MAK 101", "101", ""),
        ("MAK 102", "102", ""),
        ("AD 1004", "1004", ""),
        ("MTS 359/1", "359", "/1"),
        ("MAO 501/3", "501", "/3"),
        ("MPV 904A", "904", "A"),
        ("MPV 904E", "904", "E"),
        ("MAE 692 E1", "692", "E1"),
        ("MAE 692 E2", "692", "E2"),
        ("MAP 401", "401", ""),
    ],
)
def test_parse_myh_code(myh, number_core, suffix):
    p = parse_myh_code(myh)
    assert p is not None
    assert p.number_core == number_core
    assert p.suffix == suffix


@pytest.mark.parametrize(
    "myh,category,expected_id",
    [
        ("MAK 101", "碱性脱脂剂", "10100"),
        ("MAK 102", "碱性脱脂剂", "10200"),
        ("MAK 106", "碱性脱脂剂", "10600"),
        ("AD 1004", "碱性脱脂剂", "100400"),
        ("MTS 354", "表面活性剂", "35400"),
        ("MTS 359/1", "表面活性剂", "35901"),
        ("MAA 559", "表调", "55900"),
        ("MAP 401", "磷化", "40100"),
        ("MAP 403", "磷化", "40300"),
        ("MAE 607", "磷化添加剂", "60700"),
        ("MAE 692 E1", "磷化添加剂", "69201"),
        ("MAE 692 E2", "磷化添加剂", "69202"),
        ("MAE 692", "磷化添加剂", "69200"),
        ("MAO 501", "硅烷及含聚合物转化膜", "50100"),
        ("MAO 501/3", "硅烷及含聚合物转化膜", "50103"),
        ("MAO 502", "硅烷及含聚合物转化膜", "50200"),
        ("MAO 502/3", "硅烷及含聚合物转化膜", "50203"),
        ("MPV 901A", "钝化", "90101"),
        ("MPV 901E", "钝化", "90105"),
        ("MPV 904A", "钝化", "90401"),
        ("MPV 904E", "钝化", "90405"),
        ("MPS 868", "脱漆剂", "86800"),
        ("MAC 801", "酸洗", "80100"),
    ],
)
def test_generate_product_id_examples(myh, category, expected_id):
    r = generate_product_id(myh, category)
    assert r.ok, r.error
    assert r.product_id == expected_id


def test_mae_692_e1_e2_distinct_ids():
    r1 = generate_product_id("MAE 692 E1", "磷化添加剂")
    r2 = generate_product_id("MAE 692 E2", "磷化添加剂")
    assert r1.ok and r2.ok
    assert r1.product_id != r2.product_id
    assert r1.product_id == "69201"
    assert r2.product_id == "69202"


def test_extract_myh_from_product_name():
    assert extract_myh_from_product_name("脱脂剂 MAK 101") == "MAK 101"
    assert extract_myh_from_product_name("表面活性剂 MTS 359/1") == "MTS 359/1"
    assert extract_myh_from_product_name("硅烷添加剂 MAE 692 E1") == "MAE 692 E1"
    assert extract_myh_from_product_name("脱脂剂 AD 1004") == "AD 1004"


def test_category_mismatch_blocks():
    r = generate_product_id("MAO 501", "表调")
    assert not r.ok
    assert "55x" in r.error or "501" in r.error


def test_category_first_digit_mismatch():
    r = generate_product_id("MAK 101", "表面活性剂")
    assert not r.ok


def test_four_digit_skips_sub_range():
    ok, _ = validate_category_match("碱性脱脂剂", "1004")
    assert ok


def test_suggest_display_name():
    assert suggest_display_name("碱性脱脂剂", "MAK 101") == "脱脂剂 MAK 101"
    assert suggest_display_name("磷化添加剂", "MAE 692 E1") == "磷化添加剂 MAE 692 E1"


def test_infer_category():
    assert infer_category_from_product_name("脱脂剂 MAK 101") == "碱性脱脂剂"
    assert infer_category_from_product_name("硅烷 MAO 502") == "硅烷及含聚合物转化膜"
    assert infer_category_from_product_name("脱脂剂 AD 1004") == "碱性脱脂剂"
    assert infer_category_from_product_name("硅烷添加剂 MAE 692 E1") == "磷化添加剂"


def test_validate_category_sub_range():
    ok, _ = validate_category_match("表调", "559")
    assert ok
    ok, err = validate_category_match("表调", "501")
    assert not ok
