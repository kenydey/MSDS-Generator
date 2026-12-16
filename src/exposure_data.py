# -*- coding: utf-8 -*-
"""DNEL/PNEC 与暴露数据行整理（不联网，不伪造数据）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _rows_from_item(item: Dict[str, Any], kind: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    raw = item.get(kind) or item.get(f"{kind}_rows") or []
    if not isinstance(raw, list):
        return out
    name = str(item.get("component_name") or item.get("chinese_name") or item.get("name") or "")
    cas = str(item.get("cas_number") or item.get("cas") or "")
    for row in raw:
        if not isinstance(row, dict):
            continue
        out.append({
            "组分名称": name or str(row.get("name") or ""),
            "CAS No.": cas or str(row.get("cas") or ""),
            "数据类型": "DNEL" if kind == "dnel" else "PNEC",
            "终点": str(row.get("endpoint") or row.get("route") or row.get("media") or ""),
            "数值": str(row.get("value") or row.get("limit") or ""),
            "单位": str(row.get("unit") or ""),
            "来源": str(row.get("source") or row.get("authority") or ""),
        })
    return out


def build_exposure_rows(
    ingredients: List[Dict[str, Any]],
    prefetch: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, str]]:
    """从预取的 DNEL/PNEC 数据生成显示行。

    优先保留上游 prefetch 的 dnel/pnec 行，并合并本地 DGUV DNEL、
    NORMAN PNEC 数据；没有数值时保持为空，不猜测。
    """
    rows: List[Dict[str, str]] = []
    items = list(prefetch or [])
    for item in items:
        if not isinstance(item, dict):
            continue
        rows.extend(_rows_from_item(item, "dnel"))
        rows.extend(_rows_from_item(item, "pnec"))
    # 本地数据：DGUV DNEL 吸入 + NORMAN PNEC；中英文名称一起用于匹配。
    for ing in ingredients or []:
        if not isinstance(ing, dict):
            continue
        cas = str(ing.get("cas_number") or ing.get("cas") or "")
        cn_name = str(ing.get("chinese_name") or "")
        en_name = str(ing.get("english_name") or "")
        name = " ".join(x for x in (cn_name, en_name) if x).strip()
        for module_name in ("dnel_library", "pnec_library"):
            try:
                mod = __import__(f"src.{module_name}", fromlist=["rows_for_component"])
                rows.extend(mod.rows_for_component(cas, name))
            except Exception:
                pass
    seen = set()
    out: List[Dict[str, str]] = []
    for row in rows:
        key = tuple(str(row.get(k) or "") for k in ("组分名称", "CAS No.", "数据类型", "终点", "数值", "单位", "来源"))
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


__all__ = ["build_exposure_rows"]
