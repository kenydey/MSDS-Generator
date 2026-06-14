# -*- coding: utf-8 -*-
"""msds_auto_generator 单元测试（mock 检索）"""

from unittest.mock import patch

from src.msds_auto_generator import process_ingredients_table


@patch("src.msds_auto_generator.orchestrate_data_retrieval")
def test_process_water_hazard_non_hazardous(mock_retrieve):
    mock_retrieve.return_value = {
        "ghs_classification_list": ["STOT SE 3 (100%)"],
        "h_codes": ["H315", "H319", "H335"],
    }
    ingredients = [{
        "cas": "7732-18-5",
        "name_cn": "水",
        "name": "Water",
        "mass_percent": 60.0,
    }]
    result = process_ingredients_table(ingredients)
    assert result["hazard_by_index"][0] == "非危化学品"


@patch("src.msds_auto_generator.orchestrate_data_retrieval")
def test_process_naoh_hazardous(mock_retrieve):
    mock_retrieve.return_value = {"h_codes": ["H314"]}
    ingredients = [{
        "cas": "1310-73-2",
        "name_cn": "氢氧化钠",
        "mass_percent": 10.0,
    }]
    result = process_ingredients_table(ingredients)
    assert result["hazard_by_index"][0] == "危险化学品"
