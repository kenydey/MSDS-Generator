# -*- coding: utf-8 -*-
"""
hazard_calculator：无 Django/UI 的纯计算包。
对外入口：calculate_flavor_hazards(formula_list, ingredient_lookup) -> hazard_dict。
"""

from .models import FormulaLineItem, GHSIngredient, HazardAccumulator
from .tasks import (
    calculate_flavor_hazards,
    create_subhazard_dict,
    get_empty_subhazard_dict,
    get_hazard_list,
)

__all__ = [
    "calculate_flavor_hazards",
    "create_subhazard_dict",
    "FormulaLineItem",
    "get_empty_subhazard_dict",
    "get_hazard_list",
    "GHSIngredient",
    "HazardAccumulator",
]
