# -*- coding: utf-8 -*-
"""公开 OEL 交叉数据接入测试。"""

from src.oel_crosswalk import dataset_summary, rows_for_component
from src.oel_service import build_oel_rows


def test_public_oel_crosswalk_has_sources_and_license():
    info = dataset_summary()
    assert info["rows"] > 0
    assert info["license"] == "CC BY 4.0"
    assert info["doi"] == "10.5281/zenodo.20446747"
    rows = rows_for_component("67-64-1", "丙酮")
    assert {r["标准来源"] for r in rows} >= {"OSHA PEL", "NIOSH REL", "ACGIH TLV"}


def test_build_oel_rows_includes_crosswalk_sources():
    rows = build_oel_rows(
        [{"chinese_name": "丙酮", "cas_number": "67-64-1"}], [],
        use_pubchem=False,
    )
    sources = {r["标准来源"] for r in rows}
    assert "OSHA PEL" in sources
    assert "NIOSH REL" in sources
    assert "ACGIH TLV" in sources
    assert "EU IOELV" in sources


def test_local_dnel_library_populates_exposure_rows():
    from src.exposure_data import build_exposure_rows
    rows = build_exposure_rows(
        [{"chinese_name": "丙酮", "cas_number": "67-64-1"}], [],
    )
    assert any(r["数据类型"] == "DNEL" and r["CAS No."] == "67-64-1" for r in rows)
    assert all(r["来源"] for r in rows)


def test_supplied_oel_dataset_has_osha_niosh_acgih_rows():
    from src.oel_supplied import dataset_summary as supplied_summary, rows_for_component
    info = supplied_summary()
    assert info["rows"] > 300
    assert {"OSHA PEL", "NIOSH REL", "ACGIH TLV"} <= set(info["by_source"])
    rows = rows_for_component("71-43-2", "苯")
    assert rows and all(r["标准来源"] and r["限值"] for r in rows)


def test_acgih_tlv_library_has_twa_and_stel_rows():
    from src.acgih_library import dataset_summary as acgih_summary, rows_for_component
    info = acgih_summary()
    assert info["rows"] > 200
    rows = rows_for_component("67-64-1", "丙酮")
    assert rows and {r["类型"] for r in rows} & {"TWA", "STEL", "Ceiling"}


def test_pnec_library_populates_exposure_rows():
    from src.exposure_data import build_exposure_rows
    rows = build_exposure_rows(
        [{"chinese_name": "磺胺甲基嘧啶", "english_name": "Sulfamerazine", "cas_number": "127-79-7"}], [],
    )
    pnec = [r for r in rows if r["数据类型"] == "PNEC"]
    assert pnec and all(r["来源"] for r in pnec)
    assert {r["终点"] for r in pnec} >= {"淡水", "海水", "沉积物"}


def test_echa_dnel_library_has_oral_and_dermal_rows():
    from src.dnel_library import rows_for_component
    rows = rows_for_component("67-64-1", "丙酮 Acetone")
    assert rows
    endpoints = {r["终点"] for r in rows}
    assert any("经口" in e for e in endpoints)
    assert any("经皮" in e for e in endpoints)
    assert any("ECHA" in r["来源"] for r in rows)
