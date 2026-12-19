# -*- coding: utf-8 -*-
"""ADR 2025 Class 1 分类代码 → UN 条目查询。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_class1_codes.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def lookup_code(code: str) -> Dict[str, Any]:
    target = str(code or "").strip().upper()
    rows = [r for r in _load().get("rows") or []
            if str(r.get("classification_code") or "").upper() == target]
    if not rows:
        return {"status": "not_found", "row": None, "candidates": []}
    if len(rows) > 1:
        return {"status": "ambiguous", "row": None, "candidates": rows}
    return {"status": "matched", "row": rows[0], "candidates": rows}


def lookup_un(un: str) -> Dict[str, Any]:
    target = str(un or "").replace("UN", "").strip()
    matches = []
    for row in _load().get("rows") or []:
        for entry in row.get("entries") or []:
            if str(entry.get("un") or "") == target:
                matches.append({"classification_code": row.get("classification_code"),
                                "division": row.get("division"),
                                "compatibility_group": row.get("compatibility_group"),
                                "un": target,
                                "name": entry.get("name")})
    if not matches:
        return {"status": "not_found", "candidates": []}
    if len(matches) > 1:
        return {"status": "ambiguous", "candidates": matches}
    return {"status": "matched", "candidate": matches[0], "candidates": matches}


def classify_from_tests(data: Dict[str, Any]) -> Dict[str, Any]:
    """按 UN Manual 系列用途做高层分类流程；具体试验判据仍需实验数据。"""
    d = data or {}
    if d.get("series1_explosive") is False:
        return {"status": "not_class1", "division": "", "basis": "Series 1 判定无爆炸性质"}
    if d.get("series2_sensitive") is False:
        return {"status": "not_class1", "division": "", "basis": "Series 2 判定过于不敏感"}
    if d.get("series3_thermally_stable") is False:
        return {"status": "not_accepted", "division": "", "basis": "Series 3 判定热不稳定"}
    if d.get("series3_too_sensitive") is True:
        return {"status": "not_accepted", "division": "", "basis": "Series 3 判定过于敏感/不能分配项别"}
    if d.get("series4_too_dangerous") is True:
        return {"status": "not_accepted", "division": "", "basis": "Series 4 判定过于危险"}
    if d.get("series5_division_1_5") is True:
        return {"status": "matched", "division": "1.5", "basis": "Series 5 通过 1.5 判定"}
    division = str(d.get("series6_division") or "").strip()
    if division in ("1.1", "1.2", "1.3", "1.4"):
        if division == "1.4" and str(d.get("compatibility_group") or "").upper() == "S":
            division = "1.4S"
        return {"status": "matched", "division": division, "basis": "Series 6 判定"}
    if d.get("series7_division_1_6") is True:
        return {"status": "matched", "division": "1.6", "basis": "Series 7 判定"}
    if d.get("series8_ane_passed") is True:
        return {"status": "not_class1", "division": "", "basis": "Series 8 ANE 试验通过"}
    if d.get("series8_ane_passed") is False:
        return {"status": "candidate", "division": "", "basis": "Series 8 ANE 未通过，按 Class 1 候选继续"}
    return {"status": "not_determinable", "division": "", "basis": "试验系列结果不完整"}


def summary_text() -> str:
    rows = _load().get("rows") or []
    return "\n".join([
        "ADR 2025 Class 1 分类代码表",
        f"分类代码：{sum(1 for r in rows if r.get('classification_code'))}",
        f"UN 条目：{sum(len(r.get('entries') or []) for r in rows)}",
    ])


__all__ = ["lookup_code", "lookup_un", "classify_from_tests", "summary_text"]
