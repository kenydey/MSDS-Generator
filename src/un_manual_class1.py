# -*- coding: utf-8 -*-
"""UN Manual Rev.8 Part I Class 1 试验系列/试验判据查询。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "un_manual_class1.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def paragraph(paragraph_id: str) -> Optional[Dict[str, Any]]:
    for item in _load().get("paragraphs") or []:
        if str(item.get("id") or "") == str(paragraph_id):
            return dict(item)
    return None


def test_types(series: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = _load().get("test_types") or []
    if series is None:
        return [dict(r) for r in rows]
    target = str(series)
    return [dict(r) for r in rows if str(r.get("test_series") or "") == target]


def _norm_code(code: str) -> str:
    return re.sub(r"[^0-9A-Za-z()]+", "", str(code or "")).upper()


def test_type(code: str) -> Optional[Dict[str, Any]]:
    target = _norm_code(code)
    for row in _load().get("test_types") or []:
        if _norm_code(row.get("code") or "") == target:
            return dict(row)
    return None


def criteria_for(code: str) -> List[Dict[str, Any]]:
    row = test_type(code)
    return list((row or {}).get("criteria") or [])


def figures() -> List[Dict[str, Any]]:
    return [dict(r) for r in _load().get("figures") or []]


def summary_text() -> str:
    data = _load()
    return "\n".join([
        "UN Manual Rev.8 Part I Class 1",
        f"页数：{len(data.get('pages') or [])}",
        f"段落：{len(data.get('paragraphs') or [])}",
        f"试验类型：{len(data.get('test_types') or [])}",
        f"Figure 10：{len(data.get('figures') or [])}",
    ])


__all__ = [
    "paragraph", "test_types", "test_type", "criteria_for", "figures", "summary_text",
]
