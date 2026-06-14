# -*- coding: utf-8 -*-
"""成分危险状态判定单元测试"""

from unittest.mock import MagicMock, patch

from src.ingredient_hazard_classifier import (
    _meets_cutoff_limit,
    _normalize_ghs_class,
    determine_ingredient_hazard_status,
)


class TestNormalizeGhsClass:
    def test_strips_percentage_suffix(self):
        assert _normalize_ghs_class("STOT SE 3 (100%)") == "STOT SE 3"

    def test_unchanged_without_suffix(self):
        assert _normalize_ghs_class("Skin Corr. 1B") == "Skin Corr. 1B"


class TestCutoffLimit:
    def test_cutoff_matches_normalized_class(self):
        assert _meets_cutoff_limit(["STOT SE 3 (100%)"], 5.0) is True

    def test_cutoff_below_threshold(self):
        assert _meets_cutoff_limit(["STOT RE 1"], 0.5) is False

    def test_cutoff_at_threshold(self):
        assert _meets_cutoff_limit(["STOT RE 1"], 1.0) is True


class TestWaterClassification:
    def test_water_low_tier_only_is_non_hazardous(self):
        status = determine_ingredient_hazard_status(
            cas="7732-18-5",
            name="Water",
            name_cn="水",
            mass_percent=60.0,
            ghs_classification=["STOT SE 3 (100%)"],
            h_statements=["H315", "H319", "H335"],
        )
        assert status.is_hazardous is False
        assert "低危害" in status.reason


class TestSignificantHazards:
    @patch("src.ingredient_hazard_classifier.ChemicalDatabase")
    def test_naoh_h314_is_hazardous(self, mock_db_cls):
        mock_db = MagicMock()
        mock_db.lookup_chemical.return_value = None
        mock_db_cls.return_value = mock_db

        status = determine_ingredient_hazard_status(
            cas="1310-73-2",
            name="Sodium hydroxide",
            name_cn="氢氧化钠",
            mass_percent=10.0,
            h_statements=["H314"],
        )
        assert status.is_hazardous is True
        assert "显著危害" in status.reason

    def test_mixed_h314_and_h315_is_hazardous(self):
        status = determine_ingredient_hazard_status(
            cas="0000-00-0",
            name="Test",
            name_cn="测试",
            mass_percent=5.0,
            h_statements=["H314", "H315"],
        )
        assert status.is_hazardous is True

    def test_h335_only_is_non_hazardous(self):
        status = determine_ingredient_hazard_status(
            cas="0000-00-1",
            name="Test",
            name_cn="测试",
            mass_percent=5.0,
            h_statements=["H335"],
        )
        assert status.is_hazardous is False


class TestStotReCutoff:
    def test_stot_re1_high_concentration_is_hazardous(self):
        status = determine_ingredient_hazard_status(
            cas="0000-00-2",
            name="Test",
            name_cn="测试",
            mass_percent=5.0,
            ghs_classification=["STOT RE 1"],
        )
        assert status.is_hazardous is True
        assert "高危害" in status.reason or "cut-off" in status.reason


class TestLocalDatabase:
    @patch("src.ingredient_hazard_classifier.ChemicalDatabase")
    def test_local_db_empty_hazard_category_not_hazardous(self, mock_db_cls):
        mock_db = MagicMock()
        mock_db.lookup_chemical.return_value = {
            "cas_number": "9999-99-9",
            "chinese_name": "测试物",
            "hazard_category": "",
        }
        mock_db_cls.return_value = mock_db

        status = determine_ingredient_hazard_status(
            cas="9999-99-9",
            name="Test",
            name_cn="测试物",
            mass_percent=10.0,
        )
        assert status.is_hazardous is False

    @patch("src.ingredient_hazard_classifier.ChemicalDatabase")
    def test_local_db_with_hazard_category_is_hazardous(self, mock_db_cls):
        mock_db = MagicMock()
        mock_db.lookup_chemical.return_value = {
            "cas_number": "1310-73-2",
            "chinese_name": "氢氧化钠",
            "hazard_category": "Skin Corr. 1B",
        }
        mock_db_cls.return_value = mock_db

        status = determine_ingredient_hazard_status(
            cas="1310-73-2",
            name="Sodium hydroxide",
            name_cn="氢氧化钠",
            mass_percent=10.0,
        )
        assert status.is_hazardous is True
        assert "本地危险化学品信息表" in status.reason


class TestKnownCasFallback:
    @patch("src.ingredient_hazard_classifier.ChemicalDatabase")
    def test_known_cas_offline_fallback(self, mock_db_cls):
        mock_db = MagicMock()
        mock_db.lookup_chemical.return_value = None
        mock_db_cls.return_value = mock_db

        status = determine_ingredient_hazard_status(
            cas="7664-93-9",
            name="Sulfuric acid",
            name_cn="硫酸",
            mass_percent=10.0,
            offline_mode=True,
        )
        assert status.is_hazardous is True
        assert "已知危险化学品列表" in status.reason

    @patch("src.ingredient_hazard_classifier.ChemicalDatabase")
    def test_ethanol_not_in_known_cas_fallback(self, mock_db_cls):
        mock_db = MagicMock()
        mock_db.lookup_chemical.return_value = None
        mock_db_cls.return_value = mock_db

        status = determine_ingredient_hazard_status(
            cas="64-17-5",
            name="Ethanol",
            name_cn="乙醇",
            mass_percent=10.0,
            offline_mode=True,
        )
        assert status.is_hazardous is False
