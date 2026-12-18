# -*- coding: utf-8 -*-
"""UN DGL / ADR Table A 原始 PDF 重建结果校验。"""

import json
from pathlib import Path


def test_un_dgl_source_columns_are_clean():
    data = json.loads(Path("chemical_database/un_dgl_source.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) > 2000
    row = next(r for r in rows if r["un"] == "0004")
    assert row["class_div"] == "1.1D"
    assert "1.1D" not in row["name_desc"]
    assert row["packing_inst"].startswith("P112")


def test_adr_table_a_columns_are_clean():
    data = json.loads(Path("chemical_database/adr_table_a_2025.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) > 2500
    row = next(r for r in rows if r["un"] == "0004")
    assert row["class"] == "1"
    assert row["class_code"] == "1.1D"
    assert row["limited_qty"] == "0"
    assert row["excepted_qty"] == "E0"
    assert "AMMONIUM PICRATE" in row["name_desc"]
    assert row["transport_category"] == "1 (B1000C)"


def test_rebuilt_tables_are_in_quality_and_manifest():
    from src.data_quality import validate_adr_table, validate_un_dgl_source
    from src.dataset_registry import load_manifest
    assert validate_un_dgl_source()["ok"]
    assert validate_adr_table()["ok"]
    datasets = load_manifest().get("datasets") or {}
    assert "un_dgl_source" in datasets and "adr_table_a_2025" in datasets


def test_adr_trilingual_has_es_en_zh_names():
    data = json.loads(Path("chemical_database/adr_table_a_2025_trilingual.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) == 2939
    row = next(r for r in rows if r["un"] == "0004")
    assert row["name_es"].startswith("PICRATO AMÓNICO")
    assert row["name_en"].startswith("AMMONIUM PICRATE")
    assert row["name_zh"].startswith("苦味酸铵")
    assert row["class_code"] == "1.1D"
    assert all(r["name_zh"] and r["name_en"] for r in rows)


def test_adr_mode_lookup_has_chinese_name_and_transport_category():
    from src.transport_modal_data import load_mode_table, lookup_mode_record
    table = load_mode_table("adr")
    assert table["status"] == "complete"
    assert len(table["rows"]) == 2939
    row = lookup_mode_record("adr", "1993", pg="II")
    assert row and row["transport_category"].startswith("2 ")
    assert row["packing_instruction"].startswith("P")
    assert row["name_cn"]
