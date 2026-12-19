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


def test_rule_engine_matches_class_rules_and_explicit_unknowns():
    from src.transport_classification.rule_engine import match_rules
    m = match_rules({"flash_point_c": 10, "initial_boiling_point_c": 50})
    assert any(x["hazard_class"] == "3" and x["pg"] == "II" for x in m)
    m = match_rules({"oral_ld50_mg_kg": 10})
    assert any(x["hazard_class"] == "6.1" and x["pg"] == "II" for x in m)
    m = match_rules({"explosive_division": "1.1"})
    assert any(x["hazard_class"] == "1" and x["status"] == "not_determinable" for x in m)
    m = match_rules({"aerosol_category": "1"})
    assert any(x["hazard_class"] == "2" and x["un"] == "UN 1950" for x in m)
    m = match_rules({"flammable_solid_category": "1"})
    assert any(x["hazard_class"] == "4.1" for x in m)
    m = match_rules({"oxidizing_category": "2", "oxidizing_form": "solid"})
    assert any(x["hazard_class"] == "5.1" and x["un"] == "UN 1479" for x in m)
    m = match_rules({"skin_corr_category": "1A"})
    assert any(x["hazard_class"] == "8" and x["pg"] == "I" for x in m)
    m = match_rules({"aquatic_acute": True})
    assert any(x["hazard_class"] == "9" for x in m)


def test_rule_engine_extended_class_rules():
    from src.transport_classification.rule_engine import match_rules
    assert any(x["hazard_class"] == "4.1" and x["pg"] == "II"
               for x in match_rules({"burning_time_s": 30, "flame_passes_wetted_zone": True}))
    assert any(x["hazard_class"] == "4.3" and x["pg"] == "I"
               for x in match_rules({"water_reactive_gas_rate_l_kg_min": 10}))
    assert any(x["hazard_class"] == "5.2" and x["status"] == "not_determinable"
               for x in match_rules({"organic_peroxide_type": "D"}))
    assert any(x["hazard_class"] == "6.2" and x["un"] == "UN 2814"
               for x in match_rules({"infectious_category": "A", "infectious_host": "human"}))
    assert any(x["hazard_class"] == "7" for x in match_rules({"radionuclide": "Co-60"}))
    assert any(x["hazard_class"] == "8" for x in match_rules({"corrosive_ingredients_pct": 10}))
    assert any(x["hazard_class"] == "9" for x in match_rules({"aquatic_acute_sum": 10}))
    assert any(x["hazard_class"] == "1" for x in match_rules({"explosive_test_series": "1"}))
    assert any(x["hazard_class"] == "6.2" and x["un"] == "UN 3549"
               for x in match_rules({"infectious_medical_waste": True}))
    assert any(x["hazard_class"] == "9" and x["pg"] == "II"
               for x in match_rules({"class9_group": "M11", "class9_pg": "II"}))
    assert any(x["un"] == "UN 3480" for x in match_rules({
        "battery_chemistry": "lithium_ion", "battery_configuration": "standalone",
        "battery_38_3_passed": True,
    }))
    assert any(x["un"] == "UN 3245" for x in match_rules({"is_gmo": True}))


def test_class9_auto_from_assessment_ecotoxicity():
    from src.classification import assess_mixture
    from src.transport_classification.engine import _rule_inputs
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100"}],
        [{"raw": {"h_codes": ["H400", "H410"], "ec50": "0.05 mg/L", "noec": "0.005 mg/L"}}],
    )
    inputs = _rule_inputs(a, [], {})
    assert inputs["aquatic_mixture_category"] == "Acute 1"
    assert inputs["aquatic_acute_sum"] == 1000.0


def test_class9_tiered_tested_mixture_input():
    from src.classification import assess_mixture
    from src.transport_classification.engine import _rule_inputs
    a = assess_mixture([], [])
    inputs = _rule_inputs(a, [], {"aquatic_mixture_lc50": 0.5})
    assert inputs["aquatic_mixture_category"] == "Acute 1"
    assert inputs["aquatic_mixture_tier"] == "tested-mixture"
    from src.classification import assess_mixture as _am
    liquid_a = _am([{"chinese_name": "X", "concentration": "100", "physical_state": "液体"}],
                   [{"raw": {"h_codes": ["H400"]}}])
    liquid_i = _rule_inputs(liquid_a, [], {})
    assert liquid_i["class9_group"] == "M6"
    assert inputs["aquatic_mixture_methods"]["tested-mixture"] == "Acute 1"
    from src.transport_classification.engine import _rule_inputs as _ri
    inputs2 = _ri(a, [], {"aquatic_mixture_noec": 0.05, "aquatic_mixture_rapidly_degradable": False,
                           "aquatic_ingredients": [{"concentration": 100, "acute_category": "Acute 1"}]})
    assert inputs2["aquatic_mixture_category"] == "Acute 1"
