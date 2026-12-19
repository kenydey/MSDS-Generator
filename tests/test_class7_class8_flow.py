# -*- coding: utf-8 -*-
"""Class 7/8 流程补充测试。"""

from src.adr_class8 import classify_mixture, evaluate_bridging
from src.adr_radioactive import limits_for_radionuclide, type_a_assessment


def test_class8_stepwise_trace_reproduces_adr_example2():
    ingredients = [
        {"pg": "I", "concentration": 3, "scl": {"I": 30, "II": 5, "III": 5}},
        {"pg": "I", "concentration": 2, "scl": {"I": 20, "II": 10, "III": 5}},
        {"pg": "III", "concentration": 10, "scl": {"I": 5, "II": 5, "III": 5}},
    ]
    result = classify_mixture(ingredients)
    assert result["pg"] == "III"
    assert [s["sum"] for s in result["steps"]] == [0.2, 0.8, 3.0]
    assert result["figure"] == "2.2.8.1.6.3"


def test_class8_bridging_additional_exceptions():
    assert evaluate_bridging("dilution", "I", diluent_not_class8=True,
                             diluent_not_affect_pg=True,
                             diluent_not_increase_corrosivity=False)["status"] == "not_determinable"
    assert evaluate_bridging("batching", "II", same_manufacturer=True,
                             no_significant_variation=False)["status"] == "not_determinable"
    assert evaluate_bridging("similar", "II", same_ingredients=True, same_pg=True,
                             b_concentration_same=True, a_c_equivalent_hazard=True)["status"] == "supported"


def test_class7_radionuclide_limits_and_type_a():
    limits = limits_for_radionuclide("Co-60")
    assert limits["status"] == "matched"
    assert limits["a2_tbq"] == 0.4
    assert type_a_assessment(0.3, limits)["status"] == "within_limit"
    assert type_a_assessment(0.5, limits)["status"] == "exceeds_limit"
