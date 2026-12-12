# -*- coding: utf-8 -*-
"""公司产品类别配置测试。"""

from pathlib import Path

from src.company_product_category import (
    CompanyProductCategoryDatabase,
    config_key,
)


def _row(**overrides):
    row = {
        "公司名称": "公司A",
        "产品类别": "类别A",
        "中文名称": "产品A",
        "英文名称": "Product A",
        "产品编号": "MAK",
        "识别码": "1",
        "型号位数": 3,
        "起始序号": 1,
        "排序": 1,
        "备注": "",
    }
    row.update(overrides)
    return row


def _db(tmp_path: Path) -> CompanyProductCategoryDatabase:
    return CompanyProductCategoryDatabase(tmp_path)


def test_save_and_load(tmp_path: Path):
    db = _db(tmp_path)
    db.save_all([_row()])
    rows = db.get_for_company("公司A")
    assert len(rows) == 1
    assert rows[0]["产品编号"] == "MAK"


def test_prefix_rules(tmp_path: Path):
    db = _db(tmp_path)
    for bad in ("", "a b", "a/b", "x" * 17):
        assert db.validate_rows([_row(产品编号=bad)])


def test_duplicate_key(tmp_path: Path):
    db = _db(tmp_path)
    errors = db.validate_rows([_row(), _row()])
    assert any("重复" in e for e in errors)


def test_same_prefix_and_width_requires_same_identification(tmp_path: Path):
    db = _db(tmp_path)
    errors = db.validate_rows([
        _row(产品类别="类别A", 识别码="1"),
        _row(产品类别="类别B", 识别码="2"),
    ])
    assert any("识别码" in e for e in errors)


def test_different_width_allows_same_prefix(tmp_path: Path):
    db = _db(tmp_path)
    errors = db.validate_rows([
        _row(产品类别="类别A", 识别码="1", 型号位数=3),
        _row(产品类别="类别A", 识别码="1", 型号位数=4),
    ])
    assert errors == []


def test_replace_company_rows_preserves_other_companies(tmp_path: Path):
    db = _db(tmp_path)
    db.save_all([_row(公司名称="公司A"), _row(公司名称="公司B")])
    ok, errors = db.replace_company_rows("公司A", [_row(公司名称="公司A", 产品类别="新类别")])
    assert ok, errors
    rows = db.load_all()
    assert {r["公司名称"] for r in rows} == {"公司A", "公司B"}
    a_rows = [r for r in rows if r["公司名称"] == "公司A"]
    assert len(a_rows) == 1
    assert a_rows[0]["产品类别"] == "新类别"


def test_seed_from_archive(tmp_path: Path):
    from src.product_archive import ProductArchive

    arch = ProductArchive(tmp_path)
    arch.register_product("公司A", "类别A", "MAK 101", "产品A MAK 101")
    arch.register_product("公司A", "类别A", "MAK 102/1", "产品A MAK 102/1")
    arch.register_product("公司A", "类别B", "MTS 1004", "产品B MTS 1004")
    db = _db(tmp_path)
    rows, report = db.seed_from_archive(arch, "公司A")
    keys = {config_key(r) for r in rows}
    assert ("公司A", "类别A", "mak", 3) in keys
    assert ("公司A", "类别B", "mts", 4) in keys
    assert not report
    by_cat = {r["产品类别"]: r for r in rows}
    assert by_cat["类别A"]["识别码"] == "1"
    assert by_cat["类别B"]["型号位数"] == 4
