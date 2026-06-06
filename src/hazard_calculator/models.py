# -*- coding: utf-8 -*-
"""
hazard_calculator 纯计算模型：无 Django 依赖。
GHSIngredient / FormulaLineItem 为普通类，HazardAccumulator 为混合物 GHS 计算核心。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Callable, Dict, List, Union


class GHSIngredient:
    """
    单成分 GHS 危害数据（供 create_subhazard_dict 使用）。
    仅保留计算所需属性，默认空字符串或 None；支持 getattr(ingredient, hazard_field)。
    """

    def __init__(
        self,
        cas: str = "",
        name: str = "",
        oral_ld50: Union[Decimal, float, None] = None,
        dermal_ld50: Union[Decimal, float, None] = None,
        gases_ld50: Union[Decimal, float, None] = None,
        vapors_ld50: Union[Decimal, float, None] = None,
        dusts_mists_ld50: Union[Decimal, float, None] = None,
        acute_hazard_oral: str = "",
        acute_hazard_dermal: str = "",
        acute_hazard_gases: str = "",
        acute_hazard_vapors: str = "",
        acute_hazard_dusts_mists: str = "",
        skin_corrosion_hazard: str = "",
        eye_damage_hazard: str = "",
        germ_cell_mutagenicity_hazard: str = "",
        carcinogenicity_hazard: str = "",
        reproductive_hazard: str = "",
        skin_sensitization_hazard: str = "",
        tost_single_hazard: str = "",
        tost_repeat_hazard: str = "",
        respiratory_hazard: str = "",
        aspiration_hazard: str = "",
        **kwargs: Any,
    ):
        self.cas = cas or ""
        self.name = name or ""
        self.oral_ld50 = oral_ld50
        self.dermal_ld50 = dermal_ld50
        self.gases_ld50 = gases_ld50
        self.vapors_ld50 = vapors_ld50
        self.dusts_mists_ld50 = dusts_mists_ld50
        self.acute_hazard_oral = (acute_hazard_oral or "").strip()
        self.acute_hazard_dermal = (acute_hazard_dermal or "").strip()
        self.acute_hazard_gases = (acute_hazard_gases or "").strip()
        self.acute_hazard_vapors = (acute_hazard_vapors or "").strip()
        self.acute_hazard_dusts_mists = (acute_hazard_dusts_mists or "").strip()
        self.skin_corrosion_hazard = (skin_corrosion_hazard or "").strip()
        self.eye_damage_hazard = (eye_damage_hazard or "").strip()
        self.germ_cell_mutagenicity_hazard = (germ_cell_mutagenicity_hazard or "").strip()
        self.carcinogenicity_hazard = (carcinogenicity_hazard or "").strip()
        self.reproductive_hazard = (reproductive_hazard or "").strip()
        self.skin_sensitization_hazard = (skin_sensitization_hazard or "").strip()
        self.tost_single_hazard = (tost_single_hazard or "").strip()
        self.tost_repeat_hazard = (tost_repeat_hazard or "").strip()
        self.respiratory_hazard = (respiratory_hazard or "").strip()
        self.aspiration_hazard = (aspiration_hazard or "").strip()
        for k, v in kwargs.items():
            setattr(self, k, v)


class FormulaLineItem:
    """配方行：CAS + 质量（用于混合物计算）。"""

    __slots__ = ("cas", "weight")

    def __init__(self, cas: str, weight: Union[Decimal, float]):
        self.cas = (cas or "").strip()
        self.weight = Decimal(str(weight)) if weight is not None else Decimal("0")


def _ensure_decimal(x: Any) -> Decimal:
    if x is None:
        return Decimal("0")
    if isinstance(x, Decimal):
        return x
    try:
        return Decimal(str(x))
    except Exception:
        return Decimal("0")


from hazard_calculator.utils import acute_toxicity_list  # noqa: E402


class HazardAccumulator:
    """
    输入：subhazard_dict（各子危害权重累加 + total_weight）
    输出：基于阈值计算得到的最终混合物 GHS 危害分类与 LD50。
    """

    def __init__(self, subhazard_dict: Dict[str, Any]):
        self.subhazard_dict = subhazard_dict
        self.total_weight = _ensure_decimal(subhazard_dict.get("total_weight", 0))
        self.calculate_ld50s()

    @property
    def skin_corrosion_hazard(self) -> str:
        skin_1 = (
            self.subhazard_dict.get("skin_corrosion_hazard_1A", 0)
            + self.subhazard_dict.get("skin_corrosion_hazard_1B", 0)
            + self.subhazard_dict.get("skin_corrosion_hazard_1C", 0)
        )
        skin_2 = self.subhazard_dict.get("skin_corrosion_hazard_2", 0)
        if self.total_weight <= 0:
            return "No"
        if skin_1 / self.total_weight * 100 >= Decimal("5.0"):
            if self.subhazard_dict.get("skin_corrosion_hazard_1A", 0) >= 0:
                return "1A"
            elif self.subhazard_dict.get("skin_corrosion_hazard_1B", 0) >= 0:
                return "1B"
            else:
                return "1C"
        elif (10 * skin_1 + skin_2) / self.total_weight * 100 >= Decimal("10.0"):
            return "2"
        return "No"

    @property
    def eye_damage_hazard(self) -> str:
        skin_corrosion_1 = (
            self.subhazard_dict.get("skin_corrosion_hazard_1A", 0)
            + self.subhazard_dict.get("skin_corrosion_hazard_1B", 0)
            + self.subhazard_dict.get("skin_corrosion_hazard_1C", 0)
        )
        eye_damage_1 = self.subhazard_dict.get("eye_damage_hazard_1", 0)
        eye_damage_2 = (
            self.subhazard_dict.get("eye_damage_hazard_2A", 0)
            + self.subhazard_dict.get("eye_damage_hazard_2B", 0)
        )
        if self.total_weight <= 0:
            return "No"
        if (skin_corrosion_1 + eye_damage_1) / self.total_weight * 100 >= Decimal("3.0"):
            return "1"
        if (10 * (skin_corrosion_1 + eye_damage_1) + eye_damage_2) / self.total_weight * 100 >= Decimal("10.0"):
            if skin_corrosion_1 + eye_damage_1 + self.subhazard_dict.get("eye_damage_hazard_2A", 0) == 0:
                return "2B"
            return "2A"
        return "No"

    @property
    def germ_cell_mutagenicity_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        if self.subhazard_dict.get("germ_cell_mutagenicity_hazard_1A", 0) / self.total_weight * 100 >= Decimal("0.1"):
            return "1A"
        if self.subhazard_dict.get("germ_cell_mutagenicity_hazard_1B", 0) / self.total_weight * 100 >= Decimal("0.1"):
            return "1B"
        if self.subhazard_dict.get("germ_cell_mutagenicity_hazard_2", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "2"
        return "No"

    @property
    def carcinogenicity_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        c1 = self.subhazard_dict.get("carcinogenicity_hazard_1A", 0) + self.subhazard_dict.get("carcinogenicity_hazard_1B", 0)
        if c1 / self.total_weight * 100 >= Decimal("0.1"):
            if self.subhazard_dict.get("carcinogenicity_hazard_1A", 0) >= 0:
                return "1A"
            return "1B"
        if self.subhazard_dict.get("carcinogenicity_hazard_2", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "2"
        return "No"

    @property
    def reproductive_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        r1 = self.subhazard_dict.get("reproductive_hazard_1A", 0) + self.subhazard_dict.get("reproductive_hazard_1B", 0)
        if r1 / self.total_weight * 100 >= Decimal("0.1"):
            if self.subhazard_dict.get("reproductive_hazard_1A", 0) >= 0:
                return "1A"
            return "1B"
        if self.subhazard_dict.get("reproductive_hazard_2", 0) / self.total_weight * 100 >= Decimal("0.1"):
            return "2"
        if self.subhazard_dict.get("reproductive_hazard_3", 0) / self.total_weight * 100 >= Decimal("0.1"):
            return "3"
        return "No"

    @property
    def tost_single_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        tost3_ne = (
            self.subhazard_dict.get("tost_single_hazard_3-NE, 3-RI", 0)
            + self.subhazard_dict.get("tost_single_hazard_3-NE", 0)
        )
        tost3_ri = (
            self.subhazard_dict.get("tost_single_hazard_3-NE, 3-RI", 0)
            + self.subhazard_dict.get("tost_single_hazard_3-RI", 0)
        )
        if self.subhazard_dict.get("tost_single_hazard_1", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "1"
        if self.subhazard_dict.get("tost_single_hazard_2", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "2"
        if tost3_ne / self.total_weight * 100 >= Decimal("20.0") or tost3_ri / self.total_weight * 100 >= Decimal("20.0"):
            if tost3_ne / self.total_weight * 100 >= Decimal("20.0") and tost3_ri / self.total_weight * 100 >= Decimal("20.0"):
                return "3-NE, 3-RI"
            if tost3_ne / self.total_weight * 100 >= Decimal("20.0"):
                return "3-NE"
            if tost3_ri / self.total_weight * 100 >= Decimal("20.0"):
                return "3-RI"
        return "No"

    @property
    def tost_repeat_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        if self.subhazard_dict.get("tost_repeat_hazard_1", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "1"
        if self.subhazard_dict.get("tost_repeat_hazard_2", 0) / self.total_weight * 100 >= Decimal("1.0"):
            return "2"
        return "No"

    @property
    def respiratory_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        r1 = self.subhazard_dict.get("respiratory_hazard_1A", 0) + self.subhazard_dict.get("respiratory_hazard_1B", 0)
        if r1 / self.total_weight * 100 >= Decimal("0.1"):
            if self.subhazard_dict.get("respiratory_hazard_1A", 0) / self.total_weight * 100 >= Decimal("0.1"):
                return "1A"
            if self.subhazard_dict.get("respiratory_hazard_1B", 0) / self.total_weight * 100 >= Decimal("1.0"):
                return "1B"
            return "1"
        return "No"

    @property
    def skin_sensitization_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        s1 = self.subhazard_dict.get("skin_sensitization_hazard_1A", 0) + self.subhazard_dict.get("skin_sensitization_hazard_1B", 0)
        if s1 / self.total_weight * 100 >= Decimal("0.1"):
            if self.subhazard_dict.get("skin_sensitization_hazard_1A", 0) / self.total_weight * 100 >= Decimal("0.1"):
                return "1A"
            if self.subhazard_dict.get("skin_sensitization_hazard_1B", 0) / self.total_weight * 100 >= Decimal("1.0"):
                return "1B"
            return "1"
        return "No"

    @property
    def aspiration_hazard(self) -> str:
        if self.total_weight <= 0:
            return "No"
        if self.subhazard_dict.get("aspiration_hazard_1", 0) / self.total_weight * 100 >= Decimal("10.0"):
            return "1"
        return "No"

    @property
    def acute_hazard_oral(self) -> str:
        oral_ld50 = self.subhazard_dict.get("oral_ld50")
        if oral_ld50 is None:
            return "No"
        try:
            v = float(oral_ld50)
        except (TypeError, ValueError):
            return "No"
        if 0 < v <= 5:
            return "1"
        if 5 < v <= 50:
            return "2"
        if 50 < v <= 300:
            return "3"
        if 300 < v <= 2000:
            return "4"
        return "No"

    @property
    def acute_hazard_dermal(self) -> str:
        dermal_ld50 = self.subhazard_dict.get("dermal_ld50")
        if dermal_ld50 is None:
            return "No"
        try:
            v = float(dermal_ld50)
        except (TypeError, ValueError):
            return "No"
        if 0 < v <= 50:
            return "1"
        if 50 < v <= 200:
            return "2"
        if 200 < v <= 1000:
            return "3"
        if 1000 < v <= 2000:
            return "4"
        return "No"

    @property
    def acute_hazard_gases(self) -> str:
        gases_ld50 = self.subhazard_dict.get("gases_ld50")
        if gases_ld50 is None:
            return "No"
        try:
            v = float(gases_ld50)
        except (TypeError, ValueError):
            return "No"
        if 0 < v <= 100:
            return "1"
        if 100 < v <= 500:
            return "2"
        if 500 < v <= 2500:
            return "3"
        if 2500 < v <= 20000:
            return "4"
        return "No"

    @property
    def acute_hazard_vapors(self) -> str:
        vapors_ld50 = self.subhazard_dict.get("vapors_ld50")
        if vapors_ld50 is None:
            return "No"
        try:
            v = float(vapors_ld50)
        except (TypeError, ValueError):
            return "No"
        if 0 < v <= 0.5:
            return "1"
        if 0.5 < v <= 2.0:
            return "2"
        if 2.0 < v <= 10.0:
            return "3"
        if 10.0 < v <= 20.0:
            return "4"
        return "No"

    @property
    def acute_hazard_dusts_mists(self) -> str:
        dusts_mists_ld50 = self.subhazard_dict.get("dusts_mists_ld50")
        if dusts_mists_ld50 is None:
            return "No"
        try:
            v = float(dusts_mists_ld50)
        except (TypeError, ValueError):
            return "No"
        if 0 < v <= 0.05:
            return "1"
        if 0.05 < v <= 0.5:
            return "2"
        if 0.5 < v <= 1.0:
            return "3"
        if 1.0 < v <= 5.0:
            return "4"
        return "No"

    def calculate_ld50s(self) -> None:
        for acute_hazard, ld50_property, unknown_weight_key, max_ld50 in acute_toxicity_list:
            try:
                tw = self.total_weight
                unk = _ensure_decimal(self.subhazard_dict.get(unknown_weight_key, 0))
                sigma = _ensure_decimal(self.subhazard_dict.get(acute_hazard, 0))
                if sigma <= 0:
                    ld50 = None
                else:
                    ld50 = (tw - unk) / sigma
            except Exception:
                ld50 = None
            self.subhazard_dict[ld50_property] = ld50

    def get_hazard_dict(self) -> Dict[str, Any]:
        from hazard_calculator.hazards import hazard_class_list  # noqa: E402

        hazard_dict: Dict[str, Any] = {}
        for HazardClass in hazard_class_list:
            hazard_key = HazardClass.hazard_field
            hazard_dict[hazard_key] = getattr(self, hazard_key)
            ld50_key = getattr(HazardClass, "ld50_field", None)
            if ld50_key is not None and getattr(self, hazard_key) != "No":
                hazard_dict[ld50_key] = self.subhazard_dict.get(HazardClass.ld50_field)
        return hazard_dict

    def get_hazard_list(self) -> List[tuple]:
        from hazard_calculator.hazards import hazard_class_list  # noqa: E402

        out: List[tuple] = []
        for HazardClass in hazard_class_list:
            out.append((HazardClass.human_readable_field, getattr(self, HazardClass.hazard_field)))
            ld50_field = getattr(HazardClass, "ld50_field", None)
            if ld50_field is not None:
                try:
                    ld50_val = self.subhazard_dict.get(ld50_field)
                    if ld50_val is not None:
                        out.append((getattr(HazardClass, "human_readable_ld50", ""), round(float(ld50_val), 2)))
                except Exception:
                    pass
        return out

    def recalculate_hazards(
        self,
        formula_list: List[Any],
        ingredient_lookup: Union[Callable[[str], GHSIngredient], Dict[str, GHSIngredient]],
    ) -> None:
        from hazard_calculator.tasks import create_subhazard_dict  # noqa: E402

        self.subhazard_dict = create_subhazard_dict(formula_list, ingredient_lookup)
        self.total_weight = _ensure_decimal(self.subhazard_dict.get("total_weight", 0))
        self.calculate_ld50s()
