# -*- coding: utf-8 -*-
"""ADR 2025 Class 9 杂项条目 M1–M11 查询。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_class9_entries.json"
TABLE_A_PATH = BASE_DIR / "chemical_database" / "adr_2025_class9_table_a.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def groups() -> List[Dict[str, Any]]:
    return [dict(r) for r in _load().get("groups") or []]


def lookup_group(code: str) -> Dict[str, Any]:
    target = str(code or "").strip().upper()
    for row in _load().get("groups") or []:
        if str(row.get("group") or "").upper() == target:
            return dict(row)
    return {}


def lookup_un(un: str) -> List[Dict[str, Any]]:
    target = str(un or "").replace("UN", "").strip()
    out = []
    for row in _load().get("groups") or []:
        if target in (row.get("un_numbers") or []):
            out.append(dict(row))
    return out


def classify_misc_group(description: str, liquid: bool = False) -> str:
    """根据文字线索给出 M 组；只做候选提示，不替代 Table A/主管机关判断。"""
    text = str(description or "").lower()
    if "asbestos" in text or "石棉" in text:
        return "M1"
    if "polychlorinated" in text or "polyhalogenated" in text or "pcb" in text or "多氯" in text:
        return "M2"
    if "polymer beads" in text or "evolving flammable vapour" in text or "可发性" in text:
        return "M3"
    if ("lithium" in text or "sodium ion" in text) and ("batter" in text or "电池" in text):
        return "M4"
    if "life-saving" in text or "safety devices" in text or "救生" in text:
        return "M5"
    if "environmentally hazardous" in text or "aquatic" in text or "水生" in text:
        return "M6" if liquid else "M7"
    if "genetically modified" in text or "基因修饰" in text:
        return "M8"
    if "elevated temperature" in text or "高温" in text:
        return "M9" if liquid else "M10"
    if "miscellaneous" in text or "other" in text or "其他" in text:
        return "M11"
    return ""


def table_a_rows() -> List[Dict[str, Any]]:
    if not TABLE_A_PATH.exists():
        return []
    try:
        data = json.loads(TABLE_A_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [dict(r) for r in data.get("rows") or []]


def lookup_table_a(un: str) -> List[Dict[str, Any]]:
    target = str(un or "").replace("UN", "").strip()
    return [r for r in table_a_rows() if str(r.get("un") or "") == target]


def recommend_group(description: str = "", un: str = "", liquid: bool = False) -> Dict[str, Any]:
    """根据 Table A UN 或文字线索推荐 M1–M11；不能确定时返回空。"""
    if un:
        rows = lookup_table_a(un)
        for row in rows:
            code = str(row.get("classification_code") or "")
            if code.startswith("M"):
                return {"group": code, "un": str(row.get("un") or ""),
                        "packing_group": str(row.get("packing_group") or ""),
                        "basis": "ADR Table A"}
    group = classify_misc_group(description, liquid=liquid)
    return {"group": group, "un": str(un or ""), "packing_group": "", "basis": "文字线索" if group else ""}


def pg_for(un: str = "", group: str = "") -> str:
    """返回 Table A 中明确给出的 Class 9 PG（II/III），不推断未列明情况。"""
    if un:
        for row in lookup_table_a(un):
            pg = str(row.get("packing_group") or "").strip().upper()
            if pg in ("II", "III"):
                return pg
    if group:
        pgs = {
            str(row.get("packing_group") or "").strip().upper()
            for row in table_a_rows()
            if str(row.get("classification_code") or "") == str(group)
        }
        pgs = {p for p in pgs if p in ("II", "III")}
        if len(pgs) == 1:
            return next(iter(pgs))
    return ""


def summary_text() -> str:
    rows = groups()
    return "\n".join([
        "ADR 2025 Class 9 杂项条目",
        f"组：{len(rows)}",
        f"UN 条目数：{sum(len(r.get('un_numbers') or []) for r in rows)}",
    ])


__all__ = ["groups", "lookup_group", "lookup_un", "classify_misc_group", "summary_text"]
