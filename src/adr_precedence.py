# -*- coding: utf-8 -*-
"""ADR 2025 2.1.3.5.3 / 2.1.3.10 运输危险优先顺序查询。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_part2.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _class_pg(value: Any) -> Tuple[str, str]:
    if isinstance(value, (tuple, list)):
        return (str(value[0] or "").strip(), str(value[1] if len(value) > 1 else "").strip().upper())
    text = str(value or "").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)(?:,|\s)+([IVX]+)?", text)
    if not m:
        return "", ""
    return m.group(1), (m.group(2) or "").upper()


def _label(hazard_class: str, pg: str, route: str = "") -> str:
    labels = _labels(hazard_class, pg, route)
    return labels[0] if labels else ""


def _labels(hazard_class: str, pg: str, route: str = "") -> List[str]:
    c = str(hazard_class or "").strip()
    p = str(pg or "").strip().upper()
    r = str(route or "").strip().upper()
    if c == "6.1" and p in ("I", "II"):
        out = [f"{c}, {p}"]
        if r in ("ORAL", "DERMAL", "INHAL"):
            out.insert(0, f"{c}, {p} {r}")
        else:
            out.extend([f"{c}, {p} ORAL", f"{c}, {p} DERMAL", f"{c}, {p} INHAL"])
        return out
    if c == "6.1" and p == "III":
        return ["6.1, III"]
    return [f"{c}, {p}" if p else c]


def _normalize_label(label: str) -> str:
    return re.sub(r"\s+", " ", str(label or "").strip()).upper()


def cell(row_label: str, col_label: str) -> Optional[Dict[str, Any]]:
    matrix = _load().get("precedence_matrix") or {}
    rows = matrix.get("rows") or []
    cols = matrix.get("columns") or []
    # 按原表查找；有些方向没有数据，调用方会尝试转置。
    row = next((r for r in rows if _normalize_label(r) == _normalize_label(row_label)), None)
    col = next((c for c in cols if _normalize_label(c) == _normalize_label(col_label)), None)
    if not row or not col:
        return None
    return (matrix.get("cells") or {}).get(row, {}).get(col)


def resolve_cell(row_label: str, col_label: str, phase: str = "") -> Optional[Dict[str, str]]:
    value = cell(row_label, col_label)
    if not value:
        return None
    if value.get("solid") or value.get("liquid"):
        p = str(phase or "").strip().lower()
        if p == "solid":
            return value.get("solid")
        if p == "liquid":
            return value.get("liquid")
        return None
    return value.get("winner")


def resolve_candidates(
    first: Tuple[str, str],
    second: Tuple[str, str],
    phase: str = "",
    routes: Optional[Dict[str, str]] = None,
) -> Optional[Tuple[str, str]]:
    """返回两个候选中的优先类别/PG；无矩阵值时返回 None。"""
    routes = routes or {}
    a_labels = _labels(first[0], first[1], routes.get(str(first[0]), ""))
    b_labels = _labels(second[0], second[1], routes.get(str(second[0]), ""))
    for a in a_labels:
        for b in b_labels:
            for row, col in ((a, b), (b, a)):
                winner = resolve_cell(row, col, phase)
                if winner and winner.get("class") and winner.get("pg"):
                    return str(winner["class"]), str(winner["pg"])
    return None


def precedence_order() -> List[Dict[str, Any]]:
    items = ((_load().get("precedence") or {}).get("items") or [])
    return [{"letter": i.get("letter"), "text": i.get("text")} for i in items]


def precedence_rank(hazard_class: str) -> int:
    """2.1.3.5.3 的简化等级；用于矩阵没有覆盖时的保守排序。"""
    cls = str(hazard_class or "").strip()
    return {"7": 0, "1": 1, "2": 2, "3": 3, "4.1": 4, "4.2": 5, "5.2": 6, "6.1": 7, "6.2": 8}.get(cls, 9)


def order_candidates(candidates: Sequence[Tuple[str, str]], phase: str = "") -> List[Tuple[str, str]]:
    """按 ADR 2.1.3.5.3 / 2.1.3.10 做两两优先比较。

    只负责排序；无法解析的候选保持原顺序，绝不凭空选择一个未匹配结果。
    """
    items = [(str(c or "").strip(), str(p or "").strip().upper()) for c, p in candidates]
    # 插入排序，保持确定性和原始顺序作为 tie-break。
    for i in range(1, len(items)):
        current = items[i]
        j = i - 1
        while j >= 0:
            winner = resolve_candidates(items[j], current, phase)
            if winner == current:
                items[j + 1] = items[j]
                j -= 1
                continue
            if winner is None and precedence_rank(current[0]) < precedence_rank(items[j][0]):
                items[j + 1] = items[j]
                j -= 1
                continue
            break
        items[j + 1] = current
    return items


def summary_text() -> str:
    matrix = _load().get("precedence_matrix") or {}
    return "\n".join([
        "ADR 2025 2.1.3.10 优先顺序矩阵",
        f"行：{len(matrix.get('rows') or [])}",
        f"列：{len(matrix.get('columns') or [])}",
        f"2.1.3.5.3 顺序：{len(precedence_order())} 项",
    ])


__all__ = [
    "cell", "resolve_cell", "resolve_candidates", "order_candidates",
    "precedence_order", "summary_text",
]
