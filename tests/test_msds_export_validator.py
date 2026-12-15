# -*- coding: utf-8 -*-
"""msds_export_validator 单元测试"""

import os

from src.msds_export_validator import (
    compute_section_completion,
    validate_msds_for_export,
)
from src.pdf_import_constants import (
    NO_DATA_PLACEHOLDER,
    resolve_section_field,
    SECTION_FIELDS,
)
from src.transport_regulations_mapper import load_gb12268, lookup_un
from src.transport_classifier import compare_with_gb12268


def _minimal_form(product_name="测试产品", company="测试公司"):
    return {
        "productName": product_name,
        "revisionDate": "2025-01-01",
        "sections": {
            "section1": [
                {"label": "公司", "value": company},
                {"label": "紧急电话", "value": "123456"},
                {"label": "SDS编号", "value": "SDS-001"},
            ],
            "section2": [
                {"label": "GHS危险性类别", "value": "Skin Corr. 1B"},
                {"label": "信号词", "value": "Danger"},
                {"label": "H语句", "value": "H314"},
            ],
            "section9": [{"label": "外观", "value": "液体"}],
        },
    }


def _fill_section_placeholders(form: dict, through_section: int = 15) -> dict:
    """为 16483 4.2 测试填充各节占位值。"""
    import copy
    fd = copy.deepcopy(form)
    sections = fd.setdefault("sections", {})
    for sec_num in range(1, through_section + 1):
        key = f"section{sec_num}"
        if sec_num == 3:
            sections[key] = [
                {"label": "中文名称", "value": "测试组分"},
                {"label": "CAS号", "value": "64-17-5"},
                {"label": "浓度", "value": "100%"},
            ]
            continue
        items = []
        for field in SECTION_FIELDS.get(sec_num, []):
            items.append({"label": field, "value": NO_DATA_PLACEHOLDER})
        sections[key] = items
    return fd


def test_complete_form_passes():
    r = validate_msds_for_export(_minimal_form())
    assert r.ok


def test_missing_product_name_error():
    fd = _minimal_form(product_name="")
    r = validate_msds_for_export(fd)
    assert not r.ok
    assert any(i.field == "产品名称" for i in r.errors)


def test_missing_section2_error():
    fd = _minimal_form()
    fd["sections"]["section2"] = []
    r = validate_msds_for_export(fd)
    assert not r.ok


def test_hazardous_ingredient_missing_cas():
    fd = _minimal_form()
    ings = [{"chinese_name": "氢氧化钠", "hazard_status": "危险化学品", "concentration": "10%"}]
    r = validate_msds_for_export(fd, ings)
    assert not r.ok


def test_concentration_sum_warn():
    fd = _minimal_form()
    ings = [
        {"concentration": "30%", "hazard_status": "非危化学品"},
        {"concentration": "30%", "hazard_status": "非危化学品"},
    ]
    r = validate_msds_for_export(fd, ings)
    assert any(i.severity == "warn" for i in r.issues)


def test_missing_section9_warn():
    fd = _minimal_form()
    fd["sections"]["section9"] = []
    r = validate_msds_for_export(fd)
    assert r.ok
    assert any(i.section == "第9节" for i in r.warnings)


def test_un_number_format_warn():
    fd = _minimal_form()
    fd["sections"]["section14"] = [{"label": "UN编号", "value": "1234"}]
    r = validate_msds_for_export(fd)
    assert any(i.field == "UN编号" for i in r.warnings)


def test_logo_missing_warn():
    r = validate_msds_for_export(_minimal_form())
    assert any(i.field == "Logo" for i in r.warnings)


def test_summary_text():
    fd = _minimal_form(product_name="")
    r = validate_msds_for_export(fd)
    assert "产品名称" in r.summary_text()


def test_valid_un_number_no_warn():
    fd = _minimal_form()
    fd["sections"]["section14"] = [{"label": "UN编号", "value": "UN1824"}]
    r = validate_msds_for_export(fd)
    assert not any("UN编号" in i.field and i.severity == "warn" for i in r.issues)


def test_emergency_phone_alias_resolved():
    fd = _minimal_form()
    s1 = fd["sections"]["section1"]
    assert resolve_section_field(s1, "应急咨询电话") == "123456"


def test_ph_alias_resolved():
    fd = _minimal_form()
    fd["sections"]["section9"] = [{"label": "pH", "value": "7.0"}]
    r = validate_msds_for_export(fd)
    assert not any(
        i.section == "第9节" and "理化" in i.message for i in r.warnings
    )


def test_compute_section_completion_partial():
    fd = _minimal_form()
    comp = compute_section_completion(fd)
    assert comp[1] < 1.0
    assert 0 < comp[2] < 1.0


def test_gb16483_filled_sections_no_blank_warns():
    fd = _fill_section_placeholders(_minimal_form())
    r = validate_msds_for_export(fd)
    blank_warns = [
        i for i in r.warnings
        if "须填写内容" in i.message
    ]
    assert not blank_warns


def test_compliance_strict_upgrades_blank_to_error(monkeypatch):
    monkeypatch.setenv("COMPLIANCE_STRICT", "1")
    fd = _minimal_form()
    r = validate_msds_for_export(fd)
    assert any(i.severity == "error" and "须填写内容" in i.message for i in r.issues)


def test_lookup_un1114():
    data = load_gb12268()
    assert "entries" in data
    rec = lookup_un("UN1114")
    assert rec is not None
    assert rec.get("name_cn") == "苯"
    assert rec.get("class") == "3"


def test_compare_with_gb12268_match():
    result = compare_with_gb12268("1114", main_class="3", packing_group="II")
    assert result["class_match"] is True
    assert result["pg_match"] is True
    assert not result["messages"]


def test_compare_with_gb12268_mismatch():
    result = compare_with_gb12268("1114", main_class="8", packing_group="I")
    assert result["class_match"] is False
    assert result["pg_match"] is False
    assert result["messages"]


def test_review_ack_gate_for_assessment_warnings():
    from src.classification import assess_mixture
    from src.assessment_review import build_review_report, make_review_ack
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "50"}],
        [{"raw": {"h_codes": ["H271"]}}],
    )
    fd = _minimal_form()
    r = validate_msds_for_export(fd, assessment=a)
    assert any(i.field == "签核" for i in r.issues), r.summary_text()
    report = build_review_report(a)
    ack = make_review_ack(report, user="tester", note="reviewed")
    r2 = validate_msds_for_export(fd, assessment=a, review_ack=ack)
    assert not any(i.field == "签核" for i in r2.issues), r2.summary_text()
    # 评估变化后旧签核失效
    a2 = assess_mixture(
        [{"chinese_name": "X", "concentration": "50"}],
        [{"raw": {"h_codes": ["H272"]}}],
    )
    r3 = validate_msds_for_export(fd, assessment=a2, review_ack=ack)
    assert any(i.field == "签核" for i in r3.issues), r3.summary_text()
