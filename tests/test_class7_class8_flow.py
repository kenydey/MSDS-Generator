# -*- coding: utf-8 -*-
"""Class 7/8 流程补充测试。"""

from src.adr_class8 import classify_mixture, evaluate_bridging
from src.adr_radioactive import (
    limits_for_radionuclide, type_a_assessment, excepted_package_limit,
    assess_excepted_package, type_a_mixture_assessment, uf6_package_assignment,
    assess_type_b_or_c, assess_package,
)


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


def test_class7_package_helpers_and_dispatch():
    limits = limits_for_radionuclide("Co-60")
    lim = excepted_package_limit(limits, "solid", "special_form", "material")
    assert lim["status"] == "matched" and lim["unit"] == "A1"
    assert lim["limit_tbq"] == 0.0004
    assert assess_excepted_package(limits, "solid", "special_form", "material", 0.0001)["status"] == "passed"
    assert assess_excepted_package(limits, "solid", "special_form", "material", 0.0005)["status"] == "failed"
    assert assess_excepted_package(limits, "solid", "special_form", "material", 0.0001,
                                    surface_dose_usv_h=5.1)["status"] == "failed"
    mix = type_a_mixture_assessment([
        {"activity_tbq": 0.2, "a1_tbq": 0.4, "special_form": True},
        {"activity_tbq": 0.2, "a2_tbq": 0.4},
    ])
    assert mix["status"] == "within_limit" and mix["sum_ratio"] == 1.0
    assert uf6_package_assignment(False, False, 0.2)["un"] == "2978"
    assert uf6_package_assignment(True, False, 0.2)["un"] == "2977"
    assert uf6_package_assignment(False, False, 0.05)["un"] == "3507"
    assert assess_type_b_or_c("B(U)", False)["status"] == "not_determinable"
    assert assess_type_b_or_c("B(U)", True)["status"] == "authorized"
    assert assess_package("Type A", limits=limits, activity_tbq=0.3)["status"] == "within_limit"
    assert assess_package("Type A", limits=limits, activity_tbq=0.5)["status"] == "exceeds_limit"
    assert assess_package("LSA")["status"] == "not_determinable"
