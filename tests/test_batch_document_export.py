# -*- coding: utf-8 -*-
"""batch_document_export 与 delivery_package_builder 单元测试。"""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.batch_document_export import (
    BatchExportOptions,
    ExportRecordKey,
    _date_in_range,
    _make_ghs_filename,
    _normalize_date,
    resolve_tds_for_msds,
    run_batch_export,
    run_delivery_package,
)
from src.delivery_package_builder import _active_type_columns, build_manifest_pdf
from src.msds_database import MSDSDatabase
from src.msds_filename_helper import get_msds_filename, get_tds_filename
from src.tds_database import TDSDatabase
from tests.fixture_helpers import sample_msds_tds_pair


def _fake_write(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path


def _export_key_from_record(rec: dict) -> dict:
    return {
        "company": rec.get("公司名称"),
        "product": rec.get("产品名称"),
        "version": rec.get("版本号"),
        "revision": rec.get("修订日期"),
    }


def test_normalize_date_comparison():
    assert _normalize_date("2026-01-01") == "20260101"
    assert _date_in_range("2026-01-01", "20260101", "20261231")
    assert not _date_in_range("2025-01-01", "20260101", None)


def test_resolve_tds_for_msds_mak101(tmp_path):
    msds_rec, tds_rec = sample_msds_tds_pair()
    tds_db = TDSDatabase(db_folder=tmp_path)
    tds_db.rows = [tds_rec]
    matched = resolve_tds_for_msds(msds_rec, tds_db)
    assert matched is not None
    assert matched.get("产品名称") == msds_rec.get("产品名称")


def test_resolve_msds_by_product_id(tmp_path):
    from src.batch_document_export import resolve_msds_record

    db = MSDSDatabase(db_folder=tmp_path)
    db.rows = [
        {
            "公司名称": "公司A",
            "产品名称": "脱脂剂 MAK 101",
            "产品ID": "10100",
            "版本号": "1.0",
            "修订日期": "2025-01-01",
            "sections": {},
            "ingredients": [],
        }
    ]
    key = ExportRecordKey(
        company="",
        product="",
        version="",
        revision="",
        product_id="10100",
    )
    rec = resolve_msds_record(key, db)
    assert rec is not None
    assert rec["产品ID"] == "10100"


def test_product_subdir_uses_id(tmp_path):
    from src.batch_document_export import ProductExportItem, _product_subdir_name

    item = ProductExportItem(
        product="脱脂剂 MAK 101",
        version="1.0",
        revision="2025-01-01",
        product_id="10100",
    )
    name = _product_subdir_name(item, set())
    assert name.startswith("10100_")


def test_msds_and_tds_filename_rules():
    name, err = get_msds_filename("测试产品", "2026-01-01", "1.0", ".pdf")
    assert err is None
    assert name == "MSDS_测试产品_2026-01-01_1.0.pdf"

    tname, terr = get_tds_filename("测试产品", "1.0", "2026-01-01", ".pdf")
    assert terr is None
    assert tname == "TDS_测试产品_v1.0_2026-01-01.pdf"


def test_ghs_filename():
    assert _make_ghs_filename("产品A", "2.0", "20260101") == "产品A_2.0_GHS标签_20260101.pdf"


def test_active_type_columns_dynamic():
    opts = BatchExportOptions(
        output_dir=Path("."),
        include_msds=True,
        include_ghs=True,
        include_tds=False,
    )
    cols = _active_type_columns(opts)
    keys = [k for k, _ in cols]
    assert keys == ["msds", "ghs"]
    assert "tds" not in keys


@patch("src.batch_document_export.resolve_msds_record")
@patch("src.batch_document_export.export_tds_record")
@patch("src.batch_document_export.export_msds_record")
@patch("src.batch_document_export.export_ghs_for_msds")
def test_delivery_only_msds_ghs(mock_ghs, mock_msds, mock_tds, mock_resolve_msds, tmp_path):
    rec, _ = sample_msds_tds_pair()
    mock_resolve_msds.return_value = rec
    key = _export_key_from_record(rec)
    mock_msds.side_effect = lambda r, p, f: _fake_write(p, b"msds")
    mock_ghs.side_effect = lambda r, p, tid=None, **kw: (_fake_write(p, b"ghs"), "template")

    options = BatchExportOptions(
        output_dir=tmp_path / "pkg",
        include_msds=True,
        include_tds=False,
        include_ghs=True,
        include_manifest=True,
        delivery_mode="files",
    )
    result = run_delivery_package([key], options)
    mock_msds.assert_called_once()
    mock_ghs.assert_called_once()
    mock_tds.assert_not_called()

    cols = _active_type_columns(options)
    assert len(cols) == 2
    assert result.items[0].files.get("msds") is not None


@patch("src.batch_document_export.resolve_msds_record")
@patch("src.batch_document_export.export_tds_record")
@patch("src.batch_document_export.export_msds_record")
def test_delivery_tds_skipped_when_no_match(mock_msds, mock_tds, mock_resolve_msds, tmp_path):
    rec, _ = sample_msds_tds_pair()
    mock_resolve_msds.return_value = rec
    key = _export_key_from_record(rec)
    mock_msds.side_effect = lambda r, p, f: _fake_write(p, b"msds")

    with patch("src.batch_document_export.resolve_tds_for_msds", return_value=None):
        options = BatchExportOptions(
            output_dir=tmp_path / "pkg2",
            include_msds=True,
            include_tds=True,
            include_ghs=False,
            include_manifest=False,
        )
        result = run_delivery_package([key], options)

    mock_tds.assert_not_called()
    assert result.items[0].skipped.get("tds") == "未找到匹配 TDS"


@patch("src.batch_document_export.resolve_tds_for_msds")
@patch("src.batch_document_export.resolve_msds_record")
@patch("src.batch_document_export.export_ghs_for_msds")
@patch("src.batch_document_export.export_tds_record")
@patch("src.batch_document_export.export_msds_record")
def test_delivery_all_three_types(mock_msds, mock_tds, mock_ghs, mock_resolve_msds, mock_resolve_tds, tmp_path):
    msds_rec, tds_rec = sample_msds_tds_pair()
    mock_resolve_msds.return_value = msds_rec
    mock_resolve_tds.return_value = tds_rec

    key = _export_key_from_record(msds_rec)
    mock_msds.side_effect = lambda r, p, f: _fake_write(p, b"msds")
    mock_tds.side_effect = lambda r, p, f: _fake_write(p, b"tds")
    mock_ghs.side_effect = lambda r, p, tid=None, **kw: (_fake_write(p, b"ghs"), "template")

    options = BatchExportOptions(
        output_dir=tmp_path / "pkg3",
        include_msds=True,
        include_tds=True,
        include_ghs=True,
        include_manifest=False,
    )
    run_delivery_package([key], options)
    mock_msds.assert_called_once()
    mock_tds.assert_called_once()
    mock_ghs.assert_called_once()


def test_date_filter_on_keys():
    keys = [
        {"company": "A", "product": "P1", "version": "1.0", "revision": "2025-01-01"},
        {"company": "A", "product": "P2", "version": "1.0", "revision": "2026-06-01"},
    ]
    options = BatchExportOptions(
        output_dir=Path("."),
        include_msds=True,
        date_from="2026-01-01",
        date_to="2026-12-31",
    )

    with patch("src.batch_document_export._export_flat_record") as mock_flat:
        mock_flat.return_value = MagicMock(files={}, errors={}, skipped={})
        run_batch_export(keys, options)
        assert mock_flat.call_count == 1
        called_key = mock_flat.call_args[0][0]
        assert called_key.product == "P2"


def test_manifest_column_count(tmp_path):
    from src.batch_document_export import ProductExportItem

    items = [
        ProductExportItem(
            product="P",
            version="1.0",
            revision="2026-01-01",
            files={"msds": tmp_path / "a.pdf"},
        )
    ]
    options = BatchExportOptions(
        output_dir=tmp_path,
        include_msds=True,
        include_ghs=True,
        include_tds=False,
    )
    out = build_manifest_pdf(items, options, tmp_path / "封面清单.pdf")
    assert out.exists()
    assert out.stat().st_size > 100


def test_zip_contains_only_checked_files(tmp_path):
    from src.batch_document_export import ProductExportItem
    from src.delivery_package_builder import finalize_delivery_package

    root = tmp_path / "delivery"
    prod = root / "产品A"
    prod.mkdir(parents=True)
    msds_file = prod / "MSDS_产品A_2026-01-01_1.0.pdf"
    msds_file.write_bytes(b"pdf")

    items = [
        ProductExportItem(
            product="产品A",
            version="1.0",
            revision="2026-01-01",
            files={"msds": msds_file},
        )
    ]
    options = BatchExportOptions(
        output_dir=root,
        include_msds=True,
        include_tds=False,
        include_ghs=False,
        include_manifest=False,
        delivery_mode="zip",
    )
    paths = finalize_delivery_package(root, items, options)
    zip_path = next(p for p in paths if p.suffix == ".zip")
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    assert any("MSDS_产品A" in n for n in names)
    assert not any("TDS_" in n for n in names)


def test_export_record_key_from_dict():
    k = ExportRecordKey.from_dict(
        {"company": "C", "product": "P", "version": "1", "revision": "2026-01-01"},
        "msds",
    )
    assert k.source == "msds"
    assert k.product == "P"
