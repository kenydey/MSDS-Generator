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
    physical_transport_candidate,
)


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
