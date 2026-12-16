# -*- coding: utf-8 -*-
"""审核中心纯数据函数测试。"""

from src.classification import assess_mixture
from src.msds_database import form_data_to_record
from src.review_center import approval_summary, compare_records, versions_for


def _record(version, h):
    a = assess_mixture(
        [{"chinese_name": "X", "cas_number": "1-1-1", "concentration": "100"}],
        [{"raw": {"h_codes": [h]}}],
    )
    rec = form_data_to_record({
        "productName": "P", "version": version,
        "revisionDate": "2026-01-01",
        "sections": {"section1": [{"label": "公司", "value": "C"}]},
        "assessment_snapshot": a.to_dict(),
        "review_approval": {"user": "tester", "approved_at": "2026-01-01", "note": "ok"},
    })
    return rec


def test_versions_and_approval_summary():
    rows = [_record("1.0", "H314"), _record("2.0", "H315")]
    assert len(versions_for(rows, "C", "P")) == 2
    assert "tester" in approval_summary(rows[0])
    assert approval_summary({}) == "未签核"


def test_compare_records_detects_h_code_change():
    old = _record("1.0", "H314")
    new = _record("2.0", "H315")
    diff = compare_records(old, new)
    assert "H代码" in diff["assessment_changes"]
    assert diff["assessment_changes"]["H代码"]["old"] != diff["assessment_changes"]["H代码"]["new"]
