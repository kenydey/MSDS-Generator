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
