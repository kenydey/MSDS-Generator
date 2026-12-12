# -*- coding: utf-8 -*-
"""
GHSAdapter：将本项目成分数据转为 hazard_calculator 所需输入，
并映射 hazard_calculator 的 hazard_dict 输出为本项目 GHS 分类字符串列表。
供 core_engine.CalcEngineAdapter 使用。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional, Union

from src.models import GHSHazardInput


# hazard_calculator get_hazard_dict() 的 (hazard_field, value) -> 本项目 GHS 分类字符串（与 ghs_regulation_engine 命名一致）
# value 为 "No" 或空则不加入列表
HAZARD_DICT_TO_GHS_CLASS = {
    ("acute_hazard_oral", "1"): "Acute Tox. 1",
    ("acute_hazard_oral", "2"): "Acute Tox. 2",
    ("acute_hazard_oral", "3"): "Acute Tox. 3",
    ("acute_hazard_oral", "4"): "Acute Tox. 4",
    ("acute_hazard_oral", "5"): "Acute Tox. 5",
    ("acute_hazard_dermal", "1"): "Acute Tox. 1",
    ("acute_hazard_dermal", "2"): "Acute Tox. 2",
    ("acute_hazard_dermal", "3"): "Acute Tox. 3",
    ("acute_hazard_dermal", "4"): "Acute Tox. 4",
    ("acute_hazard_dermal", "5"): "Acute Tox. 5",
    ("acute_hazard_gases", "1"): "Acute Tox. 1",
    ("acute_hazard_gases", "2"): "Acute Tox. 2",
    ("acute_hazard_gases", "3"): "Acute Tox. 3",
    ("acute_hazard_gases", "4"): "Acute Tox. 4",
    ("acute_hazard_gases", "5"): "Acute Tox. 5",
    ("acute_hazard_vapors", "1"): "Acute Tox. 1",
    ("acute_hazard_vapors", "2"): "Acute Tox. 2",
    ("acute_hazard_vapors", "3"): "Acute Tox. 3",
    ("acute_hazard_vapors", "4"): "Acute Tox. 4",
    ("acute_hazard_vapors", "5"): "Acute Tox. 5",
    ("acute_hazard_dusts_mists", "1"): "Acute Tox. 1",
    ("acute_hazard_dusts_mists", "2"): "Acute Tox. 2",
    ("acute_hazard_dusts_mists", "3"): "Acute Tox. 3",
    ("acute_hazard_dusts_mists", "4"): "Acute Tox. 4",
    ("acute_hazard_dusts_mists", "5"): "Acute Tox. 5",
    ("skin_corrosion_hazard", "1A"): "Skin Corr. 1A",
    ("skin_corrosion_hazard", "1B"): "Skin Corr. 1B",
    ("skin_corrosion_hazard", "1C"): "Skin Corr. 1C",
    ("skin_corrosion_hazard", "1"): "Skin Corr. 1",
    ("skin_corrosion_hazard", "2"): "Skin Corr. 2",
    ("skin_corrosion_hazard", "3"): "Skin Corr. 3",
    ("eye_damage_hazard", "1"): "Eye Dam. 1",
    ("eye_damage_hazard", "2A"): "Eye Dam. 2A",
    ("eye_damage_hazard", "2B"): "Eye Dam. 2B",
    ("eye_damage_hazard", "2"): "Eye Irrit. 2",
    ("germ_cell_mutagenicity_hazard", "1A"): "Muta. 1A",
    ("germ_cell_mutagenicity_hazard", "1B"): "Muta. 1B",
    ("germ_cell_mutagenicity_hazard", "1"): "Muta. 1",
    ("germ_cell_mutagenicity_hazard", "2"): "Muta. 2",
    ("carcinogenicity_hazard", "1A"): "Carc. 1A",
    ("carcinogenicity_hazard", "1B"): "Carc. 1B",
    ("carcinogenicity_hazard", "1"): "Carc. 1",
    ("carcinogenicity_hazard", "2"): "Carc. 2",
    ("reproductive_hazard", "1A"): "Repr. 1A",
    ("reproductive_hazard", "1B"): "Repr. 1B",
    ("reproductive_hazard", "1"): "Repr. 1",
    ("reproductive_hazard", "2"): "Repr. 2",
    ("reproductive_hazard", "3"): "Repr. 3",
    ("skin_sensitization_hazard", "1A"): "Skin Sens. 1A",
    ("skin_sensitization_hazard", "1B"): "Skin Sens. 1B",
    ("skin_sensitization_hazard", "1"): "Skin Sens. 1",
    ("tost_single_hazard", "1"): "STOT SE 1",
    ("tost_single_hazard", "2"): "STOT SE 2",
    ("tost_single_hazard", "3"): "STOT SE 3",
    ("tost_single_hazard", "3-NE"): "STOT SE 3",
    ("tost_single_hazard", "3-RI"): "STOT SE 3",
    ("tost_single_hazard", "3-NE, 3-RI"): "STOT SE 3",
    ("tost_repeat_hazard", "1"): "STOT RE 1",
    ("tost_repeat_hazard", "2"): "STOT RE 2",
    ("respiratory_hazard", "1A"): "Resp. Sens. 1A",
    ("respiratory_hazard", "1B"): "Resp. Sens. 1B",
    ("respiratory_hazard", "1"): "Resp. Sens. 1",
    ("aspiration_hazard", "1"): "Asp. Tox. 1",
}


def hazard_dict_to_ghs_classification_list(hazard_dict: Dict[str, Any]) -> List[str]:
    """
    将 hazard_calculator get_hazard_dict() 的输出映射为本项目 GHS 分类列表。
    跳过 'No'、空字符串及 LD50 键（oral_ld50 等仅内部使用）。
    """
    ld50_keys = {"oral_ld50", "dermal_ld50", "gases_ld50", "vapors_ld50", "dusts_mists_ld50", "total_weight"}
    out: List[str] = []
    seen: set = set()
    for key, val in hazard_dict.items():
        if key in ld50_keys or val is None:
            continue
        v = (str(val).strip() if val is not None else "").strip()
        if not v or v.upper() == "NO":
            continue
        ghs_class = HAZARD_DICT_TO_GHS_CLASS.get((key, v))
        if ghs_class and ghs_class not in seen:
            seen.add(ghs_class)
            out.append(ghs_class)
    return out


def _parse_weight(ing: Any, default_total: float = 100.0) -> float:
    """从成分 dict 或 GHSHazardInput 取质量分数；缺省按等权或 0。"""
    if hasattr(ing, "concentration"):
        s = str(getattr(ing, "concentration", "") or "").replace("%", "").strip()
    else:
        s = str((ing.get("concentration") if isinstance(ing, dict) else "") or "").replace("%", "").strip()
    if not s:
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _to_ghs_input(ing: Any, cas: str, merged: Optional[Dict[str, Any]] = None) -> GHSHazardInput:
    """将成分项转为 GHSHazardInput；若已是 GHSHazardInput 则直接返回或复制。"""
    if isinstance(ing, GHSHazardInput):
        return ing
    if isinstance(ing, dict):
        cas = (ing.get("cas_number") or ing.get("cas") or cas or "").strip()
        merged = ing.get("merged") or ing
        return GHSHazardInput.from_merged(cas, None, merged)
    return GHSHazardInput.from_merged(cas, None, merged or {})


class GHSAdapter:
    """
    将本项目成分列表转为 hazard_calculator 的 formula_list + ingredient_lookup，
    调用 calculate_flavor_hazards，并将 hazard_dict 映射为 GHS 分类列表。
    """

    def __init__(self, default_total: float = 100.0):
        self.default_total = default_total

    def build_formula_list_and_lookup(
        self,
        ingredients: List[Any],
        per_ingredient_merged: Optional[List[Dict[str, Any]]] = None,
    ) -> tuple:
        """
        从成分表（每项为 dict 含 cas_number/concentration 或 GHSHazardInput）及可选的每成分 merged，
        构建 (formula_list, ingredient_lookup)。
        formula_list: List[(cas, weight)]，weight 为质量分数（可总和 100 或 1.0）。
        ingredient_lookup: Dict[str, GHSIngredient]。
        """
        from src.hazard_calculator.models import GHSIngredient

        formula_list: List[tuple] = []
        lookup: Dict[str, Any] = {}
        per = per_ingredient_merged or []
        for i, ing in enumerate(ingredients or []):
            cas = ""
            if isinstance(ing, dict):
                cas = (ing.get("cas_number") or ing.get("cas") or "").strip()
            elif hasattr(ing, "cas_number"):
                cas = (getattr(ing, "cas_number", "") or "").strip()
            elif hasattr(ing, "cas"):
                cas = (getattr(ing, "cas", "") or "").strip()
            if not cas:
                continue
            merged = per[i] if i < len(per) else (ing.get("merged") if isinstance(ing, dict) else None)
            ghs_in = _to_ghs_input(ing, cas, merged)
            weight = _parse_weight(ing, self.default_total)
            if isinstance(ing, dict) and "weight" in ing:
                w = ing["weight"]
                if w is not None:
                    weight = float(w) if isinstance(w, (int, float)) else float(str(w))
            formula_list.append((cas, Decimal(str(weight)) if weight else Decimal("0")))
            lookup[cas] = ghs_in.to_ghs_ingredient()
        return formula_list, lookup

    def run(
        self,
        ingredients: List[Any],
        per_ingredient_merged: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        执行计算：成分表 → formula_list + ingredient_lookup → calculate_flavor_hazards → hazard_dict，
        再映射为 ghs_classification_list。返回与 RuleBasedEngine 一致的结构，便于下游统一：
        - ghs_classification_list: List[str]
        - hazard_dict: 原始 hazard_calculator 输出（含 LD50 等）
        """
        from src.hazard_calculator import calculate_flavor_hazards

        formula_list, ingredient_lookup = self.build_formula_list_and_lookup(ingredients, per_ingredient_merged)
        if not formula_list or not ingredient_lookup:
            return {"ghs_classification_list": [], "hazard_dict": {}}
        hazard_dict = calculate_flavor_hazards(formula_list, ingredient_lookup)
        ghs_list = hazard_dict_to_ghs_classification_list(hazard_dict)
        return {"ghs_classification_list": ghs_list, "hazard_dict": hazard_dict}
