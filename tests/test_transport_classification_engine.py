# -*- coding: utf-8 -*-
"""运输分类规则引擎与 N.O.S. 回填测试。"""

from src.classification import assess_mixture
from src.transport_classification import classify_transport
from src.transport_service import build_transport_info


def _assessment(h_codes, props=None):
    return assess_mixture(
        [{"chinese_name": "X", "cas_number": "1", "concentration": "100"}],
        [{"raw": {"h_codes": h_codes}}],
        mixture_properties=props or {},
    )


def test_engine_generates_class3_candidate():
    a = _assessment(["H225"], {"flash_point_c": 10, "boiling_point_c": 50})
    result = classify_transport(a, a.components, {"flash_point_c": 10, "boiling_point_c": 50})
    assert result.class3[0] == "II"
    assert any(c.hazard_class == "3" and c.pg == "II" for c in result.candidates)


def test_engine_physical_candidate_is_provisional():
    a = _assessment([], {"flammable_solid_category": "1"})
    result = classify_transport(a, [], {"flammable_solid_category": "1"})
    assert result.physical
    assert result.physical["class"] == "4.1"
    assert any(c.hazard_class == "4.1" and c.status == "provisional" for c in result.candidates)


def test_transport_nos_generated_un_is_enriched_from_gb12268():
    a = _assessment(["H225"])
    info = build_transport_info(a, [], [], {"flash_point_c": 10, "boiling_point_c": 50})
    assert info["UN编号"] == "UN 1993"
    assert info["GB12268来源"].startswith("GB 12268-2025 UN 1993")
    assert "易燃液体" in info["运输名称"]
    assert info["_detail"]["classification_candidates"]


def test_transport_expert_classes_remain_not_determinable():
    a = _assessment([], {"explosive_division": "1.1"})
    info = build_transport_info(a, [], [], {"explosive_division": "1.1"})
    assert info["状态"] == "not_determinable"
    assert "候选" in " ".join(info["假设"])
