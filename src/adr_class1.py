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


def summary_text() -> str:
    rows = _load().get("rows") or []
    return "\n".join([
        "ADR 2025 Class 1 分类代码表",
        f"分类代码：{sum(1 for r in rows if r.get('classification_code'))}",
        f"UN 条目：{sum(len(r.get('entries') or []) for r in rows)}",
    ])


__all__ = ["lookup_code", "lookup_un", "summary_text"]
