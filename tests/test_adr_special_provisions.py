# -*- coding: utf-8 -*-
"""ADR 2025 Chapter 3.3 特殊规定解析/接入测试。"""

from src.adr_special_provisions import (
    classify_text, evaluate_special_provisions, for_row, lookup,
)


def test_lookup_and_alias():
    item = lookup("16")
    assert item and item["page"] == 609 and "competent authorities" in item["text"]
    alias = lookup("640C")
    assert alias and alias["requested_id"] == "640C" and alias["base_id"] == "640"
    assert for_row({"special_provisions": "16 640C"})[1]["base_id"] == "640"


def test_classification_and_conservative_flags():
    assert classify_text("(Reserved)") == "deleted_or_reserved"
    assert classify_text("The carriage of chemically unstable mixtures is prohibited.") == "prohibited"
    assert classify_text("These substances are not subject to the requirements of ADR when in concentrations of not more than 50 mg/kg.") == "not_subject"
    hard = evaluate_special_provisions("113")
    assert hard["hard_prohibited"] == ["113"]
    conditional = evaluate_special_provisions("305")
    assert conditional["not_subject"] == []
    assert conditional["conditional"] == ["305"]
    assert evaluate_special_provisions("16 640C")["missing"] == []
    assert evaluate_special_provisions("9999")["missing"] == ["9999"]


def test_adr_block_shows_special_provision_text():
    from src.adr_service import format_adr_block
    text = format_adr_block({"un": "0004", "special_provisions": "16 274"})
    assert "特殊规定（编号）" in text
    assert "特殊规定原文" in text
    assert "16:" in text


def test_conditional_clause_evaluation_numeric_and_explicit():
    auto = evaluate_special_provisions("38", {"composition": {"calcium carbide": 0.05}})
    assert auto["applicable"] == ["38"]
    assert auto["items"][0]["evaluation"]["status"] == "applicable"
    assert auto["items"][0]["condition_source"] == "auto_numeric_condition"
    over = evaluate_special_provisions("38", {"composition": {"calcium carbide": 0.2}})
    assert over["not_applicable"] == ["38"]
    assert evaluate_special_provisions("39", {"composition": {"silicon": 95}})["applicable"] == ["39"]
    assert evaluate_special_provisions("48", {"composition": {"hydrocyanic acid": 25}})["items"][0]["evaluation"]["effect"] == "prohibited"
    assert evaluate_special_provisions("60", {"concentration_percent": 80})["applicable"] == ["60"]
    assert evaluate_special_provisions("305", {"concentration_mg_kg": 20})["applicable"] == ["305"]
    explicit = evaluate_special_provisions("48", {"conditions": {"48": True}})
    assert explicit["items"][0]["condition_source"] == "explicit_condition"
    missing = evaluate_special_provisions("48")
    assert missing["unresolved_conditions"] == ["48"]
    assert missing["items"][0]["evaluation"]["status"] == "not_determinable"


def test_more_conditional_patterns_are_conservative():
    assert evaluate_special_provisions("145", {"receptacle_capacity_l": 250})["applicable"] == ["145"]
    assert evaluate_special_provisions("145", {"receptacle_capacity_l": 251})["not_applicable"] == ["145"]
    assert evaluate_special_provisions("190", {"capacity_ml": 50, "only_non_toxic_constituents": True})["applicable"] == ["190"]
    assert evaluate_special_provisions("190", {"capacity_ml": 60, "only_non_toxic_constituents": True})["not_applicable"] == ["190"]
    assert evaluate_special_provisions("37", {"coated": True})["applicable"] == ["37"]
    assert evaluate_special_provisions("37", {"coated": False})["not_applicable"] == ["37"]
