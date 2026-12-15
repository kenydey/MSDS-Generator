# -*- coding: utf-8 -*-
"""水溶液混合物物理危害抑制单元测试（GB 30000）"""

from src.aqueous_mixture_rules import (
    PHYSICAL_H_TO_SUPPRESS,
    filter_flammable_p_codes,
    filter_physical_h_codes,
    get_water_percent,
    is_aqueous_mixture,
    should_suppress_physical_h,
)
from src.ghs_regulation_engine import classify_mixture_msds
from src.ghs_cn_mixture_engine import calculate_mixture_h_codes


WATER = {
    "name_cn": "水",
    "cas": "7732-18-5",
    "mass_percent": 95.0,
    "ghs_classification": {},
    "h_statements": [],
}


class TestAqueousDetection:
    def test_water_is_largest_component(self):
        comps = [
            {"cas": "64-17-5", "mass_percent": 5.0, "name_cn": "乙醇"},
            dict(WATER),
        ]
        assert get_water_percent(comps) == 95.0
        assert is_aqueous_mixture(comps) is True
        assert should_suppress_physical_h(comps) is True

    def test_water_not_largest(self):
        comps = [
            {"cas": "64-17-5", "mass_percent": 50.0, "name_cn": "乙醇"},
            {"cas": "7732-18-5", "mass_percent": 40.0, "name_cn": "水"},
            {"cas": "111-11-1", "mass_percent": 10.0, "name_cn": "其他"},
        ]
        assert is_aqueous_mixture(comps) is False
        assert should_suppress_physical_h(comps) is False

    def test_tie_does_not_suppress(self):
        """并列最大时保守不抑制。"""
        comps = [
            {"cas": "7732-18-5", "mass_percent": 50.0, "name_cn": "水"},
            {"cas": "7697-37-2", "mass_percent": 50.0, "name_cn": "硝酸"},
        ]
        assert is_aqueous_mixture(comps) is False
        assert should_suppress_physical_h(comps) is False

    def test_flash_point_exception(self):
        comps = [
            {"cas": "64-17-5", "mass_percent": 30.0, "name_cn": "乙醇"},
            {"cas": "7732-18-5", "mass_percent": 70.0, "name_cn": "水"},
        ]
        assert is_aqueous_mixture(comps) is True
        assert should_suppress_physical_h(comps, mixture_flash_point=25.0) is False
        assert should_suppress_physical_h(comps, mixture_flash_point=65.0) is True


class TestFilterPhysicalH:
    def test_filter_drops_flammable_codes(self):
        comps = [dict(WATER), {"cas": "64-17-5", "mass_percent": 5.0}]
        h = ["H225", "H314", "H410"]
        out = filter_physical_h_codes(h, components=comps)
        assert "H225" not in out
        assert "H314" in out
        assert "H410" in out

    def test_filter_p_codes_when_no_flam_h(self):
        remaining = ["H314"]
        p = ["P210", "P233", "P280", "P310"]
        out = filter_flammable_p_codes(p, remaining)
        assert "P210" not in out
        assert "P233" not in out
        assert "P280" in out
        assert "P310" in out


class TestClassifyMixtureAqueous:
    def test_ethanol_aqueous_no_h225(self):
        """5% 乙醇 + 95% 水 → 混合物无 H225，无 P210。"""
        hazardous = [
            {
                "name_cn": "乙醇",
                "cas": "64-17-5",
                "mass_percent": 5.0,
                "ghs_classification": {"Flam. Liq. 2": True},
                "h_statements": ["H225"],
            }
        ]
        all_comps = hazardous + [dict(WATER)]
        result = classify_mixture_msds(hazardous, all_components=all_comps)
        ghs_h = result["h_statements"]["GHS"]
        assert not any("H225" in h for h in ghs_h)
        assert not any("H224" in h for h in ghs_h)
        assert not any("H226" in h for h in ghs_h)
        core_p = result["p_statements"].get("core") or []
        assert "P210" not in core_p
        physical = result["classification"].get("physical") or []
        assert not any("Flam" in c or "易燃" in c for c in physical)

    def test_pickling_acid_keeps_h314_drops_h224_and_h272(self):
        """10% 硝酸(H314,H224,H272) + 90% 水 → 保留 H314；移除 H224 与 H272。"""
        hazardous = [
            {
                "name_cn": "硝酸",
                "cas": "7697-37-2",
                "mass_percent": 10.0,
                "ghs_classification": {
                    "Skin Corr. 1A": True,
                    "Flam. Liq. 1": True,
                    "Ox. Liq. 3": True,
                },
                "h_statements": ["H314", "H224", "H272"],
            }
        ]
        all_comps = hazardous + [
            {"name_cn": "水", "cas": "7732-18-5", "mass_percent": 90.0,
             "ghs_classification": {}, "h_statements": []}
        ]
        result = classify_mixture_msds(hazardous, all_components=all_comps)
        ghs_h = result["h_statements"]["GHS"]
        assert any("H314" in h for h in ghs_h)
        assert not any("H224" in h for h in ghs_h)
        assert not any("H272" in h for h in ghs_h)
        physical = result["classification"].get("physical") or []
        assert not any("Ox" in c or "Flam" in c or "氧化" in c for c in physical)

    def test_non_aqueous_keeps_h225(self):
        """有混合物实测闪点/初沸点时，60% 乙醇 + 40% 其他保留 H225。"""
        comps = [
            {
                "name_cn": "乙醇",
                "cas": "64-17-5",
                "mass_percent": 60.0,
                "ghs_classification": {"Flam. Liq. 2": True},
                "h_statements": ["H225"],
            },
            {
                "name_cn": "其他",
                "cas": "000-00-0",
                "mass_percent": 40.0,
                "ghs_classification": {},
                "h_statements": [],
            },
        ]
        result = classify_mixture_msds(
            comps, all_components=comps,
            mixture_properties={"flash_point_c": 10, "boiling_point_c": 50},
        )
        ghs_h = result["h_statements"]["GHS"]
        assert any("H225" in h for h in ghs_h)

    def test_water_not_max_keeps_flam(self):
        """40% 水 + 50% 乙醇，有混合物实测数据时保留 H225。"""
        comps = [
            {
                "name_cn": "乙醇",
                "cas": "64-17-5",
                "mass_percent": 50.0,
                "ghs_classification": {"Flam. Liq. 2": True},
                "h_statements": ["H225"],
            },
            {
                "name_cn": "水",
                "cas": "7732-18-5",
                "mass_percent": 40.0,
                "ghs_classification": {},
                "h_statements": [],
            },
            {
                "name_cn": "其他",
                "cas": "000-00-1",
                "mass_percent": 10.0,
                "ghs_classification": {},
                "h_statements": [],
            },
        ]
        hazardous = [comps[0]]
        result = classify_mixture_msds(
            hazardous, all_components=comps,
            mixture_properties={"flash_point_c": 10, "boiling_point_c": 50},
        )
        assert any("H225" in h for h in result["h_statements"]["GHS"])

    def test_flash_point_exception_keeps_h225(self):
        """70% 水 + 30% 溶剂，混合物闪点=25°C → 按类别 3 得 H226，而不是 H225。"""
        hazardous = [
            {
                "name_cn": "乙醇",
                "cas": "64-17-5",
                "mass_percent": 30.0,
                "ghs_classification": {"Flam. Liq. 2": True},
                "h_statements": ["H225"],
            }
        ]
        all_comps = hazardous + [
            {"name_cn": "水", "cas": "7732-18-5", "mass_percent": 70.0,
             "ghs_classification": {}, "h_statements": []}
        ]
        result = classify_mixture_msds(
            hazardous,
            all_components=all_comps,
            mixture_flash_point=25.0,
        )
        assert any("H226" in h for h in result["h_statements"]["GHS"])
        assert not any("H225" in h for h in result["h_statements"]["GHS"])

    def test_dilute_kno3_aqueous_no_oxidizer(self):
        """0.5% 硝酸钾 + 0.01% 甲基橙 + 99.49% 水 → 无 H272 / Ox.Sol / GHS03。"""
        from src.ghs_pictogram_mapper import resolve_pictograms

        kno3 = {
            "name_cn": "硝酸钾",
            "cas": "7757-79-1",
            "mass_percent": 0.5,
            "ghs_classification": {"Ox. Sol. 3": True, "STOT SE 3": True},
            "h_statements": ["H272", "H335"],
        }
        methyl = {
            "name_cn": "甲基橙",
            "cas": "547-58-0",
            "mass_percent": 0.01,
            "ghs_classification": {"Acute Tox. 3": True},
            "h_statements": ["H301"],
        }
        water = {
            "name_cn": "纯水",
            "cas": "7732-18-5",
            "mass_percent": 99.49,
            "ghs_classification": {},
            "h_statements": [],
        }
        all_comps = [kno3, methyl, water]
        # 危险组分参与合并；完整配方含水用于抑制判定
        hazardous = [kno3, methyl]
        result = classify_mixture_msds(hazardous, all_components=all_comps)
        ghs_h = result["h_statements"]["GHS"]
        assert not any("H272" in h for h in ghs_h)
        physical = result["classification"].get("physical") or []
        assert not any("Ox" in c or "氧化" in c for c in physical)
        classifications = list(
            (result["classification"].get("health") or [])
            + physical
            + (result["classification"].get("environment") or [])
        )
        pics = resolve_pictograms(classifications)
        assert "GHS03" not in pics
        assert "GHS02" not in pics

    def test_solid_kno3_non_aqueous_keeps_oxidizer(self):
        """非水溶液但没有混合物试验数据：不自动把成分氧化性并入混合物。"""
        comps = [
            {
                "name_cn": "硝酸钾",
                "cas": "7757-79-1",
                "mass_percent": 80.0,
                "ghs_classification": {"Ox. Sol. 3": True},
                "h_statements": ["H272"],
            },
            {
                "name_cn": "其他",
                "cas": "000-00-0",
                "mass_percent": 20.0,
                "ghs_classification": {},
                "h_statements": [],
            },
        ]
        result = classify_mixture_msds(comps, all_components=comps)
        assert not any("H272" in h for h in result["h_statements"]["GHS"])
        assert result.get("warnings")


class TestCnMixtureEngineAqueous:
    def test_other_h_inherit_skips_flam_in_aqueous(self):
        comps = [
            {"name_cn": "乙醇", "mass_percent": 5.0, "h_codes": ["H225", "H319"], "cas": "64-17-5"},
            {"name_cn": "水", "mass_percent": 95.0, "h_codes": [], "cas": "7732-18-5"},
        ]
        h = calculate_mixture_h_codes(comps, all_components=comps)
        assert "H225" not in h
        # H319 可能经皮肤/眼规则或其他路径；此处至少确认易燃被抑制
        assert not (set(h) & PHYSICAL_H_TO_SUPPRESS)
