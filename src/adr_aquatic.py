# -*- coding: utf-8 -*-
"""ADR 2025 Class 9 水生环境 M 因子与混合物分类辅助。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_aquatic_m_factors.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def m_factor_acute(lc50: Optional[float]) -> Optional[int]:
    if lc50 is None:
        return None
    for row in _load().get("acute") or []:
        if row["min_exclusive"] < lc50 <= row["max_inclusive"]:
            return int(row["m"])
    if lc50 <= 0:
        return None
    return 1


def m_factor_chronic(noec: Optional[float], rapidly_degradable: bool = False) -> Optional[int]:
    if noec is None:
        return None
    for row in _load().get("chronic") or []:
        if row["min_exclusive"] < noec <= row["max_inclusive"]:
            return int(row["m_rd"] if rapidly_degradable else row["m_nrd"])
    if noec <= 0:
        return None
    return 1


def mixture_category(acute_sum: Optional[float], chronic1_sum: Optional[float],
                     chronic2_sum: Optional[float], m_factor: Optional[float] = 1.0) -> str:
    m = 1.0 if m_factor is None else float(m_factor)
    if acute_sum is not None and float(acute_sum) * m >= 25:
        return "Acute 1"
    if chronic1_sum is not None and float(chronic1_sum) * m >= 25:
        return "Chronic 1"
    if chronic1_sum is not None and chronic2_sum is not None:
        if float(chronic1_sum) * m * 10 + float(chronic2_sum) >= 25:
            return "Chronic 2"
    return ""


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Class 9 M 因子表",
        f"急性区间：{len(_load().get('acute') or [])}",
        f"慢性区间：{len(_load().get('chronic') or [])}",
    ])


__all__ = ["m_factor_acute", "m_factor_chronic", "mixture_category", "summary_text"]
