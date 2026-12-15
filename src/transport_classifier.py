# -*- coding: utf-8 -*-
"""
运输分类器（TransportClassifier）

实现 plan.md 的简化版逻辑：
- Class 3 易燃液体：由闪点/初沸点判定 PG
- Class 8 腐蚀：H314 加和 ≥ 5%
- Class 6.1 急性毒性：ATE 混合公式，LD50 或 H 代码点估计兜底
- 环境/海洋污染物：H400/H410 加和阈值
- 优先级矩阵：输出 UN 编号、主类/副危险与 PG

注意：这是“可维护的工程化简化实现”，并非完整 UN TDG/IATA/IMDG 全量判定。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


# 口服急性毒性 H 代码 → ATE 点估计（mg/kg）
H_TO_ATE_ORAL: Dict[str, float] = {
    "H300": 5.0,
    "H301": 50.0,
    "H302": 300.0,
    "H303": 2000.0,
}


def _has_h(h_codes: List[str], target: str) -> bool:
    t = (target or "").strip().upper()
    return any(str(x).strip().upper() == t for x in (h_codes or []))


def _any_h_prefix(h_codes: List[str], prefix: str) -> bool:
    p = (prefix or "").strip().upper()
    return any(str(x).strip().upper().startswith(p) for x in (h_codes or []))


def _parse_mass_percent(v: Any) -> float:
    s = str(v or "").replace("%", "").strip()
    if not s:
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0


def classify_class3(fp_c: Optional[float], bp_c: Optional[float]) -> Tuple[bool, str]:
    """
    Class 3 易燃液体 PG 判定（简化）：
    - PG I: BP <= 35°C
    - PG II: FP < 23°C 且 BP > 35°C
    - PG III: 23°C <= FP <= 60°C
    """
    if fp_c is None:
        return False, ""
    try:
        fp = float(fp_c)
    except Exception:
        return False, ""
    bp = None
    if bp_c is not None:
        try:
            bp = float(bp_c)
        except Exception:
            bp = None

    if bp is not None and bp <= 35.0:
        return True, "I"
    if fp < 23.0 and (bp is None or bp > 35.0):
        return True, "II"
    if 23.0 <= fp <= 60.0:
        return True, "III"
    return False, ""


def classify_class8_corrosive(components: List[Dict[str, Any]]) -> Tuple[bool, str]:
    """H314 成分浓度加和 ≥ 5% 判定为 Class 8，默认 PG II。"""
    s = 0.0
    for c in components or []:
        pct = float(c.get("mass_percent") or 0.0)
        h = c.get("h_codes") or c.get("h_statements") or []
        if _has_h(h, "H314"):
            s += pct
    if s >= 5.0:
        return True, "II"
    return False, ""


def _get_ate_oral(component: Dict[str, Any]) -> Optional[float]:
    """优先 LD50_oral，否则由 H300/H301/H302/H303 点估计兜底。"""
    ld50 = component.get("ld50_oral_mgkg")
    if isinstance(ld50, (int, float)) and ld50 > 0:
        return float(ld50)
    h = component.get("h_codes") or component.get("h_statements") or []
    for code in ["H300", "H301", "H302", "H303"]:
        if _has_h(h, code):
            return H_TO_ATE_ORAL.get(code)
    return None


def classify_class61_toxic_oral(components: List[Dict[str, Any]]) -> Tuple[bool, str, Optional[float]]:
    """
    Class 6.1（经口）ATE 混合公式：
      100/ATE_mix = sum(C_i / ATE_i)
    PG:
      - I: ATE <= 5
      - II: 5 < ATE <= 50
      - III: 50 < ATE <= 300
    """
    denom = 0.0
    for c in components or []:
        pct = float(c.get("mass_percent") or 0.0)
        if pct <= 0:
            continue
        ate = _get_ate_oral(c)
        if ate and ate > 0:
            denom += (pct / ate)
    if denom <= 0:
        return False, "", None
    ate_mix = 100.0 / denom
    pg = ""
    if ate_mix <= 5.0:
        pg = "I"
    elif ate_mix <= 50.0:
        pg = "II"
    elif ate_mix <= 300.0:
        pg = "III"
    else:
        return False, "", ate_mix
    return True, pg, ate_mix


def classify_marine_pollutant(components: List[Dict[str, Any]]) -> bool:
    """简化：Σ(H400/H410 成分浓度) ≥ 25% 则是海洋污染物。"""
    s = 0.0
    for c in components or []:
        pct = float(c.get("mass_percent") or 0.0)
        h = c.get("h_codes") or c.get("h_statements") or []
        if _has_h(h, "H400") or _has_h(h, "H410"):
            s += pct
    return s >= 25.0


def _pick_technical_names(components: List[Dict[str, Any]], k: int = 2) -> List[str]:
    """从成分中挑选 1-2 个“贡献最大”的技术名称（简化：按 浓度×危害权重）。"""
    scored: List[Tuple[float, str]] = []
    for c in components or []:
        name = (c.get("name_cn") or c.get("name_en") or "").strip()
        if not name:
            continue
        pct = float(c.get("mass_percent") or 0.0)
        h = c.get("h_codes") or c.get("h_statements") or []
        w = 0.0
        if _has_h(h, "H314"):
            w += 3.0
        if any(_has_h(h, x) for x in ["H300", "H301", "H302", "H303"]):
            w += 3.0
        if any(_has_h(h, x) for x in ["H224", "H225", "H226"]):
            w += 2.0
        if any(_has_h(h, x) for x in ["H400", "H410"]):
            w += 1.0
        scored.append((pct * w, name))
    scored.sort(key=lambda x: x[0], reverse=True)
    names = [n for s, n in scored if n][:k]
    # 去重保序
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


@dataclass
class TransportCoreResult:
    un_no: str = ""
    psn: str = ""
    main_class: str = ""
    sub_risk: str = ""
    pg: str = ""
    marine_pollutant: bool = False
    detail: Dict[str, Any] = None


class TransportClassifier:
    def classify(self, components: List[Dict[str, Any]]) -> TransportCoreResult:
        comps = components or []

        # 估算混合物 FP/BP：取最小值作为保守判定（简化）
        fps = [c.get("flash_point_c") for c in comps if isinstance(c.get("flash_point_c"), (int, float))]
        bps = [c.get("boiling_point_c") for c in comps if isinstance(c.get("boiling_point_c"), (int, float))]
        fp_mix = min(fps) if fps else None
        bp_mix = min(bps) if bps else None

        class3, pg3 = classify_class3(fp_mix, bp_mix)
        class8, pg8 = classify_class8_corrosive(comps)
        class61, pg61, ate_mix = classify_class61_toxic_oral(comps)
        marine = classify_marine_pollutant(comps)

        # 优先级矩阵（核心场景）
        un_no = ""
        main_class = ""
        sub_risk = ""
        pg = ""

        tech_names = _pick_technical_names(comps, k=2)
        tech_suffix = f" ({', '.join(tech_names)})" if tech_names else ""

        if class3 and class8:
            # 默认 class8 PG II；按 plan 场景区分 UN2924/UN2920
            if (pg3 or "").upper() == "II" and (pg8 or "").upper() == "II":
                un_no = "UN 2924"
                main_class = "3"
                sub_risk = "8"
                pg = "II"
                psn = f"FLAMMABLE LIQUID, CORROSIVE, N.O.S.{tech_suffix}"
            else:
                un_no = "UN 2920"
                main_class = "8"
                sub_risk = "3"
                pg = (pg8 or "II").upper()
                psn = f"CORROSIVE LIQUID, FLAMMABLE, N.O.S.{tech_suffix}"
        elif class3 and class61:
            un_no = "UN 1992"
            main_class = "3"
            sub_risk = "6.1"
            # 取更严 PG（I < II < III）
            pg = (pg3 or pg61 or "II").upper()
            psn = f"FLAMMABLE LIQUID, TOXIC, N.O.S.{tech_suffix}"
        elif class3:
            un_no = "UN 1993"
            main_class = "3"
            sub_risk = ""
            pg = (pg3 or "III").upper()
            psn = f"FLAMMABLE LIQUID, N.O.S.{tech_suffix}"
        elif class8:
            un_no = "UN 1760"
            main_class = "8"
            sub_risk = ""
            pg = (pg8 or "II").upper()
            psn = f"CORROSIVE LIQUID, N.O.S.{tech_suffix}"
        elif class61:
            un_no = "UN 2810"
            main_class = "6.1"
            sub_risk = ""
            pg = (pg61 or "II").upper()
            psn = f"TOXIC LIQUID, ORGANIC, N.O.S.{tech_suffix}"
        else:
            # 无法判定为危险货物
            un_no = ""
            main_class = ""
            sub_risk = ""
            pg = ""
            psn = "Not regulated as dangerous goods."

        # Class/Sub-risk 组合字符串（用于显示）
        class_str = main_class
        if sub_risk:
            class_str = f"{main_class} ({sub_risk})"

        return TransportCoreResult(
            un_no=un_no,
            psn=psn,
            main_class=class_str,
            sub_risk=sub_risk,
            pg=pg,
            marine_pollutant=marine,
            detail={
                "fp_mix_c": fp_mix,
                "bp_mix_c": bp_mix,
                "ate_mix_oral_mgkg": ate_mix,
                "class3_pg": pg3,
                "class8_pg": pg8,
                "class61_pg": pg61,
            },
        )


def compare_with_gb12268(
    un_no: str,
    main_class: str = "",
    packing_group: str = "",
) -> Dict[str, Any]:
    """推断结果与 GB 12268-2025 查表对比。"""
    from src.transport_regulations_mapper import lookup_un, _normalize_un_key

    key = _normalize_un_key(un_no)
    ref = lookup_un(un_no, pg=packing_group)
    out: Dict[str, Any] = {
        "un": key,
        "reference": ref,
        "class_match": None,
        "pg_match": None,
        "messages": [],
    }
    if not ref:
        out["messages"].append(f"UN {key} 未在 GB 12268-2025 品名表中找到")
        return out
    ref_class = str(ref.get("class") or "").strip()
    ref_pg = str(ref.get("pg") or "").strip()
    if main_class and ref_class:
        out["class_match"] = ref_class in main_class.replace("类", "")
        if not out["class_match"]:
            out["messages"].append(f"主类不一致：推断 {main_class}，12268 参考 {ref_class}")
    if packing_group and ref_pg:
        out["pg_match"] = ref_pg.upper() in packing_group.upper()
        if not out["pg_match"]:
            out["messages"].append(f"包装类别不一致：推断 {packing_group}，12268 参考 {ref_pg}")
    return out

