# -*- coding: utf-8 -*-
"""
第 5 部分（消防措施）文本生成器。
基于 H 代码与化学式逻辑推导灭火剂、特别危险性、消防人员防护，不依赖 P 代码。
"""

from __future__ import annotations

from typing import Any, Dict, List

try:
    from src.models import Ingredient
except ImportError:
    from ..models import Ingredient


# ---------------------------------------------------------------------------
# 标准短语库
# ---------------------------------------------------------------------------
PHRASES = {
    "default_media": "使用适合当时情况和当地环境的方式灭火（如水雾、泡沫、干粉或二氧化碳）。",
    "water_reactive": "禁止用水。使用干砂、干粉或二氧化碳灭火。避免使用大流量水灭火。",
    "flammable": "尽可能将容器从火场移至空旷处。喷水保持火场容器冷却，直至灭火结束。处在火场中的容器若已变色或从安全泄压装置中产生声音，必须马上撤离。用水雾、抗溶性泡沫、干粉或二氧化碳灭火。避免使用直流水。",
    "ppe_standard": "消防人员须佩戴自给正压式呼吸器（SCBA），穿全身消防服，在上风向灭火。",
    "hazards_default": "加热或燃烧可能产生有毒气体。",
}


class Section5Generator:
    """第五部分（消防措施）生成器：基于 H 代码与化学式推导，不写入 P 代码。"""

    def __init__(self):
        self.phrases = PHRASES.copy()

    def _determine_media(self, h_codes: List[str]) -> str:
        """根据混合物 H 代码推导灭火方法和灭火剂。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        # 1. 遇水反应 (H260, H261)
        if "H260" in h_set or "H261" in h_set:
            return self.phrases["water_reactive"]
        # 2. 易燃 (H220–H228)
        if any(h.startswith("H22") for h in h_set):
            return self.phrases["flammable"]
        # 3. 默认
        return self.phrases["default_media"]

    def _analyze_hazards(self, ingredients: List[Ingredient]) -> str:
        """根据成分化学式推导燃烧/分解产物（特别危险性）。无化学式时返回通用兜底句。"""
        has_any_formula = any((getattr(ing, "formula", None) or "").strip() for ing in (ingredients or []))
        if not has_any_formula:
            return "加热或燃烧可能产生有毒气体。"
        products = {"一氧化碳", "二氧化碳"}
        has_n = has_s = has_p = has_cl = has_f = False
        for ing in ingredients or []:
            if not (getattr(ing, "formula", None) or "").strip():
                continue
            if ing.has_element("N"):
                has_n = True
            if ing.has_element("S"):
                has_s = True
            if ing.has_element("P"):
                has_p = True
            if ing.has_element("Cl"):
                has_cl = True
            if ing.has_element("F"):
                has_f = True
        if has_n:
            products.add("氮氧化物")
        if has_s:
            products.add("硫氧化物")
        if has_p:
            products.add("磷氧化物")
        if has_cl:
            products.add("氯化氢")
        if has_f:
            products.add("氟化氢")
        return "在火场中分解产生有毒气体：" + "，".join(sorted(products)) + "，勿吸入。"

    def generate_text(
        self,
        ingredients: List[Ingredient],
        mixture_h_codes: List[str],
    ) -> Dict[str, str]:
        """
        生成第五部分完整文本（灭火方法、特别危险性、灭火注意事项）。
        ingredients: 带 formula 的 Ingredient 列表
        mixture_h_codes: 混合物 H 代码列表
        """
        media_text = self._determine_media(mixture_h_codes)
        hazards_text = self._analyze_hazards(ingredients)
        ppe_text = self.phrases["ppe_standard"]
        return {
            "灭火方法": media_text,
            "特殊危险性": hazards_text,
            "特殊灭火方法": "无资料。",
            "保护消防人员特殊的防护装备": ppe_text,
        }


def generate_section5_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 5 部分消防措施主入口：基于 H 代码与化学式推导，不写入 P 代码。

    参数：
        ingredients: 成分表 List[Dict]（可含 molecular_formula / 分子式）
        retrieval_data: 检索结果，需含 per_ingredient_data、mixture_h_codes（或 h_codes）

    返回：
        Dict[str, str]，键与 GUI 一致：灭火方法、特殊危险性、灭火注意事项
    """
    per_ingredient_data = retrieval_data.get("per_ingredient_data") or []
    mixture_h = retrieval_data.get("mixture_h_codes") or []
    h_codes = retrieval_data.get("h_codes") or []
    effective_h = mixture_h if mixture_h else h_codes

    enriched: List[Ingredient] = []
    for i, ing_dict in enumerate(ingredients or []):
        raw = None
        if i < len(per_ingredient_data):
            raw = (per_ingredient_data[i] or {}).get("raw")
        enriched.append(Ingredient.from_ingredient_dict(ing_dict, raw))

    gen = Section5Generator()
    return gen.generate_text(enriched, effective_h)


# ---------------------------------------------------------------------------
# 本地运行示例：磷酸 (H3PO4) + 乙醇 (C2H6O)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mock_ingredients = [
        {"chinese_name": "磷酸", "english_name": "Phosphoric acid", "cas_number": "7664-38-2", "concentration": "50", "molecular_formula": "H3PO4"},
        {"chinese_name": "乙醇", "english_name": "Ethanol", "cas_number": "64-17-5", "concentration": "50", "molecular_formula": "C2H6O"},
    ]
    mock_retrieval_data = {
        "per_ingredient_data": [
            {"raw": {"molecular_formula": "H3PO4"}},
            {"raw": {"molecular_formula": "C2H6O"}},
        ],
        "mixture_h_codes": ["H225", "H314"],  # 易燃液体、皮肤腐蚀
    }
    result = generate_section5_text(mock_ingredients, mock_retrieval_data)
    print("灭火方法:", result["灭火方法"])
    print("特殊危险性:", result["特殊危险性"])
    print("特殊灭火方法:", result["特殊灭火方法"])
    print("保护消防人员特殊的防护装备:", result["保护消防人员特殊的防护装备"])
