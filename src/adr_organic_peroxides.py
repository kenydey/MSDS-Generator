# -*- coding: utf-8 -*-
"""ADR 2025 2.2.52.4 有机过氧化物表查询。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_organic_peroxides.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def lookup_organic_peroxide(name: str) -> List[Dict[str, Any]]:
    target = _norm(name)
    if not target:
        return []
    out = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        key = _norm(row.get("organic_peroxide") or "")
        # 查询单组分名称必须规范化后全名相等，不能命中多组分混合配方。
        if key and target == key:
            out.append(dict(row))
    return out


def entries_by_un(un: str) -> List[Dict[str, Any]]:
    target = str(un or "").replace("UN", "").strip()
    return [dict(r) for r in _load().get("rows") or []
            if isinstance(r, dict) and str(r.get("un") or "") == target]


def type_for_un(un: str) -> str:
    for row in _load().get("rows") or []:
        if str(row.get("un") or "") == str(un or "").replace("UN", "").strip():
            return str(row.get("type") or "")
    return ""


def _num(text: Any) -> Optional[float]:
    import re as _re
    m = _re.search(r"[-+]?\d+(?:\.\d+)?", str(text or "").replace(",", "."))
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _conc_matches(rule: str, value: Optional[float]) -> Optional[bool]:
    if value is None:
        return None
    text = str(rule or "").strip().replace("≤", "<=").replace("≥", ">=").replace("–", "-").replace("\uf0a3", "<=")
    if not text:
        return None
    # 多组分 AND 规则（如 "< 82 + >9"）需要多个组分浓度，不能拿单值判定。
    if "+" in text:
        return None
    m = re.match(r"^\s*(<=|>=|<|>)?\s*(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?", text)
    if not m:
        return None
    op = m.group(1) or ""
    lo = float(m.group(2))
    hi = float(m.group(3)) if m.group(3) is not None else None
    if hi is not None:
        if op == ">":
            return lo < value <= hi
        if op == "<":
            return lo <= value < hi
        if op == ">=":
            return lo <= value <= hi
        if op == "<=":
            return lo <= value <= hi
        return lo <= value <= hi
    if op == "<=":
        return value <= lo
    if op == ">=":
        return value >= lo
    if op == "<":
        return value < lo
    if op == ">":
        return value > lo
    return abs(value - lo) < 1e-9


def select_organic_peroxide(name: str, concentration: Optional[float] = None,
                            diluent_a: Optional[float] = None,
                            diluent_b: Optional[float] = None,
                            inert_solid: Optional[float] = None,
                            water: Optional[float] = None,
                            control_temp_c: Optional[float] = None,
                            emergency_temp_c: Optional[float] = None) -> Dict[str, Any]:
    rows = lookup_organic_peroxide(name)
    if not rows:
        return {"status": "not_found", "rows": []}
    filtered = []
    for row in rows:
        if concentration is not None and str(row.get("concentration") or "").strip() and _conc_matches(row.get("concentration") or "", concentration) is not True:
            continue
        if diluent_a is not None and str(row.get("diluent_a") or "").strip() and _conc_matches(row.get("diluent_a") or "", diluent_a) is not True:
            continue
        if diluent_b is not None and str(row.get("diluent_b") or "").strip() and _conc_matches(row.get("diluent_b") or "", diluent_b) is not True:
            continue
        if inert_solid is not None and str(row.get("inert_solid") or "").strip() and _conc_matches(row.get("inert_solid") or "", inert_solid) is not True:
            continue
        if water is not None and str(row.get("water") or "").strip() and _conc_matches(row.get("water") or "", water) is not True:
            continue
        if control_temp_c is not None and row.get("control_temp_c"):
            got = _num(row.get("control_temp_c"))
            if got is not None and abs(got - control_temp_c) > 1e-6:
                continue
        if emergency_temp_c is not None and row.get("emergency_temp_c"):
            got = _num(row.get("emergency_temp_c"))
            if got is not None and abs(got - emergency_temp_c) > 1e-6:
                continue
        filtered.append(row)
    if not filtered:
        return {"status": "not_found", "rows": []}
    if len(filtered) > 1:
        return {"status": "ambiguous", "rows": filtered[:20]}
    return {"status": "matched", "rows": filtered}


def summary_text() -> str:
    rows = _load().get("rows") or []
    return "\n".join([
        "ADR 2025 2.2.52.4 有机过氧化物表",
        f"条目：{len(rows)}",
        f"UN 号：{len({r.get('un') for r in rows if r.get('un')})}",
    ])


__all__ = ["lookup_organic_peroxide", "entries_by_un", "type_for_un", "summary_text"]
