# -*- coding: utf-8 -*-
"""
Refinery：多源 merged 数据冲突与合并，输出每成分的 GHSHazardInput，供 RuleBasedEngine 与 CalcEngineAdapter 使用。
合并策略：按优先级（本地 > ECHA > EPA > PubChem）只补缺失，不覆盖已有值；或“更严格”覆盖（可配置）。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Union

from src.models import GHSHazardInput


# 合并时考虑的字段（毒理/生态/GHS），与 GHSHazardInput.from_merged 所用 merged 键一致
_MERGE_KEYS = [
    "ld50_oral", "ld50_dermal", "lc50_inhalation",
    "detailed_oral", "detailed_dermal", "detailed_inhalation",
    "ghs_classification_list", "ghs_classification", "h_codes", "p_codes",
    "standard_name", "name", "english_name", "inchi_key",
]


def _merge_two(left: Dict[str, Any], right: Dict[str, Any], only_fill_missing: bool = True) -> Dict[str, Any]:
    """将 right 合并进 left；only_fill_missing 时仅当 left 中该键为空才用 right 的值。"""
    out = dict(left)
    for k in _MERGE_KEYS:
        if k not in right:
            continue
        rv = right.get(k)
        if rv is None or (isinstance(rv, (str, list)) and not rv):
            continue
        if only_fill_missing:
            lv = out.get(k)
            if lv is not None and (not isinstance(lv, (str, list)) or lv):
                continue
        out[k] = rv
    return out


def merge_sources(
    list_of_merged: List[Dict[str, Any]],
    priority_order: Optional[List[str]] = None,
    only_fill_missing: bool = True,
) -> Dict[str, Any]:
    """
    将多个 merged 按优先级合并为一个。priority_order 为 source 标识列表（如 ["local", "echa", "epa", "pubchem"]），
    若 merged 带 _source 或 _sources_used，则按该顺序优先取非空字段；否则按 list_of_merged 顺序（先出现的优先）。
    """
    if not list_of_merged:
        return {}
    if len(list_of_merged) == 1:
        return dict(list_of_merged[0])
    acc = {}
    order = priority_order or []
    # 按 priority_order 排序；无 tag 的放最后
    def _key(d: Dict) -> int:
        src = d.get("_source") or (d.get("_sources_used") or [None])[0]
        if src and src in order:
            return order.index(src)
        return len(order)
    sorted_list = sorted(list_of_merged, key=_key)
    for m in sorted_list:
        acc = _merge_two(acc, m, only_fill_missing=only_fill_missing)
    return acc


class Refinery:
    """
    多源 merged → 每成分 GHSHazardInput。
    若每成分仅一个 merged（如 orchestrate_data_retrieval 结果），直接 from_merged；
    若每成分多源，则先 merge_sources 再 from_merged。
    """

    def __init__(self, only_fill_missing: bool = True, priority_order: Optional[List[str]] = None):
        self.only_fill_missing = only_fill_missing
        self.priority_order = priority_order or ["local", "echa", "epa", "pubchem", "chemicals"]

    def to_ghs_inputs(
        self,
        ingredients: List[Any],
        per_ingredient_merged: Optional[List[Any]] = None,
    ) -> List[GHSHazardInput]:
        """
        成分表 + 每成分 merged（或每成分多源 list of dict）→ List[GHSHazardInput]。
        ingredients: 每项为 dict（含 cas_number, concentration）或 (cas, weight)。
        per_ingredient_merged: 与 ingredients 等长，每项为一个 merged dict，或 list of merged dict（多源时先 merge_sources）。
        """
        per = per_ingredient_merged or []
        out: List[GHSHazardInput] = []
        for i, ing in enumerate(ingredients or []):
            cas = ""
            weight: Optional[Union[float, Decimal, str]] = None
            if isinstance(ing, (list, tuple)) and len(ing) >= 2:
                cas = str(ing[0]).strip()
                weight = ing[1]
            elif isinstance(ing, dict):
                cas = (ing.get("cas_number") or ing.get("cas") or "").strip()
                c = ing.get("concentration")
                if c is not None:
                    weight = str(c).replace("%", "").strip() or None
            else:
                continue
            if not cas:
                continue
            raw = per[i] if i < len(per) else None
            if isinstance(raw, list) and raw:
                merged = merge_sources(raw, self.priority_order, self.only_fill_missing)
            elif isinstance(raw, dict):
                merged = raw
            else:
                merged = {}
            out.append(GHSHazardInput.from_merged(cas, weight, merged))
        return out
