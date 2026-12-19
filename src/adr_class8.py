# -*- coding: utf-8 -*-
"""ADR 2025 Figure 2.2.8.1.6.3 流程图查询。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_class8_flow.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def nodes() -> List[Dict[str, Any]]:
    return [dict(n) for n in _load().get("nodes") or []]


def edges() -> List[Dict[str, Any]]:
    return [dict(e) for e in _load().get("edges") or []]


def node(node_id: str) -> Dict[str, Any]:
    for n in nodes():
        if n.get("id") == node_id:
            return n
    return {}


def classify_mixture(ingredients: List[Dict[str, Any]]) -> Dict[str, Any]:
    """执行 ADR Figure 2.2.8.1.6.3 的逐步加权计算并返回可审计 trace。"""
    from src.adr_criteria import class8_mixture_trace
    result = class8_mixture_trace(ingredients)
    result["figure"] = "2.2.8.1.6.3"
    return result


def evaluate_bridging(method: str, tested_pg: str, **kwargs: Any) -> Dict[str, Any]:
    from src.adr_criteria import class8_bridging
    return class8_bridging(method, tested_pg, **kwargs)


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Figure 2.2.8.1.6.3",
        f"节点：{len(nodes())}",
        f"边：{len(edges())}",
    ])


__all__ = ["nodes", "edges", "node", "classify_mixture", "evaluate_bridging", "summary_text"]
