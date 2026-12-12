# -*- coding: utf-8 -*-
"""产品档案单元测试（产品 ID 按公司隔离）。"""

from pathlib import Path

from src.company_product_category import CompanyProductCategoryDatabase
from src.product_archive import ProductArchive


def _seed_config(folder: Path, company: str, prefix: str = "MAK") -> None:
    db = CompanyProductCategoryDatabase(folder)
    rows = db.load_all()
    rows.append({
        "公司名称": company,
        "产品类别": "测试类别",
        "中文名称": "测试产品",
        "英文名称": "Test Product",
        "产品编号": prefix,
        "识别码": "1",
        "型号位数": 3,
        "起始序号": 1,
        "排序": 1,
        "备注": "",
    })
    db.save_all(rows)


def test_register_product_assigns_semantic_id(tmp_path: Path):
    _seed_config(tmp_path, "公司A")
    arch = ProductArchive(db_folder=tmp_path)
    ok, pid, rec = arch.register_product(
        "公司A",
        "测试类别",
        "MAK 101",
        "测试产品 MAK 101",
    )
    assert ok
    assert pid == "10100"
    assert rec is not None
    assert rec["MYH产品编号"] == "MAK 101"
    assert rec["产品型号"] == "101"
    assert rec["版本后缀"] == ""
    assert rec["产品编号前缀"] == "MAK"


def test_same_code_allowed_in_different_companies(tmp_path: Path):
    _seed_config(tmp_path, "公司A")
    _seed_config(tmp_path, "公司B")
    arch = ProductArchive(db_folder=tmp_path)
    ok_a, pid_a, _ = arch.register_product("公司A", "测试类别", "MAK 101", "A 产品")
    ok_b, pid_b, _ = arch.register_product("公司B", "测试类别", "MAK 101", "B 产品")
    assert ok_a and ok_b
    assert pid_a == pid_b == "10100"
    rec_a = arch.get_by_id("10100", company="公司A")
    rec_b = arch.get_by_id("10100", company="公司B")
    assert rec_a["公司名称"] == "公司A"
    assert rec_b["公司名称"] == "公司B"
    assert arch.is_id_taken("10100", company="公司A")
    assert arch.is_id_taken("10100", company="公司B")
    assert not arch.is_id_taken("10100", company="公司C")


def test_register_same_myh_returns_existing_and_updates_name(tmp_path: Path):
    _seed_config(tmp_path, "公司A")
    arch = ProductArchive(db_folder=tmp_path)
    arch.register_product("公司A", "测试类别", "MAK 102", "旧名称")
    ok, pid, rec = arch.register_product("公司A", "测试类别", "MAK 102", "新名称")
    assert ok
    assert pid == "10200"
    assert rec["标准产品名称"] == "新名称"


def test_resolve_id_by_name(tmp_path: Path):
    _seed_config(tmp_path, "公司A")
    arch = ProductArchive(db_folder=tmp_path)
    ok, _, _ = arch.register_product(
        "公司A", "测试类别", "MAK 101", "测试产品 MAK 101", ["测试产品MAK101"]
    )
    assert ok
    assert arch.resolve_id("公司A", "测试产品 MAK 101") == "10100"
    assert arch.resolve_id("公司A", "测试产品MAK101") == "10100"
    # 同名产品在另一家公司不应解析到公司A的 ID
    assert arch.resolve_id("公司B", "测试产品 MAK 101") is None


def test_is_id_taken_in_archive(tmp_path: Path):
    _seed_config(tmp_path, "公司A")
    arch = ProductArchive(db_folder=tmp_path)
    ok, _, _ = arch.register_product(
        "公司A", "测试类别", "MAK 104", "测试产品 MAK 104"
    )
    assert ok
    assert arch.is_id_taken("10400", company="公司A")
    assert not arch.is_id_taken("10400", company="公司B")
