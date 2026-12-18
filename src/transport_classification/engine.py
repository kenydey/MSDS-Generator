# -*- coding: utf-8 -*-
"""运输候选生成引擎：把现有规则输出统一成 TransportCandidate。

本模块先覆盖当前可解释的 Class 3/8/6.1、Class 2/4/5 试验候选和
Class 9 环境危害；Class 1/5.2/7 等专家型类别继续输出 not_determinable。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from src.classification.models import MixtureAssessment

from .models import TransportCandidate, TransportClassification
from .rules import (
    class3_candidate,
    class61_candidate,
    class8_candidate,
    component_fp_bp,
    physical_transport_candidate,
)
from .rule_engine import match_rules


def _rule_inputs(
    assessment: MixtureAssessment,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    fp = props.get("flash_point_c", props.get("flash_point"))
    bp = props.get("initial_boiling_point_c", props.get("boiling_point_c", props.get("boiling_point")))
    try:
        fp = float(fp) if fp is not None else None
    except (TypeError, ValueError):
        fp = None
    try:
        bp = float(bp) if bp is not None else None
    except (TypeError, ValueError):
        bp = None
    estimated = False
    if fp is None or bp is None:
        f2, b2 = component_fp_bp(per_ingredient_data)
        if fp is None:
            fp = f2
            estimated = estimated or f2 is not None
        if bp is None:
            bp = b2
            estimated = estimated or b2 is not None
    acute = assessment.acute_toxicity or {}

    def _ate(route: str, form: str = "") -> Optional[float]:
        info = acute.get(route)
        if not isinstance(info, dict):
            return None
        if form:
            sub = info.get(form)
            if isinstance(sub, dict) and sub.get("ate") is not None:
                return sub.get("ate")
        value = info.get("ate")
        return value if isinstance(value, (int, float)) else None

    skin = next((h for h in assessment.hazards if h.hazard_key == "skin_corr"), None)
    inputs = {
        "flash_point_c": fp,
        "initial_boiling_point_c": bp,
        "flash_point_estimated": estimated,
        "oral_ld50_mg_kg": _ate("oral"),
        "dermal_ld50_mg_kg": _ate("dermal"),
        "inhalation_dust_mist_lc50_mg_l": _ate("inhalation", "dust_mist"),
        "inhalation_vapor_lc50_ppmv": _ate("inhalation", "vapor"),
        "skin_corr_category": str(skin.category or "").upper() if skin else "",
        "flammable_solid_category": props.get("flammable_solid_category"),
        "self_heating_category": props.get("self_heating_category"),
        "water_reactive_category": props.get("water_reactive_category"),
        "oxidizing_category": props.get("oxidizing_category"),
        "oxidizing_form": props.get("oxidizing_form"),
        "aerosol_category": props.get("aerosol_category"),
        "gas_group": props.get("gas_group"),
        "pyrophoric": bool(props.get("pyrophoric_liquid") or props.get("pyrophoric_solid")),
        "explosive_division": props.get("explosive_division"),
        "organic_peroxide_category": props.get("organic_peroxide_category"),
        "infectious_category": props.get("infectious_category"),
        "radionuclide_activity": props.get("radionuclide_activity"),
        "aquatic_acute": any(h.hazard_key == "aquatic_acute" for h in assessment.hazards),
        "aquatic_chronic": any(h.hazard_key == "aquatic_chronic" for h in assessment.hazards),
    }
    return inputs


def classify_transport(
    assessment: MixtureAssessment,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> TransportClassification:
    pg3, fp, bp, fp_estimated = class3_candidate(assessment, per_ingredient_data, mixture_properties)
    pg8, pg8_estimated = class8_candidate(assessment)
    pg61, routes61 = class61_candidate(assessment)
    environmental = bool(
        [h for h in assessment.hazards if h.hazard_key in ("aquatic_acute", "aquatic_chronic")]
    )
    physical = physical_transport_candidate(assessment, mixture_properties)

    candidates: List[TransportCandidate] = []
    if pg3:
        assumptions = []
        if fp_estimated:
            assumptions.append("闪点/沸点由组分最低值估计，需实测确认")
        candidates.append(TransportCandidate(
            hazard_class="3", pg=pg3,
            status="provisional" if fp_estimated else "confirmed",
            basis=f"闪点 {fp:g}℃ / 初始沸点 {bp:g}℃" if fp is not None and bp is not None else f"闪点 {fp}℃",
            assumptions=assumptions, rule_id="GB6944-2025/2.2.3",
            source="GB 6944-2025 / ADR 2025 2.2.3",
            inputs={"flash_point_c": fp, "boiling_point_c": bp, "estimated": fp_estimated},
        ))
    if pg8:
        candidates.append(TransportCandidate(
            hazard_class="8", pg=pg8,
            status="provisional" if pg8_estimated else "confirmed",
            basis="皮肤腐蚀分类用于 Class 8 候选",
            assumptions=["皮肤腐蚀子类不足时 PG 按 II 暂定"] if pg8_estimated else [],
            rule_id="GB6944-2025/2.2.8",
            source="GB 6944-2025 / ADR 2025 2.2.8",
        ))
    if pg61:
        candidates.append(TransportCandidate(
            hazard_class="6.1", pg=pg61, status="confirmed",
            basis=f"急性毒性 ATE；途径={','.join(routes61)}",
            rule_id="GB6944-2025/2.2.6.1",
            source="GB 6944-2025 / ADR 2025 2.2.6.1",
            inputs={"routes": list(routes61)},
        ))
    if physical:
        cls = str(physical.get("class") or "")
        candidates.append(TransportCandidate(
            hazard_class=cls, pg=str(physical.get("pg") or ""),
            un=str(physical.get("un") or ""), psn=str(physical.get("psn") or ""),
            status=str(physical.get("status") or "provisional"),
            basis=str(physical.get("basis") or ""),
            assumptions=[str(physical.get("assumption"))] if physical.get("assumption") else [],
            rule_id="GB6944-2025/2.2.2-2.2.5",
            source="GB 6944-2025 / ADR 2025",
        ))
    if environmental:
        candidates.append(TransportCandidate(
            hazard_class="9", pg="III", status="provisional",
            basis="存在水生环境危害分类", rule_id="GB6944-2025/2.2.9",
            source="GB 6944-2025 / ADR 2025 2.2.9",
        ))

    return TransportClassification(
        class3=(pg3, fp, bp, fp_estimated),
        class8=(pg8, pg8_estimated),
        class61=(pg61, routes61),
        physical=physical,
        environmental=environmental,
        candidates=candidates,
    )


__all__ = ["classify_transport"]
