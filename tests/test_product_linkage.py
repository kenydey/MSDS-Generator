# -*- coding: utf-8 -*-
"""产品联动服务测试"""

from src.product_linkage import (
    check_version_alignment,
    ensure_product_id_on_save,
)


def test_check_version_alignment_ok():
    msds = {"版本号": "1.0", "修订日期": "2025-01-01"}
    tds = {"版本号": "1.0", "修订日期": "2025-01-01"}
    ok, msg = check_version_alignment(msds, tds)
    assert ok
    assert msg == ""


def test_check_version_alignment_mismatch():
    msds = {"版本号": "1.0", "修订日期": "2025-01-01"}
    tds = {"版本号": "2.0", "修订日期": "2025-06-01"}
    ok, msg = check_version_alignment(msds, tds)
    assert not ok
    assert "不一致" in msg


def test_ensure_product_id_blocks_without_archive(tmp_path, monkeypatch):
    from src.product_archive import ProductArchive

    arch = ProductArchive(db_folder=tmp_path)
    monkeypatch.setattr("src.product_linkage.ProductArchive", lambda: arch)
    ok, pid, err = ensure_product_id_on_save("公司", "未知产品 XYZ")
    assert not ok
    assert "配方库" in err
