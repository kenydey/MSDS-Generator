# -*- coding: utf-8 -*-
"""SDS 第 8/11/12 部分 OEL/DNEL/PNEC 导出测试。"""

from src.msds_section_generators import generate_full_msds_from_ingredients
from src.oel_conflicts import conflicts, sort_rows
from src.sds_consistency import build_consistency_report


def _retrieval():
    return {
        "per_ingredient_data": [{"raw": {}}],
        "oel_rows": [{
            "组分名称": "苯", "CAS No.": "71-43-2",
            "标准来源": "OSHA PEL", "区域": "美国", "标准版本": "OSHA Annotated PELs",
            "类型": "TWA", "限值": "10 ppm", "临界效应": "", "备注": "Z-2",
        }],
        "exposure_rows": [
            {"组分名称": "苯", "CAS No.": "71-43-2", "数据类型": "DNEL",
             "终点": "吸入-系统", "数值": "1", "单位": "mg/m³", "来源": "DGUV"},
            {"组分名称": "苯", "CAS No.": "71-43-2", "数据类型": "PNEC",
             "终点": "淡水", "数值": "0.1", "单位": "µg/L", "来源": "NORMAN"},
        ],
    }


def test_section8_exports_five_columns_with_source_in_note():
    out = generate_full_msds_from_ingredients(
        [{"chinese_name": "苯", "cas_number": "71-43-2", "concentration": "100"}],
        _retrieval(), {},
    )
    lines = out[8]["职业接触限值"].splitlines()
    assert lines and len(lines[0].split("\t")) == 5
    assert "OSHA PEL" in lines[0] and "Z-2" in lines[0]


def test_section11_and_12_export_dnel_pnec():
    out = generate_full_msds_from_ingredients(
        [{"chinese_name": "苯", "cas_number": "71-43-2", "concentration": "100"}],
        _retrieval(), {},
    )
    assert "吸入-系统" in out[11]["DNEL"]
    assert "淡水" in out[12]["PNEC"]


def test_consistency_warns_when_dnel_pnec_missing():
    from src.classification import assess_mixture
    a = assess_mixture(
        [{"chinese_name": "苯", "cas_number": "71-43-2", "concentration": "100"}],
        [{"raw": {}}],
    )
    a.exposure_rows = _retrieval()["exposure_rows"]
    report = build_consistency_report({"sections": {}}, a)
    codes = {i.code for i in report.issues}
    assert {"dnel-missing", "pnec-missing"} <= codes


def test_oel_conflicts_report_keeps_sources():
    rows = [
        {"组分名称": "苯", "CAS No.": "71-43-2", "标准来源": "OSHA PEL", "类型": "TWA", "限值": "10 ppm"},
        {"组分名称": "苯", "CAS No.": "71-43-2", "标准来源": "ACGIH TLV", "类型": "TWA", "限值": "1 ppm"},
    ]
    items = conflicts(rows)
    assert items and items[0]["distinct_values"] == 2
    ordered = sort_rows(rows, "中国")
    assert ordered[0]["标准来源"] == "ACGIH TLV"
