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

    优先用统一分类解析器按“类别 + 类别号 + 途径”精确匹配，解决旧配置中
    “any(keyword in text)”导致 Acute Tox. 4 同时输出 H300/H301/H302 的
    串码问题。解析不了的文本才退回旧配置表。
    """
    h_codes: List[str] = []
    p_codes: List[str] = []
    seen_h: set = set()
    seen_p: set = set()
    classifications = [str(x).strip() for x in (ghs_classification_list or []) if str(x).strip()]
    if not classifications:
        return [], []

    def _add_h(code: str) -> None:
        code = (code or "").strip()
        if code and code.upper() not in seen_h:
            seen_h.add(code.upper())
            h_codes.append(code)

    def _add_p(code: str) -> None:
        code = (code or "").strip()
        if code and code.upper() not in seen_p:
            seen_p.add(code.upper())
            p_codes.append(code)

    try:
        from src.classification.rules import parse_classification_entry, p_codes_for_h
        parsed_any = False
        for text in classifications:
            entries = parse_classification_entry(text)
            if not entries:
                continue
            parsed_any = True
            for e in entries:
                for h in e.get("h_codes") or []:
                    _add_h(h)
        if parsed_any:
            for p in p_codes_for_h(h_codes):
                _add_p(p)
            return h_codes, p_codes
    except Exception:
        pass

    # 兼容旧配置：只对无法解析的文本使用关键词匹配，并保留其 H/P。
    data = _load_ghs_standard_map()
    mappings = data.get("mappings") or []
    text = " ".join(classifications).lower()
    for rule in mappings:
        kw_list = rule.get("keywords") or []
        if not kw_list:
            continue
        if not any(kw.lower() in text for kw in kw_list):
            continue
        for c in rule.get("h_codes") or []:
            _add_h((c or "").strip().upper())
        for c in rule.get("p_codes") or []:
            _add_p((c or "").strip().upper())
    return h_codes, p_codes
