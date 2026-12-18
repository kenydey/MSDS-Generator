# -*- coding: utf-8 -*-
"""提取 ADR 2025 2.2.9.1.10.4.2 的 M 因子表。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_aquatic_m_factors.json"

ACUTE: List[Dict[str, Any]] = [
    {"min_exclusive": 0.1, "max_inclusive": 1, "m": 1, "raw": "0.1 < L(E)C50 <= 1"},
    {"min_exclusive": 0.01, "max_inclusive": 0.1, "m": 10, "raw": "0.01 < L(E)C50 <= 0.1"},
    {"min_exclusive": 0.001, "max_inclusive": 0.01, "m": 100, "raw": "0.001 < L(E)C50 <= 0.01"},
    {"min_exclusive": 0.0001, "max_inclusive": 0.001, "m": 1000, "raw": "0.0001 < L(E)C50 <= 0.001"},
    {"min_exclusive": 0.00001, "max_inclusive": 0.0001, "m": 10000, "raw": "0.00001 < L(E)C50 <= 0.0001"},
]
CHRONIC: List[Dict[str, Any]] = [
    {"min_exclusive": 0.01, "max_inclusive": 0.1, "m_nrd": 1, "m_rd": 1,
     "raw": "0.01 < NOEC <= 0.1"},
    {"min_exclusive": 0.001, "max_inclusive": 0.01, "m_nrd": 10, "m_rd": 1,
     "raw": "0.001 < NOEC <= 0.01"},
    {"min_exclusive": 0.0001, "max_inclusive": 0.001, "m_nrd": 100, "m_rd": 10,
     "raw": "0.0001 < NOEC <= 0.001"},
    {"min_exclusive": 0.00001, "max_inclusive": 0.0001, "m_nrd": 1000, "m_rd": 100,
     "raw": "0.00001 < NOEC <= 0.0001"},
    {"min_exclusive": 0.000001, "max_inclusive": 0.00001, "m_nrd": 10000, "m_rd": 1000,
     "raw": "0.000001 < NOEC <= 0.00001"},
]


def main() -> int:
    data = {
        "source": "ADR 2025 2.2.9.1.10.4.2 Table 2.2.9.1.10.4.2",
        "version": "ADR 2025",
        "acute": ACUTE,
        "chronic": CHRONIC,
        "note": "NRD = 非快速降解；RD = 快速降解；表中范围之后的区间按 10 倍继续。",
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
