# -*- coding: utf-8 -*-
"""
GB/T 16483 混合物加合法（Additivity Formula）判定引擎
符合中国法规：GB/T 16483、GB 30000（等同采用 UN GHS Rev.7+）

核心功能：
1. 急性毒性 ATE 加合法（口服/经皮/吸入）
2. 水生环境危害加合法（Chronic 1/2/3，M-factor）
3. cut-off / 浓度限值判定
4. 危险成分识别与分类
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import math
import re

try:
    from src.ghs_cn_mixture_engine import (
        H_TO_ATE_ORAL,
        H_TO_ATE_DERMAL,
        H_TO_ATE_INHALATION,
    )
except ImportError:
    H_TO_ATE_ORAL = {"H300": 5.0, "H301": 50.0, "H302": 300.0, "H303": 2000.0}
    H_TO_ATE_DERMAL = {"H310": 50.0, "H311": 200.0, "H312": 1000.0, "H313": 2000.0}
    H_TO_ATE_INHALATION = {"H330": 0.1, "H331": 0.5, "H332": 2.5, "H333": 10.0}


# ============================================
# GB/T 16483 cut-off 值（浓度阈值，%）
# ============================================
GB_CUTOFF_LIMITS = {
    # 急性毒性
    "Acute Tox. 1": 0.1,
    "Acute Tox. 2": 0.1,
    "Acute Tox. 3": 0.1,
    "Acute Tox. 4": 1.0,
    
    # 皮肤腐蚀/刺激
    "Skin Corr. 1": 1.0,
    "Skin Corr. 1A": 1.0,
    "Skin Corr. 1B": 1.0,
    "Skin Corr. 1C": 1.0,
    "Eye Dam. 1": 1.0,
    
    # 致癌性、生殖毒性、诱变性（不适用加合法，仅 cut-off）
    "Carc. 1": 0.1,
    "Carc. 1A": 0.1,
    "Carc. 1B": 0.1,
    "Carc. 2": 0.1,
    "Muta. 1": 0.1,
    "Muta. 1A": 0.1,
    "Muta. 1B": 0.1,
    "Muta. 2": 0.1,
    "Repr. 1": 0.1,
    "Repr. 1A": 0.1,
    "Repr. 1B": 0.1,
    "Repr. 2": 0.1,
    
    # 皮肤致敏
    "Skin Sens. 1": 0.1,
    "Skin Sens. 1A": 0.1,
    "Skin Sens. 1B": 0.1,
    
    # STOT
    "STOT RE 1": 1.0,
    "STOT RE 2": 1.0,
    "STOT SE 3": 1.0,
    
    # 水生环境危害
    "Aquatic Acute 1": 0.1,
    "Aquatic Chronic 1": 0.1,
    "Aquatic Chronic 2": 0.1,
    "Aquatic Chronic 3": 1.0,
}


# ============================================
# 急性毒性分类阈值（ATE，mg/kg 或 mg/L）
# ============================================
ACUTE_TOXICITY_THRESHOLDS = {
    "Acute Tox. 1": {"oral": 5, "dermal": 50, "inhalation": 0.1},
    "Acute Tox. 2": {"oral": 50, "dermal": 200, "inhalation": 0.5},
    "Acute Tox. 3": {"oral": 300, "dermal": 1000, "inhalation": 2.5},
    "Acute Tox. 4": {"oral": 2000, "dermal": 2000, "inhalation": 10},
}


# ============================================
# 水生环境危害分类阈值
# ============================================
AQUATIC_CHRONIC_THRESHOLDS = {
    "Aquatic Chronic 1": 0.1,  # mg/L
    "Aquatic Chronic 2": 1.0,  # mg/L
    "Aquatic Chronic 3": 10.0,  # mg/L
}


@dataclass
class IngredientData:
    """成分数据结构"""
    cas: Optional[str] = None
    name: Optional[str] = None
    name_cn: Optional[str] = None
    mass_percent: float = 0.0
    
    # 急性毒性数据（LD50/LC50，mg/kg 或 mg/L）
    acute_toxicity: Dict[str, Optional[float]] = field(default_factory=lambda: {
        "oral_ld50": None,
        "dermal_ld50": None,
        "inhalation_lc50": None,
    })
    
    # GHS 分类
    ghs_classification: List[str] = field(default_factory=list)
    
    # H 代码（用于无 LD50 时 ATE 点估计兜底）
    h_codes: List[str] = field(default_factory=list)
    
    # 水生环境危害数据
    aquatic_classification: Dict[str, Optional[Any]] = field(default_factory=lambda: {
        "chronic": None,  # 1, 2, 3 或 None
        "m_factor": 1,  # M 因子，默认 1
    })


@dataclass
class MixtureClassificationResult:
    """混合物分类结果"""
    # 混合物分类
    mixture_classification: List[str] = field(default_factory=list)
    
    # ATE 值（混合物）
    ate: Dict[str, Optional[float]] = field(default_factory=lambda: {
        "oral": None,
        "dermal": None,
        "inhalation": None,
    })
    
    # 危险成分列表
    hazardous_ingredients: List[Dict[str, Any]] = field(default_factory=list)
    
    # 非危险成分列表
    non_hazardous_ingredients: List[Dict[str, Any]] = field(default_factory=list)
    
    # 计算过程记录（用于审计）
    calculation_log: List[str] = field(default_factory=list)
    
    # 水生环境危害分类结果
    aquatic_chronic_classification: Optional[str] = None
    aquatic_chronic_sum: Optional[float] = None  # Σ(C × M)
    # UN GHS 4.1.3.5.5 各档贡献（用于 eco_detail）
    aquatic_chronic_1_sum: Optional[float] = None  # Σ(C×M) Chronic 1
    aquatic_chronic_2_sum: Optional[float] = None  # Σ(C×M) Chronic 2
    aquatic_chronic_3_sum: Optional[float] = None  # Σ(C×M) Chronic 3


def _parse_acute_toxicity_classification(ghs_class: str) -> Optional[Tuple[str, int]]:
    """
    解析急性毒性分类字符串，返回 (途径, 类别)。
    支持英文 "Acute Tox. X" 与中文 "急性毒性-经口, 类别 X" 等。
    """
    if not ghs_class:
        return None
    
    ghs_str = str(ghs_class).strip()
    
    # 中文：急性毒性-经口/经皮/吸入, 类别 1/2/3/4（含无空格 类别1）
    cn_route = None
    if "急性毒性-经口" in ghs_str:
        cn_route = "oral"
    elif "急性毒性-经皮" in ghs_str:
        cn_route = "dermal"
    elif "急性毒性-吸入" in ghs_str:
        cn_route = "inhalation"
    if cn_route:
        cat_match = re.search(r"类别\s*(\d)", ghs_str)
        if cat_match:
            try:
                category = int(cat_match.group(1))
                if 1 <= category <= 4:
                    return (cn_route, category)
            except (ValueError, IndexError):
                pass
        return None
    
    # 英文：匹配 Acute Tox. X 格式
    match = re.search(r"Acute\s*Tox\.?\s*(\d+)", ghs_str, re.IGNORECASE)
    if not match:
        return None
    
    category = int(match.group(1))
    
    # 判断暴露途径
    if "oral" in ghs_str.lower() or "吞咽" in ghs_str or "经口" in ghs_str:
        return ("oral", category)
    elif "dermal" in ghs_str.lower() or "皮肤" in ghs_str or "经皮" in ghs_str:
        return ("dermal", category)
    elif "inhalation" in ghs_str.lower() or "吸入" in ghs_str:
        return ("inhalation", category)
    else:
        return ("oral", category)


def _ld50_to_ate(ld50: float, route: str) -> Optional[float]:
    """
    将 LD50/LC50 转换为 ATE（Acute Toxicity Estimate）
    
    ATE 计算公式：
    - 口服/经皮：ATE = LD50 / 1000
    - 吸入：ATE = LC50 / 10
    """
    if ld50 is None or ld50 <= 0:
        return None
    
    if route == "inhalation":
        return ld50 / 10.0
    else:
        return ld50 / 1000.0


def _ate_to_ld50(ate: float, route: str) -> float:
    """
    将 ATE 转换为 LD50/LC50
    """
    if route == "inhalation":
        return ate * 10.0
    else:
        return ate * 1000.0


def _calculate_mixture_ate(
    ingredients: List[IngredientData],
    route: str,
    log: List[str]
) -> Optional[float]:
    """
    计算混合物的 ATE（急性毒性估计值）
    
    公式：100 / ATE_mix = Σ (Ci / ATEi)
    其中：
    - Ci = 成分 i 的浓度（%）
    - ATEi = 成分 i 的 ATE 值
    
    返回：ATE_mix（混合物 ATE）
    """
    log.append(f"\n计算混合物 {route} 途径的 ATE...")
    
    sum_ci_atei = 0.0
    valid_ingredients = []
    
    for ing in ingredients:
        if ing.mass_percent <= 0:
            continue
        
        # 获取该途径的 LD50/LC50
        if route == "oral":
            ld50 = ing.acute_toxicity.get("oral_ld50")
        elif route == "dermal":
            ld50 = ing.acute_toxicity.get("dermal_ld50")
        elif route == "inhalation":
            ld50 = ing.acute_toxicity.get("inhalation_lc50")
        else:
            continue
        
        if ld50 is None or ld50 <= 0:
            # 尝试从 GHS 分类推断
            ate = None
            for ghs_class in ing.ghs_classification:
                parsed = _parse_acute_toxicity_classification(ghs_class)
                if parsed and parsed[0] == route:
                    category = parsed[1]
                    # 使用类别阈值的中值作为估计
                    thresholds = ACUTE_TOXICITY_THRESHOLDS.get(f"Acute Tox. {category}", {})
                    threshold = thresholds.get(route)
                    if threshold:
                        ate = threshold / 1000.0 if route != "inhalation" else threshold / 10.0
                    break
            # 无 LD50 且 GHS 未解析到时，用 H 代码推断 ATE
            if ate is None:
                h_codes = getattr(ing, "h_codes", None) or []
                for h in h_codes:
                    h = (h or "").strip().upper()
                    if not h:
                        continue
                    if route == "oral" and h in H_TO_ATE_ORAL:
                        ate = H_TO_ATE_ORAL[h] / 1000.0
                        log.append(f"  成分 {ing.name or ing.cas}: 从 {h} 推断口服 ATE={ate:.4f}")
                        break
                    if route == "dermal" and h in H_TO_ATE_DERMAL:
                        ate = H_TO_ATE_DERMAL[h] / 1000.0
                        log.append(f"  成分 {ing.name or ing.cas}: 从 {h} 推断经皮 ATE={ate:.4f}")
                        break
                    if route == "inhalation" and h in H_TO_ATE_INHALATION:
                        ate = H_TO_ATE_INHALATION[h] / 10.0
                        log.append(f"  成分 {ing.name or ing.cas}: 从 {h} 推断吸入 ATE={ate:.4f}")
                        break
            if ate is None:
                log.append(f"  成分 {ing.name or ing.cas}: 无 {route} 途径数据，跳过")
                continue
        else:
            # 转换为 ATE
            ate = _ld50_to_ate(ld50, route)
        
        if ate and ate > 0:
            ci = ing.mass_percent
            ci_atei = ci / ate
            sum_ci_atei += ci_atei
            valid_ingredients.append((ing.name or ing.cas, ci, ate, ci_atei))
            log.append(f"  成分 {ing.name or ing.cas}: C={ci}%, ATE={ate:.4f}, C/ATE={ci_atei:.4f}")
    
    if sum_ci_atei <= 0:
        log.append(f"  无有效数据，无法计算 {route} 途径的 ATE")
        return None
    
    # 计算混合物 ATE
    ate_mix = 100.0 / sum_ci_atei
    log.append(f"  Σ(Ci/ATEi) = {sum_ci_atei:.4f}")
    log.append(f"  ATE_mix = 100 / {sum_ci_atei:.4f} = {ate_mix:.4f}")
    
    return ate_mix


def _classify_acute_toxicity(ate: float, route: str) -> Optional[str]:
    """
    根据 ATE 值判定急性毒性类别
    
    返回：例如 "Acute Tox. 4"
    """
    if ate is None or ate <= 0:
        return None
    
    # 将 ATE 转换为 LD50/LC50 进行比较
    ld50 = _ate_to_ld50(ate, route)
    thresholds = ACUTE_TOXICITY_THRESHOLDS
    
    if route == "oral":
        if ld50 <= 5:
            return "Acute Tox. 1"
        elif ld50 <= 50:
            return "Acute Tox. 2"
        elif ld50 <= 300:
            return "Acute Tox. 3"
        elif ld50 <= 2000:
            return "Acute Tox. 4"
    elif route == "dermal":
        if ld50 <= 50:
            return "Acute Tox. 1"
        elif ld50 <= 200:
            return "Acute Tox. 2"
        elif ld50 <= 1000:
            return "Acute Tox. 3"
        elif ld50 <= 2000:
            return "Acute Tox. 4"
    elif route == "inhalation":
        if ld50 <= 0.1:
            return "Acute Tox. 1"
        elif ld50 <= 0.5:
            return "Acute Tox. 2"
        elif ld50 <= 2.5:
            return "Acute Tox. 3"
        elif ld50 <= 10:
            return "Acute Tox. 4"
    
    return None


def _calculate_aquatic_chronic_classification(
    ingredients: List[IngredientData],
    log: List[str]
) -> Tuple[Optional[str], Optional[float], float, float, float]:
    """
    计算水生环境慢性危害分类（UN GHS 4.1.3.5.5 加和法，含 M 因子）
    
    - Chronic 1: Σ(Chronic 1 × M) ≥ 25% → Aquatic Chronic 1
    - Chronic 2: (M×10×Chronic 1) + Chronic 2 ≥ 25% → 10*sum_c1 + sum_c2 ≥ 25%
    - Chronic 3: (M×100×Chronic 1) + (10×Chronic 2) + Chronic 3 ≥ 25%
    
    返回：(分类, 用于显示的 Σ(C×M), chronic_1_sum, chronic_2_sum, chronic_3_sum)
    """
    log.append(f"\n计算水生环境慢性危害分类（UN GHS 4.1.3.5.5）...")
    
    sum_cm = 0.0
    chronic_1_sum = 0.0
    chronic_2_sum = 0.0
    chronic_3_sum = 0.0
    
    for ing in ingredients:
        if ing.mass_percent <= 0:
            continue
        
        chronic = ing.aquatic_classification.get("chronic")
        m_factor = ing.aquatic_classification.get("m_factor", 1)
        
        if chronic is None:
            for ghs_class in ing.ghs_classification:
                if "Aquatic Chronic 1" in ghs_class:
                    chronic = 1
                    break
                elif "Aquatic Chronic 2" in ghs_class:
                    chronic = 2
                    break
                elif "Aquatic Chronic 3" in ghs_class:
                    chronic = 3
                    break
                # 中文：危害水生环境-长期危害, 类别 1/2/3
                if "危害水生环境-长期危害" in (ghs_class or "") or "危害水生环境-长期" in (ghs_class or ""):
                    if "类别 1" in (ghs_class or "") or "类别1" in (ghs_class or ""):
                        chronic = 1
                        break
                    if "类别 2" in (ghs_class or "") or "类别2" in (ghs_class or ""):
                        chronic = 2
                        break
                    if "类别 3" in (ghs_class or "") or "类别3" in (ghs_class or ""):
                        chronic = 3
                        break
        
        if chronic is None:
            continue
        
        ci = ing.mass_percent
        cm = ci * m_factor
        sum_cm += cm
        
        if chronic == 1:
            chronic_1_sum += cm
            log.append(f"  成分 {ing.name or ing.cas}: C={ci}%, M={m_factor}, Chronic 1, C×M={cm:.2f}%")
        elif chronic == 2:
            chronic_2_sum += cm
            log.append(f"  成分 {ing.name or ing.cas}: C={ci}%, M={m_factor}, Chronic 2, C×M={cm:.2f}%")
        elif chronic == 3:
            chronic_3_sum += cm
            log.append(f"  成分 {ing.name or ing.cas}: C={ci}%, M={m_factor}, Chronic 3, C×M={cm:.2f}%")
    
    log.append(f"  Σ(C×M) = {sum_cm:.2f}%")
    log.append(f"  Chronic 1 贡献: {chronic_1_sum:.2f}%")
    log.append(f"  Chronic 2 贡献: {chronic_2_sum:.2f}%")
    log.append(f"  Chronic 3 贡献: {chronic_3_sum:.2f}%")
    
    # UN GHS 4.1.3.5.5 分级判定
    w2 = 10.0 * chronic_1_sum + chronic_2_sum
    w3 = 100.0 * chronic_1_sum + 10.0 * chronic_2_sum + chronic_3_sum
    log.append(f"  加权和(Chronic 2): 10×C1+C2 = {w2:.2f}%")
    log.append(f"  加权和(Chronic 3): 100×C1+10×C2+C3 = {w3:.2f}%")
    
    if chronic_1_sum >= 25.0:
        log.append(f"  判定结果: Aquatic Chronic 1 (Σ(C×M)={chronic_1_sum:.2f}% ≥ 25%)")
        return "Aquatic Chronic 1", chronic_1_sum, chronic_1_sum, chronic_2_sum, chronic_3_sum
    elif w2 >= 25.0:
        log.append(f"  判定结果: Aquatic Chronic 2 (10×C1+C2={w2:.2f}% ≥ 25%)")
        return "Aquatic Chronic 2", chronic_2_sum, chronic_1_sum, chronic_2_sum, chronic_3_sum
    elif w3 >= 25.0:
        log.append(f"  判定结果: Aquatic Chronic 3 (100×C1+10×C2+C3={w3:.2f}% ≥ 25%)")
        return "Aquatic Chronic 3", chronic_3_sum, chronic_1_sum, chronic_2_sum, chronic_3_sum
    
    log.append(f"  判定结果: 无水生环境慢性危害分类 (加权和均 < 25%)")
    return None, sum_cm, chronic_1_sum, chronic_2_sum, chronic_3_sum


def _meets_cutoff(ingredient: IngredientData) -> bool:
    """
    检查成分是否满足 GB/T 16483 cut-off 限制
    """
    if ingredient.mass_percent <= 0:
        return False
    
    for ghs_class in ingredient.ghs_classification:
        cutoff = GB_CUTOFF_LIMITS.get(ghs_class)
        if cutoff is not None and ingredient.mass_percent >= cutoff:
            return True
    
    return False


def _is_hazardous_ingredient(ingredient: IngredientData) -> bool:
    """
    判定成分是否为危险成分
    
    条件：
    1. 存在 GHS 分类
    2. 且浓度 ≥ GB/T 16483 cut-off
    3. 或该成分对混合物分类有实际贡献（参与加合法计算）
    """
    # 条件1：存在 GHS 分类
    if not ingredient.ghs_classification:
        return False
    
    # 条件2：满足 cut-off 限制
    if _meets_cutoff(ingredient):
        return True
    
    # 条件3：参与加合法计算（有急性毒性或水生环境危害数据）
    has_acute_tox = any(
        v is not None and v > 0
        for v in ingredient.acute_toxicity.values()
    )
    has_aquatic = ingredient.aquatic_classification.get("chronic") is not None
    
    if has_acute_tox or has_aquatic:
        return True
    
    return False


def classify_mixture(
    ingredients: List[Dict[str, Any]]
) -> MixtureClassificationResult:
    """
    混合物分类主函数
    
    输入：
        ingredients: 成分列表，每个元素包含：
            - cas: CAS号
            - name: 英文名称
            - name_cn: 中文名称（可选）
            - mass_percent: 质量百分比
            - acute_toxicity: {"oral_ld50": ..., "dermal_ld50": ..., "inhalation_lc50": ...}
            - ghs_classification: ["Acute Tox. 4", ...]
            - aquatic_classification: {"chronic": 1/2/3, "m_factor": 1}
    
    输出：
        MixtureClassificationResult
    """
    result = MixtureClassificationResult()
    result.calculation_log.append("=" * 60)
    result.calculation_log.append("GB/T 16483 混合物加合法判定")
    result.calculation_log.append("=" * 60)
    
    # 转换输入数据
    ingredient_data_list = []
    for ing_dict in ingredients:
        ing = IngredientData(
            cas=ing_dict.get("cas"),
            name=ing_dict.get("name"),
            name_cn=ing_dict.get("name_cn"),
            mass_percent=float(ing_dict.get("mass_percent", 0.0)),
            acute_toxicity=ing_dict.get("acute_toxicity", {}),
            ghs_classification=ing_dict.get("ghs_classification", []),
            h_codes=list(ing_dict.get("h_codes") or []),
            aquatic_classification=ing_dict.get("aquatic_classification", {}),
        )
        ingredient_data_list.append(ing)
    
    result.calculation_log.append(f"\n输入成分数量: {len(ingredient_data_list)}")
    for ing in ingredient_data_list:
        result.calculation_log.append(
            f"  - {ing.name or ing.cas}: {ing.mass_percent}%"
        )
    
    # ============================================
    # 1. 急性毒性加合法（口服/经皮/吸入）
    # ============================================
    result.calculation_log.append("\n" + "=" * 60)
    result.calculation_log.append("1. 急性毒性加合法判定")
    result.calculation_log.append("=" * 60)
    
    for route in ["oral", "dermal", "inhalation"]:
        ate_mix = _calculate_mixture_ate(ingredient_data_list, route, result.calculation_log)
        if ate_mix:
            result.ate[route] = ate_mix
            classification = _classify_acute_toxicity(ate_mix, route)
            if classification:
                route_label = {"oral": "口服", "dermal": "经皮", "inhalation": "吸入"}[route]
                classification_with_route = f"{classification} ({route_label})"
                if classification_with_route not in result.mixture_classification:
                    result.mixture_classification.append(classification_with_route)
                result.calculation_log.append(f"  {route_label}途径分类: {classification_with_route}")
    
    # ============================================
    # 2. 水生环境危害加合法
    # ============================================
    result.calculation_log.append("\n" + "=" * 60)
    result.calculation_log.append("2. 水生环境危害加合法判定")
    result.calculation_log.append("=" * 60)
    
    aquatic_class, aquatic_sum, c1_sum, c2_sum, c3_sum = _calculate_aquatic_chronic_classification(
        ingredient_data_list, result.calculation_log
    )
    result.aquatic_chronic_1_sum = c1_sum
    result.aquatic_chronic_2_sum = c2_sum
    result.aquatic_chronic_3_sum = c3_sum
    if aquatic_class:
        result.aquatic_chronic_classification = aquatic_class
        result.aquatic_chronic_sum = aquatic_sum
        if aquatic_class not in result.mixture_classification:
            result.mixture_classification.append(aquatic_class)
    
    # ============================================
    # 3. cut-off 判定（不适用加合法的危害）
    # ============================================
    result.calculation_log.append("\n" + "=" * 60)
    result.calculation_log.append("3. cut-off 判定（致癌性、生殖毒性、诱变性等）")
    result.calculation_log.append("=" * 60)
    
    non_additivity_categories = ["Carc.", "Muta.", "Repr.", "Skin Sens."]
    for ing in ingredient_data_list:
        for ghs_class in ing.ghs_classification:
            # 检查是否为不适用加合法的类别
            if any(cat in ghs_class for cat in non_additivity_categories):
                if _meets_cutoff(ing):
                    if ghs_class not in result.mixture_classification:
                        result.mixture_classification.append(ghs_class)
                    result.calculation_log.append(
                        f"  成分 {ing.name or ing.cas}: {ghs_class} "
                        f"(浓度 {ing.mass_percent}% ≥ cut-off)"
                    )
    
    # ============================================
    # 4. 危险成分与非危险成分分类
    # ============================================
    result.calculation_log.append("\n" + "=" * 60)
    result.calculation_log.append("4. 危险成分判定")
    result.calculation_log.append("=" * 60)
    
    for ing in ingredient_data_list:
        if _is_hazardous_ingredient(ing):
            result.hazardous_ingredients.append({
                "cas": ing.cas,
                "name": ing.name,
                "name_cn": ing.name_cn,
                "classification": ing.ghs_classification.copy(),
                "mass_percent": ing.mass_percent,
            })
            result.calculation_log.append(
                f"  危险成分: {ing.name or ing.cas} "
                f"(浓度: {ing.mass_percent}%, 分类: {', '.join(ing.ghs_classification)})"
            )
        else:
            result.non_hazardous_ingredients.append({
                "cas": ing.cas,
                "name": ing.name,
                "name_cn": ing.name_cn,
            })
            result.calculation_log.append(
                f"  非危险成分: {ing.name or ing.cas} (浓度: {ing.mass_percent}%)"
            )
    
    result.calculation_log.append("\n" + "=" * 60)
    result.calculation_log.append("判定完成")
    result.calculation_log.append("=" * 60)
    
    return result


def _tox_summary_text(route: str, ate_mix: float, ld50_mix: float, classification: Optional[str]) -> str:
    """生成急性毒性单途径描述文本。"""
    route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
    if route == "inhalation":
        unit = "mg/L"
        val_str = f"{ld50_mix:.2f} {unit}"
    else:
        unit = "mg/kg"
        val_str = f"{ld50_mix:.2f} {unit}"
    cat_str = classification if classification else "未分类"
    return f"根据混合物加合法计算，{route_label} ATE mix 对应 {val_str}，属于 {cat_str}。"


def format_result_for_msds(result: MixtureClassificationResult) -> Dict[str, Any]:
    """
    将判定结果格式化为 MSDS 输出格式，含 tox_detail（急性毒性数值与描述）和 eco_detail（水生环境危害计算细节）。
    
    返回格式：
    {
        "mixture_classification": [...],
        "ate": {...},
        "tox_detail": { "oral": { "ate_mix", "ld50_mix", "classification", "summary_text" }, ... },
        "eco_detail": { "aquatic_chronic": { "classification", "sum_cm", "chronic_1_sum", ... } },
        "section_11_toxicology": {...},
        "section_12_ecology": {...},
        ...
    }
    """
    output: Dict[str, Any] = {
        "mixture_classification": result.mixture_classification.copy(),
        "ate": result.ate.copy(),
        "hazardous_ingredients": result.hazardous_ingredients.copy(),
        "non_hazardous_ingredients": result.non_hazardous_ingredients.copy(),
        "tox_detail": {},
        "eco_detail": {},
    }
    
    for route in ["oral", "dermal", "inhalation"]:
        ate_val = result.ate.get(route)
        if ate_val is None or ate_val <= 0:
            continue
        ld50_mix = _ate_to_ld50(ate_val, route)
        classification = _classify_acute_toxicity(ate_val, route)
        summary_text = _tox_summary_text(route, ate_val, ld50_mix, classification)
        output["tox_detail"][route] = {
            "ate_mix": ate_val,
            "ld50_mix": ld50_mix,
            "classification": classification,
            "summary_text": summary_text,
        }
    
    if result.aquatic_chronic_classification:
        c1 = result.aquatic_chronic_1_sum or 0.0
        c2 = result.aquatic_chronic_2_sum or 0.0
        c3 = result.aquatic_chronic_3_sum or 0.0
        sum_cm = result.aquatic_chronic_sum or 0.0
        summary_text = (
            f"水生环境慢性危害分类（加合法）：{result.aquatic_chronic_classification}；"
            f"Σ(C×M) 相关：Chronic 1 贡献 {c1:.2f}%，Chronic 2 贡献 {c2:.2f}%，Chronic 3 贡献 {c3:.2f}%（含 M 因子加权）。"
        )
        output["eco_detail"]["aquatic_chronic"] = {
            "classification": result.aquatic_chronic_classification,
            "sum_cm": sum_cm,
            "chronic_1_sum": c1,
            "chronic_2_sum": c2,
            "chronic_3_sum": c3,
            "summary_text": summary_text,
        }
    else:
        c1 = result.aquatic_chronic_1_sum or 0.0
        c2 = result.aquatic_chronic_2_sum or 0.0
        c3 = result.aquatic_chronic_3_sum or 0.0
        if c1 > 0 or c2 > 0 or c3 > 0:
            summary_text = (
                f"水生环境慢性危害（加合法）：未达分类阈值。"
                f"Chronic 1 贡献 {c1:.2f}%，Chronic 2 贡献 {c2:.2f}%，Chronic 3 贡献 {c3:.2f}%。"
            )
            output["eco_detail"]["aquatic_chronic"] = {
                "classification": None,
                "sum_cm": c1 + c2 + c3,
                "chronic_1_sum": c1,
                "chronic_2_sum": c2,
                "chronic_3_sum": c3,
                "summary_text": summary_text,
            }
    
    # 兼容：第11/12部分结构化（供 msds_section_filler 等使用）
    section_11: Dict[str, Any] = {}
    for route in ["oral", "dermal", "inhalation"]:
        if result.ate.get(route):
            section_11[f"acute_toxicity_{route}"] = {
                "ate": result.ate[route],
                "classification": _classify_acute_toxicity(result.ate[route], route),
            }
    if section_11:
        output["section_11_toxicology"] = section_11
    
    if result.aquatic_chronic_classification:
        output["section_12_ecology"] = {
            "aquatic_chronic": {
                "classification": result.aquatic_chronic_classification,
                "sum_cm": result.aquatic_chronic_sum,
            }
        }
    
    return output
