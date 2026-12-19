# -*- coding: utf-8 -*-
"""多模式运输比较与审计摘要测试。"""

from src.classification import assess_mixture
from src.multimodal_transport import build_mode_comparison


def _assessment():
    ingredients = [{"chinese_name": "Solvent", "cas_number": "1", "concentration": "100"}]
    per = [{"raw": {"ghs_classification_list": ["Flam. Liq. 2"], "h_codes": ["H225"]}}]
    return assess_mixture(ingredients, per, mixture_properties={"flash_point_c": 10, "boiling_point_c": 50}), ingredients, per


def test_multimodal_comparison_and_fingerprint():
    a, ingredients, per = _assessment()
    comp = build_mode_comparison(a, ingredients, per, {"flash_point_c": 10, "boiling_point_c": 50}, preferred_un="1993")
    assert [m["mode"] for m in comp["modes"]] == ["road", "adr", "sea"]
    assert comp["fingerprint"] and len(comp["fingerprint"]) == 64
    text = comp["comparison_text"]
    assert "多模式运输比较" in text and "道路 JT/T 617" in text and "ADR 2025" in text and "IMDG 2024" in text
    assert "多模式冲突" in text or "未发现" in text


def test_multimodal_conflict_is_reported(monkeypatch):
    import src.transport_service as ts
    def fake(*args, **kwargs):
        mode = kwargs.get("mode", "road")
        return {"运输方式代码": mode, "运输方式": mode, "状态": "confirmed",
                "UN编号": {"road": "UN 1993", "adr": "UN 1090", "sea": "UN 1993"}[mode],
                "运输名称": "n", "运输名称英文": "n", "运输危险类别": "3", "包装类别": "II",
                "规则完整性": "test"}
    monkeypatch.setattr(ts, "build_transport_info", fake)
    a, ingredients, per = _assessment()
    comp = build_mode_comparison(a, ingredients, per, modes=("road", "adr", "sea"))
    assert any(c["field"] == "UN编号" for c in comp["conflicts"])


def test_review_report_includes_multimodal_audit():
    from src.assessment_review import build_review_report
    a, ingredients, per = _assessment()
    comp = build_mode_comparison(a, ingredients, per, {"flash_point_c": 10, "boiling_point_c": 50}, preferred_un="1993")
    report = build_review_report(a, {"状态": "confirmed", "规则完整性": "test"}, [], mode_comparison=comp)
    assert any(i.code == "multimodal-compare" and "指纹" in i.message for i in report.items)
