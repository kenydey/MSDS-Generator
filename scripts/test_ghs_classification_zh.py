# -*- coding: utf-8 -*-
"""GHS 分类中文映射单元测试"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from src.ghs_classification_zh import (
    format_ghs_classifications_zh,
    translate_ghs_classification,
)
from src.ghs_pictogram_mapper import get_section2_ghs_data


def test_translate_acute_tox():
    zh = translate_ghs_classification("Acute Tox. 3")
    assert "急性毒性" in zh
    assert "类别 3" in zh
    assert "Acute Tox" not in zh or "未收录" in zh


def test_translate_oxid_sol():
    zh = translate_ghs_classification("Oxid. Sol. 3")
    assert "氧化性固体" in zh
    assert "类别 3" in zh


def test_get_section2_ghs_data_zh():
    data = get_section2_ghs_data(["Oxid. Sol. 3", "Acute Tox. 4"])
    text = data.get("ghs_classification_text") or ""
    assert "氧化性固体" in text
    assert "急性毒性" in text
    assert data.get("pictogram_codes")


def test_format_list():
    text = format_ghs_classifications_zh(["Acute Tox. 3", "Acute Tox. 3"])
    lines = [ln for ln in text.split("\n") if ln.strip()]
    assert len(lines) == 1


def test_generate_section2_label_elements():
    from src.msds_section_generators import generate_section2

    out = generate_section2([], ["H302"], ["P264"], ["Acute Tox. 4"])
    assert "标签要素" in out
    assert out["标签要素"]
    assert "信号词" in out["标签要素"]
    assert "急性毒性" in out["标签要素"] or "GHS 危险性类别" in out["标签要素"]


def test_generate_full_msds_no_name_error():
    from src.msds_section_generators import generate_full_msds_from_ingredients

    retrieval = {
        "h_codes": ["H302"],
        "p_codes": ["P264"],
        "ghs_classification": ["Acute Tox. 4"],
        "ghs_classification_text": "急性毒性 - 类别 4",
    }
    sections = generate_full_msds_from_ingredients(
        [{"chinese_name": "测试", "cas_number": "7732-18-5", "concentration": "100"}],
        retrieval,
        options={},
    )
    assert 2 in sections
    assert sections[2].get("标签要素")


def main() -> int:
    test_translate_acute_tox()
    test_translate_oxid_sol()
    test_get_section2_ghs_data_zh()
    test_format_list()
    test_generate_section2_label_elements()
    test_generate_full_msds_no_name_error()
    print("ALL GHS ZH TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
