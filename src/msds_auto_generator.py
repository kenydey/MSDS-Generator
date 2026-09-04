# -*- coding: utf-8 -*-
"""
MSDS 自动生成引擎 + 数据编排器（主模块）
整合所有功能：成分危险判定、数据检索、混合物分类、MSDS字段填充
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple
from src.ingredient_hazard_classifier import determine_ingredient_hazard_status, IngredientHazardStatus

try:
    from src.api_keys import is_offline_mode
except ImportError:
    is_offline_mode = lambda: False
from src.data_orchestrator import orchestrate_data_retrieval
from src.ghs_regulation_engine import classify_mixture_msds
from src.msds_section_filler import fill_all_sections

# 导入 GB/T 16483 混合物加合法判定引擎
try:
    from src.mixture_additivity_classifier import (
        classify_mixture,
        format_result_for_msds,
        IngredientData,
    )
    ADDITIVITY_CLASSIFIER_AVAILABLE = True
except ImportError:
    ADDITIVITY_CLASSIFIER_AVAILABLE = False
    classify_mixture = None
    format_result_for_msds = None
    IngredientData = None


# 模块级内存缓存：identifier -> 检索结果，同一进程内重复 CAS/名称不重复请求
_retrieval_cache: Dict[str, Dict[str, Any]] = {}

_CAS_PATTERN = re.compile(r"^\d{2,7}-\d{2}-\d$")


def _cache_key(identifier: str) -> str:
    """规范化缓存 key：CAS 用 strip，否则 strip+lower"""
    s = (identifier or "").strip()
    if not s:
        return ""
    if _CAS_PATTERN.match(s):
        return s
    return s.lower()


def _safe_mass_percent(v: Any) -> float:
    """安全解析质量百分比，支持 '5.2'、'5.2%'、5.2 等格式"""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().replace("%", "").strip()
    if not s:
        return 0.0
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def process_ingredients_table(
    ingredients: List[Dict[str, Any]],
    progress_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    处理成分表，自动判定危险/非危险成分，并生成 MSDS 数据
    
    输入：
        ingredients: 成分列表，每个元素包含：
            - cas: CAS号（可选）
            - name / name_en: 英文名称（可选）
            - name_cn: 中文名称（可选）
            - mass_percent: 质量百分比
    
    输出：
        {
            "hazardous_ingredients": [...],  # 危险成分列表
            "non_hazardous_ingredients": [...],  # 非危险成分列表
            "mixture_classification": {...},  # 混合物分类
            "signal_word": "...",
            "h_statements": [...],
            "p_statements": {...},
            "sections": {
                "section1": {...},
                "section2": {...},
                "section9": {...},
                "section11": {...}
            },
            "ingredient_data": [...]  # 每个成分的详细数据
        }
    """
    # 步骤1：为每个成分检索数据（有 identifier 的并行检索，无 identifier 的填空）
    total = len(ingredients)
    ingredient_data_list: List[Optional[Dict[str, Any]]] = [None] * total
    echa_clp_data_map: Dict[str, Dict[str, Any]] = {}

    def _fetch_one(item: Tuple[int, Dict[str, Any], str, float]) -> Tuple[int, Dict[str, Any], str, float, Dict[str, Any]]:
        i, ing, identifier, mass = item
        try:
            data = orchestrate_data_retrieval(identifier)
        except Exception:
            data = {}
        return (i, ing, identifier, mass, data)

    # 先处理无 identifier 的槽位并收集待检索任务
    tasks: List[Tuple[int, Dict[str, Any], str, float]] = []
    for i, ing in enumerate(ingredients):
        identifier = ing.get("cas") or ing.get("name") or ing.get("name_en") or ing.get("name_cn")
        identifier = str(identifier).strip() if identifier else ""
        mass = _safe_mass_percent(ing.get("mass_percent"))
        if not identifier:
            ingredient_data_list[i] = {
                "cas": ing.get("cas"),
                "name": ing.get("name") or ing.get("name_en"),
                "name_cn": ing.get("name_cn"),
                "mass_percent": mass,
                "raw": {},
            }
            if progress_callback and total:
                progress_callback(i + 1, total, "")
            continue
        cache_key = _cache_key(identifier)
        if cache_key and cache_key in _retrieval_cache:
            data = _retrieval_cache[cache_key]
            cas = data.get("_cas_number") or ing.get("cas") or ""
            cas = str(cas).strip() if cas else ""
            if cas:
                echa_clp_data_map[cas] = {
                    "ghs_classification_list": data.get("ghs_classification_list") or [],
                    "h_codes": data.get("h_codes") or [],
                    "p_codes": data.get("p_codes") or [],
                }
            ingredient_data_list[i] = {
                "cas": cas or ing.get("cas"),
                "name": ing.get("name") or ing.get("name_en"),
                "name_cn": ing.get("name_cn"),
                "mass_percent": mass,
                "raw": data,
            }
            if progress_callback and total:
                progress_callback(i + 1, total, identifier)
            continue
        tasks.append((i, ing, identifier, mass))

    # 并行检索未命中缓存的成分
    max_workers = min(4, len(tasks)) if tasks else 0
    done = 0
    if max_workers > 0:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(_fetch_one, t): t for t in tasks}
            for future in as_completed(futures):
                i, ing, identifier, mass, data = future.result()
                cache_key = _cache_key(identifier)
                if cache_key:
                    _retrieval_cache[cache_key] = data
                cas = data.get("_cas_number") or ing.get("cas") or ""
                cas = str(cas).strip() if cas else ""
                if cas:
                    echa_clp_data_map[cas] = {
                        "ghs_classification_list": data.get("ghs_classification_list") or [],
                        "h_codes": data.get("h_codes") or [],
                        "p_codes": data.get("p_codes") or [],
                    }
                ingredient_data_list[i] = {
                    "cas": cas or ing.get("cas"),
                    "name": ing.get("name") or ing.get("name_en"),
                    "name_cn": ing.get("name_cn"),
                    "mass_percent": mass,
                    "raw": data,
                }
                done += 1
                if progress_callback and total:
                    progress_callback(done + (total - len(tasks)), total, identifier)

    # 确保所有槽位已填（兜底）
    for i in range(total):
        if ingredient_data_list[i] is None:
            ing = ingredients[i]
            ingredient_data_list[i] = {
                "cas": ing.get("cas"),
                "name": ing.get("name") or ing.get("name_en"),
                "name_cn": ing.get("name_cn"),
                "mass_percent": _safe_mass_percent(ing.get("mass_percent")),
                "raw": {},
            }
    
    # 步骤2：准备成分数据用于危险判定
    ingredients_for_classification = []
    for ing_data in ingredient_data_list:
        raw = ing_data.get("raw") or {}
        # 优先使用ghs_classification_list，如果没有则尝试从hazard_category转换
        ghs_list = raw.get("ghs_classification_list") or []
        if not ghs_list:
            hazard_cat = raw.get("hazard_category", "").strip()
            if hazard_cat:
                # 将危险性类别字符串转换为列表
                ghs_list = [cat.strip() for cat in re.split(r"[;,]", hazard_cat.replace("；", ";").replace("，", ",")) if cat.strip()]
        
        ingredients_for_classification.append({
            "cas": ing_data.get("cas"),
            "name": ing_data.get("name"),
            "name_cn": ing_data.get("name_cn"),
            "mass_percent": ing_data.get("mass_percent", 0.0),
            "ghs_classification": ghs_list,
            "h_statements": raw.get("h_codes") or [],
            "p_statements": raw.get("p_codes") or [],
            "raw_data": raw,  # 供 determine_ingredient_hazard_status 闪点/ATE/CMR/环境危害判定
        })
    
    # 步骤3：判定危险/非危险成分（按输入顺序，便于与 ingredients_table 对应）
    hazardous_statuses: List[IngredientHazardStatus] = []
    non_hazardous_statuses: List[IngredientHazardStatus] = []
    hazard_by_index: Dict[int, str] = {}
    reason_by_index: Dict[int, str] = {}
    offline = is_offline_mode() if callable(is_offline_mode) else False

    formula_context: Dict[str, Any] = {}
    try:
        from src.aqueous_mixture_rules import is_aqueous_mixture
        formula_context["is_aqueous"] = is_aqueous_mixture(ingredients_for_classification)
    except ImportError:
        formula_context["is_aqueous"] = False

    for idx, ing in enumerate(ingredients_for_classification):
        cas = ing.get("cas")
        echa_data = echa_clp_data_map.get(cas) if cas else None
        status = determine_ingredient_hazard_status(
            cas=cas,
            name=ing.get("name"),
            name_cn=ing.get("name_cn"),
            mass_percent=ing.get("mass_percent", 0.0),
            ghs_classification=ing.get("ghs_classification"),
            h_statements=ing.get("h_statements"),
            p_statements=ing.get("p_statements"),
            echa_clp_data=echa_data,
            raw_data=ing.get("raw_data"),
            offline_mode=offline,
            formula_context=formula_context,
        )
        hazard_by_index[idx] = "危险化学品" if status.is_hazardous else "非危化学品"
        reason_by_index[idx] = status.reason or ""
        if status.is_hazardous:
            hazardous_statuses.append(status)
        else:
            non_hazardous_statuses.append(status)
    
    # 步骤4：准备混合物分类输入（仅危险成分）
    mixture_components: List[Dict[str, Any]] = []
    for status in hazardous_statuses:
        mixture_components.append({
            "cas": status.cas,
            "name_en": status.name,
            "name_cn": status.name_cn,
            "mass_percent": status.mass_percent,
            "ghs_classification": {c: True for c in status.classification},
            "h_statements": status.h_statements,
        })
    
    # 步骤5：执行混合物分类
    # 5a. 使用法规级引擎（用于 H/P 语句、Signal Word 等）
    # 传入完整配方（含水等非危组分）以便水溶液物理危害抑制判定
    mixture_classification_result = {}
    if mixture_components:
        mixture_classification_result = classify_mixture_msds(
            mixture_components,
            all_components=ingredients_for_classification,
        )
    
    # 5b. 使用 GB/T 16483 加合法引擎（用于急性毒性和水生环境危害计算）
    additivity_result = None
    if ADDITIVITY_CLASSIFIER_AVAILABLE and classify_mixture and hazardous_statuses:
        try:
            # 准备加合法输入数据
            additivity_input = []
            for status in hazardous_statuses:
                raw_data = next(
                    (ing.get("raw", {}) for ing in ingredient_data_list 
                     if ing.get("cas") == status.cas), {}
                )
                
                # 提取急性毒性数据
                acute_toxicity = {
                    "oral_ld50": raw_data.get("ld50_oral"),
                    "dermal_ld50": raw_data.get("ld50_dermal"),
                    "inhalation_lc50": raw_data.get("lc50_inhalation"),
                }
                
                # 提取水生环境危害数据
                aquatic_classification = {
                    "chronic": None,  # 需要从 GHS 分类中提取
                    "m_factor": 1,
                }
                
                # 从 GHS 分类中提取水生环境危害类别
                for ghs_class in status.classification:
                    if "Aquatic Chronic 1" in ghs_class:
                        aquatic_classification["chronic"] = 1
                    elif "Aquatic Chronic 2" in ghs_class:
                        aquatic_classification["chronic"] = 2
                    elif "Aquatic Chronic 3" in ghs_class:
                        aquatic_classification["chronic"] = 3
                
                additivity_input.append({
                    "cas": status.cas,
                    "name": status.name,
                    "name_cn": status.name_cn,
                    "mass_percent": status.mass_percent,
                    "acute_toxicity": acute_toxicity,
                    "aquatic_classification": aquatic_classification,
                    "ghs_classification": status.classification,
                })
            
            if additivity_input:
                additivity_result = classify_mixture(additivity_input)
        except Exception:
            # 加合法计算失败不影响主流程
            additivity_result = None
    
    # 步骤6：填充 MSDS 章节（传入加合法结果）
    sections = fill_all_sections(
        mixture_classification_result,
        ingredient_data_list,
        additivity_result=additivity_result,
    )
    
    # 步骤7：构建输出结果
    result = {
        "hazardous_ingredients": [
            {
                "cas": s.cas,
                "name": s.name,
                "name_cn": s.name_cn,
                "mass_percent": s.mass_percent,
                "classification": s.classification,
                "h_statements": s.h_statements,
                "p_statements": s.p_statements,
                "reason": s.reason,
            }
            for s in hazardous_statuses
        ],
        "non_hazardous_ingredients": [
            {
                "cas": s.cas,
                "name": s.name,
                "name_cn": s.name_cn,
                "mass_percent": s.mass_percent,
            }
            for s in non_hazardous_statuses
        ],
        "mixture_classification": mixture_classification_result.get("classification", {}),
        "signal_word": mixture_classification_result.get("signal_word", "Warning"),
        "h_statements": mixture_classification_result.get("h_statements", {}).get("GHS", []),
        "p_statements": mixture_classification_result.get("p_statements", {}),
        "sections": sections,
        "ingredient_data": ingredient_data_list,
        "hazard_by_index": hazard_by_index,
        "reason_by_index": reason_by_index,
    }
    
    # 如果加合法计算成功，添加加合法结果
    if additivity_result:
        result["additivity_result"] = format_result_for_msds(additivity_result) if format_result_for_msds else None
    
    return result


def add_hazard_column_to_table(
    ingredients_table: List[Dict[str, Any]],
    progress_callback: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    为成分表添加危险判定列。
    数据源优先级（黄金四角）：
    0. 本地危险化学品信息表（一票否决：在表中即危化品）
    1. PubChem PUG（主数据源）
    2. EPA ctx-python（毒理/生态）
    3. chemicals（兜底，缺沸点/熔点/闪点时）
    4. ECHA CLP（补充 GHS/H/P）
    
    输入：
        ingredients_table: 成分表，每个元素包含 cas, name, name_cn, mass_percent 等
    
    输出：
        添加了 "hazard_status" 列的成分表
        hazard_status 值："危险化学品" | "非危化学品" | "未知" | "判定失败"
    """
    updated_table: List[Dict[str, Any]] = []
    default_status = "判定失败"
    reason_by_index: Dict[int, str] = {}

    try:
        result = process_ingredients_table(ingredients_table, progress_callback)
        hazard_by_index = result.get("hazard_by_index") or {}
        reason_by_index = result.get("reason_by_index") or {}
    except Exception:
        hazard_by_index = {}
        reason_by_index = {}

    for idx, ing in enumerate(ingredients_table):
        hazard_status = hazard_by_index.get(idx, default_status)
        updated_ing = ing.copy()
        updated_ing["hazard_status"] = hazard_status
        updated_ing["hazard_reason"] = reason_by_index.get(idx, "")
        updated_table.append(updated_ing)

    return updated_table
