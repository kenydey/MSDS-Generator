# -*- coding: utf-8 -*-
"""ADR 2025 2.2.52.4 有机过氧化物表查询。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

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
        if key and (target == key or target in key or key in target):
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


def summary_text() -> str:
    rows = _load().get("rows") or []
    return "\n".join([
        "ADR 2025 2.2.52.4 有机过氧化物表",
        f"条目：{len(rows)}",
        f"UN 号：{len({r.get('un') for r in rows if r.get('un')})}",
    ])


__all__ = ["lookup_organic_peroxide", "entries_by_un", "type_for_un", "summary_text"]
