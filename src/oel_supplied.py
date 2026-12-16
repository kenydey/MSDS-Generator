# -*- coding: utf-8 -*-
"""用户提供的 OEL 对照数据（OSHA/NIOSH/ACGIH/GBZ）加载。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "oel_supplied_2026.json"


def _norm(s: Any) -> str:
    return re.sub(r"[\s\-_/]+", "", str(s or "").strip().upper())


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def rows_for_component(cas: str = "", name: str = "") -> List[Dict[str, str]]:
    cas_n = _norm(cas)
    name_n = _norm(name)
    out: List[Dict[str, str]] = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        row_cas = _norm(row.get("CAS No."))
        row_name = _norm(row.get("组分名称"))
        if cas_n and row_cas and row_cas == cas_n:
            out.append(dict(row))
        elif not cas_n and name_n and row_name and (name_n == row_name or name_n in row_name or row_name in name_n):
            out.append(dict(row))
    return out


def dataset_summary() -> Dict[str, Any]:
    rows = _load().get("rows") or []
    by_source: Dict[str, int] = {}
    for r in rows:
        if isinstance(r, dict):
            src = str(r.get("标准来源") or "未知")
            by_source[src] = by_source.get(src, 0) + 1
    return {"rows": len(rows), "by_source": by_source, "source": str(_load().get("source") or "")}


__all__ = ["rows_for_component", "dataset_summary"]
