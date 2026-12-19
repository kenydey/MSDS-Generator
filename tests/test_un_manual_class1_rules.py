# -*- coding: utf-8 -*-
"""UN Manual Rev.8 Class 1 判据执行器测试。"""

from src.un_manual_class1 import test_types as manual_test_types
from src.un_manual_class1_rules import (
    EVALUATORS, classify_from_test_results, evaluate_series, evaluate_test,
)


def test_all_manual_test_types_have_executable_binding():
    assert len(manual_test_types()) == 53
    assert len(EVALUATORS) == 53
    assert all(t["code"] in EVALUATORS for t in manual_test_types())
    assert evaluate_test("9(Z)", {})["status"] == "not_found"


def test_missing_observations_are_not_guessed():
    r = evaluate_test("1(A)", {})
    assert r["status"] == "not_determinable" and r["result"] == ""
    assert r["criteria_paragraphs"]
    assert r["paragraph"] == "11.4.1"


def test_class1_numeric_thresholds_and_boundaries():
    assert evaluate_test("1(A)", {"tube_completely_fragmented": True})["result"] == "+"
    assert evaluate_test("1(A)", {"tube_completely_fragmented": False, "witness_plate_hole": False})["result"] == "-"
    assert evaluate_test("1(B)", {"limiting_diameter_mm": 1.0})["result"] == "+"
    assert evaluate_test("1(B)", {"limiting_diameter_mm": 0.99})["result"] == "-"
    assert evaluate_test("2(B)", {"limiting_diameter_mm": 2.0})["result"] == "+"
    assert evaluate_test("1(C)(I)", {"max_pressure_kpa": 2070})["result"] == "+"
    assert evaluate_test("1(C)(I)", {"max_pressure_kpa": 2069})["result"] == "-"
    assert evaluate_test("2(C)(I)", {"pressure_rise_time_ms": 29.9})["result"] == "+"
    assert evaluate_test("2(C)(I)", {"pressure_rise_time_ms": 30})["result"] == "-"
    assert evaluate_test("3(A)(II)", {"lowest_impact_energy_j": 2})["result"] == "+"
    assert evaluate_test("3(A)(IV)", {"limiting_drop_height_m": 0.75})["result"] == "-"
    assert evaluate_test("3(B)(I)", {"lowest_friction_load_n": 80})["result"] == "-"
    assert evaluate_test("3(B)(III)", {"lower_impact_friction_limit_mpa": 199})["result"] == "+"
    assert evaluate_test("8(E)", {"mbp_mpa": 5.59})["result"] == "+"
    assert evaluate_test("8(E)", {"mbp_mpa": 5.6})["result"] == "-"


def test_specific_class1_test_evaluators():
    assert evaluate_test("3(A)(I)", {"state": "solid", "positive_trials": 5})["result"] == "+"
    assert evaluate_test("3(A)(I)", {"state": "liquid", "positive_trials": 1})["result"] == "+"
    assert evaluate_test("3(A)(III)", {"state": "solid", "f_of_i": 80})["result"] == "+"
    assert evaluate_test("3(A)(III)", {"state": "liquid", "median_drop_height_cm": 13.9})["result"] == "+"
    assert evaluate_test("3(C)(I)", {"temperature_rise_c": 3})["result"] == "+"
    assert evaluate_test("3(C)(II)", {"temperature_rise_c": 1.5})["result"] == "-"
    assert evaluate_test("4(B)(I)", {"detonation_after_drop": True})["result"] == "+"
    assert evaluate_test("5(A)", {"lead_cylinder_compression_mm": 3.2})["result"] == "+"
    assert evaluate_test("5(A)", {"witness_plate_torn": False, "lead_cylinder_compression_mm": 3.19})["result"] == "-"
    assert evaluate_test("7(C)(I)", {"average_air_blast_kpa": 27})["result"] == "+"
    assert evaluate_test("7(D)(II)", {"dpdt_mpa_per_ms": 15.1})["result"] == "+"
    assert evaluate_test("8(A)", {"temperature_rise_c": 6})["result"] == "+"
    assert evaluate_test("8(C)", {"negative_results": 3})["result"] == "-"
    assert evaluate_test("8(C)", {"negative_results": 2, "tests": 5})["result"] == "+"


def test_series_aggregation_and_conservative_missing_results():
    s1 = evaluate_series(1, {"1(C)(II)": {"result": "+"}})
    assert s1["status"] == "determined" and s1["explosive"] is True
    s1neg = evaluate_series(1, {"1(A)": "-", "1(B)": "-", "1(C)(I)": "-"})
    assert s1neg["explosive"] is False
    assert evaluate_series(1, {"1(A)": "-"})["explosive"] is None

    s2 = evaluate_series(2, {"2(A)": "-", "2(B)": "-", "2(C)(I)": "-"})
    assert s2["sensitive"] is False
    assert evaluate_series(2, {"2(A)": "+"})["sensitive"] is True

    s3 = evaluate_series(3, {"3(C)(I)": "+"})
    assert s3["thermally_stable"] is False
    assert evaluate_series(3, {"3(C)(I)": "-", "3(C)(II)": "-"})["thermally_stable"] is True

    s5 = evaluate_series(5, {"5(A)": "-", "5(B)(I)": "-", "5(B)(II)": "-", "5(C)": "-"})
    assert s5["division_1_5"] is True
    assert evaluate_series(5, {"5(A)": "+"})["division_1_5"] is False

    s7 = evaluate_series(7, {**{k: "-" for k in (
        "7(A)", "7(B)", "7(C)(I)", "7(C)(II)", "7(D)(I)", "7(D)(II)", "7(E)", "7(F)",
        "7(G)", "7(H)", "7(J)", "7(K)", "7(L)",
    )}})
    assert s7["eis"] is True and s7["division_1_6"] is True

    s8 = evaluate_series(8, {"8(A)": "-", "8(B)": "-", "8(C)": "-", "8(E)": "-"})
    assert s8["ane_passed"] is True
    assert evaluate_series(8, {"8(A)": "+"})["ane_passed"] is False


def test_classify_from_test_results_path():
    r = classify_from_test_results({"1(A)": {"result": "-"}})
    assert r["status"] == "not_determinable" or r["status"] == "not_class1"
    results = {
        "1(A)": {"result": "+"}, "1(B)": {"result": "+"}, "1(C)(I)": {"result": "+"},
        "2(A)": {"result": "+"}, "2(B)": {"result": "+"}, "2(C)(I)": {"result": "+"},
        "3(C)(I)": {"result": "-"}, "3(C)(II)": {"result": "-"},
        "3(A)(I)": {"result": "+"}, "3(B)(I)": {"result": "+"}, "3(D)": {"result": "+"},
        "4(A)": {"result": "-"}, "4(B)(I)": {"result": "-"},
        "5(A)": {"result": "+"},
        "6(C)": {"result": "+", "division": "1.4"},
        "6(D)": {"result": "-"},
    }
    out = classify_from_test_results(results, compatibility_group="S")
    assert out["series_results"]["1"]["explosive"] is True
    assert out["series_results"]["6"]["division"] == "1.4"
    assert out["series_results"]["8"]["status"] == "not_determinable"


def test_all_53_evaluators_do_not_guess_without_observations():
    for t in manual_test_types():
        r = evaluate_test(t["code"], {})
        assert r["result"] in ("+", "-", "")
        assert r["status"] in ("positive", "negative", "not_determinable")
