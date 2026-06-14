# -*- coding: utf-8 -*-
"""section3_builder 单元测试"""

from src.section3_builder import build_section3_rows, hazardous_from_ingredient_list


def test_water_not_in_hazardous_list():
    ings = [{"cas_number": "7732-18-5", "hazard_status": "非危化学品", "concentration": "60%"}]
    assert hazardous_from_ingredient_list(ings) == []


def test_naoh_hazardous_rows():
    ings = [{
        "cas_number": "1310-73-2",
        "chinese_name": "氢氧化钠",
        "english_name": "Sodium hydroxide",
        "concentration": "10%",
        "hazard_status": "危险化学品",
    }]
    hazardous = hazardous_from_ingredient_list(ings)
    rows = build_section3_rows(hazardous)
    assert len(rows) == 1
    assert rows[0]["cas"] == "1310-73-2"
    assert rows[0]["chinese"] == "氢氧化钠"


def test_concentration_formatter():
    ings = [{"cas_number": "1310-73-2", "concentration": "10", "hazard_status": "危险化学品"}]
    rows = build_section3_rows(ings, concentration_formatter=lambda v: f"{v}%")
    assert rows[0]["concentration"] == "10%"


def test_skip_no_cas():
    ings = [{"chinese_name": "未知", "hazard_status": "危险化学品"}]
    rows = build_section3_rows(ings)
    assert rows == []
