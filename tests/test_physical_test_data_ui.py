# -*- coding: utf-8 -*-
"""混合物物理试验数据录入与持久化回归测试。"""

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_physical_test_dialog_round_trip(qapp):
    from gui_pyside6.dialogs.physical_test_dialog import PhysicalTestDialog

    dlg = PhysicalTestDialog(
        {
            "flash_point_c": "10",
            "oxidizing_form": "liquid",
            "oxidizing_category": "1",
            "source": "混合物试验报告",
        },
        "测试产品",
    )
    data = dlg.get_data()
    assert data["flash_point_c"] == "10"
    assert data["oxidizing_category"] == "1"
    assert data["source"] == "混合物试验报告"

    dlg._widgets["aerosol_category"].setCurrentIndex(1)
    dlg._widgets["source"].setText("外部实验室")
    dlg._on_save()
    data = dlg.get_data()
    assert data["aerosol_category"] == "1"
    assert data["source"] == "外部实验室"
    dlg.close()


def test_physical_test_dialog_rejects_invalid_numbers(qapp):
    from gui_pyside6.dialogs.physical_test_dialog import PhysicalTestDialog

    dlg = PhysicalTestDialog({}, "测试产品")
    dlg._widgets["flash_point_c"].setText("not-a-number")
    err = dlg._validate(dlg._collect())
    assert err and "闪点" in err
    dlg.close()


def test_physical_test_data_round_trips_through_msds_database():
    from src.msds_database import form_data_to_record, record_to_form_data

    fd = {
        "productName": "测试产品",
        "sections": {},
        "physical_test_data": {
            "flash_point_c": "10",
            "oxidizing_form": "liquid",
            "oxidizing_category": "1",
            "source": "混合物试验报告",
        },
    }
    rec = form_data_to_record(fd)
    assert rec["physical_test_data"]["oxidizing_category"] == "1"
    back = record_to_form_data(rec)
    assert back["physical_test_data"]["source"] == "混合物试验报告"


def test_auto_retrieve_dialog_collects_saved_physical_data_with_section9_fallback(qapp):
    from gui_pyside6.dialogs.auto_retrieve_dialog import AutoRetrieveDialog

    class FakeMain:
        def collect_form_data(self):
            return {
                "physical_test_data": {
                    "oxidizing_form": "liquid",
                    "oxidizing_category": "1",
                    "source": "试验报告",
                },
                "sections": {
                    "section9": [
                        {"label": "闪点", "value": "12 ℃"},
                        {"label": "沸点", "value": "78 ℃"},
                    ],
                },
            }

    dlg = AutoRetrieveDialog(FakeMain())
    props = dlg._collect_mixture_properties()
    assert props["oxidizing_category"] == "1"
    assert props["source"] == "试验报告"
    assert props["flash_point_c"] == "12 ℃"
    assert props["initial_boiling_point_c"] == "78 ℃"
    dlg.close()


def test_assessment_snapshot_survives_database_round_trip():
    from src.classification import assess_mixture
    from src.classification.models import MixtureAssessment
    from src.msds_database import form_data_to_record, record_to_form_data

    a = assess_mixture(
        [{"chinese_name": "X", "concentration": "100"}],
        [{"raw": {"h_codes": ["H302"]}}],
    )
    snapshot = a.to_dict()
    restored = MixtureAssessment.from_dict(snapshot)
    assert restored is not None
    assert restored.label.h_codes == a.label.h_codes
    assert restored.input_valid == a.input_valid
    fd = {
        "productName": "X",
        "sections": {},
        "assessment_snapshot": snapshot,
        "review_approval": {"fingerprint": "abc", "form_fingerprint": "def"},
    }
    rec = form_data_to_record(fd)
    back = record_to_form_data(rec)
    restored2 = MixtureAssessment.from_dict(back.get("assessment_snapshot") or {})
    assert restored2 is not None
    assert "H302" in restored2.label.h_codes
    assert back["review_approval"]["fingerprint"] == "abc"


def test_local_standard_data_quality_summary():
    from src.data_quality import summary
    result = summary()
    assert result["checks"]["gb12268"]["rows"] >= 2800
    assert result["checks"]["gb12268"]["unique_un"] >= 2000
    assert result["checks"]["gb6944"]["precedence_rows"] >= 19
    assert result["checks"]["hp"]["h_count"] > 0
    assert result["ok"], result["issues"]


def test_exposure_rows_preserve_dnel_pnec_sources():
    from src.exposure_data import build_exposure_rows
    rows = build_exposure_rows(
        [{"chinese_name": "X", "cas_number": "1-1-1"}],
        [{
            "component_name": "X", "cas_number": "1-1-1",
            "dnel_rows": [{"endpoint": "吸入", "value": "1", "unit": "mg/m³", "source": "X"}],
            "pnec_rows": [{"media": "水", "value": "0.1", "unit": "mg/L", "source": "Y"}],
        }],
    )
    assert len(rows) == 2
    assert {r["数据类型"] for r in rows} == {"DNEL", "PNEC"}
    assert rows[0]["来源"] in ("X", "Y")
