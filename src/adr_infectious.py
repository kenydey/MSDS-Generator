# -*- coding: utf-8 -*-
"""ADR 2025 Category A 感染性物质指示性清单查询。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_infectious_pathogens.json"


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


def lookup_pathogen(name: str) -> List[Dict[str, Any]]:
    target = _norm(name)
    if not target:
        return []
    out = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        p = _norm(row.get("pathogen") or "")
        if p and (target == p or target in p or p in target):
            out.append(dict(row))
    return out


def pathogens_for(host: str = "", cultures_only: bool | None = None) -> List[Dict[str, Any]]:
    out = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        if host and str(row.get("host") or "") != str(host):
            continue
        if cultures_only is not None and bool(row.get("cultures_only")) != cultures_only:
            continue
        out.append(dict(row))
    return out


def category_for_pathogen(name: str, host: str = "") -> Dict[str, Any]:
    matches = lookup_pathogen(name)
    if host:
        matches = [r for r in matches if r.get("host") == host]
    if not matches:
        return {"status": "not_found", "row": None, "candidates": []}
    if len(matches) > 1:
        return {"status": "ambiguous", "row": None, "candidates": matches[:10]}
    row = matches[0]
    return {"status": "matched", "row": row, "candidates": matches}


def summary_text() -> str:
    rows = _load().get("rows") or []
    return "\n".join([
        "ADR 2025 2.2.62.1.4.1 Category A 指示性病原体",
        f"总数：{len(rows)}",
        f"人类：{sum(1 for r in rows if r.get('host') == 'human')}",
        f"动物：{sum(1 for r in rows if r.get('host') == 'animal')}",
    ])


__all__ = ["lookup_pathogen", "pathogens_for", "category_for_pathogen", "summary_text"]
