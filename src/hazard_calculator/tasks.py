# -*- coding: utf-8 -*-
"""
hazard_calculator 主入口：无 Django/xlrd 依赖。
calculate_flavor_hazards(formula_list, ingredient_lookup) 为对外 API。
"""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any, Callable, Dict, List, Union

from hazard_calculator.models import GHSIngredient, HazardAccumulator
from hazard_calculator.utils import acute_toxicity_list
from hazard_calculator.hazards import hazard_class_list


def _normalize_fli(fli: Any) -> tuple:
    """formula_list 项 → (cas, weight)。支持 (cas, weight) 或带 .cas/.weight 的对象。"""
    if isinstance(fli, (list, tuple)) and len(fli) >= 2:
        return (str(fli[0]).strip(), Decimal(str(fli[1])))
    cas = getattr(fli, "cas", None) or ""
    w = getattr(fli, "weight", None) or 0
    return (str(cas).strip(), Decimal(str(w)))


def _get_ingredient(ingredient_lookup: Union[Callable[[str], GHSIngredient], Dict[str, GHSIngredient]], cas: str) -> GHSIngredient | None:
    """按 CAS 从 ingredient_lookup 取成分；取不到返回 None。"""
    if callable(ingredient_lookup):
        return ingredient_lookup(cas)
    return ingredient_lookup.get(cas) if isinstance(ingredient_lookup, dict) else None


empty_subhazard_dict: Dict[str, Any] = {}


def get_empty_subhazard_dict() -> Dict[str, Any]:
    """
    返回空 subhazard_dict 的副本；首次执行时根据 hazard_class_list 初始化所有键为 0。
    """
    global empty_subhazard_dict
    if empty_subhazard_dict:
        return copy.copy(empty_subhazard_dict)
    for HazardClass in hazard_class_list:
        keys_to_add = HazardClass.get_subhazard_dict_keys()
        for key in keys_to_add:
            empty_subhazard_dict[key] = 0
    return copy.copy(empty_subhazard_dict)


def create_subhazard_dict(
    formula_list: List[Any],
    ingredient_lookup: Union[Callable[[str], GHSIngredient], Dict[str, GHSIngredient]],
) -> Dict[str, Any]:
    """
    根据配方（CAS + 质量）与成分查找表，构建 subhazard_dict（各子危害权重累加 + total_weight）。
    formula_list: List[(cas, weight)] 或 List[FormulaLineItem]。
    ingredient_lookup: callable(cas) -> GHSIngredient 或 dict[cas] -> GHSIngredient。
    """
    total_weight = sum(_normalize_fli(fli)[1] for fli in formula_list)
    hazard_dict = get_empty_subhazard_dict()
    hazard_dict["total_weight"] = total_weight
    if total_weight <= 0:
        return hazard_dict
    for fli in formula_list:
        cas, weight = _normalize_fli(fli)
        if not cas:
            continue
        ingredient = _get_ingredient(ingredient_lookup, cas)
        if ingredient is None:
            continue
        for HazardClass in hazard_class_list:
            weights_to_add = HazardClass.add_weight_to_subhazard_dict(ingredient, weight, total_weight)
            for key in weights_to_add:
                hazard_dict[key] = hazard_dict.get(key, 0) + weights_to_add[key]
    return hazard_dict


def calculate_flavor_hazards(
    formula_list: List[Any],
    ingredient_lookup: Union[Callable[[str], GHSIngredient], Dict[str, GHSIngredient]],
) -> Dict[str, Any]:
    """
    主入口：根据配方与成分查找表计算混合物 GHS 危害分类与 LD50。
    返回与 HazardAccumulator.get_hazard_dict() 一致的字典。
    """
    subhazard_dict = create_subhazard_dict(formula_list, ingredient_lookup)
    accumulator = HazardAccumulator(subhazard_dict)
    return accumulator.get_hazard_dict()


def get_hazard_list(
    formula_list: List[Any],
    ingredient_lookup: Union[Callable[[str], GHSIngredient], Dict[str, GHSIngredient]],
) -> List[tuple]:
    """
    与 calculate_flavor_hazards 等价，但返回列表形式（便于控制顺序、含 LD50 四舍五入）。
    """
    subhazard_dict = create_subhazard_dict(formula_list, ingredient_lookup)
    accumulator = HazardAccumulator(subhazard_dict)
    return accumulator.get_hazard_list()
