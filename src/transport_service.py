# -*- coding: utf-8 -*-
"""基于统一混合物评估的运输信息（第 14 部分）服务。

注意：这是一份“有数据才判定、无数据不给假阴性”的工程实现。完整的多类别
TDG/IATA/IMDG/JT/T 617 例外与限量规则仍需在后续标准档案阶段补齐。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.classification.models import MixtureAssessment
from src.transport_data_fetcher import _safe_float, parse_temperature_to_c
from src.transport_database import find_entry_by_name, get_entries, get_entry, normalize_un
from src.transport_regulations_mapper import IATA_TABLE, IMDG_TABLE, labels_from_classes
from src.transport_modal_data import (
    describe_mode_record, load_mode_table, lookup_mode_record,
)
from src.transport_classification import classify_transport


def _component_fp_bp(per_ingredient_data: Optional[Sequence[Dict[str, Any]]]) -> Tuple[Optional[float], Optional[float]]:
    fps: List[float] = []
    bps: List[float] = []
    for item in per_ingredient_data or []:
        raw = (item or {}).get("raw") or {}
        fp = parse_temperature_to_c(raw.get("flash_point") if raw.get("flash_point") is not None else raw.get("flash_point_c"))
        bp = parse_temperature_to_c(raw.get("boiling_point") if raw.get("boiling_point") is not None else raw.get("boiling_point_c"))
        if fp is not None:
            fps.append(fp)
        if bp is not None:
            bps.append(bp)
    return (min(fps) if fps else None, min(bps) if bps else None)


def _pg_rank(pg: str) -> int:
    return {"I": 1, "II": 2, "III": 3}.get((pg or "").upper(), 9)


def _more_severe_pg(a: str, b: str) -> str:
    if not a:
        return b
    if not b:
        return a
    return a if _pg_rank(a) <= _pg_rank(b) else b


def _component_names(assessment: MixtureAssessment) -> List[str]:
    return [
        c.chinese_name or c.english_name or c.cas
        for c in assessment.components
        if c.chinese_name or c.english_name or c.cas
    ]


def _hazard(assessment: MixtureAssessment, key: str):
    return [h for h in assessment.hazards if h.hazard_key == key]


def _acute_categories(assessment: MixtureAssessment) -> Dict[str, Any]:
    return assessment.acute_toxicity or {}


def _class3(assessment: MixtureAssessment, per_data, mixture_properties) -> Tuple[Optional[str], Optional[float], Optional[float], bool]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    fp = props.get("flash_point_c", props.get("flash_point"))
    bp = props.get("initial_boiling_point_c", props.get("boiling_point_c", props.get("boiling_point")))
    fp = _safe_float(fp) if fp is not None else None
    bp = _safe_float(bp) if bp is not None else None
    estimated = False
    if fp is None:
        fp, _ = _component_fp_bp(per_data)
        estimated = fp is not None
    if bp is None:
        _, bp = _component_fp_bp(per_data)
        estimated = estimated or bp is not None
    if fp is None:
        return None, fp, bp, False
    if fp < 23:
        if bp is not None:
            return ("I" if bp <= 35 else "II"), fp, bp, estimated
        # 初始沸点缺失时无法区分 I/II；按 II 暂定，并强制保留估计标记。
        return "II", fp, bp, True
    if fp <= 60:
        return "III", fp, bp, estimated
    return None, fp, bp, estimated


def _class8(assessment: MixtureAssessment) -> Tuple[Optional[str], bool]:
    skin = _hazard(assessment, "skin_corr")
    if not skin:
        return None, False
    cat = str(skin[0].category or "").upper()
    if cat == "1A":
        return "I", False
    if cat == "1B":
        return "II", False
    if cat == "1C":
        return "III", False
    # H314 但无 1A/1B/1C 子类：按 II 作为保守/暂定值，需按实际暴露时间核对。
    return "II", True


def _class61(assessment: MixtureAssessment, mixture_properties: Optional[Dict[str, Any]] = None) -> Tuple[Optional[str], List[str]]:
    from src.transport_classification.rules import class61_candidate
    pg, routes = class61_candidate(assessment, mixture_properties)
    if pg is not None:
        return pg, routes
    # 兼容旧调用方：没有可换算的实际 ATE 时，保留原来的类别提示（仅私有兼容包装；
    # build_transport_info/classify_transport 使用已修正的 class61_candidate）。
    entries: List[Tuple[str, str]] = []
    acute = _acute_categories(assessment)
    for route in ("oral", "dermal", "inhalation"):
        info = acute.get(route)
        cats: List[str] = []
        if isinstance(info, dict):
            if info.get("category"):
                cats.append(str(info.get("category")))
            elif route == "inhalation":
                for value in info.values():
                    if isinstance(value, dict) and value.get("category"):
                        cats.append(str(value.get("category")))
        for cat in cats:
            if cat in ("1", "2", "3"):
                entries.append((route, {"1": "I", "2": "II", "3": "III"}[cat]))
    if not entries:
        return None, []
    best_route, pg = entries[0]
    for route, candidate in entries[1:]:
        if _pg_rank(candidate) < _pg_rank(pg):
            pg, best_route = candidate, route
    routes = [best_route] + [r for r, _ in entries if r != best_route]
    return pg, list(dict.fromkeys(routes))


def _physical_transport_candidate(
    assessment: MixtureAssessment,
    mixture_properties: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """从混合物试验数据得到 Class 2/4/5 候选。

    这些类别的运输 PG/UN 仍受 GB 12268/GB 6944 特殊规定和试验方法影响，
    这里只提供可解释的候选，并强制返回 provisional/not_determinable。
    """
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    def txt(key: str) -> str:
        return str(props.get(key) or "").strip().upper()

    if txt("aerosol_category"):
        return {
            "class": "2", "pg": "", "un": "UN 1950", "psn": "AEROSOLS",
            "status": "provisional", "basis": "混合物气溶胶试验数据",
            "assumption": "Class 2 气溶胶需按喷雾/非喷雾及现行运输规则确认 UN 1950 包装与标签",
        }
    flammable_solid = txt("flammable_solid_category")
    if flammable_solid:
        pg = "II" if flammable_solid in ("1", "2") else "III"
        return {
            "class": "4.1", "pg": pg, "un": "UN 1325",
            "psn": "FLAMMABLE SOLID, ORGANIC, N.O.S.", "status": "provisional",
            "basis": f"混合物易燃固体试验类别 {flammable_solid}",
            "assumption": "Class 4.1 PG 需按燃烧速率试验确认，当前为暂定候选",
        }
    self_heating = txt("self_heating_category")
    if self_heating:
        pg = "II" if self_heating in ("1", "2") else "III"
        return {
            "class": "4.2", "pg": pg, "un": "UN 3088",
            "psn": "SELF-HEATING SOLID, ORGANIC, N.O.S.", "status": "provisional",
            "basis": f"混合物自热试验类别 {self_heating}",
            "assumption": "Class 4.2 PG 需按自热试验/包装体积确认，当前为暂定候选",
        }
    water_reactive = txt("water_reactive_category")
    if water_reactive:
        pg = {"1": "I", "2": "II", "3": "III"}.get(water_reactive, "II")
        return {
            "class": "4.3", "pg": pg, "un": "UN 2813",
            "psn": "WATER-REACTIVE SOLID, N.O.S.", "status": "provisional",
            "basis": f"混合物遇水反应试验类别 {water_reactive}",
            "assumption": "Class 4.3 UN/PSN 与副危险性需按具体物质核对，当前为暂定候选",
        }
    oxidizing = txt("oxidizing_category")
    if oxidizing:
        form = txt("oxidizing_form")
        pg = "II" if oxidizing in ("1", "2") else "III"
        if "液体" in form or "LIQUID" in form or form == "L":
            un, psn = "UN 3139", "OXIDIZING LIQUID, N.O.S."
        else:
            un, psn = "UN 1479", "OXIDIZING SOLID, N.O.S."
        return {
            "class": "5.1", "pg": pg, "un": un, "psn": psn,
            "status": "provisional",
            "basis": f"混合物氧化性试验类别 {oxidizing}（形态 {form or '未填'}）",
            "assumption": "Class 5.1 PG 与形态条目需按现行运输规则确认，当前为暂定候选",
        }
    for key, cls in (
        ("explosive_division", "1"), ("self_reactive_category", "4.1"),
        ("organic_peroxide_category", "5.2"),
        ("pyrophoric_liquid", "4.2"), ("pyrophoric_solid", "4.2"),
    ):
        if not txt(key):
            continue
        candidate_class = txt(key) if key == "explosive_division" else cls
        candidates = []
        try:
            from src.transport_database import get_entries_by_class
            candidates = get_entries_by_class(candidate_class, limit=5)
        except Exception:
            candidates = []
        hint = ""
        if candidates:
            names = [
                f"UN {r.get('un')} {r.get('name_cn') or r.get('name_en') or ''}".strip()
                for r in candidates[:3]
            ]
            hint = "；候选（需人工选型）：" + "、".join(names)
        return {
            "class": cls, "pg": "", "un": "", "psn": "",
            "status": "not_determinable", "basis": f"存在 {key} 数据",
            "assumption": f"Class {cls} 需要专门 UN/包装/试验数据，当前无法自动给出运输条目{hint}",
        }
    return None


def _mixture_state_for_class8(assessment: MixtureAssessment) -> str:
    states = {str(c.physical_state or "").strip().lower() for c in assessment.components if c.physical_state}
    return "solid" if states == {"solid"} else "liquid"


def build_transport_info(
    assessment: MixtureAssessment,
    ingredients: Optional[Sequence[Dict[str, Any]]] = None,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
    preferred_un: Optional[str] = None,
    mode: str = "road",
) -> Dict[str, Any]:
    from src.transport_decision import estimate_transport_inputs, missing_transport_inputs
    effective_props, auto_estimated_fields, auto_assumptions = estimate_transport_inputs(assessment, mixture_properties)
    classification = classify_transport(assessment, per_ingredient_data, effective_props)
    pg3, fp, bp, fp_estimated = classification.class3
    pg8, pg8_estimated = classification.class8
    pg61, routes61 = classification.class61

    environmental = classification.environmental
    marine = environmental  # 生态危害分类作为海洋污染物标记的保守依据；需按 IMDG 最终核对
    state8 = _mixture_state_for_class8(assessment)
    solid = state8 == "solid"
    route61 = routes61[0] if routes61 else ""
    mode_key = str(mode or "road").strip().lower()
    if mode_key not in ("road", "rail", "sea", "air", "adr"):
        mode_key = "road"
    mode_label = {"road": "道路", "rail": "铁路", "sea": "海运", "air": "空运", "adr": "ADR 2025"}[mode_key]

    basis: List[str] = []
    assumptions: List[str] = []
    auto_notes = list(auto_assumptions)
    if fp is not None:
        basis.append(f"闪点 {fp:g}℃" + ("（由组分最低值估计，需实测确认）" if fp_estimated else "（混合物实测）"))
    if bp is not None:
        basis.append(f"初始沸点 {bp:g}℃" + ("（由组分最低值估计，需实测确认）" if fp_estimated else "（混合物实测）"))
    if pg3:
        basis.append(f"Class 3 易燃液体 PG {pg3}")
    if pg8:
        basis.append(f"Class 8 腐蚀性{'固体' if solid else '液体'} PG {pg8}")
    if pg61:
        basis.append(f"Class 6.1 急性毒性 PG {pg61}（{'/'.join(routes61)}）")
    if environmental:
        basis.append("具有水生环境危害，按环境危害评估")
    if pg8_estimated:
        assumptions.append("皮肤腐蚀无 1A/1B/1C 子类，Class 8 PG 暂按 II，需按运输暴露时间确认")
    if fp_estimated:
        assumptions.append("闪点/沸点由组分最低值估计，需混合物实测确认")
    assumptions.extend(auto_notes)

    physical_transport = classification.physical
    if physical_transport:
        assumptions.append(str(physical_transport.get("assumption") or ""))
        basis.append(str(physical_transport.get("basis") or ""))

    # 危险类别优先级：先按已知危险货物的 PG 严重度；无法区分时按 3→8→6.1。
    candidates: List[Tuple[str, str]] = []
    if pg3:
        candidates.append(("3", pg3))
    if pg8:
        candidates.append(("8", pg8))
    if pg61:
        candidates.append(("6.1", pg61))

    un_no = ""
    psn = ""
    main_class = ""
    sub_risk = ""
    pg = ""
    status = "confirmed"
    if pg8_estimated or fp_estimated:
        status = "provisional"
    labels: List[str] = []

    rule_candidates = list(getattr(classification, "candidates", []) or [])
    if not candidates and not physical_transport and rule_candidates:
        # 规则引擎候选进入顶层结论（legacy 未覆盖的类别不能只藏在 _detail）。
        status_order = {"confirmed": 0, "provisional": 1, "not_determinable": 2}
        pg_order = {"I": 0, "II": 1, "III": 2, "": 9}
        class_order = {"1": 0, "2": 1, "3": 2, "4.1": 3, "4.2": 4, "4.3": 5, "5.1": 6, "5.2": 7,
                       "6.1": 8, "6.2": 9, "7": 10, "8": 11, "9": 12}
        best = sorted(rule_candidates, key=lambda c: (
            status_order.get(str(c.status), 3), 0 if c.un else 1,
            pg_order.get(str(c.pg), 9), class_order.get(str(c.hazard_class), 99), str(c.rule_id)
        ))[0]
        main_class = str(best.hazard_class or "")
        pg = str(best.pg or "")
        un_no = str(best.un or "")
        psn = str(best.psn or "")
        status = str(best.status or "provisional")
        if best.basis:
            basis.append(str(best.basis))
        if best.assumptions:
            assumptions.extend(str(x) for x in best.assumptions)
        if main_class == "9" and not un_no:
            states = {str(c.physical_state or "").lower() for c in assessment.components if c.physical_state}
            solid9 = bool(states) and states <= {"solid", "固体"}
            un_no = "UN 3077" if solid9 else "UN 3082"
            psn = ("ENVIRONMENTALLY HAZARDOUS SUBSTANCE, SOLID, N.O.S." if solid9
                   else "ENVIRONMENTALLY HAZARDOUS SUBSTANCE, LIQUID, N.O.S.")
            if not pg:
                pg = "III"
        if best.status == "not_determinable" or (not un_no and not psn):
            missing_inputs = missing_transport_inputs(assessment, effective_props)
            if not missing_inputs:
                missing_inputs = ["具体UN条目/运输名称"]
            status = "requires_input"
            un_no = "待补充"
            pg = "待补充"
            psn = "待补充混合物试验数据：" + "、".join(missing_inputs)
            assumptions.append("规则候选缺少可确定的UN/运输名称：" + "、".join(missing_inputs) + "；请补充后重新计算")
        else:
            assumptions.append("运输结论来自规则引擎候选，需按现行规则核对。")
    elif candidates:
        # ADR 模式使用 2.1.3.10 优先顺序矩阵；其余模式保留 GB 保守排序。
        if mode_key == "adr":
            try:
                from src.adr_precedence import order_candidates
                candidates = order_candidates(candidates, phase=state8)
            except Exception:
                pass
        if not (mode_key == "adr"):
            # 取最严重 PG；相同 PG 时 3 < 8 < 6.1 的顺序只是保守默认，最终按法规表核对。
            candidates.sort(key=lambda x: (_pg_rank(x[1]), {"3": 0, "8": 1, "6.1": 2}.get(x[0], 9)))
        primary_class, primary_pg = candidates[0]
        others = [c for c, _ in candidates[1:]]
        pg = primary_pg
        if primary_class == "3" and "8" in others:
            if "6.1" in others:
                un_no = "UN 2924"
                main_class = "3"
                sub_risk = "8"
                psn = "FLAMMABLE LIQUID, CORROSIVE, N.O.S."
                status = "provisional"
                assumptions.append("同时具有 Class 3/8/6.1 危险时需按 GB 12268/GB 6944 专项确认")
            else:
                winner = None
                try:
                    from src.gb6944_precedence import resolve_precedence
                    winner = resolve_precedence("3", pg3, "8", pg8, state=state8)
                except Exception:
                    winner = None
                if winner:
                    basis.append(f"GB 6944-2025 表1 判定 Class 3/8 优先类别为 {winner}")
                if winner == "8" or (winner is None and _pg_rank(pg8) < _pg_rank(pg3)):
                    un_no = "UN 2920"
                    main_class, sub_risk = "8", "3"
                else:
                    un_no = "UN 2924"
                    main_class, sub_risk = "3", "8"
                psn = "FLAMMABLE LIQUID, CORROSIVE, N.O.S." if main_class == "3" else "CORROSIVE LIQUID, FLAMMABLE, N.O.S."
        elif primary_class == "8" and "3" in others:
            un_no = "UN 2921" if solid else "UN 2920"
            main_class = "8"
            sub_risk = "3"
            psn = "CORROSIVE SOLID, FLAMMABLE, N.O.S." if solid else "CORROSIVE LIQUID, FLAMMABLE, N.O.S."
            if "6.1" in others:
                status = "provisional"
                assumptions.append("同时具有 Class 8/3/6.1 危险时需按 GB 12268/GB 6944 专项确认")
        elif primary_class == "8" and "6.1" in others:
            winner = None
            try:
                from src.gb6944_precedence import resolve_precedence
                winner = resolve_precedence("6.1", pg61, "8", pg8, route=route61, state=state8)
            except Exception:
                winner = None
            if winner:
                basis.append(f"GB 6944-2025 表1 判定 Class 6.1/8 优先类别为 {winner}")
            if winner == "6.1":
                un_no = "UN 2928" if solid else "UN 2927"
                main_class, sub_risk = "6.1", "8"
                psn = "TOXIC SOLID, CORROSIVE, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, CORROSIVE, ORGANIC, N.O.S."
            else:
                un_no = "UN 2923" if solid else "UN 2922"
                main_class, sub_risk = "8", "6.1"
                psn = "CORROSIVE SOLID, TOXIC, N.O.S." if solid else "CORROSIVE LIQUID, TOXIC, N.O.S."
            status = "provisional"
        elif primary_class == "6.1" and "3" in others:
            un_no = "UN 2930" if solid else "UN 2929"
            main_class = "6.1"
            sub_risk = "3"
            psn = "TOXIC SOLID, FLAMMABLE, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, FLAMMABLE, ORGANIC, N.O.S."
            status = "provisional"
        elif primary_class == "6.1" and "8" in others:
            winner = None
            try:
                from src.gb6944_precedence import resolve_precedence
                winner = resolve_precedence("6.1", pg61, "8", pg8, route=route61, state=state8)
            except Exception:
                winner = None
            if winner:
                basis.append(f"GB 6944-2025 表1 判定 Class 6.1/8 优先类别为 {winner}")
            if winner == "8":
                un_no = "UN 2923" if solid else "UN 2922"
                main_class, sub_risk = "8", "6.1"
                psn = "CORROSIVE SOLID, TOXIC, N.O.S." if solid else "CORROSIVE LIQUID, TOXIC, N.O.S."
            else:
                un_no = "UN 2928" if solid else "UN 2927"
                main_class, sub_risk = "6.1", "8"
                psn = "TOXIC SOLID, CORROSIVE, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, CORROSIVE, ORGANIC, N.O.S."
            status = "provisional"
        elif primary_class == "3" and "6.1" in others:
            winner = None
            try:
                from src.gb6944_precedence import resolve_precedence
                winner = resolve_precedence("3", pg3, "6.1", pg61, route=route61)
            except Exception:
                winner = None
            if winner:
                basis.append(f"GB 6944-2025 表1 判定 Class 3/6.1 优先类别为 {winner}")
            if winner == "6.1":
                un_no = "UN 2930" if solid else "UN 2929"
                main_class, sub_risk = "6.1", "3"
                psn = "TOXIC SOLID, FLAMMABLE, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, FLAMMABLE, ORGANIC, N.O.S."
            else:
                un_no = "UN 1992"
                main_class, sub_risk = "3", "6.1"
                psn = "FLAMMABLE LIQUID, TOXIC, N.O.S."
        elif primary_class == "3":
            un_no = "UN 1993"
            main_class = "3"
            psn = "FLAMMABLE LIQUID, N.O.S."
        elif primary_class == "8":
            un_no = "UN 1759" if solid else "UN 1760"
            main_class = "8"
            psn = "CORROSIVE SOLID, N.O.S." if solid else "CORROSIVE LIQUID, N.O.S."
        elif primary_class == "6.1":
            un_no = "UN 2811" if solid else "UN 2810"
            main_class = "6.1"
            psn = "TOXIC SOLID, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, ORGANIC, N.O.S."
    elif physical_transport and physical_transport.get("un"):
        un_no = str(physical_transport.get("un") or "")
        psn = str(physical_transport.get("psn") or "")
        main_class = str(physical_transport.get("class") or "")
        pg = str(physical_transport.get("pg") or "")
        status = str(physical_transport.get("status") or "provisional")
        if environmental:
            assumptions.append("同时存在水生环境危害，需按运输规则确认海洋污染物/环境危害标记")
    elif physical_transport:
        missing_inputs = missing_transport_inputs(assessment, effective_props)
        if not missing_inputs:
            missing_inputs = ["具体UN条目/运输名称"]
        status = "requires_input"
        un_no = "待补充"
        main_class = "待补充"
        pg = "待补充"
        psn = "待补充混合物试验数据：" + "、".join(missing_inputs)
        assumptions.append(str(physical_transport.get("assumption") or "运输条目无法自动判定"))
        assumptions.append("缺少混合物试验/实测数据：" + "、".join(missing_inputs) + "；补充后重新计算")
    elif environmental:
        state = "liquid"
        states = {c.physical_state for c in assessment.components if c.physical_state}
        if "solid" in states and "liquid" not in states:
            state = "solid"
        un_no = "UN 3082" if state == "liquid" else "UN 3077"
        main_class = "9"
        pg = "III"
        psn = "ENVIRONMENTALLY HAZARDOUS SUBSTANCE, LIQUID, N.O.S." if state == "liquid" else "ENVIRONMENTALLY HAZARDOUS SUBSTANCE, SOLID, N.O.S."
        status = "provisional"
        if fp_estimated or not states:
            assumptions.append("未提供混合物物态/实测数据，Class 9 环境危害条目为暂定")
    else:
        # 不再把“未匹配到运输类别”写成含糊的“无法判定/人工确认”。
        # 区分：明确非危险货物 / 缺少必需混合物试验数据。
        missing_inputs = missing_transport_inputs(assessment, effective_props)
        has_evidence = any(c.classifications or c.h_codes for c in assessment.components) or fp is not None
        if missing_inputs or not has_evidence:
            status = "requires_input"
            if not missing_inputs:
                missing_inputs = ["成分GHS分类与理化数据"]
            un_no = "待补充"
            main_class = "待补充"
            pg = "待补充"
            psn = "待补充混合物试验数据：" + "、".join(missing_inputs)
            assumptions.append("缺少混合物试验/实测数据：" + "、".join(missing_inputs) + "；补充后重新计算，不会把未判定当作正式运输结论")
        else:
            status = "not_regulated"
            un_no = "不适用（非危险货物）"
            main_class = "不适用"
            pg = "不适用"
            psn = "不适用（非危险货物）"
            assumptions.append("已评估 Class 3/8/6.1/9 及现有物理危险性输入，未发现触发运输危险货物分类的判据")

    # 优先使用 GB 12268-2025 具体条目（纯物质、单组分，或调用方明确给出 UN）。
    table_record: Optional[Dict[str, Any]] = None
    table_un = ""
    table_from_explicit = False
    table_variant_ambiguous = False
    pref = normalize_un(preferred_un)
    pref_name = ""
    pref_state = ""
    if len(assessment.components) == 1:
        c0 = assessment.components[0]
        pref_name = c0.chinese_name or c0.english_name or ""
        pref_state = c0.physical_state or ""
    if pref:
        from src.transport_database import select_entry
        variants = get_entries(pref)
        selected, candidates, ambiguous = select_entry(
            pref, pg=pg, name=pref_name, state=pref_state,
        )
        if selected is None and ambiguous and candidates:
            # 保留候选并标记暂定，绝不静默把首条当成唯一解。
            selected = candidates[0]
            table_variant_ambiguous = True
            names = [str(r.get("name_cn") or r.get("name_en") or "") for r in candidates[:4]]
            assumptions.append(
                f"GB 12268-2025 UN {pref} 存在多个无法唯一确定的条目，已暂取首条；候选："
                + "；".join(names)
            )
        table_record = selected
        if len(variants) > 1 and not table_variant_ambiguous:
            assumptions.append(f"GB 12268-2025 UN {pref} 存在多个包装类别/形态条目，已按当前评估 PG/名称/状态选择")
        if table_record is not None:
            table_un = pref
            table_from_explicit = True
    if table_record is None and len(assessment.components) == 1:
        comp = assessment.components[0]
        for nm in (comp.chinese_name, comp.english_name):
            if not nm:
                continue
            rec = find_entry_by_name(nm, pg=pg, state=comp.physical_state or "")
            if rec is not None:
                table_record = rec
                table_un = normalize_un(rec.get("un"))
                break
    # 混合物自动生成 N.O.S. 条目后，再用 GB 12268 选择具体条目/中文名。
    if table_record is None and un_no:
        from src.transport_database import select_entry
        generated_un = normalize_un(un_no)
        selected, candidates, ambiguous = select_entry(
            generated_un, pg=pg, name=psn, state=(pref_state or state8),
        )
        if selected is not None:
            table_record = selected
            table_un = generated_un
            if ambiguous:
                table_variant_ambiguous = True
                names = [str(r.get("name_cn") or r.get("name_en") or "") for r in candidates[:4]]
                assumptions.append(
                    f"GB 12268-2025 UN {generated_un} 存在多个无法唯一确定的条目，已暂取首条；候选："
                    + "；".join(names)
                )
    status_before_table = status
    table_name_cn = str((table_record or {}).get("name_cn") or "")
    table_name_en = str((table_record or {}).get("name_en") or "")
    if table_record is not None and table_un:
        table_class = str(table_record.get("class") or "")
        table_sub = str(table_record.get("sub_risk") or "")
        table_pg = str(table_record.get("pg") or "")
        if table_class:
            un_no = f"UN {table_un}"
            main_class = table_class
            sub_risk = table_sub
            if table_pg:
                pg = table_pg
            if table_name_en:
                psn = table_name_en
            # 评估本身处于估计/多条目歧义时，查表不能把它升级为已确认。
            if status_before_table == "provisional":
                status = "provisional"
            elif status_before_table == "not_determinable":
                status = "not_determinable"
            else:
                status = "provisional" if (fp_estimated or pg8_estimated or table_variant_ambiguous) else "confirmed"
            basis.append(
                f"GB 12268-2025 UN {table_un}：{table_name_cn or table_name_en}，"
                f"类别 {table_class}{('，次要危险性 ' + table_sub) if table_sub else ''}"
                f"{('，包装类别 ' + table_pg) if table_pg else ''}"
            )
    if table_record is not None and table_record.get("marine_pollutant"):
        marine = True

    if un_no and psn.endswith("N.O.S.") and table_record is None:
        tech = _component_names(assessment)
        if tech:
            psn = f"{psn} ({', '.join(tech[:2])})"

    class_str = main_class
    if sub_risk:
        class_str = f"{main_class} ({sub_risk})"

    if main_class:
        labels = labels_from_classes(main_class, sub_risk)
    else:
        labels = []
    if marine and "Environmentally Hazardous Substance" not in labels:
        labels.append("Environmentally Hazardous Substance")

    iata = ""
    imdg = ""
    modal_table = load_mode_table(mode_key)
    modal_record = None
    adr_lookup: Optional[Dict[str, Any]] = None
    adr_conflicts: List[str] = []
    adr_special: Dict[str, Any] = {}
    if un_no:
        key = un_no
        pg_key = (pg or "").upper()
        rec = (IATA_TABLE.get(key, {}) or {}).get(pg_key)
        if rec:
            iata = f"PAX: {rec.get('PAX','—')}, CAO: {rec.get('CAO','—')}"
        imdg_rec = IMDG_TABLE.get(key)
        if imdg_rec:
            imdg = f"EmS: {imdg_rec.get('EmS','—')}"
        if mode_key == "adr":
            try:
                from src.adr_service import lookup_adr, compare_adr_with_base
                adr_lookup = lookup_adr(
                    un_no, pg=pg, name=(psn or pref_name), state=state8,
                    class_value=main_class,
                )
                if adr_lookup.get("status") == "matched":
                    modal_record = adr_lookup.get("row")
                    adr_conflicts = compare_adr_with_base(modal_record or {}, {
                        "un": un_no, "class": main_class, "pg": pg,
                        "limited_qty": str((table_record or {}).get("limited") or ""),
                        "packing_inst": str((table_record or {}).get("packaging") or ""),
                    })
                    if adr_conflicts:
                        status = "provisional" if status == "confirmed" else status
                        assumptions.append("ADR 2025 与 GB 12268/GB 6944 存在差异：" + "；".join(adr_conflicts))
                else:
                    status = "provisional" if status == "confirmed" else status
                    warning = "；".join(adr_lookup.get("warnings") or [])
                    assumptions.append("ADR 2025 未唯一匹配" + ("：" + warning if warning else ""))
            except Exception as exc:
                assumptions.append(f"ADR 2025 查询失败：{exc}")
        else:
            modal_record = lookup_mode_record(
                mode_key, un_no, pg=pg, name=pref_name, state=state8,
            )
        if mode_key == "adr" and modal_record:
            try:
                from src.adr_special_provisions import evaluate_special_provisions
                adr_special = evaluate_special_provisions(modal_record)
                if adr_special.get("hard_prohibited"):
                    assumptions.append("ADR 特殊规定无条件禁止运输：" + "、".join(adr_special["hard_prohibited"]))
                    # 禁止运输的条目不能继续以 confirmed 交给下游。
                    status = "not_determinable"
                elif adr_special.get("conditional"):
                    assumptions.append("ADR 条件性特殊规定需逐条核对：" + "、".join(adr_special["conditional"]))
                if adr_special.get("missing"):
                    assumptions.append("ADR 特殊规定编号未解析：" + "、".join(adr_special["missing"]))
            except Exception:
                adr_special = {}
        modal_desc = describe_mode_record(modal_record or {})
        if modal_record and modal_desc:
            if mode_key == "air":
                iata = modal_desc
            elif mode_key == "sea":
                imdg = modal_desc
            else:
                basis.append(f"{modal_table.get('authority') or mode_label} 规则：{modal_desc}")
    elif mode_key == "adr":
        adr_lookup = {"status": "not_found", "row": None, "candidates": [], "warnings": ["没有 UN 编号，无法查询 ADR Table A"]}
    if mode_key in ("air", "sea") and str(modal_table.get("status") or "missing") != "complete":
        status = "provisional" if status == "confirmed" else status
        assumptions.append(
            f"{mode_label}规则表状态为 {modal_table.get('status') or 'missing'}，"
            "不是完整授权表，需按现行规则核对"
        )
    if mode_key == "air" and not iata:
        assumptions.append("空运 IATA 包装说明未收录")
    if mode_key == "sea" and not imdg:
        assumptions.append("海运 IMDG 信息未收录")

    if physical_transport and candidates:
        status = "provisional" if status == "confirmed" else status
        assumptions.append("同时存在 Class 3/8/6.1 与 Class 2/4/5 候选，需按复合危险性/优先表专项确认")
    adr_info = ""
    if mode_key == "adr":
        try:
            from src.adr_service import format_adr_block
            adr_info = format_adr_block(
                modal_record,
                str((adr_lookup or {}).get("status") or ""),
                list((adr_lookup or {}).get("warnings") or []) + list(adr_conflicts),
            )
        except Exception:
            adr_info = ""
    jt_pack_text = jt_hazard_text = jt_tunnel_text = ""
    try:
        from src.jtt617_rules import packaging_instruction, hazard_id_meaning, tunnel_restriction
        mr = modal_record or {}
        jt_pack_text = packaging_instruction(str(mr.get("packing_instruction") or ""))
        jt_hazard_text = hazard_id_meaning(str(mr.get("hazard_id") or ""))
        jt_tunnel_text = tunnel_restriction(str(mr.get("transport_category") or ""))
    except Exception:
        pass
    not_regulated = status == "not_regulated"
    requires_input = status == "requires_input"
    display_un = un_no or ("不适用（非危险货物）" if not_regulated else "待补充" if requires_input else "无法判定")
    display_name = (table_name_cn or psn) or ("不适用（非危险货物）" if not_regulated else "待补充试验数据" if requires_input else "无法判定")
    display_class = class_str or ("不适用" if not_regulated else "待补充" if requires_input else "无法判定")
    display_pg = pg or ("不适用" if not_regulated else "待补充" if requires_input else "无法判定")
    return {
        "UN编号": display_un,
        # 中文 SDS 优先显示 GB 12268 中文正式运输名称；英文名称另存字段。
        "运输名称": display_name,
        "运输名称英文": table_name_en or psn,
        "运输危险类别": display_class,
        "包装类别": display_pg,
        "包装标志": ([] if requires_input else ["不适用"] if not_regulated else labels),
        "包装方法": ("待补充" if requires_input else "不适用（非危险货物）" if not_regulated else str((table_record or {}).get("packaging") or "")),
        "IATA包装说明": iata or ("不适用（非危险货物）" if not_regulated else "待补充试验数据" if requires_input else "未收录（需按现行 IATA 规则核对）"),
        "IMDG信息": imdg or ("不适用（非危险货物）" if not_regulated else "待补充试验数据" if requires_input else "未收录（需按现行 IMDG 规则核对）"),
        "运输判定状态": status,
        "缺失试验数据": list(missing_transport_inputs(assessment, effective_props)) if requires_input else [],
        "混合物试验数据来源": "+".join(auto_estimated_fields) if auto_estimated_fields else "",
        "特殊规定": str((table_record or {}).get("special") or ""),
        "有限数量": str((table_record or {}).get("limited") or ""),
        "例外数量": str((table_record or {}).get("excepted") or ""),
        "包装指南": str((table_record or {}).get("packaging") or ""),
        "特殊包装规定": str((table_record or {}).get("special_packaging") or ""),
        "可移动罐柜指南": str((table_record or {}).get("tank") or ""),
        "可移动罐柜特殊规定": str((table_record or {}).get("tank_special") or ""),
        "GB12268来源": f"GB 12268-2025 UN {table_un}" if table_record is not None and table_un else "",
        "海洋污染物(是/否)": "未知" if not assessment.components else ("是" if marine else "否"),
        "环境危害与海洋污染物": "是" if marine else ("未知" if not assessment.components else "否"),
        "运输注意事项": (
            "按 GB 12268-2025 / GB 6944-2025 及实际运输方式核对；"
            "本结果基于当前成分数据，缺少混合物实测/运输数据时不得作为最终运输文件。"
        ),
        "规则版本": "GB 12268-2025 / GB 6944-2025",
        "运输方式规则版本": (
            f"{modal_table.get('authority') or mode_label} {modal_table.get('version') or ''}".strip()
            if modal_table.get("status") != "missing"
            else "未内置（仅 GB 12268/GB 6944 基础信息）"
        ),
        "运输方式规则状态": str(modal_table.get("status") or "missing"),
        "JT617运输类别": str((modal_record or {}).get("transport_category") or ""),
        "JT617运输特殊规定(包件)": str((modal_record or {}).get("transport_special_package") or ""),
        "JT617运输特殊规定(散装)": str((modal_record or {}).get("transport_special_bulk") or ""),
        "JT617装卸": str((modal_record or {}).get("loading") or ""),
        "JT617操作": str((modal_record or {}).get("handling") or ""),
        "JT617危险性识别号": str((modal_record or {}).get("hazard_id") or ""),
        "JT617包装指南": str((modal_record or {}).get("packing_instruction") or ""),
        "JT617特殊规定": str((modal_record or {}).get("special_provisions") or ""),
        "JT617分类代码": str((modal_record or {}).get("classification_code") or ""),
        "JT617混合包装规定": str((modal_record or {}).get("mixed_packing") or ""),
        "JT617可移动罐柜": str((modal_record or {}).get("portable_tank") or ""),
        "JT617可移动罐柜特殊规定": str((modal_record or {}).get("portable_tank_special") or ""),
        "JT617罐体代码": str((modal_record or {}).get("tank_code") or ""),
        "JT617罐体特殊规定": str((modal_record or {}).get("tank_special") or ""),
        "JT617罐式运输车辆": str((modal_record or {}).get("tank_vehicle") or ""),
        "JT617有限数量": str((modal_record or {}).get("limited_quantity") or ""),
        "JT617例外数量": str((modal_record or {}).get("excepted_quantity") or ""),
        "JT617包装指南说明": jt_pack_text,
        "JT617危险性识别号含义": jt_hazard_text,
        "JT617隧道限制说明": jt_tunnel_text,
        **({
            "ADR标签": str((modal_record or {}).get("labels") or ""),
            "ADR运输类别": str((modal_record or {}).get("transport_category") or ""),
            "ADR包装说明": str((modal_record or {}).get("packing_instruction") or ""),
            "ADR特殊规定": str((modal_record or {}).get("special_provisions") or ""),
            "ADR特殊规定解析": adr_special,
            "ADR有限数量": str((modal_record or {}).get("limited_quantity") or ""),
            "ADR例外数量": str((modal_record or {}).get("excepted_quantity") or ""),
            "ADR特殊包装规定": str((modal_record or {}).get("special_packing") or ""),
            "ADR混合包装规定": str((modal_record or {}).get("mixed_packing") or ""),
            "ADR便携式罐体": str((modal_record or {}).get("portable_tank") or ""),
            "ADR便携式罐体特殊规定": str((modal_record or {}).get("portable_tank_special") or ""),
            "ADR罐体代码": str((modal_record or {}).get("adr_tank") or ""),
            "ADR罐体特殊规定": str((modal_record or {}).get("adr_tank_special") or ""),
            "ADR罐式车辆": str((modal_record or {}).get("tank_vehicle") or ""),
            "ADR运输特殊规定(包件)": str((modal_record or {}).get("transport_packages") or ""),
            "ADR运输特殊规定(散装)": str((modal_record or {}).get("transport_bulk") or ""),
            "ADR装卸": str((modal_record or {}).get("loading") or ""),
            "ADR操作": str((modal_record or {}).get("operation") or ""),
            "ADR危险性识别号": str((modal_record or {}).get("hazard_id") or ""),
            "ADR信息": adr_info,
            "ADR查询状态": str((adr_lookup or {}).get("status") or ""),
            "ADR冲突": list(adr_conflicts),
        } if mode_key == "adr" else {}),
        "规则完整性": (
            "GB 12268/GB 6944 全量；JT/T 617.3-2018 已清洗" if mode_key == "road"
            else ("GB 12268/GB 6944 全量；ADR 2025 Table A" if mode_key == "adr"
                  else ("GB 12268/GB 6944 全量；IMDG 2024 Amendment 42-24 DGL" if mode_key == "sea"
                        else "GB 12268/GB 6944 全量；IATA/JT/T 617 尚未完整收录，需按现行版本核对"))
        ),
        "运输方式": mode_label,
        "运输方式代码": mode_key,
        "状态": status,
        "分类依据": basis,
        "假设": list(dict.fromkeys(assumptions)),
        "_detail": {
            "flash_point_c": fp,
            "boiling_point_c": bp,
            "flash_point_estimated": fp_estimated,
            "class3_pg": pg3,
            "class8_pg": pg8,
            "class61_pg": pg61,
            "class61_routes": routes61,
            "environmental": environmental,
            "classification_candidates": [c.to_dict() for c in classification.candidates],
            "classification_warnings": list(classification.warnings),
            "marine_pollutant": marine,
        },
    }


__all__ = ["build_transport_info"]
