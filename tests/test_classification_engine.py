import pytest
# -*- coding: utf-8 -*-
"""统一混合物分类引擎回归测试。"""

from src.classification import assess_mixture, assessment_to_legacy
from src.ghs_pictogram_mapper import resolve_pictograms


def _component(name="X", cas="1-1-1", pct=100.0, classifications=None, h_codes=None):
    return (
        {"chinese_name": name, "cas_number": cas, "concentration": str(pct)},
        {"raw": {
            "ghs_classification_list": list(classifications or []),
            "h_codes": list(h_codes or []),
        }},
    )


def _assess(*items, props=None):
    ingredients = [x[0] for x in items]
    per = [x[1] for x in items]
    return assess_mixture(ingredients, per, mixture_properties=props)


def test_acute_category4_is_ghs07_not_ghs06():
    a = _assess(_component(classifications=["Acute Tox. 4"], h_codes=["H302"]))
    assert a.label.signal_word == "警告"
    assert a.label.pictograms == ["GHS07"]
    assert "H302" in a.label.h_codes
    assert "H310" not in a.label.h_codes and "H332" not in a.label.h_codes


def test_aspiration_and_stot_mapping():
    a = _assess(_component(classifications=["Asp. Tox. 1"], h_codes=["H304"]))
    assert a.label.pictograms == ["GHS08"]

    a = _assess(_component(classifications=["STOT SE 2"], h_codes=["H371"]))
    assert a.label.pictograms == ["GHS08"]

    a = _assess(_component(classifications=["STOT SE 3"], h_codes=["H335"]))
    assert a.label.pictograms == ["GHS07"]


def test_signal_words_from_classification_table():
    cases = {
        "Acute Tox. 4": "警告",
        "Eye Dam. 1": "危险",
        "Flam. Liq. 2": "危险",
        "Carc. 1": "危险",
        "Skin Sens. 1A": "警告",
    }
    for cls, expected in cases.items():
        props = {"flash_point_c": 10, "boiling_point_c": 50} if cls == "Flam. Liq. 2" else None
        h = ["H302"] if cls == "Acute Tox. 4" else []
        a = _assess(_component(classifications=[cls], h_codes=h), props=props)
        assert a.label.signal_word == expected, cls


def test_pictogram_precedence_keeps_sensitizer_exclamation():
    a = _assess(_component(classifications=["Skin Corr. 1", "Skin Sens. 1"], h_codes=["H314", "H317"]))
    assert a.label.pictograms == ["GHS05", "GHS07"]
    # H314 会带来眼损伤结果，但标签应省略重复的 H318。
    assert "H314" in a.label.h_codes
    assert "H318" not in a.label.h_codes


def test_pictogram_precedence_with_skull():
    a = _assess(_component(classifications=["Acute Tox. 3", "Skin Sens. 1"], h_codes=["H301", "H317"]))
    assert a.label.pictograms == ["GHS06"]


def test_resolve_pictograms_no_longer_maps_acute4_or_asp_to_skull():
    assert resolve_pictograms(["Acute Tox. 4"]) == ["GHS07"]
    assert resolve_pictograms(["Asp. Tox. 1"]) == ["GHS08"]
    assert resolve_pictograms(["STOT SE 2"]) == ["GHS08"]
    assert resolve_pictograms(["Unknown substance"]) == []


def test_chinese_combined_classification_category_two_is_irritation():
    from src.classification.rules import parse_classification_entry, split_classification_text
    parts = split_classification_text(
        "皮肤腐蚀/刺激,类别 2\n严重眼损伤/眼刺激,类别 2\n"
        "特异性靶器官毒性-一次接触,类别 3\n（呼吸道刺激）"
    )
    assert parts[0] == "皮肤腐蚀/刺激,类别 2"
    skin = parse_classification_entry(parts[0])[0]
    eye = parse_classification_entry(parts[1])[0]
    stot = parse_classification_entry(parts[2])[0]
    assert skin["hazard_key"] == "skin_irrit" and skin["h_codes"] == ["H315"]
    assert eye["hazard_key"] == "eye_irrit" and eye["h_codes"] == ["H319"]
    assert stot["hazard_key"] == "stot_se" and stot["category"] == "3"


def test_legacy_hp_mapper_no_longer_multi_matches():
    from src.ghs_hp_mapper import map_ghs_to_h_p
    # 无途径的类别 4 只列同类别可能途径，不能串出 H300/H301/H310 等更高类别代码。
    h, _ = map_ghs_to_h_p(["Acute Tox. 4"])
    assert "H300" not in h and "H301" not in h and "H310" not in h
    assert set(h) == {"H302", "H312", "H332"}
    h, _ = map_ghs_to_h_p(["Acute Tox. 4 (oral)"])
    assert h == ["H302"]
    h, _ = map_ghs_to_h_p(["Eye Dam. 1"])
    assert h == ["H318"]
    h, _ = map_ghs_to_h_p(["Skin Irrit. 2"])
    assert h == ["H315"]
    h, _ = map_ghs_to_h_p(["Flam. Liq. 2"])
    assert h == ["H225"]


def test_acute_toxicity_additivity_uses_real_ate_units():
    a = _assess(
        _component("Toxic", "1", 5.0, ["Acute Tox. 1"], ["H300"]),
        _component("Water", "7732-18-5", 95.0),
    )
    info = a.acute_toxicity["oral"]
    assert abs(info["ate"] - 100.0) < 1e-6
    assert info["unit"] == "mg/kg"
    assert info["classification"] == "Acute Tox. 3"
    assert a.label.h_codes == ["H301"]


def test_h_code_fallback_does_not_invent_routes():
    a = _assess(_component(classifications=[], h_codes=["H302"]))
    acute = [h for h in a.hazards if h.hazard_key == "acute"]
    assert len(acute) == 1
    assert acute[0].route == "oral"
    assert all(x.route != "dermal" for x in acute)


def test_missing_concentration_is_not_equal_weighted():
    a = assess_mixture([{"chinese_name": "X", "cas_number": "1", "concentration": ""}], [])
    assert a.input_valid is False
    assert a.hazards == []
    assert any("缺少质量百分比" in w for w in a.warnings)


def test_cmr_threshold_and_h_case_suffix():
    a = _assess(_component("X", "1", 0.01, ["Carc. 1"], ["H350"]))
    assert not [h for h in a.hazards if h.hazard_key == "carc"]

    a = _assess(_component("X", "1", 0.1, ["Carc. 1"], ["H350"]))
    assert a.label.h_codes == ["H350"]

    a = _assess(_component("X", "1", 100, ["Repr. 1A"], ["H360Fd"]))
    assert a.label.h_codes == ["H360Fd"]


def test_stot_se3_20_percent_threshold():
    a = _assess(
        _component("X", "1", 19.0, ["STOT SE 3"], ["H335"]),
        _component("Water", "7732-18-5", 81.0),
    )
    assert not [h for h in a.hazards if h.hazard_key == "stot_se"]

    a = _assess(
        _component("X", "1", 20.0, ["STOT SE 3"], ["H335"]),
        _component("Water", "7732-18-5", 80.0),
    )
    assert [h for h in a.hazards if h.hazard_key == "stot_se"]


def test_aquatic_acute_and_chronic_are_separate():
    a = _assess(_component("X", "1", 30.0, ["Aquatic Acute 1"], ["H400"]))
    assert [h.hazard_key for h in a.hazards] == ["aquatic_acute"]
    assert a.label.h_codes == ["H400"]

    a = _assess(_component("X", "1", 30.0, ["Aquatic Chronic 1"], ["H410"]))
    assert [h.hazard_key for h in a.hazards] == ["aquatic_chronic"]
    assert a.label.h_codes == ["H410"]


def test_environmental_only_has_no_signal_word():
    a = _assess(_component("X", "1", 30.0, ["Aquatic Acute 1"], ["H400"]))
    assert a.label.signal_word == ""
    assert a.label.pictograms == ["GHS09"]


def test_transport_uses_severity_and_environmental_un():
    from src.transport_service import build_transport_info
    a = _assess(
        _component("X", "1", 100.0, ["Skin Corr. 1"], ["H314"]),
    )
    t = build_transport_info(a, a.components, [], {"flash_point_c": 40, "boiling_point_c": 100})
    assert t["运输危险类别"].startswith("8")
    assert t["包装类别"] in ("I", "II", "III")

    a = _assess(_component("X", "1", 30.0, ["Aquatic Chronic 1"], ["H410"]))
    t = build_transport_info(a, [], [], {})
    assert t["UN编号"] == "UN 3082"
    assert t["运输危险类别"] == "9"


def test_auto_fill_does_not_fall_back_to_component_union():
    from src.msds_section_generators import generate_full_msds_from_ingredients
    ingredients = [
        {"chinese_name": "A", "cas_number": "1", "concentration": "1"},
        {"chinese_name": "Water", "cas_number": "7732-18-5", "concentration": "99"},
    ]
    per = [
        {"raw": {"ghs_classification_list": ["Acute Tox. 4"], "h_codes": ["H302"]}},
        {"raw": {}},
    ]
    a = assess_mixture(ingredients, per)
    legacy = assessment_to_legacy(a)
    retrieval = {"ingredients": ingredients, "per_ingredient_data": per, "assessment": a,
                 **{k: v for k, v in legacy.items() if k != "assessment"}}
    out = generate_full_msds_from_ingredients(ingredients, retrieval, {})
    # 1% H302 的混合物低于急性毒性分类阈值，不能回退到成分并集 H302。
    assert "H302" not in out[2]["危险性说明"]
    assert out[2]["信号词"] == "无"


def test_section12_does_not_inject_mock_eco_data():
    from src.generators.section12 import generate_section12_text
    ing = [{"chinese_name": "正磷酸", "english_name": "Phosphoric acid", "cas_number": "7664-38-2", "concentration": "100"}]
    out = generate_section12_text(ing, {"per_ingredient_data": [{"raw": {}}], "eco_detail": {}})
    assert "3.25" not in out["生态毒性"]


def test_ghs_text_renderer_prefers_gb_chinese():
    from src.ghs_text_renderer import get_default_renderer
    r = get_default_renderer()
    assert "GB" in (r.zh_source or "")
    assert r.render_statement(["H301"], "ZH")[0].startswith("吞咽会中毒")
    assert r.render_statement(["H314"], "ZH")[0].startswith("造成严重皮肤灼伤")
    p = r.render_statement(["P305+P351+P338"], "ZH")[0]
    assert p.startswith("如进入眼睛")
    p2 = r.render_statement(["P403+P233"], "ZH")[0]
    assert "通风良好" in p2 and "保持容器密闭" in p2
    assert r.render_statement(["H360Fd"], "ZH")[0].startswith("可能损害生育力")


def test_oel_rows_distinguish_gbz_and_eh40():
    from src.oel_service import build_oel_rows
    ingredients = [{"chinese_name": "乙醇", "cas_number": "64-17-5", "concentration": "100"}]
    rows = build_oel_rows(ingredients, [{
        "gbz_rows": [],
        "eh40_rows": [{
            "组分名称": "乙醇", "CAS No.": "64-17-5", "标准来源": "EH40 (UK)",
            "类型": "TWA", "限值": "1000 ppm", "临界效应": "", "备注": "",
        }],
    }], use_pubchem=False)
    assert rows and rows[0]["标准来源"] == "EH40 (UK)"
    assert "GB EH40" not in rows[0]["标准来源"]


def test_oel_database_name_fallback_and_fields():
    from src.oel_gbz_database import OelGbzDatabase
    from src.oel_eh40_database import OelEh40Database
    rows = OelGbzDatabase().get_oel_rows_by_cas("", "氨")
    assert rows
    assert rows[0]["标准来源"] == "GBZ 2.1-2019"
    assert rows[0]["临界效应"]
    eh = OelEh40Database().get_oel_rows_by_cas("", "氨")
    if eh:
        assert eh[0]["标准来源"] == "EH40 (UK)"


def test_transport_no_data_is_not_false_negative():
    from src.transport_service import build_transport_info
    a = _assess(_component("Inert", "1", 100.0))
    # 没有分类、没有闪点/毒性/生态数据，不能直接断言"不受管制"。
    t = build_transport_info(a, [], [], {})
    assert t["状态"] in ("provisional", "not_determinable", "requires_input")
    assert "不受管制" not in t["运输名称"]


def test_gb12268_full_transport_table_has_variants():
    from src.transport_database import get_entries, get_entry
    rows_1133 = get_entries("1133")
    assert [r["pg"] for r in rows_1133] == ["I", "II", "III"]
    assert get_entry("0190")["class"] == "1"
    assert get_entry("0018")["sub_risk"] == "6.1, 8"
    assert get_entry("1170", pg="III")["pg"] == "III"


def test_transport_uses_gb12268_entry_for_explicit_un():
    from src.transport_service import build_transport_info
    a = _assess(_component("Solvent", "1", 100.0, ["Flam. Liq. 2"], ["H225"]))
    t = build_transport_info(
        a, [], [], {"flash_point_c": 10, "boiling_point_c": 50},
        preferred_un="1993",
    )
    assert t["UN编号"] == "UN 1993"
    assert "易燃液体" in t["运输名称"]
    assert t["GB12268来源"].startswith("GB 12268-2025 UN 1993")
    assert t["状态"] == "confirmed"


def test_transport_class3_pg_and_3_8_precedence():
    from src.transport_service import build_transport_info
    a = _assess(_component("Solvent", "1", 100.0, ["Flam. Liq. 2"], ["H225"]))
    t = build_transport_info(a, [], [], {"flash_point_c": 10, "boiling_point_c": 50})
    assert t["UN编号"] == "UN 1993"
    assert t["包装类别"] == "II"

    a = _assess(_component("Corrosive", "1", 100.0, ["Skin Corr. 1"], ["H314"]))
    t = build_transport_info(a, [], [], {"flash_point_c": 40, "boiling_point_c": 100})
    # 闪点 40℃ 是 Class 3 PG III，腐蚀类别 8 PG II 更严重。
    assert t["运输危险类别"].startswith("8")
    assert t["包装类别"] == "II"


def test_physical_hazards_use_mixture_test_data_and_not_component_union():
    a = _assess(_component(h_codes=["H271"]))
    assert not any(h.hazard_key == "oxid" for h in a.hazards)
    assert any("物理危害" in u and "缺少混合物试验" in u for u in a.unresolved)

    a = _assess(_component(), props={"oxidizing_liquid_category": 1})
    assert any(h.hazard_key == "oxid" and h.category == "1" for h in a.hazards)
    assert a.label.pictograms == ["GHS03"]

    a = _assess(_component(), props={"flash_point_c": 10})
    assert not any(h.hazard_key == "flam_liq" for h in a.hazards)
    assert any("无法区分 Flam. Liq. 1/2" in w for w in a.warnings)


def test_gas_lc50_ppmv_is_used_and_mg_l_is_not_silently_mixed():
    a = assess_mixture(
        [{"chinese_name": "G", "concentration": "100", "physical_state": "gas"}],
        [{"raw": {"lc50_inhalation": "500 ppmV"}}],
    )
    assert any(h.hazard_key == "acute" and h.category == "2" for h in a.hazards)
    assert a.acute_toxicity["inhalation"]["gas"]["unit"] == "ppmV"

    a = assess_mixture(
        [{"chinese_name": "G", "concentration": "100", "physical_state": "gas"}],
        [{"raw": {"lc50_inhalation": "10 mg/L"}}],
    )
    assert not any(h.hazard_key == "acute" for h in a.hazards)
    assert any("不是 ppmV" in w for w in a.warnings)


def test_class3_missing_boiling_point_is_provisional():
    from src.transport_service import build_transport_info
    a = _assess(_component(), props={"flash_point_c": 10})
    info = build_transport_info(
        a,
        [{"chinese_name": "X", "concentration": "100"}],
        [{"raw": {}}],
        mixture_properties={"flash_point_c": 10},
    )
    assert info.get("包装类别") == "II"
    assert info.get("状态") == "provisional"


def test_class61_uses_most_severe_inhalation_form():
    from src.transport_service import _class61
    ingredients = [
        {"chinese_name": "G", "concentration": "50", "physical_state": "gas"},
        {"chinese_name": "V", "concentration": "50", "physical_state": "liquid"},
    ]
    per = [
        {"raw": {"lc50_inhalation": "5000 ppmV"}},
        {"raw": {"lc50_inhalation": "0.1 mg/L"}},
    ]
    a = assess_mixture(ingredients, per)
    pg, routes = _class61(a)
    assert pg == "I"
    assert routes == ["inhalation"]


def test_ecotox_endpoints_are_parsed_and_can_derive_category():
    a = assess_mixture(
        [{"chinese_name": "E", "concentration": "100"}],
        [{"raw": {"ec50_acute": "0.5 mg/L", "noec": "0.2 mg/L", "log_kow": "3.2"}}],
    )
    assert a.ecotoxicity["components"][0]["acute_endpoint_mg_l"] == pytest.approx(0.5)
    assert a.ecotoxicity["components"][0]["chronic_endpoint_mg_l"] == pytest.approx(0.2)
    assert any(h.hazard_key == "aquatic_acute" and h.category == "1" for h in a.hazards)
    assert any(h.hazard_key == "aquatic_chronic" and h.category == "2" for h in a.hazards)


def test_review_report_blocks_invalid_input_and_ack_is_fingerprint_bound():
    from src.assessment_review import build_review_report, make_review_ack, review_ack_matches
    a = _assess(_component(pct=50), props={"oxidizing_liquid_category": 1})
    report = build_review_report(a)
    assert report.review_required
    assert report.warnings
    ack = make_review_ack(report, user="tester", note="ok")
    assert review_ack_matches(report, ack)
    a2 = _assess(_component(), props={"oxidizing_liquid_category": 2})
    report2 = build_review_report(a2)
    assert not review_ack_matches(report2, ack)


def test_gb6944_precedence_matrix_drives_transport_pairs():
    from src.gb6944_precedence import resolve_precedence
    assert resolve_precedence("3", "I", "8", "I", state="liquid") == "3"
    assert resolve_precedence("3", "II", "8", "I", state="liquid") == "8"
    assert resolve_precedence("3", "III", "8", "II", state="liquid") == "8"
    assert resolve_precedence("6.1", "II", "8", "II", route="inhalation", state="liquid") == "6.1"
    assert resolve_precedence("6.1", "II", "8", "II", route="dermal", state="liquid") == "8"
    assert resolve_precedence("3", "III", "6.1", "I", route="dermal") == "6.1"


def test_oel_all_local_sources_are_listed_without_mixture_weighting():
    from src.oel_service import build_oel_rows
    rows = build_oel_rows(
        [{"chinese_name": "氨", "cas_number": "7664-41-7"}],
        [{
            "gbz_rows": [{"标准来源": "GBZ 2.1-2019", "类型": "PC-TWA", "限值": "20 mg/m³"}],
            "eh40_rows": [{"标准来源": "EH40 (UK)", "类型": "TWA", "限值": "18 mg/m³"}],
        }],
        use_pubchem=False,
    )
    sources = {r["标准来源"] for r in rows}
    assert {"GBZ 2.1-2019", "EH40 (UK)"} <= sources
    assert "OSHA PEL" in sources  # 公开跨标准补充数据
    regions = {r["区域"] for r in rows}
    assert {"中国", "英国", "美国"} <= regions
    uk = build_oel_rows(
        [{"chinese_name": "氨", "cas_number": "7664-41-7"}],
        [{
            "gbz_rows": [{"标准来源": "GBZ 2.1-2019", "类型": "PC-TWA", "限值": "20 mg/m³"}],
            "eh40_rows": [{"标准来源": "EH40 (UK)", "类型": "TWA", "限值": "18 mg/m³"}],
        }],
        use_pubchem=False, region="英国",
    )
    assert uk and all(r["区域"] == "英国" for r in uk)


def test_transport_variants_same_pg_use_name_or_state_and_mode_status():
    from src.transport_database import select_entry
    rec, rows, ambiguous = select_entry(
        "2031", "II", name="硝酸，发红烟的除外，含硝酸低于65%",
    )
    assert rec and "低于65%" in rec["name_cn"] and not ambiguous
    rec, rows, ambiguous = select_entry("2215", "III", state="liquid")
    assert rec and "熔融" in rec["name_cn"] and not ambiguous
    rec, rows, ambiguous = select_entry("2215", "III", state="solid")
    assert rec and "熔融" not in rec["name_cn"] and not ambiguous
    rec, rows, ambiguous = select_entry("2031", "II", name="硝酸")
    assert rec is None and ambiguous

    from src.transport_service import build_transport_info
    a = _assess(_component("Ethanol", "64-17-5", 100.0, ["Flam. Liq. 2"], ["H225"]))
    road = build_transport_info(
        a, [], [], {"flash_point_c": 10, "boiling_point_c": 50},
        preferred_un="1993", mode="road",
    )
    assert road["运输方式"] == "道路"
    assert road["规则完整性"] == "GB 12268/GB 6944 全量；JT/T 617.3-2018 已清洗"
    assert road["状态"] == "confirmed"


def test_mixture_measured_acute_and_ecotox_override_additivity():
    a = _assess(
        _component(classifications=["Acute Tox. 4"], h_codes=["H302"]),
        props={
            "mixture_ld50_oral": "4 mg/kg",
            "mixture_ec50_acute": "0.5 mg/L",
            "mixture_noec_chronic": "0.5 mg/L",
            "source": "混合物试验报告",
            "report_id": "R-001",
        },
    )
    oral = a.hazard_results("acute")
    assert oral and oral[0].category == "1"
    assert oral[0].confidence == "observed"
    assert "混合物实测" in oral[0].basis[0]
    assert a.acute_toxicity["oral"]["mixture_test"] is True
    assert any(h.hazard_key == "aquatic_acute" and h.category == "1" for h in a.hazards)
    assert any(h.hazard_key == "aquatic_chronic" and h.category == "2" for h in a.hazards)


def test_mixture_skin_eye_test_data_overrides_component_additivity():
    a = _assess(
        _component(classifications=["Skin Corr. 1B"], h_codes=["H314"]),
        props={"mixture_skin_corr_category": "1A", "source": "试验报告"},
    )
    corr = [h for h in a.hazards if h.hazard_key == "skin_corr"]
    assert corr and corr[0].category == "1A" and corr[0].confidence == "observed"
    assert any(h.hazard_key == "eye_dam" and h.category == "1" for h in a.hazards)
    assert any("混合物实测" in b for h in corr for b in h.basis)


def test_physical_transport_candidates_cover_class_2_4_5_with_provisional_status():
    from src.transport_service import build_transport_info
    a = _assess(_component("X", "1-1-1", 100.0, [], []))
    t = build_transport_info(a, [], [], {"flammable_solid_category": "1"}, mode="road")
    assert t["UN编号"] == "UN 1325" and t["运输危险类别"] == "4.1"
    assert t["状态"] == "provisional"
    t = build_transport_info(
        a, [], [], {"oxidizing_category": "2", "oxidizing_form": "液体"}, mode="road",
    )
    assert t["UN编号"] == "UN 3139" and t["运输危险类别"] == "5.1"
    t = build_transport_info(a, [], [], {"aerosol_category": "1"}, mode="air")
    assert t["UN编号"] == "UN 1950" and t["运输危险类别"] == "2"
    t = build_transport_info(a, [], [], {"explosive_division": "1.1"}, mode="road")
    assert t["状态"] == "requires_input"
    assert "候选" in " ".join(t["假设"])


def test_mixture_stot_cmr_sensitization_and_aspiration_override():
    a = _assess(_component("X", "1-1-1", 100.0, ["Carc. 1A"], ["H350"]),
                props={
                    "mixture_stot_se_category": "1",
                    "mixture_stot_re_category": "2",
                    "mixture_skin_sens_category": "1A",
                    "mixture_resp_sens_category": "1B",
                    "mixture_carc_category": "2",
                    "mixture_muta_category": "1A",
                    "mixture_repr_category": "2",
                    "mixture_aspiration_category": "1",
                })
    by_key = {h.hazard_key: h for h in a.hazards}
    assert by_key["stot_se"].category == "1" and by_key["stot_se"].confidence == "observed"
    assert by_key["stot_re"].category == "2"
    assert by_key["skin_sens"].category == "1A"
    assert by_key["resp_sens"].category == "1B"
    assert by_key["carc"].category == "2"
    assert by_key["muta"].category == "1A"
    assert by_key["repr"].category == "2"
    assert by_key["asp"].category == "1"
