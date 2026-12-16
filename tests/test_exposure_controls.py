# -*- coding: utf-8 -*-
"""暴露控制建议测试。"""

from src.classification import assess_mixture
from src.exposure_controls import recommend_exposure_controls
from src.msds_section_generators import generate_section8


def test_corrosive_hazard_gets_eye_wash_and_glove_controls():
    a = assess_mixture(
        [{"chinese_name": "腐蚀品", "cas_number": "1-1-1", "concentration": "100"}],
        [{"raw": {"h_codes": ["H314"]}}],
    )
    controls = recommend_exposure_controls(a)
    assert "洗眼" in controls["工程控制"]
    assert "耐腐蚀" in controls["手防护"] or "化学品手套" in controls["手防护"]


def test_generate_section8_merges_exposure_controls():
    out = generate_section8([], exposure_controls={"工程控制": "专项工程控制"})
    assert out["工程控制"] == "专项工程控制"
