# -*- coding: utf-8 -*-
"""产品档案单元测试"""

from pathlib import Path

import pytest

from src.product_archive import ProductArchive


def test_register_product_assigns_semantic_id(tmp_path: Path):
    arch = ProductArchive(db_folder=tmp_path)
    ok, pid, rec = arch.register_product(
        "测试公司",
        "碱性脱脂剂",
        "MAK 101",
        "脱脂剂 MAK 101",
    )
    assert ok
    assert pid == "10100"
    assert rec is not None
    assert rec["MYH产品编号"] == "MAK 101"


def test_register_same_myh_returns_existing(tmp_path: Path):
    arch = ProductArchive(db_folder=tmp_path)
    arch.register_product("公司A", "碱性脱脂剂", "MAK 102", "脱脂剂 MAK 102")
    ok, pid, _ = arch.register_product("公司A", "碱性脱脂剂", "MAK 102", "别名")
    assert ok
    assert pid == "10200"


def test_resolve_id_by_name(tmp_path: Path):
    arch = ProductArchive(db_folder=tmp_path)
    arch.register_product("公司A", "磷化", "MAP 401", "磷化剂 MAP 401", ["磷化剂MAP 401"])
    assert arch.resolve_id("公司A", "磷化剂 MAP 401") == "40100"
    assert arch.resolve_id("公司A", "磷化剂MAP 401") == "40100"


def test_is_id_taken_in_archive(tmp_path: Path):
    arch = ProductArchive(db_folder=tmp_path)
    arch.register_product("公司A", "表面活性剂", "MTS 354", "表面活性剂 MTS 354")
    assert arch.is_id_taken("35400")
