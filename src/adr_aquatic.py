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


def mixture_from_ingredients(ingredients: List[Dict[str, Any]]) -> Dict[str, Any]:
    """按成分分类、浓度和 M 因子自动汇总 Class 9 水生环境混合物。

    ingredients 字段：acute_category(Acute 1)、chronic_category(Chronic 1/2)、
    lc50、noec、m_factor、rapidly_degradable、concentration（%）。
    支持显式 M 因子；缺省时按 LC50/NOEC 查 ADR M 因子表。
    """
    acute1_sum = 0.0
    chronic1_sum = 0.0
    chronic2_sum = 0.0
    used = []
    warnings = []
    for item in ingredients or []:
        if not isinstance(item, dict):
            continue
        try:
            conc = float(str(item.get("concentration", 0)).replace("%", ""))
        except (TypeError, ValueError):
            continue
        if conc <= 0:
            continue
        ac = str(item.get("acute_category") or "")
        cc = str(item.get("chronic_category") or "")
        lc50 = item.get("lc50")
        noec = item.get("noec")
        rd = bool(item.get("rapidly_degradable"))
        explicit_m = item.get("m_factor")
        # 相关成分浓度门槛：Acute/Chronic 1 >=0.1%，其他 >=1%。
        if (ac == "Acute 1" or cc == "Chronic 1") and conc < 0.1:
            continue
        if ac != "Acute 1" and cc not in ("Chronic 1", "Chronic 2") and conc < 1:
            continue
        if ac == "Acute 1":
            m = int(explicit_m) if explicit_m not in (None, "") else (
                m_factor_acute(float(lc50)) if lc50 is not None else 1
            )
            acute1_sum += conc * (m or 1)
            used.append({"acute_category": ac, "concentration": conc, "m": m or 1})
        if cc == "Chronic 1":
            m = int(explicit_m) if explicit_m not in (None, "") else (
                m_factor_chronic(float(noec), rd) if noec is not None else 1
            )
            chronic1_sum += conc * (m or 1)
            used.append({"chronic_category": cc, "concentration": conc, "m": m or 1})
        elif cc == "Chronic 2":
            chronic2_sum += conc
            used.append({"chronic_category": cc, "concentration": conc, "m": 1})
        if ac != "Acute 1" and cc not in ("Chronic 1", "Chronic 2"):
            warnings.append("成分缺少可用的急/慢性水生分类")
    category = mixture_category(acute1_sum, chronic1_sum, chronic2_sum, 1.0)
    return {
        "acute1_sum": acute1_sum,
        "chronic1_sum": chronic1_sum,
        "chronic2_sum": chronic2_sum,
        "category": category,
        "ingredients": used,
        "warnings": warnings,
        "tier": "summation",
    }


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Class 9 M 因子表",
        f"急性区间：{len(_load().get('acute') or [])}",
        f"慢性区间：{len(_load().get('chronic') or [])}",
    ])


__all__ = ["m_factor_acute", "m_factor_chronic", "mixture_category", "mixture_from_ingredients", "summary_text"]
