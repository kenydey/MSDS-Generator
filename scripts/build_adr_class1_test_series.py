# -*- coding: utf-8 -*-
"""Class 1 试验系列用途与高层判定流程（依据 UN Manual Rev.8 的系列用途）。"""

from __future__ import annotations
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "chemical_database" / "adr_2025_class1_test_series.json"
SERIES = [
    {"series": 1, "role": "acceptance", "question": "是否具有爆炸性质", "types": ["1(a)", "1(b)", "1(c)"]},
    {"series": 2, "role": "acceptance", "question": "是否足够敏感而不能归入 Class 1", "types": ["2(a)", "2(b)", "2(c)"]},
    {"series": 3, "role": "acceptance", "question": "是否热稳定", "types": ["3(a)", "3(b)", "3(c)"]},
    {"series": 4, "role": "acceptance", "question": "是否过于危险而不能运输", "types": ["4(a)", "4(b)"]},
    {"series": 5, "role": "division", "question": "是否可划入 1.5", "types": ["5(a)", "5(b)", "5(c)"]},
    {"series": 6, "role": "division", "question": "应划入 1.1/1.2/1.3/1.4", "types": ["6(a)", "6(b)", "6(c)", "6(d)"]},
    {"series": 7, "role": "division", "question": "是否为极不敏感物品/可划入 1.6", "types": ["7(a)-7(f)", "7(g)", "7(h)", "7(j)", "7(k)", "7(l)"]},
    {"series": 8, "role": "ANE", "question": "是否通过 ANE 试验以排除 Class 1", "types": ["8(a)", "8(b)", "8(c)", "8(d)", "8(e)"]},
]
data = {
    "source": "UN Manual of Tests and Criteria, Part I, 10.3/10.4 (high-level series roles)",
    "version": "UN Manual Rev.8 / ADR 2025 reference",
    "note": "系列 1-4 是 acceptance，5-7 是 division assignment，8 是 ANE 排除/Class 1 candidate；具体判定值需按 Manual 各试验方法。",
    "series": SERIES,
}
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print("series", len(SERIES))
