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
    assert report["modes"]["sea"]["status"] == "complete"


def test_jtt617_rules_lookup():
    from src.jtt617_rules import packaging_instruction, hazard_id_meaning, tunnel_restriction, class3_pg
    assert packaging_instruction("P001")
    assert "易燃液体" in hazard_id_meaning("30")
    assert "隧道" in tunnel_restriction("1(C/E)") or "E" in tunnel_restriction("1(C/E)")
    assert class3_pg(10, 50) == "II"


def test_cleaned_imdg_2024_dgl_and_modal_lookup():
    from src.transport_modal_data import load_mode_table, lookup_mode_record, describe_mode_record
    table = load_mode_table("sea")
    assert table["status"] == "complete"
    assert len(table["rows"]) == 2857
    assert table["authority"].startswith("International Maritime Organization")
    assert "42-24" in table["version"]
    ac = lookup_mode_record("sea", "1090", pg="II")
    assert ac and ac["name_en"] == "ACETONE"
    assert ac["ems"] == "F-E, S-D"
    assert ac["stowage_handling"] == "Category E"
    assert "积载与操作" in describe_mode_record(ac)
    env = lookup_mode_record("sea", "3082", pg="III")
    assert env and env["name_en"] == "ENVIRONMENTALLY HAZARDOUS SUBSTANCE, LIQUID, N.O.S."
    assert env["name_zh"] == "对环境有害的液态物质，未另作规定的"
    assert lookup_mode_record("sea", "1169") is None
    assert all(r.get("class_div") and r.get("name_en") for r in table["rows"])
    assert not any(str(r.get("name_zh") or "").endswith("!") for r in table["rows"])
    assert all(r.get("name_zh") for r in table["rows"])
    assert lookup_mode_record("sea", "3488", pg="I")["name_zh"].startswith("吸入毒性液体")
    assert "LC₅₀" in lookup_mode_record("sea", "3488", pg="I")["name_zh"]
    assert lookup_mode_record("sea", "3536")["name_zh"].startswith("装在货物运输装置中的锂电池")
    assert lookup_mode_record("sea", "1993", pg="III")["packing_group"] == "III"


def test_cleaned_jtt617_road_table_and_crosswalk():
    import json
    from pathlib import Path
    from src.transport_modal_data import load_mode_table, lookup_mode_record
    road = load_mode_table("road")
    assert road["status"] == "complete"
    assert len(road["rows"]) == 2901
    assert all(r.get("class") != "三" for r in road["rows"])
    assert all(r.get("pg", "") in ("", "I", "II", "III") for r in road["rows"])
    row = lookup_mode_record("road", "1228", pg="II")
    assert row and row["class"] == "3" and row["pg"] == "II"
    prohibited = lookup_mode_record("road", "0020", name="AMMUNITION,TOXIC", pg="")
    assert prohibited and prohibited["road_status"] == "prohibited" and prohibited["pg"] == ""
    not_subject = lookup_mode_record("road", "1327", pg="")
    assert not_subject and not_subject["road_status"] == "not_subject"
    cross = json.loads(Path("chemical_database/jtt617_road_crosswalk.json").read_text(encoding="utf-8"))
    assert cross["jt_rows"] == 2901
    assert cross["overlap_un"] == 2308
    assert len(cross["jt_only_un"]) == 1
    assert len(cross["gb_only_un"]) == 39


def test_jtt617_classification_helpers():
    from src.jtt617_rules import class1_compatibility_group, toxic_pg
    assert class1_compatibility_group("1.1D") == "D"
    assert class1_compatibility_group("1.4S") == "S"
    assert toxic_pg(oral=10) == "II"
    assert toxic_pg(oral=3) == "I"
    assert toxic_pg(inhalation_dust_mist=3) == "III"
    assert toxic_pg() == ""
