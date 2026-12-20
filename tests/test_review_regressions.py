# -*- coding: utf-8 -*-
"""代码审查发现的关键回归测试。"""

from src.mixture_additivity_classifier import classify_mixture


def test_ate_ghs_and_h_code_are_not_scaled_and_remain_category4():
    for ing in (
        {"cas": "1", "name": "A", "mass_percent": 100, "ghs_classification": ["Acute Tox. 4 (oral)"]},
        {"cas": "1", "name": "A", "mass_percent": 100, "h_codes": ["H302"]},
    ):
        result = classify_mixture([ing])
        assert result.mixture_classification == ["Acute Tox. 4 (口服)"]
        assert result.ate["oral"] == 2000.0


def test_unstable_explosive_normalization_and_gas_pressure_falsy_values():
    from src.classification.engine import assess_mixture
    for division in ("unstable", "UNSTABLE", "不稳定"):
        a = assess_mixture(
            [{"chinese_name": "X", "concentration": "100"}], [{"raw": {}}],
            mixture_properties={"explosive_division": division},
        )
        assert [(h.hazard_key, h.h_codes) for h in a.hazards] == [("explosive", ["H200"])]
    for value in (False, 0, "no", "无"):
        a = assess_mixture(
            [{"chinese_name": "X", "concentration": "100"}], [{"raw": {}}],
            mixture_properties={"gas_under_pressure": value},
        )
        assert not any(h.hazard_key == "gas_pressure" for h in a.hazards)


def test_measured_skin_irritation_overrides_additivity_corrosion_and_eye_damage():
    from src.classification.engine import assess_mixture
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100", "skin_corr_category": "1B"}],
        [{"raw": {}}],
        mixture_properties={"mixture_skin_irrit_category": "2", "source": "test"},
    )
    hazards = [h.hazard_key for h in a.hazards]
    assert "skin_corr" not in hazards
    assert hazards.count("skin_irrit") == 1
    assert "eye_dam" not in hazards


def test_measured_aquatic_non_classification_overrides_additivity():
    from src.classification.engine import _assess_aquatic
    from src.classification.models import ComponentProfile
    profile = ComponentProfile(index=0, chinese_name="X", mass_percent=100,
                               eco_data={"acute": 1, "chronic": 1})
    hazards, detail = _assess_aquatic(
        [profile], [],
        mixture_properties={"mixture_ec50_acute": "500 mg/L",
                            "mixture_noec_chronic": "500 mg/L"},
    )
    keys = {h.hazard_key for h in hazards}
    assert "aquatic_acute" not in keys
    assert "aquatic_chronic" not in keys
    assert detail["acute"]["mixture_test"] == "not_classified"
    assert detail["chronic"]["mixture_test"] == "not_classified"


def test_label_code_parsing_preserves_h_suffix_and_p_combinations():
    from src.ghs_label_reportlab import _parse_h_codes, _parse_p_codes
    assert _parse_h_codes("H360Fd 可能损害生育力\nH350i 吸入可能致癌") == ["H360Fd", "H350i"]
    assert _parse_p_codes("P301+P310\nP305+P351+P338") == ["P301+P310", "P305+P351+P338"]


def test_class61_transport_pg_uses_actual_lc50_not_ghs_category_mapping():
    from src.classification.engine import assess_mixture
    from src.transport_classification.engine import classify_transport
    props = {"mixture_lc50_inhalation": "0.8 mg/L", "mixture_inhalation_form": "dust_mist"}
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100"}], [{"raw": {}}],
        mixture_properties=props,
    )
    assert classify_transport(a, None, props).class61 == ("II", ["inhalation"])
    props = {"mixture_lc50_inhalation": "0.1 mg/L", "mixture_inhalation_form": "dust_mist"}
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100"}], [{"raw": {}}],
        mixture_properties=props,
    )
    assert classify_transport(a, None, props).class61 == ("I", ["inhalation"])


def test_solid_class8_transport_uses_solid_un_and_psn():
    from src.classification.engine import assess_mixture
    from src.transport_service import build_transport_info
    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100", "physical_state": "solid"}],
        [{"raw": {}}],
        mixture_properties={"mixture_skin_corr_category": "1B"},
    )
    info = build_transport_info(a)
    assert info["UN编号"] == "UN 1759"
    assert "SOLID" in info["运输名称英文"]


def test_sp103_is_hard_prohibited_and_special_provision_parser():
    from src.adr_special_provisions import evaluate_special_provisions
    out = evaluate_special_provisions("103")
    assert "103" in out["hard_prohibited"]
    assert "103" not in out["conditional"]


def test_transport_data_fetcher_keeps_canonical_keys_and_parses_units():
    from src.transport_data_fetcher import TransportDataFetcher, parse_ld50_mgkg, parse_temperature_to_c
    assert parse_temperature_to_c("Closed cup flash point 12 °C") == 12.0
    assert parse_temperature_to_c("54 °F") == 12.22
    assert parse_ld50_mgkg("2 g/kg") == 2000.0
    assert parse_ld50_mgkg("> 2000 mg/kg") is None
    fetcher = TransportDataFetcher()
    fetcher._pubchem_available = False
    out = fetcher.enrich_component("C1", {"flash_point_c": 10, "boiling_point_c": 50,
                                          "ld50_oral_mgkg": 100})
    assert out["flash_point_c"] == 10.0
    assert out["boiling_point_c"] == 50.0
    assert out["ld50_oral_mgkg"] == 100.0


def test_class1_missing_state_and_test_count_are_not_determinable():
    from src.un_manual_class1_rules import evaluate_test
    assert evaluate_test("3(A)(I)", {"positive_trials": 1})["status"] == "not_determinable"
    assert evaluate_test("8(C)", {"negative_results": 1})["status"] == "not_determinable"


def test_organic_peroxide_exact_lookup_and_compound_rule_not_single_value():
    from src.adr_organic_peroxides import _conc_matches, lookup_organic_peroxide
    rows = lookup_organic_peroxide("DI-tert-BUTYL PEROXIDE")
    assert rows and all("+" not in str(r.get("organic_peroxide") or "") for r in rows)
    assert _conc_matches("< 82 + >9", 40) is None


def test_class7_excepted_instrument_item_and_missing_dimension():
    from src.adr_radioactive import assess_6_4_11_2_exception, excepted_package_limit
    limits = {"a1_tbq": 0.4, "a2_tbq": 0.4}
    item = excepted_package_limit(limits, "solid", "special_form", "instrument_item")
    whole = excepted_package_limit(limits, "solid", "special_form", "instrument")
    assert item["status"] == whole["status"] == "matched"
    assert item["limit_tbq"] < whole["limit_tbq"]
    out = assess_6_4_11_2_exception("a", 5.0, smallest_dimension_cm=None,
                                    moderator={"status": "satisfied"})
    assert out["status"] == "not_determinable"


def test_oel_dedup_does_not_duplicate_acgih_and_single_source_mode():
    from src.oel_service import build_oel_rows
    rows = build_oel_rows(
        [{"chinese_name": "丙酮", "english_name": "Acetone", "cas_number": "67-64-1"}],
        [], use_pubchem=False,
    )
    keys = [(r.get("标准来源"), r.get("标准版本"), r.get("类型"), r.get("限值")) for r in rows]
    assert len(keys) == len(set(keys))
    single = build_oel_rows(
        [{"chinese_name": "丙酮", "english_name": "Acetone", "cas_number": "67-64-1"}],
        [], use_pubchem=False, include_all_sources=False,
    )
    assert len({r.get("标准来源") for r in single}) == 1


def test_osha_name_fallback_does_not_match_generic_mixture_word_or_fake_cas():
    from src.oel_osha_store import rows_for_component
    rows = rows_for_component("143-22-6", "Phenyl ether-biphenyl mixture, vapor")
    assert rows
    assert all("Methyl acetylene" not in str(r.get("组分名称") or "") for r in rows)
    assert all(not ("Phenyl ether" in str(r.get("组分名称") or "") and r.get("CAS No.") == "143-22-6") for r in rows)


def test_formula_preserves_hazard_reason_and_version_sort_is_numeric():
    from src.formula_database import _normalize_record
    from src.version_sort import version_sort_key
    rec = _normalize_record({"成分列表": [{"cas_number": "1", "hazard_reason": "致癌/血液毒性"}]})
    assert rec["成分列表"][0]["hazard_reason"] == "致癌/血液毒性"
    assert version_sort_key("10.0") > version_sort_key("2.0")
    assert version_sort_key("1.10") > version_sort_key("1.9")


def test_manifest_verify_detects_deleted_entry():
    from src.dataset_registry import load_manifest, verify_manifest
    manifest = load_manifest()
    assert manifest and manifest.get("datasets")
    broken = {**manifest, "datasets": dict(manifest["datasets"])}
    broken["datasets"].pop("oel_osha_sqlite", None)
    from unittest.mock import patch
    with patch("src.dataset_registry.load_manifest", return_value=broken):
        out = verify_manifest()
    assert not out["ok"]


def test_transport_ghs_only_non_transport_hazard_is_explicit_not_regulated():
    from src.classification import assess_mixture
    from src.transport_service import build_transport_info
    from src.msds_section_generators import generate_full_msds_from_ingredients
    ings = [{"chinese_name": "X", "cas_number": "1", "concentration": "100%"}]
    per = [{"raw": {"ghs_classification": ["Eye Irrit. 2"], "h_codes": ["H319"]}}]
    a = assess_mixture(ings, per, mixture_properties={})
    t = build_transport_info(a, ings, per, mixture_properties={})
    assert t["状态"] == "not_regulated"
    assert t["UN编号"] == "不适用（非危险货物）"
    assert "无法判定" not in t["运输名称"]
    out = generate_full_msds_from_ingredients(
        ings, {"per_ingredient_data": per, "oel_rows": [], "transport_info": t, "assessment": a}, {},
    )
    assert out[14]["联合国危险货物编号(UN号)"] == "不适用（非危险货物）"
    assert "未发现危险货物分类依据，需人工确认" not in out[14]["运输注意事项"]


def test_transport_oxidizing_ghs_auto_estimate_is_provisional_class51():
    from src.classification import assess_mixture
    from src.transport_service import build_transport_info
    ings = [{"chinese_name": "硝酸", "cas_number": "1", "concentration": "100%"}]
    per = [{"raw": {"ghs_classification_list": ["氧化性液体,类别 3"], "h_codes": ["H272"]}}]
    a = assess_mixture(ings, per, mixture_properties={})
    t = build_transport_info(a, ings, per, mixture_properties={})
    assert t["状态"] == "provisional"
    assert t["运输危险类别"] == "5.1"
    assert t["UN编号"] == "UN 3139"
    assert t["包装类别"] == "III"
    assert "oxidizing_category" in t["混合物试验数据来源"]
    assert any("需混合物试验" in x for x in t["假设"])


def test_transport_missing_peroxide_input_blocks_export_without_fake_conclusion():
    from src.classification import assess_mixture
    from src.transport_service import build_transport_info
    from src.msds_section_generators import generate_full_msds_from_ingredients
    from src.msds_export_validator import validate_msds_for_export
    from tests.test_msds_export_validator import _minimal_form
    ings = [{"chinese_name": "X", "cas_number": "1", "concentration": "100%"}]
    per = [{"raw": {"ghs_classification_list": ["有机过氧化物,类别 B"], "h_codes": ["H240"]}}]
    a = assess_mixture(ings, per, mixture_properties={})
    t = build_transport_info(a, ings, per, mixture_properties={})
    assert t["状态"] == "requires_input"
    assert "有机过氧化物" in " ".join(t["缺失试验数据"])
    assert "无法判定" not in t["运输名称"]
    out = generate_full_msds_from_ingredients(
        ings, {"per_ingredient_data": per, "oel_rows": [], "transport_info": t, "assessment": a}, {},
    )
    assert "缺失试验数据" in out[14]["运输注意事项"]
    fd = _minimal_form()
    fd["sections"]["section14"] = [{"label": k, "value": v} for k, v in out[14].items()]
    result = validate_msds_for_export(fd, assessment=a)
    assert not result.ok
    assert any("运输" in i.message for i in result.errors)


def test_manual_mixture_test_data_recomputes_oxidizing_transport_without_retrieval():
    from src.classification import assess_mixture
    from src.transport_service import build_transport_info
    ings = [{"chinese_name": "X", "cas_number": "1", "concentration": "100%"}]
    per = [{"raw": {"ghs_classification_list": ["氧化性液体,类别 3"], "h_codes": ["H272"]}}]
    props = {"oxidizing_form": "liquid", "oxidizing_category": "3"}
    a = assess_mixture(ings, per, mixture_properties=props)
    t = build_transport_info(a, ings, per, mixture_properties=props)
    assert t["状态"] == "provisional"
    assert t["运输危险类别"] == "5.1"
    assert t["UN编号"] == "UN 3139"


def test_section8_oel_fill_ignores_placeholder_rows_and_keeps_only_valuable_ingredients():
    from src.msds_section_generators import _format_oel_rows, generate_full_msds_from_ingredients
    valid = {
        "组分名称": "苯", "CAS No.": "71-43-2", "标准来源": "OSHA PEL",
        "区域": "美国", "标准版本": "OSHA PEL", "类型": "TWA",
        "限值": "1 ppm", "临界效应": "白血病", "备注": "",
    }
    placeholder = {
        "组分名称": "去离子水", "CAS No.": "7732-18-5", "标准来源": "",
        "区域": "", "标准版本": "", "类型": "", "限值": "无资料",
        "临界效应": "", "备注": "",
    }
    text = _format_oel_rows([valid, placeholder])
    assert "苯" in text and "1 ppm" in text
    assert "去离子水" not in text and "无资料" not in text
    out = generate_full_msds_from_ingredients(
        [{"chinese_name": "去离子水", "cas_number": "7732-18-5", "concentration": "100%"}],
        {"per_ingredient_data": [], "oel_rows": [placeholder]},
        {},
    )
    assert out[8]["职业接触限值"] == ""
