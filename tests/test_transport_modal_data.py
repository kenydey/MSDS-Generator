# -*- coding: utf-8 -*-
"""外部运输方式规则表导入测试。"""

import json

from src.transport_modal_data import (
    describe_mode_record, load_mode_table, lookup_mode_record, mode_table_status,
)


def test_mode_table_missing_is_reported_not_fabricated(tmp_path):
    assert mode_table_status("air", base_dir=tmp_path) == "missing"
    assert load_mode_table("air", base_dir=tmp_path)["rows"] == []
    assert lookup_mode_record("air", "1993", base_dir=tmp_path) is None


def test_mode_table_loader_and_lookup(tmp_path):
    (tmp_path / "air.json").write_text(json.dumps({
        "mode": "air", "authority": "IATA DGR", "version": "2026", "status": "complete",
        "rows": [{
            "un": "1993", "pg": "II", "psn": "FLAMMABLE LIQUID, N.O.S.",
            "packing_instruction": "353/364", "special_provisions": "A3",
            "limited_quantity": "1 L", "source_page": "123",
        }],
    }, ensure_ascii=False), encoding="utf-8")
    table = load_mode_table("air", base_dir=tmp_path)
    assert table["status"] == "complete"
    rec = lookup_mode_record("air", "UN 1993", pg="II", base_dir=tmp_path)
    assert rec and rec["packing_instruction"] == "353/364"
    text = describe_mode_record(rec)
    assert "包装说明" in text and "1 L" in text


def test_builtin_jtt617_road_and_iata_amendment_tables():
    from src.transport_modal_data import load_mode_table
    road = load_mode_table("road")
    assert len(road["rows"]) > 2500
    assert road["authority"].startswith("JT/T 617.3")
    air = load_mode_table("air")
    assert len(air["rows"]) >= 1
    assert air["status"] == "amendment"


def test_un_tdg_table_was_built_from_mineru():
    import json
    from pathlib import Path
    data = json.loads(Path("chemical_database/un_tdg_2013_zh.json").read_text(encoding="utf-8"))
    assert len(data["rows"]) > 2500
    assert data["rows"][0]["un"] == "0004"


def test_transport_gap_report_marks_amendment_modes():
    from src.transport_gap_report import build_report
    report = build_report(write=True)
    assert report["gb12268"]["unique_un"] > 2000
    assert report["jtt617_3"]["rows"] > 2000
    assert report["modes"]["air"]["status"] == "amendment"
    assert report["modes"]["sea"]["status"] in ("missing", "amendment")


def test_jtt617_rules_lookup():
    from src.jtt617_rules import packaging_instruction, hazard_id_meaning, tunnel_restriction, class3_pg
    assert packaging_instruction("P001")
    assert "易燃液体" in hazard_id_meaning("30")
    assert "隧道" in tunnel_restriction("1(C/E)") or "E" in tunnel_restriction("1(C/E)")
    assert class3_pg(10, 50) == "II"
