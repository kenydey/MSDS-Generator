# -*- coding: utf-8 -*-
"""
双引擎 GHS 编排：RuleBasedEngine（本地规则）+ CalcEngineAdapter（hazard_calculator 内核），
Refinery 处理数据冲突，TransportEngine 沿用现有。输出统一 GHS 分类、H/P、信号词、运输信息。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.models import GHSHazardInput
from src.refinery import Refinery


# ---------------------------------------------------------------------------
# TransportEngine：复用现有 generate_transport_info
# ---------------------------------------------------------------------------
def _get_transport_engine():
    try:
        from src.transport_engine import generate_transport_info
        return generate_transport_info
    except ImportError:
        return None


# ---------------------------------------------------------------------------
# RuleBasedEngine：单物质 GHSAutoClassifier，混合物 classify_mixture_msds
# ---------------------------------------------------------------------------
class RuleBasedEngine:
    """封装现有本地规则：单物质 GHSAutoClassifier；混合物 classify_mixture_msds。"""

    def run(
        self,
        ingredients: List[Any],
        ghs_inputs: List[GHSHazardInput],
        is_mixture: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        输入：成分表 + 每成分 GHSHazardInput（与 ingredients 等长）。
        输出：ghs_classification_list, h_codes, p_codes, signal_word（与下游一致）。
        """
        if is_mixture is None:
            is_mixture = len(ghs_inputs) > 1
        if not ghs_inputs:
            return {"ghs_classification_list": [], "h_codes": [], "p_codes": [], "signal_word": "无"}
        if not is_mixture:
            return self._run_single(ghs_inputs[0])
        return self._run_mixture(ingredients, ghs_inputs)

    def _run_single(self, ghs_in: GHSHazardInput) -> Dict[str, Any]:
        """单物质：用 GHSAutoClassifier.classify(merged_like_dict)。"""
        try:
            from src.ghs_auto_classifier import GHSAutoClassifier, format_classification_for_msds
        except ImportError:
            return _empty_result()
        merged = _ghs_input_to_merged_like(ghs_in)
        classifier = GHSAutoClassifier()
        cl = classifier.classify(merged)
        ghs_list = getattr(cl, "hazard_categories", None) or []
        h_codes = getattr(cl, "h_statements", None) or []
        p_codes = getattr(cl, "p_statements", None) or []
        signal_word = getattr(cl, "signal_word", None) or "警告"
        if not h_codes and not ghs_list:
            signal_word = "无"
        return {"ghs_classification_list": ghs_list, "h_codes": h_codes, "p_codes": p_codes, "signal_word": signal_word}

    def _run_mixture(self, ingredients: List[Any], ghs_inputs: List[GHSHazardInput]) -> Dict[str, Any]:
        """混合物：classify_mixture_msds(components)，含水完整配方用于水溶液抑制。"""
        try:
            from src.ghs_regulation_engine import classify_mixture_msds
            from src.ghs_hp_mapper import map_ghs_to_h_p
        except ImportError:
            return _empty_result()
        components = []
        all_components = []
        for i, g in enumerate(ghs_inputs):
            weight = _mass_percent_from_ingredient(ingredients[i] if i < len(ingredients or []) else None, g)
            ghs_list = g.to_ghs_classification_list()
            h_codes, p_codes = map_ghs_to_h_p(ghs_list) if ghs_list else ([], [])
            comp = {
                "name_cn": getattr(g, "name", "") or "",
                "name_en": getattr(g, "standard_name", "") or getattr(g, "name", "") or "",
                "cas": (g.cas or "").strip(),
                "mass_percent": weight,
                "ghs_classification": {c: True for c in ghs_list} if ghs_list else {},
                "h_statements": h_codes,
            }
            all_components.append(comp)
            if ghs_list or h_codes:
                components.append(comp)
        # 若 ingredients 比 ghs_inputs 更长，补全水等仅存在于配方表的组分
        if ingredients and len(ingredients) > len(ghs_inputs):
            for i in range(len(ghs_inputs), len(ingredients)):
                ing = ingredients[i]
                if not isinstance(ing, dict):
                    continue
                weight = _mass_percent_from_ingredient(ing, None)  # type: ignore[arg-type]
                all_components.append({
                    "name_cn": str(ing.get("name_cn") or ing.get("chinese_name") or ""),
                    "name_en": str(ing.get("name") or ing.get("name_en") or ""),
                    "cas": str(ing.get("cas") or ing.get("cas_number") or "").strip(),
                    "mass_percent": weight,
                    "ghs_classification": {},
                    "h_statements": [],
                })
        # 也从 ingredients 同步 CAS/浓度（含水量），保证水溶液检测准确
        for i, g in enumerate(ghs_inputs):
            if i >= len(ingredients or []):
                break
            ing = ingredients[i]
            if not isinstance(ing, dict):
                continue
            cas = str(ing.get("cas") or ing.get("cas_number") or "").strip()
            if cas and not all_components[i].get("cas"):
                all_components[i]["cas"] = cas
            pct = _mass_percent_from_ingredient(ing, g)
            if pct > 0:
                all_components[i]["mass_percent"] = pct
            name_cn = ing.get("name_cn") or ing.get("chinese_name")
            if name_cn:
                all_components[i]["name_cn"] = str(name_cn)

        result = classify_mixture_msds(
            components or all_components,
            all_components=all_components,
        )
        classification = result.get("classification") or {}
        health = classification.get("health") or []
        env = classification.get("environment") or []
        physical = classification.get("physical") or []
        ghs_list = list(health) + list(physical) + list(env)
        h_by_reg = result.get("h_statements") or {}
        ghs_h = h_by_reg.get("GHS") or []
        p_statements = result.get("p_statements") or {}
        core_p = p_statements.get("core") or []
        signal_word = result.get("signal_word") or ""
        if "危险" in signal_word or "Danger" in signal_word:
            signal_word = "危险"
        elif "警告" in signal_word or "Warning" in signal_word:
            signal_word = "警告"
        else:
            # 环境危害等类别没有信号词；不得伪造“警告”。
            signal_word = "无"
        return {"ghs_classification_list": ghs_list, "h_codes": ghs_h, "p_codes": core_p, "signal_word": signal_word}


def _ghs_input_to_merged_like(ghs_in: GHSHazardInput) -> Dict[str, Any]:
    """GHSHazardInput → GHSAutoClassifier.classify() 所需的 data dict。"""
    d = {"cas_number": ghs_in.cas, "name": ghs_in.name}
    if ghs_in.oral_ld50 is not None:
        d["ld50_oral"] = f"{ghs_in.oral_ld50} mg/kg"
    if ghs_in.dermal_ld50 is not None:
        d["ld50_dermal"] = f"{ghs_in.dermal_ld50} mg/kg"
    if ghs_in.gases_ld50 is not None:
        d["lc50_inhalation"] = f"{ghs_in.gases_ld50} mg/L"
    d["ghs_classification"] = ghs_in.to_ghs_classification_list()
    return d


def _mass_percent_from_ingredient(ing: Any, ghs_in: Any = None) -> float:
    """从成分 dict 或 GHSHazardInput 取质量分数。"""
    if ing is not None and isinstance(ing, dict):
        for key in ("mass_percent", "percent", "concentration"):
            raw = ing.get(key)
            if raw is None or raw == "":
                continue
            s = str(raw).replace("%", "").replace("％", "").strip()
            if s:
                try:
                    return float(s)
                except ValueError:
                    pass
    return 0.0


def _empty_result() -> Dict[str, Any]:
    return {"ghs_classification_list": [], "h_codes": [], "p_codes": [], "signal_word": "无"}


# ---------------------------------------------------------------------------
# CalcEngineAdapter：hazard_calculator 通过 GHSAdapter
# ---------------------------------------------------------------------------
class CalcEngineAdapter:
    """封装 hazard_calculator：GHSAdapter → calculate_flavor_hazards → GHS 分类列表。"""

    def __init__(self, default_total: float = 100.0):
        from src.ghs_calc_adapter import GHSAdapter
        self._adapter = GHSAdapter(default_total=default_total)

    def run(
        self,
        ingredients: List[Any],
        per_ingredient_merged: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """返回 ghs_classification_list, hazard_dict；下游需再映射 H/P、signal_word。"""
        result = self._adapter.run(ingredients, per_ingredient_merged)
        ghs_list = result.get("ghs_classification_list") or []
        try:
            from src.ghs_hp_mapper import map_ghs_to_h_p
            h_codes, p_codes = map_ghs_to_h_p(ghs_list)
        except ImportError:
            h_codes, p_codes = [], []
        signal_word = "无"
        try:
            from src.classification.rules import (
                hazard_label_meta,
                merge_signal_words,
                parse_classification_entry,
            )
            signal_word = merge_signal_words(
                hazard_label_meta(entry)[0]
                for c in ghs_list
                for entry in parse_classification_entry(c)
            ) or "无"
        except Exception:
            pass
        return {
            "ghs_classification_list": ghs_list,
            "h_codes": h_codes,
            "p_codes": p_codes,
            "signal_word": signal_word,
            "hazard_dict": result.get("hazard_dict") or {},
        }


# ---------------------------------------------------------------------------
# 双引擎编排（可配置）
# ---------------------------------------------------------------------------
def run_core_engine(
    ingredients: List[Any],
    per_ingredient_merged: Optional[List[Dict[str, Any]]] = None,
    use_calc_engine: bool = True,
    use_rule_engine: bool = True,
    prefer_calc_for_mixture: bool = True,
) -> Dict[str, Any]:
    """
    统一入口：Refinery → GHSHazardInput；单物质优先 RuleBasedEngine；
    混合物优先 CalcEngineAdapter（若有足够成分数据），否则回退 RuleBasedEngine。
    返回：ghs_classification_list, h_codes, p_codes, signal_word（与现有流程一致）。
    """
    refinery = Refinery()
    ghs_inputs = refinery.to_ghs_inputs(ingredients, per_ingredient_merged)
    if not ghs_inputs:
        return _empty_result()
    is_mixture = len(ghs_inputs) > 1
    rule_engine = RuleBasedEngine()
    calc_engine = CalcEngineAdapter()
    result_rule = rule_engine.run(ingredients, ghs_inputs, is_mixture=is_mixture) if use_rule_engine else _empty_result()
    result_calc = calc_engine.run(ingredients, per_ingredient_merged) if use_calc_engine else _empty_result()
    if not is_mixture:
        return result_rule
    if prefer_calc_for_mixture and use_calc_engine and (result_calc.get("ghs_classification_list")):
        return result_calc
    return result_rule


def generate_transport_info_from_core(
    ingredients: List[Dict[str, Any]],
    per_ingredient_data: List[Dict[str, Any]],
    final_ghs_list: Optional[List[str]] = None,
    final_h_codes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """在 core_engine 得到最终分类后，调用现有 transport_engine 生成运输信息。"""
    gen = _get_transport_engine()
    if not gen:
        return {}
    return gen(ingredients, per_ingredient_data)
