# -*- coding: utf-8 -*-
"""
第 11 部分（毒理学信息）详细文本生成器。
按成分列出毒理数据，皮肤/眼用描述语（H 代码映射），致突变/致癌支持详细描述或「无资料」。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

try:
    from src.models import Ingredient, ToxRecord
except ImportError:
    from ..models import Ingredient, ToxRecord


# ---------------------------------------------------------------------------
# H 代码 → 皮肤/眼描述映射表（不写 "Category 1"，用描述性短语）
# ---------------------------------------------------------------------------
H_TO_SKIN_DESC = {
    "H314": "严重灼伤",
    "H315": "皮肤刺激",
}
H_TO_EYE_DESC = {
    "H318": "严重眼睛损伤",
    "H319": "严重眼睛刺激",
}

# 致敏相关 H
H_SENSITIZATION = {"H317", "H334"}
# 致癌相关 H
H_CARCINOGENICITY = {"H350", "H350i", "H351"}
# 致突变相关 H
H_MUTAGENICITY = {"H340", "H341"}
# 生殖毒性 H360/H361/H362
H_REPRODUCTIVE = {"H360", "H360F", "H360D", "H360FD", "H360Fd", "H360Df", "H361", "H361f", "H361d", "H361fd", "H362"}
# 特异性靶器官系统毒性一次接触 H370/H371
H_STOT_SE = {"H370", "H371"}
# 特异性靶器官系统毒性反复接触 H372/H373
H_STOT_RE = {"H372", "H373"}
# 吸入危害 H304
H_ASPIRATION = {"H304"}


def _format_acute_toxicity(
    ingredients: List[Ingredient],
    tox_detail: Optional[Dict[str, Any]] = None,
) -> str:
    """
    急性毒性：按「急性口服毒性」「急性皮肤毒性」「急性吸入毒性」三块，
    每块内按成分遍历，有则追加行：「{成分名}：LD50/LC50：{value} {unit}，物种：{species}」。
    若无任何成分的详细数据，回退到 tox_detail 的混合物加合法结果。
    """
    blocks = []

    # 急性口服毒性
    oral_lines = []
    for ing in ingredients:
        for rec in ing.detailed_oral:
            oral_lines.append(f"  {ing.display_name()}：{rec.to_line('LD50')}")
    if oral_lines:
        blocks.append("急性口服毒性：\n" + "\n".join(oral_lines))

    # 急性皮肤毒性
    dermal_lines = []
    for ing in ingredients:
        for rec in ing.detailed_dermal:
            dermal_lines.append(f"  {ing.display_name()}：{rec.to_line('LD50')}")
    if dermal_lines:
        blocks.append("急性皮肤毒性：\n" + "\n".join(dermal_lines))

    # 急性吸入毒性
    inh_lines = []
    for ing in ingredients:
        for rec in ing.detailed_inhalation:
            inh_lines.append(f"  {ing.display_name()}：{rec.to_line('LC50')}")
    if inh_lines:
        blocks.append("急性吸入毒性：\n" + "\n".join(inh_lines))

    if blocks:
        if tox_detail:
            mixture_lines = []
            for route, label in [("oral", "经口"), ("dermal", "经皮"), ("inhalation", "吸入")]:
                d = tox_detail.get(route)
                if not d:
                    continue
                mixture_lines.append(f"{label}：{d.get('summary_text') or d.get('classification') or ''}")
            if mixture_lines:
                blocks.append("混合物加合结果：\n" + "\n".join(mixture_lines))
        return "\n\n".join(blocks)

    # 回退：混合物加合法
    if tox_detail:
        fallback_lines = []
        for route, label in [("oral", "经口"), ("dermal", "经皮"), ("inhalation", "吸入")]:
            d = tox_detail.get(route)
            if not d:
                continue
            ate = d.get("ate_mix")
            ld50 = d.get("ld50_mix")
            cl = d.get("classification") or "未分类"
            if route == "inhalation":
                fallback_lines.append(f"{label} LC50: {ld50:.2f} mg/L (ATE mix={ate:.4f})，{cl}")
            else:
                fallback_lines.append(f"{label} LD50: {ld50:.2f} mg/kg (ATE mix={ate:.4f})，{cl}")
        if fallback_lines:
            return "根据混合物加合法计算：\n" + "\n".join(fallback_lines)

    return "无资料。"


def _format_skin_eye(h_codes: List[str]) -> Tuple[str, str]:
    """
    皮肤/眼睛刺激或腐蚀：按 H 映射表得到描述语。
    皮肤取 H314 优先于 H315，眼睛取 H318 优先于 H319。
    """
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    skin = "无资料。"
    eye = "无资料。"
    if "H314" in h_set:
        skin = H_TO_SKIN_DESC["H314"]
    elif "H315" in h_set:
        skin = H_TO_SKIN_DESC["H315"]
    if "H318" in h_set:
        eye = H_TO_EYE_DESC["H318"]
    elif "H319" in h_set:
        eye = H_TO_EYE_DESC["H319"]
    return skin, eye


def _format_sensitization(h_codes: List[str]) -> str:
    """致敏性：若存在 H317/H334 等，输出简短描述；否则「无资料」或「根据成分与 GHS 分类评估」。"""
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_SENSITIZATION:
        if "H334" in h_set:
            return "可能导致呼吸道过敏。"
        if "H317" in h_set:
            return "可能导致皮肤过敏。"
        return "可能导致皮肤或呼吸道过敏。"
    return "无资料。"


def _format_carcinogenicity(ingredients: List[Ingredient], h_codes: List[str]) -> str:
    """
    致癌性：若任一分有 carcinogenicity_desc 且非「无资料」，优先用该描述（可按成分列出）；
    否则若有 H350/H351，输出「成分被分类为致癌物」；否则「无资料」。
    """
    lines = []
    for ing in ingredients:
        if ing.carcinogenicity_desc and ing.carcinogenicity_desc.strip() != "无资料":
            lines.append(f"  {ing.display_name()}：{ing.carcinogenicity_desc}")
    if lines:
        return "致癌性：\n" + "\n".join(lines)
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_CARCINOGENICITY:
        return "成分被分类为致癌物。"
    return "无资料。"


def _format_mutagenicity(ingredients: List[Ingredient], h_codes: List[str]) -> str:
    """
    生殖细胞突变性：若任一分有 mutagenicity_desc 且非「无资料」，直接使用（支持 Mock 长文本）；
    否则若有 H340/H341，输出「成分被分类为致突变物」；否则「无资料」。
    """
    parts = []
    for ing in ingredients:
        if ing.mutagenicity_desc and ing.mutagenicity_desc.strip() != "无资料":
            parts.append((ing.display_name(), ing.mutagenicity_desc.strip()))
    if parts:
        if len(parts) == 1:
            return parts[0][1]
        return "\n".join(f"  {name}：{desc}" for name, desc in parts)
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_MUTAGENICITY:
        return "成分被分类为致突变物。"
    return "无资料。"


def _format_reproductive_toxicity(h_codes: List[str]) -> str:
    """生殖毒性：H360/H361/H362 等。"""
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_REPRODUCTIVE:
        return "成分被分类为生殖毒性物质。"
    return "无资料。"


def _format_stot_se(h_codes: List[str]) -> str:
    """特异性靶器官系统毒性一次接触：H370/H371。"""
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_STOT_SE:
        return "成分被分类为特异性靶器官系统毒性（一次接触）。"
    return "无资料。"


def _format_stot_re(h_codes: List[str]) -> str:
    """特异性靶器官系统毒性反复接触：H372/H373。"""
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_STOT_RE:
        return "成分被分类为特异性靶器官系统毒性（反复接触）。"
    return "无资料。"


def _format_aspiration_hazard(h_codes: List[str]) -> str:
    """吸入危害：H304/H331。"""
    h_set = {str(h).strip().upper() for h in (h_codes or []) if h}
    if h_set & H_ASPIRATION:
        return "成分被分类为吸入危害物质。"
    return "无资料。"


def generate_section11_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 11 部分毒理学信息主入口：按成分详细列出毒理数据，皮肤/眼用描述语，CMR 支持详细描述或兜底。

    参数：
        ingredients: 成分表 List[Dict]（chinese_name, english_name, cas_number, concentration 等）
        retrieval_data: 检索结果，需含 per_ingredient_data、mixture_h_codes（或 h_codes）、tox_detail

    返回：
        Dict[str, str]，键与 GUI 第 11 部分字段一致：急性毒性、皮肤刺激、眼睛刺激、致敏性、致癌性、生殖细胞突变性
    """
    per_ingredient_data = retrieval_data.get("per_ingredient_data") or []
    mixture_h = retrieval_data.get("mixture_h_codes") or []
    h_codes = retrieval_data.get("h_codes") or []
    effective_h = mixture_h if mixture_h else h_codes
    tox_detail = retrieval_data.get("tox_detail") or {}

    # 将 ingredients 与 per_ingredient_data 对齐，构建 List[Ingredient]
    enriched: List[Ingredient] = []
    for i, ing_dict in enumerate(ingredients or []):
        raw = None
        if i < len(per_ingredient_data):
            raw = (per_ingredient_data[i] or {}).get("raw")
        enriched.append(Ingredient.from_ingredient_dict(ing_dict, raw))

    acute = _format_acute_toxicity(enriched, tox_detail)
    skin, eye = _format_skin_eye(effective_h)
    sensitization = _format_sensitization(effective_h)
    carcinogenicity = _format_carcinogenicity(enriched, effective_h)
    mutagenicity = _format_mutagenicity(enriched, effective_h)
    reproductive = _format_reproductive_toxicity(effective_h)
    stot_se = _format_stot_se(effective_h)
    stot_re = _format_stot_re(effective_h)
    aspiration = _format_aspiration_hazard(effective_h)

    return {
        "急性毒性": acute,
        "皮肤刺激": skin,
        "眼睛刺激": eye,
        "致敏性": sensitization,
        "致癌性": carcinogenicity,
        "生殖细胞突变性": mutagenicity,
        "生殖毒性": reproductive,
        "特异性靶器官系统毒性一次接触": stot_se,
        "特异性靶器官系统毒性反复接触": stot_re,
        "吸入危害": aspiration,
    }


# ---------------------------------------------------------------------------
# Mock 数据示例：仅用 Mock 数据验证「按成分 LD50 + 埃姆斯试验长文本」输出
# 运行：python -m src.generators.section11
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mock_ingredients = [
        {
            "chinese_name": "磷酸二氢锌",
            "english_name": "Zinc Dihydrogen Phosphate",
            "cas_number": "",
            "concentration": "50",
        },
        {
            "chinese_name": "正磷酸",
            "english_name": "Orthophosphoric acid",
            "cas_number": "7664-38-2",
            "concentration": "50",
        },
    ]
    mock_per_ingredient_data = [
        {
            "raw": {
                "detailed_oral": [{"value": "> 2,000", "unit": "mg/kg", "species": "大鼠"}],
                "detailed_dermal": [{"value": "> 2,000", "unit": "mg/kg", "species": "大鼠"}],
                "mutagenicity_desc": "磷酸二氢锌 埃姆斯试验 结果:负 方法：致突变性，GLP: 是，体外测试没有显示诱变效应。",
            },
        },
        {
            "raw": {
                "ld50_oral": "2600",
                "ld50_dermal": None,
                "lc50_inhalation": None,
            },
        },
    ]
    mock_retrieval_data = {
        "per_ingredient_data": mock_per_ingredient_data,
        "mixture_h_codes": ["H314", "H318"],
        "h_codes": ["H314", "H318"],
        "tox_detail": {},
    }
    result = generate_section11_text(mock_ingredients, mock_retrieval_data)
    print("=== 第 11 部分 Mock 输出 ===\n")
    for k, v in result.items():
        print(f"【{k}】\n{v}\n")
