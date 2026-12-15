# -*- coding: utf-8 -*-
"""
第 12 部分（生态学信息）实测数据详细文本生成器。
按物种（鱼、水蚤、藻类）列出 LC50/EC50 等实测数据，并输出持久性、生物累积性、土壤迁移性。
"""

from __future__ import annotations

from typing import Any, Dict, List

try:
    from src.models import EcoDataDetailed, EcoTestRecord, Ingredient
except ImportError:
    from ..models import EcoDataDetailed, EcoTestRecord, Ingredient


def populate_mock_eco_data(ingredients: List[Ingredient]) -> None:
    """
    若成分无生态详细数据，则按成分识别填充演示数据（正磷酸、磷酸二氢锌）。
    用于验证 UI 与格式；修改 ingredients 就地。
    """
    for ing in ingredients:
        if ing.eco_detail and ing.eco_detail.has_any_data():
            continue
        name_cn = (ing.chinese_name or "").strip()
        cas = (ing.cas_number or "").strip()

        # 正磷酸：CAS 7664-38-2 或中文名含「正磷酸」
        if cas == "7664-38-2" or "正磷酸" in name_cn:
            ing.eco_detail = EcoDataDetailed(
                fish=[
                    EcoTestRecord(
                        endpoint="LC50",
                        value="3 - 3.25",
                        unit="mg/L",
                        duration="96h",
                        species="蓝鳃太阳鱼",
                        method="",
                    ),
                ],
                daphnia=[
                    EcoTestRecord(
                        endpoint="EC50",
                        value="> 100",
                        unit="mg/L",
                        duration="48 h",
                        species="水蚤",
                        method="OECD Test Guideline 202",
                    ),
                ],
                algae=[],
                persistence="无资料",
                bioaccum="无资料",
                mobility="无资料",
            )
            continue

        # 磷酸二氢锌：中文名含「磷酸二氢锌」
        if "磷酸二氢锌" in name_cn:
            ing.eco_detail = EcoDataDetailed(
                fish=[],
                daphnia=[
                    EcoTestRecord(
                        endpoint="EC50",
                        value="9.04",
                        unit="mg/L",
                        duration="48 h",
                        species="水蚤",
                        method="OECD Test Guideline 202",
                    ),
                ],
                algae=[
                    EcoTestRecord(
                        endpoint="ErC50",
                        value="0.37",
                        unit="mg/L",
                        duration="72 h",
                        species="绿藻",
                        method="OECD Test Guideline 201, GLP: 是",
                    ),
                ],
                persistence="无资料",
                bioaccum="无资料",
                mobility="无资料",
            )


def _format_ecotoxicity_block(ingredients: List[Ingredient]) -> str:
    """
    生态毒性：分三块「对鱼的毒性」「对水蚤和其他水生无脊椎动物的毒性」「对藻类的毒性」，
    每块内按成分逐条输出「{成分名} {record.to_line()}」。
    """
    blocks = []

    # 对鱼的毒性
    lines = []
    for ing in ingredients:
        if not ing.eco_detail or not ing.eco_detail.fish:
            continue
        for rec in ing.eco_detail.fish:
            lines.append(f"  {ing.display_name()}：{rec.to_line()}")
    if lines:
        blocks.append("对鱼的毒性：\n" + "\n".join(lines))
    else:
        blocks.append("对鱼的毒性：\n  无资料。")

    # 对水蚤和其他水生无脊椎动物的毒性
    lines = []
    for ing in ingredients:
        if not ing.eco_detail or not ing.eco_detail.daphnia:
            continue
        for rec in ing.eco_detail.daphnia:
            lines.append(f"  {ing.display_name()}：{rec.to_line()}")
    if lines:
        blocks.append("对水蚤和其他水生无脊椎动物的毒性：\n" + "\n".join(lines))
    else:
        blocks.append("对水蚤和其他水生无脊椎动物的毒性：\n  无资料。")

    # 对藻类的毒性
    lines = []
    for ing in ingredients:
        if not ing.eco_detail or not ing.eco_detail.algae:
            continue
        for rec in ing.eco_detail.algae:
            lines.append(f"  {ing.display_name()}：{rec.to_line()}")
    if lines:
        blocks.append("对藻类的毒性：\n" + "\n".join(lines))
    else:
        blocks.append("对藻类的毒性：\n  无资料。")

    return "\n\n".join(blocks)


def _format_persistence(ingredients: List[Ingredient]) -> str:
    """持久性和降解性：有 eco_detail.persistence 则「{成分名} {persistence}」，否则「根据成分评估。」"""
    lines = []
    for ing in ingredients:
        if not ing.eco_detail:
            continue
        p = (ing.eco_detail.persistence or "").strip()
        if p and p != "无资料":
            lines.append(f"  {ing.display_name()}：{p}")
    if lines:
        return "持久性和降解性：\n" + "\n".join(lines)
    return "根据成分评估。"


def _format_bioaccum(ingredients: List[Ingredient]) -> str:
    """潜在的生物累积性：有 eco_detail.bioaccum 则「{成分名} {bioaccum}」，否则「根据成分评估。」"""
    lines = []
    for ing in ingredients:
        if not ing.eco_detail:
            continue
        b = (ing.eco_detail.bioaccum or "").strip()
        if b and b != "无资料":
            lines.append(f"  {ing.display_name()}：{b}")
    if lines:
        return "潜在的生物累积性：\n" + "\n".join(lines)
    return "根据成分评估。"


def _format_mobility(ingredients: List[Ingredient]) -> str:
    """土壤中的迁移性：有 eco_detail.mobility 则「{成分名} {mobility}」，否则「无资料。」"""
    lines = []
    for ing in ingredients:
        if not ing.eco_detail:
            continue
        m = (ing.eco_detail.mobility or "").strip()
        if m and m != "无资料":
            lines.append(f"  {ing.display_name()}：{m}")
    if lines:
        return "土壤中的迁移性：\n" + "\n".join(lines)
    return "无资料。"


def generate_section12_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 12 部分生态学信息主入口：按物种与成分列出实测数据，并输出持久性、生物累积性、土壤迁移性。

    参数：
        ingredients: 成分表 List[Dict]
        retrieval_data: 检索结果，需含 per_ingredient_data、eco_detail（加合法结论，用于无详细数据时回退）

    返回：
        Dict[str, str]，键：生态毒性、持久性和降解性、生物累积性、土壤中的迁移性
    """
    per_ingredient_data = retrieval_data.get("per_ingredient_data") or []
    eco_detail = retrieval_data.get("eco_detail") or {}
    aquatic_chronic_summary = ""
    if eco_detail.get("aquatic_chronic") and isinstance(eco_detail["aquatic_chronic"], dict):
        aquatic_chronic_summary = (eco_detail["aquatic_chronic"].get("summary_text") or "").strip()

    # 将 ingredients 与 per_ingredient_data 对齐，构建 List[Ingredient]
    enriched: List[Ingredient] = []
    for i, ing_dict in enumerate(ingredients or []):
        raw = None
        if i < len(per_ingredient_data):
            raw = (per_ingredient_data[i] or {}).get("raw")
        enriched.append(Ingredient.from_ingredient_dict(ing_dict, raw))

    # 不再在正式 SDS 生成路径注入演示/示例生态数据。
    # 缺少实测数据时由 GHS/加合结论或“无资料”明确显示，不能用 Mock 数据
    # 伪装成试验结果。
    has_any_eco = any(ing.eco_detail and ing.eco_detail.has_any_data() for ing in enriched)

    if has_any_eco:
        ecotoxicity = _format_ecotoxicity_block(enriched)
        if aquatic_chronic_summary:
            ecotoxicity += "\n\n混合物评估：\n" + aquatic_chronic_summary
        persistence = _format_persistence(enriched)
        bioaccum = _format_bioaccum(enriched)
        mobility = _format_mobility(enriched)
    else:
        # 回退：使用加合法结论或默认文案
        ecotoxicity = aquatic_chronic_summary or "根据成分与 GHS 分类评估。"
        persistence = "根据成分评估。"
        bioaccum = "根据成分评估。"
        mobility = "无资料。"

    return {
        "生态毒性": ecotoxicity,
        "持久性和降解性": persistence,
        "生物累积性": bioaccum,
        "土壤中的迁移性": mobility,
    }


# ---------------------------------------------------------------------------
# Mock 数据示例：验证正磷酸、磷酸二氢锌的详细列举输出
# 运行：python -m src.generators.section12
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mock_ingredients = [
        {"chinese_name": "磷酸二氢锌", "english_name": "Zinc Dihydrogen Phosphate", "cas_number": "", "concentration": "50"},
        {"chinese_name": "正磷酸", "english_name": "Orthophosphoric acid", "cas_number": "7664-38-2", "concentration": "50"},
    ]
    mock_retrieval_data = {"per_ingredient_data": [{"raw": {}}, {"raw": {}}], "eco_detail": {}}
    result = generate_section12_text(mock_ingredients, mock_retrieval_data)
    print("=== 第 12 部分 Mock 输出 ===\n")
    for k, v in result.items():
        print(f"【{k}】\n{v}\n")
