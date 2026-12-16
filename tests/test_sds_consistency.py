# -*- coding: utf-8 -*-
"""SDS 跨章节一致性检查测试。"""

from src.classification import assess_mixture
from src.sds_consistency import build_consistency_report


def _assessment():
    return assess_mixture(
        [{"chinese_name": "腐蚀性物质", "cas_number": "1-1-1", "concentration": "100"}],
        [{"raw": {"h_codes": ["H314"]}}],
    )


def _form(a, signal=None, h="H314", un="UN 1760", pg="II"):
    classes = "; ".join(a.label.classification_texts or a.label.classifications or [])
    return {
        "sections": {
            "section2": [
                {"label": "GHS危险性类别", "value": classes},
                {"label": "信号词", "value": signal if signal is not None else a.label.signal_word},
                {"label": "危险性说明", "value": h},
                {"label": "防范说明", "value": " ".join(a.label.p_codes or [])},
            ],
            "section14": [
                {"label": "联合国危险货物编号(UN号)", "value": un},
                {"label": "包装类别", "value": pg},
                {"label": "联合国危险性分类", "value": "8"},
            ],
        },
    }


def test_consistent_sections_have_no_errors():
    a = _assessment()
    a.transport = {"UN编号": "UN 1760", "包装类别": "II", "运输危险类别": "8", "状态": "confirmed"}
    report = build_consistency_report(_form(a), a)
    assert report.ok, report.summary_text()


def test_section2_h_and_signal_mismatch_are_errors():
    a = _assessment()
    a.transport = {"UN编号": "UN 1760", "包装类别": "II", "运输危险类别": "8", "状态": "confirmed"}
    report = build_consistency_report(_form(a, signal="警告", h="H315"), a)
    assert not report.ok
    codes = {i.code for i in report.errors}
    assert "h-missing" in codes
    assert "signal-mismatch" in codes


def test_section14_un_and_pg_mismatch_are_errors():
    a = _assessment()
    a.transport = {"UN编号": "UN 1760", "包装类别": "II", "运输危险类别": "8", "状态": "confirmed"}
    report = build_consistency_report(_form(a, un="UN 9999", pg="III"), a)
    codes = {i.code for i in report.errors}
    assert "un-mismatch" in codes
    assert "pg-mismatch" in codes


def test_validator_blocks_section2_mismatch_when_assessment_present():
    from src.msds_export_validator import validate_msds_for_export
    from tests.test_msds_export_validator import _minimal_form

    a = _assessment()
    fd = _minimal_form()
    fd["sections"]["section2"] = [
        {"label": "GHS危险性类别", "value": "; ".join(a.label.classification_texts)},
        {"label": "信号词", "value": "警告"},
        {"label": "危险性说明", "value": "H315"},
    ]
    r = validate_msds_for_export(fd, assessment=a)
    assert not r.ok
