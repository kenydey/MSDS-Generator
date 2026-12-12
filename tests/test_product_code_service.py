# -*- coding: utf-8 -*-
"""产品编码服务测试：自动新核、变体、手动校验、公司隔离。"""

from pathlib import Path

from src.company_product_category import CompanyProductCategoryDatabase
from src.product_archive import ProductArchive
from src.product_code_service import (
    assign_new_code,
    assign_variant_code,
    next_model,
    validate_manual_code,
)


def _seed(tmp_path: Path, company="公司A", prefix="MAK", width=3, ident="1", category="类别A"):
    cfg = {
        "公司名称": company,
        "产品类别": category,
        "中文名称": "产品",
        "英文名称": "Product",
        "产品编号": prefix,
        "识别码": ident,
        "型号位数": width,
        "起始序号": 1,
        "排序": 1,
        "备注": "",
    }
    db = CompanyProductCategoryDatabase(tmp_path)
    existing = db.load_all()
    db.save_all(existing + [cfg])
    return cfg


def test_next_model_3_4_5_digits(tmp_path: Path):
    arch = ProductArchive(tmp_path)
    for width, prefix in ((3, "A"), (4, "B"), (5, "C")):
        cfg = _seed(tmp_path, prefix=prefix, width=width)
        model, err = next_model("公司A", cfg, arch)
        assert err is None
        assert len(model) == width
        assert model.startswith("1")


def test_new_codes_increment(tmp_path: Path):
    cfg = _seed(tmp_path)
    arch = ProductArchive(tmp_path)
    seen = []
    for _ in range(3):
        result = assign_new_code("公司A", cfg, arch)
        assert result["ok"], result.get("error")
        seen.append(result["code"])
        arch.register_product(
            "公司A", "类别A", result["code"], result["chinese_name"], config=cfg
        )
    assert seen == ["MAK 101", "MAK 102", "MAK 103"]


def test_variant_uses_same_core_and_next_suffix(tmp_path: Path):
    cfg = _seed(tmp_path)
    arch = ProductArchive(tmp_path)
    base = assign_new_code("公司A", cfg, arch)
    arch.register_product("公司A", "类别A", base["code"], base["chinese_name"], config=cfg)
    variant = assign_variant_code("公司A", cfg, "101", "/1", arch)
    assert variant["ok"], variant.get("error")
    assert variant["code"] == "MAK 101/1"
    assert variant["product_id"] == "10101"
    arch.register_product(
        "公司A", "类别A", variant["code"], variant["chinese_name"], config=cfg
    )
    # 已经存在 101 和 101/1，下一个新核应为 102
    nxt = assign_new_code("公司A", cfg, arch)
    assert nxt["code"] == "MAK 102"


def test_manual_rejects_used_core(tmp_path: Path):
    cfg = _seed(tmp_path)
    arch = ProductArchive(tmp_path)
    result = assign_new_code("公司A", cfg, arch)
    arch.register_product(
        "公司A", "类别A", result["code"], result["chinese_name"], config=cfg
    )
    checked = validate_manual_code("公司A", cfg, "MAK 101", arch)
    assert not checked["ok"]
    assert "后缀" in checked["error"]


def test_manual_allows_variant(tmp_path: Path):
    cfg = _seed(tmp_path)
    arch = ProductArchive(tmp_path)
    result = assign_new_code("公司A", cfg, arch)
    arch.register_product(
        "公司A", "类别A", result["code"], result["chinese_name"], config=cfg
    )
    checked = validate_manual_code("公司A", cfg, "MAK 101/2", arch)
    assert checked["ok"], checked.get("error")
    assert checked["product_id"] == "10102"


def test_company_isolation_same_code(tmp_path: Path):
    cfg_a = _seed(tmp_path, company="公司A")
    cfg_b = _seed(tmp_path, company="公司B")
    arch = ProductArchive(tmp_path)
    a = assign_new_code("公司A", cfg_a, arch)
    b = assign_new_code("公司B", cfg_b, arch)
    assert a["code"] == b["code"] == "MAK 101"
    assert a["product_id"] == b["product_id"] == "10100"
    arch.register_product("公司A", "类别A", a["code"], a["chinese_name"], config=cfg_a)
    # 公司 B 仍可分配同一个 101
    b2 = assign_new_code("公司B", cfg_b, arch)
    assert b2["code"] == "MAK 101"


def test_shared_prefix_across_categories_shares_sequence(tmp_path: Path):
    cfg_a = _seed(tmp_path, category="类别A")
    cfg_b = _seed(tmp_path, category="类别B")
    arch = ProductArchive(tmp_path)
    a = assign_new_code("公司A", cfg_a, arch)
    arch.register_product("公司A", "类别A", a["code"], a["chinese_name"], config=cfg_a)
    b = assign_new_code("公司A", cfg_b, arch)
    assert b["code"] == "MAK 102"


def test_five_digit_variant(tmp_path: Path):
    cfg = _seed(tmp_path, prefix="MAP", width=5)
    arch = ProductArchive(tmp_path)
    base = assign_new_code("公司A", cfg, arch)
    assert base["code"] == "MAP 10001"
    arch.register_product("公司A", "类别A", base["code"], base["chinese_name"], config=cfg)
    variant = assign_variant_code("公司A", cfg, "10001", "/1", arch)
    assert variant["ok"], variant.get("error")
    assert variant["code"] == "MAP 10001/1"
    assert variant["product_id"] == "1000101"
