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


def test_class7_lsa_sco_and_un_mapping():
    from src.adr_radioactive import classify_lsa, classify_sco, un_for_industrial_group, assess_package
    assert classify_lsa(lsa_i_ore_or_natural=True)["group"] == "LSA-I"
    assert classify_lsa(1e5, 2.0, state="solid", exempt_concentration_bq_g=1e4)["group"] == "LSA-I"
    assert classify_lsa(tritium_tbq_per_l=0.8)["group"] == "LSA-II"
    assert classify_lsa(1e-5 * 2e12, 2.0, state="liquid")["group"] == "LSA-II"
    assert classify_lsa(1e-3 * 2e12, 2.0, state="solid", solid_distributed=True)["group"] == "LSA-III"
    assert classify_sco(3, 3e4, 3e4)["group"] == "SCO-I"
    assert classify_sco(300, 7e5, 7e5)["group"] == "SCO-II"
    assert classify_sco(3, 3e6, 7e5, sco3_large_object=True, sco3_sealed_and_dry=True)["group"] == "SCO-III"
    assert un_for_industrial_group("LSA-II", fissile=True, fissile_excepted=False)["un"] == "3324"
    assert un_for_industrial_group("SCO-I", fissile=True, fissile_excepted=False)["un"] == "3326"
    assert assess_package("LSA", group="LSA-I")["un"] == "2912"


def test_special_form_design_checklist():
    from src.adr_radioactive import special_form_test_assessment
    base = dict(dimension_mm=5, impact_passed=True, percussion_passed=True,
                bending_passed=True, heat_passed=True, leaching_bq=2000)
    assert special_form_test_assessment(**base)["status"] == "passed"
    bad = dict(base, leaching_bq=2001)
    assert special_form_test_assessment(**bad)["status"] == "failed"
    missing = dict(base)
    missing.pop("impact_passed")
    assert special_form_test_assessment(**missing)["status"] == "not_determinable"
    capsule = dict(base, capsule=True, capsule_destroy_to_open=False)
    assert special_form_test_assessment(**capsule)["status"] == "failed"
    assert special_form_test_assessment(**base)["approval_required"] is True


def test_type_a_design_test_conditions():
    from src.class7_type_a_design import type_a_design_test_assessment
    base = dict(
        water_spray_passed=True, drop_height_m=1.2, drop_passed=True,
        stacking_duration_h=24, stacking_load_pa=50000, package_mass_kg=1000,
        vertically_projected_area_m2=1.0,
        penetration_bar_mass_kg=6, penetration_bar_diameter_cm=3.2,
        penetration_drop_height_m=1.0, penetration_passed=True,
        leakage_passed=True, radiation_increase_percent=19.9,
    )
    assert type_a_design_test_assessment(**base)["status"] == "passed"
    assert type_a_design_test_assessment(**dict(base, radiation_increase_percent=20.1))["status"] == "failed"
    assert type_a_design_test_assessment(**dict(base, drop_height_m=1.1))["status"] == "failed"
    assert type_a_design_test_assessment(**dict(base, stacking_load_pa=40000))["status"] == "failed"
    missing = dict(base); missing.pop("water_spray_passed")
    assert type_a_design_test_assessment(**missing)["status"] == "not_determinable"


def test_fissile_exceptions_csi_and_special_arrangements():
    from src.adr_radioactive import (
        fissile_exception_assessment, criticality_safety_index,
        criticality_summary, assess_special_arrangement, assess_package,
    )
    assert fissile_exception_assessment(
        u235_enrichment_pct=1.0, pu_u233_pct_of_u235=1.0,
        homogeneous=True, lattice_arrangement=False,
    )["status"] == "excepted"
    assert fissile_exception_assessment(total_fissile_g_per_package=2.0,
                                        consignment_limit_met=True)["status"] == "excepted"
    assert fissile_exception_assessment(total_fissile_g_per_package=3.0,
                                        consignment_limit_met=True)["status"] == "not_excepted"
    csi = criticality_safety_index(10, 5)
    assert csi["status"] == "matched" and csi["csi"] == 10.0
    assert criticality_safety_index(float("inf"), float("inf"))["csi"] == 0.0
    assert criticality_summary([10, 20, 20])["status"] == "within_limit"
    assert criticality_summary([10, 20, 21])["status"] == "exceeds_limit"
    assert criticality_summary([10, None])["status"] == "not_determinable"
    assert assess_special_arrangement()["status"] == "not_determinable"
    assert assess_special_arrangement("CA-001", actual_mode="road", approved_modes=["road"])["status"] == "authorized_special_arrangement"
    assert assess_special_arrangement("CA-001", actual_mode="sea", approved_modes=["road"])["status"] == "mode_not_approved"
    assert assess_package("special arrangement", approval_reference="CA-001")["status"] == "authorized_special_arrangement"


def test_class7_certificate_and_fissile_package_assessment():
    from src.class7_authorization import assess_authorization_certificate, assess_fissile_package
    cert = {
        "certificate_type": "special arrangement", "authority": "CA", "issue_date": "2026-01-01",
        "expiry_date": "2027-01-01", "regulations": "ADR 2025",
        "statement": "This certificate does not relieve the consignor from compliance.", "packaging_description": "P",
        "authorized_content": "C", "operational_controls": "O", "emergency_arrangements": "E",
        "compensatory_measures": "CM", "management_system": "M", "signature": "S", "approved_modes": ["road"],
    }
    assert assess_authorization_certificate(cert, shipment_date="2026-06-01", actual_mode="road")["status"] == "valid"
    assert assess_authorization_certificate(cert, shipment_date="2027-06-01")["status"] == "expired"
    assert assess_authorization_certificate(cert, actual_mode="sea")["status"] == "mode_not_approved"
    incomplete = dict(cert); incomplete.pop("signature")
    assert assess_authorization_certificate(incomplete)["status"] == "incomplete"
    assert assess_authorization_certificate(None)["status"] == "not_determinable"
    assert assess_fissile_package({"status": "excepted", "exceptions": ["2.2.7.2.3.5(d)"]})["status"] == "excepted"
    assert assess_fissile_package(n_normal=10, n_accident=5, smallest_dimension_cm=10, seal_present=True)["status"] == "within_limit"
    assert assess_fissile_package(n_normal=10, n_accident=5, smallest_dimension_cm=9, seal_present=True)["status"] == "failed"
    assert assess_fissile_package(package_csi=30, other_packages_csi=[21])["status"] == "approval_required"
    assert assess_fissile_package(package_csi=30, other_packages_csi=[21], approval_reference="CA-1")["status"] == "approved_over_50"


def test_type_b_design_certificate_wiring():
    from src.adr_radioactive import assess_type_b_or_c, assess_package
    cert = {
        "certificate_type": "design", "authority": "CA", "issue_date": "2026-01-01",
        "expiry_date": "2027-01-01", "regulations": "ADR 2025", "statement": "x",
        "package_identification": "PKG-1", "packaging_description": "P", "drawings": "D",
        "authorized_content": "C", "containment_system": "CS", "operational_controls": "O",
        "emergency_arrangements": "E", "management_system": "M", "signature": "S",
    }
    assert assess_type_b_or_c("B(U)", certificate=cert)["status"] == "authorized"
    assert assess_package("Type B(U)", certificate=cert)["status"] == "authorized"
    bad = dict(cert); bad["expiry_date"] = "2020-01-01"
    assert assess_type_b_or_c("B(U)", certificate=bad, shipment_date="2026-01-01")["status"] == "certificate_expired"


def test_adr_6_4_11_2_exception_formulas_and_evidence():
    from src.adr_radioactive import (
        z_for_enrichment, fissile_exception_csi, moderator_condition_assessment,
        assess_6_4_11_2_exception, plutonium_exception_assessment, criticality_analysis_assessment,
    )
    assert z_for_enrichment(1.5) == 2200 and z_for_enrichment(5) == 850
    assert z_for_enrichment(10) == 660 and z_for_enrichment(100) == 450
    a = fissile_exception_csi("a", 10, 0, 10)
    assert abs(a["csi"] - 50 * 5 * 10 / 660) < 1e-12
    b = fissile_exception_csi("b", 10, 0, 10)
    assert abs(b["csi"] - 50 * 2 * 10 / 660) < 1e-12
    c = fissile_exception_csi("c", 10, 0)
    assert abs(c["csi"] - 50 * 2 * 10 / 450) < 1e-12
    assert moderator_condition_assessment(5, 10)["status"] == "satisfied"
    assert moderator_condition_assessment(15, 10)["status"] == "failed"
    ex = assess_6_4_11_2_exception("a", a["csi"], 10, moderator={"status": "satisfied"})
    assert ex["status"] == "excepted"
    assert assess_6_4_11_2_exception("a", 11, 10, moderator={"status": "satisfied"})["status"] == "failed"
    assert plutonium_exception_assessment(100, 15)["status"] == "excepted"
    assert plutonium_exception_assessment(1001, 15)["status"] == "not_excepted"
    rec = {"method": "approved transport criticality method", "code_name": "X", "code_version": "1",
           "isotopic_composition": {"U-235": 1.0}, "geometry": {"outer": "cylinder"},
           "moderation": {"water": "flooded"}, "reflection": {"water_cm": 20},
           "report_id": "R1", "qualified_by": "Q", "approved_method": True, "n_normal": 10, "n_accident": 5}
    assert criticality_analysis_assessment(rec)["status"] == "accepted"
    assert criticality_analysis_assessment({})["status"] == "not_determinable"
    assert criticality_analysis_assessment(dict(rec, approved_method=False))["status"] == "not_accepted"
    from src.class7_authorization import assess_fissile_package
    assert assess_fissile_package(criticality_analysis=rec, smallest_dimension_cm=10, seal_present=True)["status"] == "within_limit"
