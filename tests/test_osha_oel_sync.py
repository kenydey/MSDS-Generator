# -*- coding: utf-8 -*-
"""OSHA Annotated PEL HTML 解析与 SQLite 读取测试。"""

from src.osha_oel_sync import clean_cell, parse_html


def test_clean_cell_normalizes_space():
    assert clean_cell(" 10\xa0mg/m 3 ") == "10 mg/m 3"
    assert clean_cell(None) == ""


def test_parse_z1_table_html():
    html = """
    <table>
      <tr><th>Substance</th><th>CAS No. (c)</th><th>Regulatory Limits</th><th>Recommended Limits</th></tr>
      <tr><td>Acetaldehyde</td><td>75-07-0</td><td>200</td><td>360</td>
          <td>(C) 25 ppm</td><td>Ca See Appendix A</td><td>ACETALDEHYDE - ACGIH</td></tr>
    </table>
    """
    table = parse_html(html, "Z-1", "https://example.test/z-1")
    assert len(table.raw_rows) == 1
    assert table.raw_rows[0]["osha_ppm"] == "200"
    assert {r["source"] for r in table.limits} == {"OSHA PEL", "Cal/OSHA PEL", "NIOSH REL"}


def test_parse_z2_table_html():
    html = """
    <table>
      <tr><td>Substance</td><td>8-hour Time Weighted Average (TWA)</td><td>Acceptable Ceiling Concentration</td><td>Acceptable maximum peak...</td><td>Maximum Duration</td><td>Cal/OSHA PEL</td><td>NIOSH REL</td><td>ACGIH TLV</td></tr>
      <tr><td>Benzene</td><td>10 ppm</td><td>25 ppm</td><td>50 ppm</td><td>10 min</td><td>See Annotated Z-1</td><td>Ca</td><td>BENZENE - ACGIH</td></tr>
    </table>
    """
    table = parse_html(html, "Z-2", "https://example.test/z-2")
    assert table.raw_rows
    types = {r["limit_type"] for r in table.limits}
    assert {"TWA", "Ceiling", "Peak", "Maximum duration"} <= types


def test_osha_sqlite_store_matches_cas():
    from src.oel_osha_store import rows_for_component
    rows = rows_for_component("75-07-0", "Acetaldehyde")
    assert rows
    assert {r["标准来源"] for r in rows} >= {"OSHA PEL", "Cal/OSHA PEL", "NIOSH REL"}
