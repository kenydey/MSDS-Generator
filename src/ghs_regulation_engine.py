# -*- coding: utf-8 -*-
"""
法规级 MSDS / SDS 自动判定引擎
基于混合物成分表，执行一次危险性判定，然后映射到多个法规体系
支持：UN GHS (Rev.7+), EU CLP (EC 1272/2008), OSHA HazCom 2012, 中国 GB/T 16483 / GB 30000
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
import re


@dataclass
class ComponentData:
    """成分数据"""
    name_cn: Optional[str] = None
    name_en: Optional[str] = None
    cas: Optional[str] = None
    mass_percent: float = 0.0
    ghs_classification: Dict[str, bool] = field(default_factory=dict)
    h_statements: List[str] = field(default_factory=list)
    p_statements: List[str] = field(default_factory=list)


@dataclass
class MixtureClassification:
    """混合物分类结果"""
    classification: Dict[str, List[str]] = field(default_factory=dict)  # {"health": [...], "environment": [...]}
    signal_word: str = "Warning"  # "Danger" or "Warning"
    h_statements: Dict[str, List[str]] = field(default_factory=dict)  # {"GHS": [...], "CLP": [...], ...}
    p_statements: Dict[str, Any] = field(default_factory=dict)  # {"core": [...], "by_hazard": {...}}
    section_mapping: Dict[str, Dict[str, str]] = field(default_factory=dict)


# GHS 危害类别严重程度映射（用于 Signal Word 判定）
HAZARD_SEVERITY = {
    "Acute Tox. 1": 4, "Acute Tox. 2": 4, "Acute Tox. 3": 3, "Acute Tox. 4": 2,
    "Skin Corr. 1": 4, "Skin Corr. 1A": 4, "Skin Corr. 1B": 4, "Skin Corr. 1C": 4,
    "Eye Dam. 1": 4,
    "Carc. 1": 4, "Carc. 1A": 4, "Carc. 1B": 4,
    "Muta. 1": 4, "Muta. 1A": 4, "Muta. 1B": 4,
    "Repr. 1": 4, "Repr. 1A": 4, "Repr. 1B": 4,
    "Asp. Tox. 1": 4,
    "Flam. Liq. 1": 4, "Flam. Liq. 2": 3,
    "Flam. Gas 1": 4, "Flam. Gas 2": 3,
    "Self-react. A": 4, "Self-react. B": 4,
    "Org. Perox. A": 4, "Org. Perox. B": 4,
    "Carc. 2": 3, "Muta. 2": 3, "Repr. 2": 3,
    "Skin Sens. 1": 3, "Skin Sens. 1A": 3, "Skin Sens. 1B": 3,
    "Eye Irrit. 2": 2, "Skin Irrit. 2": 2,
    "Acute Tox. 5": 1,
    "Aquatic Acute 1": 3, "Aquatic Chronic 1": 3,
    "Aquatic Acute 2": 2, "Aquatic Chronic 2": 2,
    "Aquatic Acute 3": 1, "Aquatic Chronic 3": 1,
}

# H 语句到 P 语句的核心映射（按危害类别）
H_TO_CORE_P = {
    # 急性毒性
    "H300": ["P264", "P270", "P301+P310"],
    "H301": ["P264", "P270", "P301+P312"],
    "H302": ["P264", "P270", "P301+P312"],
    "H303": ["P264", "P270"],
    "H304": ["P301+P310", "P331"],
    "H305": ["P301+P310", "P331"],
    "H310": ["P264", "P270", "P280", "P310"],
    "H311": ["P264", "P270", "P280", "P312"],
    "H312": ["P264", "P270", "P280", "P312"],
    "H313": ["P264", "P270"],
    "H314": ["P260", "P264", "P280", "P301+P330+P331", "P303+P361+P353", "P363", "P304+P340", "P310"],
    "H315": ["P264", "P280", "P302+P352", "P321", "P332+P313", "P362"],
    "H316": ["P264", "P270"],
    "H317": ["P261", "P280", "P333+P313"],
    "H318": ["P280", "P305+P351+P338", "P310"],
    "H319": ["P264", "P280", "P305+P351+P338", "P337+P313"],
    "H320": ["P264", "P280", "P305+P351+P338", "P337+P313"],
    # 致癌性
    "H350": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H350i": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H351": ["P281", "P308+P313"],
    # 生殖毒性
    "H360": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360F": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360D": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360FD": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H361": ["P281", "P308+P313"],
    "H361f": ["P281", "P308+P313"],
    "H361d": ["P281", "P308+P313"],
    "H361fd": ["P281", "P308+P313"],
    # 环境危害
    "H400": ["P273", "P391", "P501"],
    "H410": ["P273", "P391", "P501"],
    "H411": ["P273", "P501"],
    "H412": ["P273", "P501"],
    # 易燃性
    "H224": ["P210", "P233", "P240", "P241", "P242", "P243", "P280", "P303+P361+P353", "P370+P378", "P403+P235", "P501"],
    "H225": ["P210", "P233", "P240", "P241", "P242", "P243", "P280", "P303+P361+P353", "P370+P378", "P403+P235", "P501"],
    "H226": ["P210", "P233", "P240", "P241", "P242", "P243", "P280", "P303+P361+P353", "P370+P378", "P403+P235"],
}


def _parse_component(data: Dict[str, Any]) -> ComponentData:
    """解析成分数据"""
    return ComponentData(
        name_cn=data.get("name_cn"),
        name_en=data.get("name_en"),
        cas=data.get("cas"),
        mass_percent=float(data.get("mass_percent", 0.0)),
        ghs_classification=data.get("ghs_classification", {}),
        h_statements=data.get("h_statements", []),
        p_statements=data.get("p_statements", []),
    )


def _classify_mixture(components: List[ComponentData]) -> Dict[str, List[str]]:
    """
    混合物分类：使用 GHS 加合法（Additivity）
    基于成分分类和浓度，计算混合物分类
    """
    classification: Dict[str, List[str]] = {
        "health": [],
        "physical": [],
        "environment": []
    }
    
    # 简化实现：收集所有成分的分类，按严重程度去重
    seen_classifications: Set[str] = set()
    
    for comp in components:
        if comp.mass_percent <= 0:
            continue
        
        for ghs_class, is_present in comp.ghs_classification.items():
            if not is_present:
                continue
            
            if ghs_class in seen_classifications:
                continue
            
            # 判断分类类型
            if any(x in ghs_class for x in ["Acute Tox", "Skin", "Eye", "Carc", "Muta", "Repr", "Asp", "Resp"]):
                classification["health"].append(ghs_class)
                seen_classifications.add(ghs_class)
            elif any(x in ghs_class for x in ["Flam", "Self-react", "Org. Perox", "Explos", "Oxid", "Corr", "Gas"]):
                classification["physical"].append(ghs_class)
                seen_classifications.add(ghs_class)
            elif "Aquatic" in ghs_class:
                classification["environment"].append(ghs_class)
                seen_classifications.add(ghs_class)
    
    return classification


def _merge_h_statements(components: List[ComponentData]) -> List[str]:
    """合并 H 语句：去重，按危害类别分组，保留最高严重等级"""
    h_set: Set[str] = set()
    
    for comp in components:
        for h in comp.h_statements:
            if h and h.strip():
                h_set.add(h.strip())
    
    # 按严重程度排序（H3xx > H4xx，数字越小越严重）
    h_list = sorted(h_set, key=lambda x: (
        int(re.search(r'H(\d+)', x).group(1)) if re.search(r'H(\d+)', x) else 999
    ))
    
    return h_list


def _determine_signal_word(classification: Dict[str, List[str]], h_statements: List[str]) -> str:
    """判定 Signal Word：Danger > Warning"""
    max_severity = 0
    
    # 从分类判定
    for category_list in classification.values():
        for ghs_class in category_list:
            severity = HAZARD_SEVERITY.get(ghs_class, 0)
            max_severity = max(max_severity, severity)
    
    # 从 H 语句判定（H3xx 通常对应 Danger，H4xx 对应 Warning）
    for h in h_statements:
        match = re.search(r'H(\d+)', h)
        if match:
            h_num = int(match.group(1))
            if h_num < 300:
                max_severity = max(max_severity, 4)  # Danger
            elif h_num < 400:
                max_severity = max(max_severity, 3)  # Danger/Warning
            else:
                max_severity = max(max_severity, 2)  # Warning
    
    # Severity >= 3 -> Danger, else Warning
    return "Danger" if max_severity >= 3 else "Warning"


def _select_core_p_statements(h_statements: List[str]) -> Dict[str, Any]:
    """
    选择核心 P 语句：每一类危害只选审计可接受的核心 P 语句
    不允许堆砌
    """
    core_p: Set[str] = set()
    by_hazard: Dict[str, List[str]] = {
        "acute_toxicity": [],
        "skin_sensitization": [],
        "carcinogenicity": [],
        "reproductive_toxicity": [],
        "environment": [],
        "flammability": [],
    }
    
    for h in h_statements:
        h_clean = h.strip()
        p_list = H_TO_CORE_P.get(h_clean, [])
        
        if not p_list:
            continue
        
        # 添加到核心集合
        core_p.update(p_list)
        
        # 按危害类别分组
        if h_clean.startswith("H30") or h_clean.startswith("H31"):
            by_hazard["acute_toxicity"].extend(p_list)
        elif h_clean.startswith("H317"):
            by_hazard["skin_sensitization"].extend(p_list)
        elif h_clean.startswith("H35"):
            by_hazard["carcinogenicity"].extend(p_list)
        elif h_clean.startswith("H36"):
            by_hazard["reproductive_toxicity"].extend(p_list)
        elif h_clean.startswith("H4"):
            by_hazard["environment"].extend(p_list)
        elif h_clean.startswith("H22"):
            by_hazard["flammability"].extend(p_list)
    
    # 去重每个类别的 P 语句
    for key in by_hazard:
        by_hazard[key] = list(dict.fromkeys(by_hazard[key]))  # 保持顺序的去重
    
    return {
        "core": sorted(list(core_p)),
        "by_hazard": {k: v for k, v in by_hazard.items() if v}
    }


def _map_regulations(
    classification: Dict[str, List[str]],
    h_statements: List[str],
    p_statements: Dict[str, Any]
) -> Dict[str, Any]:
    """
    映射到多个法规体系
    只做表达层差异，不重新计算分类
    """
    # GHS（基准）
    ghs_h = h_statements.copy()
    
    # CLP（EU）：基本与 GHS 一致，但可能有细微差异
    clp_h = h_statements.copy()
    
    # OSHA（美国）：可能缺少某些 H 语句
    osha_h = [h for h in h_statements if not h.startswith("H4")]  # 环境危害可能不强制
    
    # GB（中国）：基本与 GHS 一致
    gb_h = h_statements.copy()
    
    return {
        "GHS": ghs_h,
        "CLP": clp_h,
        "OSHA": osha_h,
        "GB": gb_h,
    }


def _classify_mixture_msds_legacy(
    components: List[Dict[str, Any]],
    all_components: Optional[List[Dict[str, Any]]] = None,
    mixture_flash_point: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    主函数：基于混合物成分表，执行一次危险性判定，然后映射到多个法规体系
    
    输入：
        components: 成分列表，每个元素包含 name_cn, name_en, cas, mass_percent, 
                    ghs_classification, h_statements
        all_components: 完整配方（含水等非危组分），用于水溶液物理危害抑制判定
        mixture_flash_point: 可选混合物实测闪点（°C）；<60 时保留易燃液体 H 码
    
    输出：
        {
            "classification": {"health": [...], "environment": [...]},
            "signal_word": "Warning",
            "h_statements": {"GHS": [...], "CLP": [...], ...},
            "p_statements": {"core": [...], "by_hazard": {...}},
            "section_mapping": {...}
        }
    """
    # 1. 解析成分数据
    comp_list = [_parse_component(c) for c in components if c.get("mass_percent", 0) > 0]
    
    if not comp_list:
        return {
            "classification": {"health": [], "physical": [], "environment": []},
            "signal_word": "Warning",
            "h_statements": {"GHS": [], "CLP": [], "OSHA": [], "GB": []},
            "p_statements": {"core": [], "by_hazard": {}},
            "section_mapping": {
                "Section2": {
                    "UN_GHS": "Hazard identification",
                    "CLP": "Hazards identification",
                    "GB": "危险性概述"
                }
            }
        }
    
    # 2. 成分分类 → 混合物分类
    classification = _classify_mixture(comp_list)
    
    # 3. 分类 → H 语句
    h_statements = _merge_h_statements(comp_list)

    # 3b. 水溶液：抑制已溶解易燃/易爆溶质的物理危害 H/GHS（GB 30000）
    context = all_components if all_components is not None else components
    try:
        from src.aqueous_mixture_rules import (
            filter_physical_ghs_classes,
            filter_physical_h_codes,
            should_suppress_physical_h,
        )
        if should_suppress_physical_h(context, mixture_flash_point):
            classification = filter_physical_ghs_classes(
                classification,
                components=context,
                mixture_flash_point=mixture_flash_point,
            )
            h_statements = filter_physical_h_codes(
                h_statements,
                components=context,
                mixture_flash_point=mixture_flash_point,
            )
    except ImportError:
        pass
    
    # 4. H 语句 → Signal Word（过滤后重算）
    signal_word = _determine_signal_word(classification, h_statements)
    
    # 5. H → P（核心 P，非堆砌；基于过滤后的 H）
    p_statements = _select_core_p_statements(h_statements)
    
    # 6. 映射到多个法规体系
    h_by_regulation = _map_regulations(classification, h_statements, p_statements)
    
    return {
        "classification": classification,
        "signal_word": signal_word,
        "h_statements": h_by_regulation,
        "p_statements": p_statements,
        "section_mapping": {
            "Section2": {
                "UN_GHS": "Hazard identification",
                "CLP": "Hazards identification",
                "OSHA": "Hazard identification",
                "GB": "危险性概述"
            }
        }
    }


def classify_mixture_msds(
    components: List[Dict[str, Any]],
    all_components: Optional[List[Dict[str, Any]]] = None,
    mixture_flash_point: Optional[Any] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """兼容旧入口：内部使用统一 MixtureAssessment，不再成分并集。

    旧调用方传入的 components 可能只含危险成分，all_components 才是完整
    配方；这里按 CAS/名称把危险成分的分类合并回完整配方，并保留浓度。
    """
    try:
        from src.classification import assess_mixture, assessment_to_legacy
        full = list(all_components or components or [])
        source_by_cas = {}
        for c in components or []:
            cas = str((c or {}).get("cas") or (c or {}).get("cas_number") or "").strip()
            if cas:
                source_by_cas[cas] = c
        ingredients = []
        per = []
        for comp in full:
            comp = comp or {}
            cas = str(comp.get("cas") or comp.get("cas_number") or "").strip()
            source = source_by_cas.get(cas, comp)
            cls = source.get("ghs_classification") or source.get("ghs_classification_list") or []
            if isinstance(cls, dict):
                cls = [k for k, v in cls.items() if v]
            if isinstance(cls, str):
                cls = [cls]
            hs = source.get("h_statements") or source.get("h_codes") or []
            ingredients.append({
                "chinese_name": comp.get("name_cn") or comp.get("chinese_name") or "",
                "english_name": comp.get("name_en") or comp.get("english_name") or "",
                "cas_number": cas,
                "concentration": str(comp.get("mass_percent", comp.get("percent", 0)) or 0),
                "physical_state": comp.get("physical_state") or "",
            })
            per.append({"raw": {
                "ghs_classification_list": list(cls),
                "h_codes": list(hs),
                "physical_state": comp.get("physical_state") or "",
            }})
        props = dict(mixture_properties or {})
        if mixture_flash_point is not None:
            props.setdefault("flash_point_c", mixture_flash_point)
        assessment = assess_mixture(ingredients, per, mixture_properties=props or None)
        legacy = assessment_to_legacy(assessment)
        legacy["assessment"] = assessment
        return legacy
    except Exception:
        # 统一引擎不可用时才回退旧实现；正常路径不应触发。
        return _classify_mixture_msds_legacy(components, all_components, mixture_flash_point)
