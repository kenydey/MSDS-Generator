# -*- coding: utf-8 -*-
"""第 8 部分 OEL 备注：保留来源/表号，不显示抓取时间和 URL。"""

from src.msds_section_generators import _format_oel_rows
from src.oel_notes import clean_oel_remark, format_oel_note
from src.oel_osha_store import rows_for_component
from src.oel_service import build_oel_rows


def test_osha_rows_keep_audit_fields_but_not_in_display_note():
    rows = rows_for_component("67-64-1", "Acetone 丙酮")
    assert rows
    for row in rows:
        assert row["备注"] in ("Z-1", "Z-2", "Z-3")
        assert "抓取" not in row["备注"] and "http" not in row["备注"].lower()
        assert row.get("来源URL", "").startswith("https://www.osha.gov/")
        assert row.get("抓取时间")


def test_section8_has_separate_source_rows_and_clean_note():
    rows = build_oel_rows(
        [{"chinese_name": "丙酮", "english_name": "Acetone", "cas_number": "67-64-1"}],
        [], use_pubchem=False,
    )
    osha = [r for r in rows if r.get("标准版本") == "OSHA Annotated PELs"]
    sources = {r["标准来源"] for r in osha}
    assert {"OSHA PEL", "Cal/OSHA PEL", "NIOSH REL"} <= sources
    assert len({(r["标准来源"], r["类型"], r["限值"]) for r in osha}) == len(osha)
    for r in osha:
        assert r["备注"] == "Z-1"
        assert "抓取" not in r["备注"]
    lines = _format_oel_rows(osha).splitlines()
    assert any("NIOSH REL | 美国 | OSHA Annotated PELs | Z-1" in line for line in lines)
    assert all("抓取" not in line and "http" not in line.lower() for line in lines)


def test_legacy_merged_remark_is_normalized_without_losing_source():
    row = {
        "组分名称": "x", "CAS No.": "1", "标准来源": "NIOSH REL", "区域": "美国",
        "标准版本": "OSHA Annotated PELs", "类型": "REL", "限值": "1 ppm", "临界效应": "",
        "备注": "NIOSH REL | 美国 | OSHA Annotated PELs | Z-1 表；抓取 2026-12-16T21:52:35；https://www.osha.gov/annotated-pels/table-z-1",
    }
    assert clean_oel_remark(row["备注"], row) == "Z-1"
    assert format_oel_note(row) == "NIOSH REL | 美国 | OSHA Annotated PELs | Z-1"
    assert "抓取" not in format_oel_note(row)


def test_legacy_note_without_structured_fields_is_also_cleaned():
    note = "Z-1 表；抓取 2026-12-16T21:52:35；https://www.osha.gov/annotated-pels/table-z-1"
    assert clean_oel_remark(note) == "Z-1"
