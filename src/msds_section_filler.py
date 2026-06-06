# -*- coding: utf-8 -*-
"""
MSDS 章节字段填充模块
基于检索到的数据填充 MSDS 各章节字段
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from src.ghs_regulation_engine import classify_mixture_msds

# 导入加合法结果类型
try:
    from src.mixture_additivity_classifier import MixtureClassificationResult
    ADDITIVITY_AVAILABLE = True
except ImportError:
    ADDITIVITY_AVAILABLE = False
    MixtureClassificationResult = None


def _format_value(v: Any, unit: str = "") -> str:
    """格式化数值"""
    if v is None:
        return "无可用数据"
    if isinstance(v, (int, float)):
        if unit:
            return f"{v} {unit}"
        return str(v)
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v) if v else "无可用数据"
    return str(v) if v else "无可用数据"


def fill_section1(safety_summary: Optional[str], p_statements: Dict[str, Any]) -> Dict[str, str]:
    """
    填充 Section 1（安全操作建议）
    来自 P 语句归纳 + 安全摘要
    非危险成分不生成
    """
    section1 = {}
    
    # P 语句归纳
    core_p = p_statements.get("core", [])
    if core_p:
        section1["安全操作建议"] = "；".join(core_p)
    
    # 安全摘要
    if safety_summary:
        section1["安全操作建议"] = (section1.get("安全操作建议", "") + "\n\n" + safety_summary).strip()
    
    if not section1:
        section1["安全操作建议"] = "无特殊安全操作要求"
    
    return section1


def fill_section2(
    mixture_classification: Dict[str, List[str]],
    signal_word: str,
    h_statements: List[str],
    p_statements: Dict[str, Any],
) -> Dict[str, str]:
    """
    填充 Section 2（危险性概述）
    - GHS 分类（混合物）
    - H 语句（去重 + 分组）
    - Signal Word（唯一）
    - 核心 P 语句（不堆砌）
    """
    section2 = {}
    
    # GHS 分类
    all_classifications = []
    for category_list in mixture_classification.values():
        all_classifications.extend(category_list)
    section2["GHS分类"] = "; ".join(all_classifications) if all_classifications else "未分类"
    
    # H 语句
    section2["H代码"] = "; ".join(h_statements) if h_statements else "无"
    
    # Signal Word
    section2["信号词"] = signal_word
    
    # P 语句
    core_p = p_statements.get("core", [])
    section2["P代码"] = "; ".join(core_p) if core_p else "无"
    
    return section2


def fill_section9(physical_properties: Dict[str, Any]) -> Dict[str, str]:
    """
    填充 Section 9（理化性质）
    - 沸点
    - 熔点
    - 密度
    - 闪点
    - 若无数据，标注"无可用数据"
    """
    section9 = {}
    
    section9["沸点(°C)"] = _format_value(physical_properties.get("boiling_point"), "°C")
    section9["熔点(°C)"] = _format_value(physical_properties.get("melting_point"), "°C")
    section9["密度(g/cm³)"] = _format_value(physical_properties.get("density"), "g/cm³")
    section9["闪点(°C)"] = _format_value(physical_properties.get("flash_point"), "°C")
    section9["自燃温度(°C)"] = _format_value(physical_properties.get("autoignition_temp"), "°C")
    section9["蒸气压(kPa)"] = _format_value(physical_properties.get("vapor_pressure"), "kPa")
    
    return section9


def fill_section11(
    toxicology_summary: Optional[str],
    ld50_oral: Optional[str],
    lc50_inhalation: Optional[str],
    classification: List[str],
    h_statements: List[str],
    additivity_result: Optional[Any] = None,
) -> Dict[str, str]:
    """
    填充 Section 11（毒理学）
    - 急性毒性摘要（优先使用加合法结果）
    - LD50 / LC50（如有）
    - 皮肤/眼睛刺激性
    - 致敏 / 致癌性（如适用）
    
    加合法生成的急性毒性信息自动填写进入第11部分
    """
    section11 = {}
    
    tox_info = []
    
    # 优先使用加合法计算的急性毒性结果
    if additivity_result and hasattr(additivity_result, 'ate'):
        ate = additivity_result.ate
        if ate.get("oral"):
            ate_oral = ate["oral"]
            ld50_oral_calc = ate_oral * 1000.0  # ATE 转 LD50
            tox_info.append(f"急性经口LD50（混合物加合法计算）: {ld50_oral_calc:.2f} mg/kg (ATE={ate_oral:.4f} mg/kg)")
        if ate.get("dermal"):
            ate_dermal = ate["dermal"]
            ld50_dermal_calc = ate_dermal * 1000.0
            tox_info.append(f"急性经皮LD50（混合物加合法计算）: {ld50_dermal_calc:.2f} mg/kg (ATE={ate_dermal:.4f} mg/kg)")
        if ate.get("inhalation"):
            ate_inhalation = ate["inhalation"]
            lc50_inhalation_calc = ate_inhalation * 10.0  # ATE 转 LC50
            tox_info.append(f"急性吸入LC50（混合物加合法计算）: {lc50_inhalation_calc:.2f} mg/L (ATE={ate_inhalation:.4f} mg/L)")
        
        # 添加加合法计算的分类
        for mix_class in additivity_result.mixture_classification:
            if "Acute Tox" in mix_class:
                tox_info.append(f"混合物急性毒性分类（加合法）: {mix_class}")
    
    # 如果没有加合法结果，使用原始数据
    if not tox_info:
        if ld50_oral:
            tox_info.append(f"急性经口LD50: {ld50_oral} mg/kg")
        
        if lc50_inhalation:
            tox_info.append(f"急性吸入LC50: {lc50_inhalation} mg/L")
    
    # 从分类中提取毒理信息
    for ghs_class in classification:
        if "Acute Tox" in ghs_class and not any("加合法" in t for t in tox_info):
            tox_info.append(f"急性毒性: {ghs_class}")
        elif "Skin" in ghs_class or "Eye" in ghs_class:
            tox_info.append(f"皮肤/眼睛刺激: {ghs_class}")
        elif "Carc" in ghs_class:
            tox_info.append(f"致癌性: {ghs_class}")
        elif "Muta" in ghs_class:
            tox_info.append(f"致突变性: {ghs_class}")
        elif "Repr" in ghs_class:
            tox_info.append(f"生殖毒性: {ghs_class}")
        elif "Skin Sens" in ghs_class:
            tox_info.append(f"皮肤致敏: {ghs_class}")
    
    # 从 H 语句中提取
    for h in h_statements:
        if h.startswith("H30") or h.startswith("H31"):
            tox_info.append(f"危险声明: {h}")
    
    # 毒理学摘要
    if toxicology_summary:
        tox_info.append(f"\n毒理学摘要:\n{toxicology_summary}")
    
    section11["毒性信息"] = "\n".join(tox_info) if tox_info else "无可用数据"
    
    return section11


def fill_section12(
    additivity_result: Optional[Any] = None,
) -> Dict[str, str]:
    """
    填充 Section 12（生态学信息）
    
    加合法生成的水生环境危害信息自动填写进入第12部分
    """
    section12 = {}
    
    eco_info = []
    
    # 使用加合法计算的水生环境危害结果
    if additivity_result and hasattr(additivity_result, 'aquatic_chronic_classification'):
        if additivity_result.aquatic_chronic_classification:
            classification = additivity_result.aquatic_chronic_classification
            sum_cm = additivity_result.aquatic_chronic_sum or 0.0
            eco_info.append(
                f"水生环境慢性危害分类（加合法计算）: {classification}\n"
                f"Σ(C×M) = {sum_cm:.2f}%"
            )
    
    if not eco_info:
        eco_info.append("无可用数据")
    
    section12["生态毒性"] = "\n".join(eco_info)
    
    return section12


def fill_all_sections(
    mixture_data: Dict[str, Any],
    ingredient_data_list: List[Dict[str, Any]],
    additivity_result: Optional[Any] = None,
) -> Dict[str, Dict[str, str]]:
    """
    填充所有 MSDS 章节
    
    输入：
        mixture_data: 混合物整体数据（分类、H/P语句等）
        ingredient_data_list: 各成分的数据列表
        additivity_result: GB/T 16483 加合法计算结果（可选）
    
    输出：
        {
            "section1": {...},
            "section2": {...},
            "section9": {...},
            "section11": {...},  # 包含加合法计算的急性毒性
            "section12": {...}  # 包含加合法计算的水生环境危害
        }
    """
    # 提取混合物数据
    mixture_classification = mixture_data.get("classification", {})
    signal_word = mixture_data.get("signal_word", "Warning")
    h_statements = mixture_data.get("h_statements", {}).get("GHS", [])
    p_statements = mixture_data.get("p_statements", {})
    
    # 合并所有成分的物化性质（取第一个非空值）
    physical_properties = {}
    toxicology_summary = None
    safety_summary = None
    ld50_oral = None
    lc50_inhalation = None
    
    for ing_data in ingredient_data_list:
        raw = ing_data.get("raw", {})
        
        # 物化性质
        for key in ["boiling_point", "melting_point", "density", "flash_point", 
                    "autoignition_temp", "vapor_pressure"]:
            if key not in physical_properties and raw.get(key):
                physical_properties[key] = raw.get(key)
        
        # 毒理学
        if not toxicology_summary and raw.get("toxicology_summary"):
            toxicology_summary = raw.get("toxicology_summary")
        if not safety_summary and raw.get("safety_summary"):
            safety_summary = raw.get("safety_summary")
        if not ld50_oral and raw.get("ld50_oral"):
            ld50_oral = raw.get("ld50_oral")
        if not lc50_inhalation and raw.get("lc50_inhalation"):
            lc50_inhalation = raw.get("lc50_inhalation")
    
    # 填充各章节
    sections = {
        "section1": fill_section1(safety_summary, p_statements),
        "section2": fill_section2(mixture_classification, signal_word, h_statements, p_statements),
        "section9": fill_section9(physical_properties),
        "section11": fill_section11(
            toxicology_summary, 
            ld50_oral, 
            lc50_inhalation, 
            mixture_classification.get("health", []), 
            h_statements,
            additivity_result=additivity_result,
        ),
        "section12": fill_section12(additivity_result=additivity_result),
    }
    
    return sections
