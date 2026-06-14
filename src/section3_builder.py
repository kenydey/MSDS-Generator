# -*- coding: utf-8 -*-
"""第三部分（组成/成分）行构建：成分表与 MSDS 第三节统一字段映射。"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional


def _get_str(d: Dict[str, Any], *keys: str) -> str:
    for k in keys:
        v = d.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def build_section3_rows(
    hazardous_ingredients: List[Dict[str, Any]],
    *,
    concentration_formatter: Optional[Callable[[Any], str]] = None,
) -> List[Dict[str, str]]:
    """
    将危险成分列表转为 Section3Widget 行结构。

    输出每项: chinese, english, cas, concentration, remark
    """
    rows: List[Dict[str, str]] = []
    fmt = concentration_formatter or (lambda v: str(v or "").strip())

    for ing in hazardous_ingredients or []:
        cas = _get_str(ing, "cas_number", "cas")
        if not cas:
            continue
        chinese = _get_str(ing, "chinese_name", "name_cn")
        english = _get_str(ing, "english_name", "name", "name_en")
        raw_conc = ing.get("concentration") or ing.get("mass_percent") or ""
        concentration = fmt(raw_conc)
        rows.append({
            "chinese": chinese,
            "english": english,
            "cas": cas,
            "concentration": concentration,
            "remark": _get_str(ing, "remark", "hazard_reason"),
        })
    return rows


def hazardous_from_ingredient_list(ingredients: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从成分表条目筛选危险化学品。"""
    out = []
    for ing in ingredients or []:
        status = (ing.get("hazard_status") or "").strip()
        if status == "危险化学品":
            out.append(ing)
    return out
