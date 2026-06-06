# -*- coding: utf-8 -*-
"""
GHS 分类 → H/P 代码映射
用于本地危险化学品信息表仅有 hazard_category/ghs_classification_list 时推导 h_codes、p_codes。
与 hp_statement_parser 的 H_CATEGORY_MAP 等对齐，避免重复维护。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

_GHS_MAP_CACHE: Dict[str, Any] | None = None


def _load_ghs_standard_map() -> Dict[str, Any]:
    """加载 config/ghs_standard_map.json，带缓存"""
    global _GHS_MAP_CACHE
    if _GHS_MAP_CACHE is not None:
        return _GHS_MAP_CACHE
    base = Path(__file__).resolve().parent.parent
    path = base / "config" / "ghs_standard_map.json"
    if not path.exists():
        _GHS_MAP_CACHE = {"mappings": []}
        return _GHS_MAP_CACHE
    try:
        with open(path, "r", encoding="utf-8") as f:
            _GHS_MAP_CACHE = json.load(f)
    except Exception:
        _GHS_MAP_CACHE = {"mappings": []}
    return _GHS_MAP_CACHE


def map_ghs_to_h_p(ghs_classification_list: List[str]) -> Tuple[List[str], List[str]]:
    """
    从 GHS 分类列表推导 H 代码、P 代码。
    查表 + 简单规则，返回 (h_codes, p_codes)，均已去重且保持顺序。
    """
    h_codes: List[str] = []
    p_codes: List[str] = []
    seen_h: set = set()
    seen_p: set = set()
    data = _load_ghs_standard_map()
    mappings = data.get("mappings") or []
    text = " ".join(str(x).strip() for x in (ghs_classification_list or []) if x).lower()
    if not text:
        return [], []
    for rule in mappings:
        kw_list = rule.get("keywords") or []
        if not kw_list:
            continue
        if not any(kw.lower() in text for kw in kw_list):
            continue
        for c in rule.get("h_codes") or []:
            code = (c or "").strip().upper()
            if code and code not in seen_h:
                seen_h.add(code)
                h_codes.append(code)
        for c in rule.get("p_codes") or []:
            code = (c or "").strip().upper()
            if code and code not in seen_p:
                seen_p.add(code)
                p_codes.append(code)
    return h_codes, p_codes
