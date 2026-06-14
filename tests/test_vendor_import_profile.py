# -*- coding: utf-8 -*-
"""vendor_import_profile 单元测试。"""

from __future__ import annotations

from src.vendor_import_profile import (
    detect_supplier_from_form_data,
    learn_from_corrections,
    merge_keyword_map,
    normalize_supplier_key,
    save_profile,
    load_profile,
)


def test_normalize_supplier_key():
    key = normalize_supplier_key("巴斯夫（中国）有限公司")
    assert key
    assert " " not in key


def test_merge_keyword_map():
    base = [{"field": "产品名称", "keywords": ["Product Name"]}]
    profile = {
        "keyword_overrides": [{"field": "产品名称", "keywords": ["品名"]}],
    }
    merged = merge_keyword_map(base, profile)
    kws = merged[0]["keywords"]
    assert "Product Name" in kws
    assert "品名" in kws


def test_learn_from_corrections(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.vendor_import_profile._profiles_dir",
        lambda base=None: tmp_path,
    )
    profile = {
        "supplier_name": "测试供应商",
        "keyword_overrides": [],
        "field_corrections": [],
        "confidence_boosts": {},
        "stats": {"imports": 0, "corrections": 0},
    }
    updated = learn_from_corrections(profile, [{
        "section": 1,
        "field": "电话",
        "original": "123",
        "final": "456",
        "source_text": "Tel：123",
    }])
    assert updated["stats"]["corrections"] == 1
    assert updated["confidence_boosts"].get("电话", 0) > 0
    path = save_profile(updated)
    loaded = load_profile("测试供应商")
    assert loaded is not None
    assert loaded["stats"]["corrections"] == 1


def test_detect_supplier():
    assert detect_supplier_from_form_data({"公司": "ABC"}) == "ABC"
    assert detect_supplier_from_form_data({"Supplier": "XYZ"}) == "XYZ"
