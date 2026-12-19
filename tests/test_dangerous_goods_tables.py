# -*- coding: utf-8 -*-
"""UN DGL / ADR Table A 原始 PDF 重建结果校验。"""

import json
from pathlib import Path


def test_un_dgl_source_columns_are_clean():
    data = json.loads(Path("chemical_database/un_dgl_source.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) > 2000
    row = next(r for r in rows if r["un"] == "0004")
    assert row["class_div"] == "1.1D"
    assert "1.1D" not in row["name_desc"]
    assert row["packing_inst"].startswith("P112")


def test_adr_table_a_columns_are_clean():
    data = json.loads(Path("chemical_database/adr_table_a_2025.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) > 2500
    row = next(r for r in rows if r["un"] == "0004")
    assert row["class"] == "1"
    assert row["class_code"] == "1.1D"
    assert row["limited_qty"] == "0"
    assert row["excepted_qty"] == "E0"
    assert "AMMONIUM PICRATE" in row["name_desc"]
    assert row["transport_category"] == "1 (B1000C)"


def test_rebuilt_tables_are_in_quality_and_manifest():
    from src.data_quality import validate_adr_table, validate_un_dgl_source
    from src.dataset_registry import load_manifest
    assert validate_un_dgl_source()["ok"]
    assert validate_adr_table()["ok"]
    datasets = load_manifest().get("datasets") or {}
    assert "un_dgl_source" in datasets and "adr_table_a_2025" in datasets


def test_adr_trilingual_has_es_en_zh_names():
    data = json.loads(Path("chemical_database/adr_table_a_2025_trilingual.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert len(rows) == 2939
    row = next(r for r in rows if r["un"] == "0004")
    assert row["name_es"].startswith("PICRATO AMÓNICO")
    assert row["name_en"].startswith("AMMONIUM PICRATE")
    assert row["name_zh"].startswith("苦味酸铵")
    assert row["class_code"] == "1.1D"
    assert all(r["name_zh"] and r["name_en"] for r in rows)


def test_adr_mode_lookup_has_chinese_name_and_transport_category():
    from src.transport_modal_data import load_mode_table, lookup_mode_record
    table = load_mode_table("adr")
    assert table["status"] == "complete"
    assert len(table["rows"]) == 2939
    row = lookup_mode_record("adr", "1090", pg="II")
    assert row and row["transport_category"].startswith("2 ")
    assert row["packing_instruction"].startswith("P")
    assert row["name_cn"]


def test_adr_service_strict_lookup_and_ambiguity():
    from src.adr_service import lookup_adr
    matched = lookup_adr("1090", pg="II", class_value="3", name="ACETONE")
    assert matched["status"] == "matched"
    assert matched["row"]["transport_category"].startswith("2 ")
    ambiguous = lookup_adr("1993", pg="II", class_value="3", name="FLAMMABLE LIQUID, N.O.S.")
    assert ambiguous["status"] == "ambiguous"
    assert ambiguous["row"] is None and len(ambiguous["candidates"]) >= 2
    wrong_pg = lookup_adr("1090", pg="I", class_value="3", name="ACETONE")
    assert wrong_pg["status"] == "not_found"
    class_one = lookup_adr("0004", class_value="1.1D", name="AMMONIUM PICRATE")
    assert class_one["status"] == "matched"
    assert class_one["row"]["classification_code"] == "1.1D"


def test_section14_has_adr_info():
    from src.msds_section_generators import generate_section14
    out = generate_section14([], {"ADR信息": "ADR 2025（欧洲道路）：\n运输类别：2 (D/E)"})
    assert "ADR 2025" in out["ADR信息"]
    assert "2 (D/E)" in out["ADR信息"]


def test_transport_info_adr_matches_unique_entry():
    from src.classification import assess_mixture
    from src.transport_service import build_transport_info
    assessment = assess_mixture(
        [{"chinese_name": "丙酮", "cas_number": "67-64-1", "concentration": "100"}],
        [{"raw": {"h_codes": ["H225"]}}],
    )
    info = build_transport_info(
        assessment, [], [], {"flash_point_c": -20, "boiling_point_c": 56},
        preferred_un="1090", mode="adr",
    )
    assert info["ADR查询状态"] == "matched"
    assert "ADR 2025" in info["ADR信息"]
    assert "2 (D/E)" in info["ADR信息"]
    assert "P001" in info["ADR信息"]


def test_adr_2025_part2_parse_has_precedence_and_class_criteria():
    from src.adr_part2 import paragraph, class_paragraphs, precedence_items, summary_text
    p = paragraph("2.1.3.5.3")
    assert p and "order of precedence" in p["text"]
    items = precedence_items()
    assert len(items) == 9
    assert items[0]["letter"] == "a" and "Class 7" in items[0]["text"]
    assert items[-1]["letter"] == "i" and "Class 6.2" in items[-1]["text"]
    assert class_paragraphs("6.1")
    assert class_paragraphs("4.1")
    assert "段" not in summary_text() or "2" in summary_text()
    data = json.loads(Path("chemical_database/adr_2025_part2.json").read_text(encoding="utf-8"))
    assert data["class_criteria"]["6.1"]["start_page"] == 206
    assert any(t["page"] == 127 and t["row_count"] >= 10 for t in data["tables"])


def test_adr_precedence_matrix_and_2353_order():
    from src.adr_precedence import resolve_candidates, order_candidates, precedence_order
    assert len(precedence_order()) == 9
    assert resolve_candidates(("3", "II"), ("8", "I"), "liquid") == ("8", "I")
    assert resolve_candidates(("3", "I"), ("4.1", "II"), "solid") == ("4.1", "II")
    assert resolve_candidates(("3", "I"), ("4.1", "II"), "liquid") == ("3", "I")
    assert resolve_candidates(("6.1", "II"), ("8", "I"), "liquid") == ("8", "I")
    assert order_candidates([("3", "II"), ("8", "I")], "liquid") == [("8", "I"), ("3", "II")]


def test_adr_class_criteria_thresholds():
    from src.adr_criteria import class3_pg, class61_pg, class8_pg, thresholds
    assert class3_pg(10, 50) == "II"
    assert class3_pg(30, 100) == "III"
    assert class61_pg(oral=5, dermal=50, dust_mist=0.2) == "I"
    assert class8_pg(2) == "I" and class8_pg(60) == "II" and class8_pg(240) == "III"
    assert len(thresholds("6.1")) >= 10
    assert len(thresholds("1")) >= 1
    from src.adr_criteria import mixture_ate, vapor_pg
    assert abs(mixture_ate([{"concentration": 50, "ate": 10}, {"concentration": 50, "ate": 10}], "oral") - 10) < 1e-6
    assert vapor_pg(500, 6000) == "I"
    assert vapor_pg(2500, 3000) == "II"


def test_adr_category_a_pathogen_list():
    from src.adr_infectious import category_for_pathogen, pathogens_for
    rows = pathogens_for()
    assert len(rows) >= 60
    assert any("Bacillus anthracis" in r["pathogen"] for r in rows)
    hit = category_for_pathogen("Ebola virus", "human")
    assert hit["status"] == "matched" and hit["row"]["un"] == "UN No. 2814"
    assert any(r["host"] == "animal" for r in rows)


def test_adr_classified_tables_and_mixture_calculators():
    from src.adr_criteria import class8_mixture_pg, aquatic_mixture_category
    assert class8_mixture_pg([{"pg": "I", "concentration": 5}]) == "I"
    assert class8_mixture_pg([
        {"pg": "I", "concentration": 3, "scl": {"I": 30, "II": 5, "III": 5}},
        {"pg": "I", "concentration": 2, "scl": {"I": 20, "II": 10, "III": 5}},
        {"pg": "III", "concentration": 10, "scl": {"III": 5}},
    ]) == "III"
    assert aquatic_mixture_category(25, 0, 0) == "Acute 1"
    assert aquatic_mixture_category(0, 25, 0) == "Chronic 1"
    assert aquatic_mixture_category(0, 0, 25) == "Chronic 2"
    from src.adr_organic_peroxides import lookup_organic_peroxide, type_for_un
    rows = lookup_organic_peroxide("ACETYL ACETONE PEROXIDE")
    assert rows and any(r["un"] == "3105" for r in rows)
    assert type_for_un("3112") == "B"
    from src.adr_class1 import lookup_code, lookup_un
    assert lookup_code("1.1C")["status"] == "matched"
    assert lookup_un("0474")["status"] == "matched"
    from src.adr_radioactive import transport_index, package_category, a1_a2
    assert transport_index(0.0123) == 1.3
    assert package_category(0.004, 0) == "I-WHITE"
    assert a1_a2("beta_gamma_only")["A2_TBq"] == 0.02


def test_adr_radionuclide_aquatic_and_peroxide_selector():
    from src.adr_radioactive import lookup_radionuclide
    rows = lookup_radionuclide("Co-60")
    assert rows and rows[0]["a2_tbq"] == 0.4
    from src.adr_aquatic import m_factor_acute, m_factor_chronic
    assert m_factor_acute(0.05) == 10
    assert m_factor_chronic(0.005, True) == 1
    assert m_factor_chronic(0.005, False) == 10
    from src.adr_organic_peroxides import select_organic_peroxide
    hit = select_organic_peroxide("ACETYL ACETONE PEROXIDE", 42)
    assert hit["status"] == "matched" and hit["rows"][0]["un"] == "3105"
    assert select_organic_peroxide("ACETYL ACETONE PEROXIDE", 35)["status"] == "ambiguous"
    from src.adr_criteria import class8_bridging
    assert class8_bridging("dilution", "I", diluent_not_class8=True,
                           diluent_not_affect_pg=True)["pg"] == "I"
    assert class8_bridging("dilution", "I")["status"] == "not_determinable"
    from src.adr_aquatic import mixture_from_ingredients
    mix = mixture_from_ingredients([
        {"acute_category": "Acute 1", "lc50": 0.05, "concentration": 5},
        {"chronic_category": "Chronic 1", "noec": 0.005, "rapidly_degradable": True,
         "concentration": 10},
    ])
    assert mix["acute1_sum"] == 50 and mix["category"] == "Acute 1"
    from src.adr_class9 import classify_misc_group, lookup_un
    assert classify_misc_group("lithium ion batteries") == "M4"
    assert lookup_un("3082")


def test_adr_class1_test_series_workflow():
    from src.adr_class1 import classify_from_tests
    assert classify_from_tests({"series1_explosive": False})["status"] == "not_class1"
    r = classify_from_tests({
        "series1_explosive": True, "series2_sensitive": True,
        "series3_thermally_stable": True, "series4_too_dangerous": False,
        "series6_division": "1.4", "compatibility_group": "S",
    })
    assert r["status"] == "matched" and r["division"] == "1.4S"
    assert classify_from_tests({"series5_division_1_5": True})["division"] == "1.5"
    assert classify_from_tests({"series7_division_1_6": True})["division"] == "1.6"


def test_un_manual_class1_manual_data():
    from src.un_manual_class1 import paragraph, test_types, test_type, criteria_for, figures
    assert len(test_types()) >= 50
    assert test_type("1(a)")["name"] == "UN gap test"
    assert test_type("1(c)(ii)")["name"] == "Internal ignition test"
    assert criteria_for("1(a)")
    assert paragraph("11.1.1") and "three types of test" in paragraph("11.1.1")["text"]
    assert any(f["figure"] == "10.2" for f in figures())
    from src.adr_aquatic import classify_tested_mixture, additivity_acute, aquatic_bridging
    assert classify_tested_mixture(lc50=0.5)["category"] == "Acute 1"
    assert classify_tested_mixture(noec=0.05, rapidly_degradable=False)["chronic"] == "Chronic 1"
    assert classify_tested_mixture(noec=0.05, rapidly_degradable=True)["chronic"] == "Chronic 2"
    assert abs(additivity_acute([{"concentration": 50, "lc50": 1}, {"concentration": 50, "lc50": 1}]) - 1) < 1e-6
    assert aquatic_bridging("dilution", "Acute 1", diluent_equivalent_or_less_hazardous=True,
                            diluent_not_affect_hazard=True)["status"] == "supported"
    assert len(test_types("8")) >= 5


def test_adr_class8_flow_class7_package_class9_table_a():
    from src.adr_class8 import nodes, edges
    assert len(nodes()) == 9 and len(edges()) == 9
    assert any(e["from"] == "d1" and e["to"] == "d2" and e["label"] == "Yes" for e in edges())
    from src.adr_radioactive import package_paragraphs, package_data
    assert len(package_paragraphs("2.2.7.2.4")) == 7
    assert "2.2.7.2.6" in package_data()["missing_sections"]
    from src.adr_class9 import table_a_rows, lookup_table_a
    rows = table_a_rows()
    assert len(rows) == 51
    assert any(r["classification_code"] == "M4" for r in rows)
    assert lookup_table_a("1841")


def test_class9_full_algorithm_helpers():
    from src.adr_aquatic import (
        m_factor_acute, m_factor_chronic, classify_tested_mixture,
        additivity_chronic, more_conservative_category, aquatic_bridging,
    )
    assert m_factor_acute(0.000001) == 1000000
    assert m_factor_chronic(0.0000005, False) == 100000
    assert m_factor_chronic(0.05, True) == 1
    assert m_factor_chronic(0.2, False) == 1
    assert classify_tested_mixture(acute_endpoints={"fish": 0.5, "crustacea": 2})["category"] == "Acute 1"
    assert classify_tested_mixture(noec=0.05, rapidly_degradable=False)["chronic"] == "Chronic 1"
    assert classify_tested_mixture(noec=0.05, rapidly_degradable=True)["chronic"] == "Chronic 2"
    assert abs(additivity_chronic([
        {"concentration": 50, "noec": 1, "rapidly_degradable": True},
        {"concentration": 50, "noec": 1, "rapidly_degradable": True},
    ]) - 1) < 1e-6
    assert more_conservative_category("Chronic 2", "Acute 1", "Chronic 1") == "Acute 1"
    assert aquatic_bridging("similar", "Acute 1", same_ingredients=True,
                            same_category=True, b_concentration_same=True,
                            a_c_equivalent_hazard=True)["status"] == "supported"
    from src.adr_class9 import recommend_group, pg_for
    assert recommend_group("lithium ion batteries")["group"] == "M4"
    assert pg_for("1841") == "III"
    assert pg_for(group="M11") == ""
    from src.adr_class9 import find_entries, validate_entry
    assert find_entries(un="2212")[0]["classification_code"] == "M1"
    assert find_entries(name="ZINC HYDROSULPHITE")[0]["un"] == "1931"
    assert validate_entry(un="2212", proposed_pg="II")["status"] == "matched"
    assert validate_entry(un="2212", proposed_pg="I")["status"] == "pg_conflict"
    assert recommend_group(description="ASBESTOS, AMPHIBOLE")["group"] == "M1"
    r = recommend_group(description="GENETICALLY MODIFIED MICROORGANISMS")
    assert r["group"] == "M8" and r["status"] == "ambiguous"


def test_class9_section_1_7_1_11_1_12_1_14():
    from src.adr_class9 import recommend_battery, recommend_gmo, section_1_12_status
    assert recommend_battery("lithium_ion", "standalone")["un"] == "3480"
    assert recommend_battery("lithium_metal", "packed_with_equipment")["un"] == "3091"
    assert recommend_battery("sodium_ion", "contained_in_equipment")["un"] == "3552"
    assert recommend_battery("lithium_ion", "standalone", False)["status"] == "not_accepted"
    assert recommend_gmo()["un"] == "3245"
    assert section_1_12_status()["status"] == "deleted"
