# -*- coding: utf-8 -*-
"""
GHS 混合物加合法判定引擎（中国 GB/T 16483、GB 30000 系列）
核心逻辑：反向解析 H 代码 -> 数学计算 -> 正向生成混合物 H/P。

- 逻辑 A：急性毒性 ATE 加和公式（GB 30000.18）
- 逻辑 B：皮肤/眼部 浓度加和法（GB 30000.19/20）
- 逻辑 C：CMR 阈值法（致癌/致突变/生殖）
- P 代码：由混合物 H 映射，去重与优选（如 P310 优于 P313）
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

# 复用法规引擎中的 H->P 映射，避免重复维护
try:
    from src.ghs_regulation_engine import H_TO_CORE_P
except Exception:
    H_TO_CORE_P = {}


# ---------------------------------------------------------------------------
# GB 30000.18 急性毒性 ATE 点估计值（mg/kg 或 mg/L）
# 当仅知 H 代码而无 LD50/LC50 时，用该类别的典型上界作为 ATE
# ---------------------------------------------------------------------------
# 口服 H300~H303
H_TO_ATE_ORAL: Dict[str, float] = {
    # H300 同时用于类别 1/2；无源类别时取类别 1 的 5 mg/kg 保守估计。
    "H300": 5.0,
    "H301": 300.0,
    "H302": 2000.0,
    "H303": 5000.0,
}
# 经皮 H310~H313
H_TO_ATE_DERMAL: Dict[str, float] = {
    "H310": 50.0,
    "H311": 1000.0,
    "H312": 2000.0,
    "H313": 5000.0,
}
# 吸入 H330~H333（旧接口无形态信息，采用蒸气形态的 mg/L 门槛；
# 新的统一引擎按 gas/vapor/dust_mist 分别处理）
H_TO_ATE_INHALATION: Dict[str, float] = {
    "H330": 0.5,
    "H331": 10.0,
    "H332": 20.0,
    "H333": 50.0,
}

# ATE 值 -> 混合物输出 H（口服）
_ATE_ORAL_TO_H: List[Tuple[float, str]] = [
    (5.0, "H300"),
    (50.0, "H300"),
    (300.0, "H301"),
    (2000.0, "H302"),
    (5000.0, "H303"),
]
_ATE_DERMAL_TO_H: List[Tuple[float, str]] = [
    (50.0, "H310"),
    (200.0, "H310"),
    (1000.0, "H311"),
    (2000.0, "H312"),
    (5000.0, "H313"),
]
_ATE_INHALATION_TO_H: List[Tuple[float, str]] = [
    (0.5, "H330"),
    (2.0, "H330"),
    (10.0, "H331"),
    (20.0, "H332"),
    (50.0, "H333"),
]


def _ate_to_h_oral(ate_mix: float) -> Optional[str]:
    """ATE_mix（口服，mg/kg）-> 混合物 H 代码"""
    if ate_mix <= 0:
        return None
    for bound, h in _ATE_ORAL_TO_H:
        if ate_mix <= bound:
            return h
    return "H303"


def _ate_to_h_dermal(ate_mix: float) -> Optional[str]:
    if ate_mix <= 0:
        return None
    for bound, h in _ATE_DERMAL_TO_H:
        if ate_mix <= bound:
            return h
    return "H313"


def _ate_to_h_inhalation(ate_mix: float) -> Optional[str]:
    if ate_mix <= 0:
        return None
    for bound, h in _ATE_INHALATION_TO_H:
        if ate_mix <= bound:
            return h
    return "H333"


# ---------------------------------------------------------------------------
# 皮肤/眼部 加和法 使用的 H 代码与权重
# ---------------------------------------------------------------------------
# Skin Corr 1 -> H314；Skin Irrit 2 -> H315
SKIN_CORR_1_H = {"H314"}
SKIN_IRRIT_2_H = {"H315"}
# Eye Dam 1 -> H318；Eye Irrit 2 -> H319
EYE_DAM_1_H = {"H318"}
EYE_IRRIT_2_H = {"H319", "H320"}

# CMR 类别 1 阈浓度 0.1%；类别 2 阈浓度 1.0%
CMR_CAT1_H: Set[str] = {"H350", "H350i", "H340", "H360", "H360F", "H360D", "H360FD"}
CMR_CAT2_H: Set[str] = {"H351", "H341", "H361", "H361f", "H361d", "H361fd"}
CMR_THRESHOLD_CAT1 = 0.1
CMR_THRESHOLD_CAT2 = 1.0


def _normalize_h(h: str) -> str:
    try:
        from src.classification.rules import normalize_h_code
        return normalize_h_code(h)
    except Exception:
        # 保留 Fd/Df/fd/i 等有语义的后缀，不能整体 upper。
        return (h or "").strip()


def _get_percent(c: Dict[str, Any]) -> float:
    return float(c.get("mass_percent") if "mass_percent" in c else c.get("percent", 0) or 0)


def _get_h_codes(c: Dict[str, Any]) -> List[str]:
    raw = c.get("h_codes") or c.get("h_statements") or []
    if isinstance(raw, str):
        return re.findall(r"H\d+(?:\w*)", raw, re.I) or []
    return [str(x).strip() for x in raw if x]


def _acute_toxicity_ate_mixture(
    components: List[Dict[str, Any]],
    route: str,
    h_to_ate: Dict[str, float],
    ate_to_h_fn,
) -> Optional[str]:
    """
    按 100/ATE_mix = Σ(Ci/ATEi) 计算混合物 ATE，再映射回 H。
    仅使用 percent > 0 且具有该途径 H 代码的成分。
    """
    sum_ci_atei = 0.0
    for comp in components:
        percent = _get_percent(comp)
        if percent <= 0:
            continue
        h_codes = _get_h_codes(comp)
        ate = None
        for h in h_codes:
            hn = _normalize_h(h)
            if hn in h_to_ate:
                ate = h_to_ate[hn]
                break
        if ate is None or ate <= 0:
            continue
        sum_ci_atei += percent / ate
    if sum_ci_atei <= 0:
        return None
    ate_mix = 100.0 / sum_ci_atei
    return ate_to_h_fn(ate_mix)


def _skin_eye_summation(components: List[Dict[str, Any]]) -> List[str]:
    """
    皮肤腐蚀/刺激、严重眼损伤/眼刺激 浓度加和法（GB 30000.19/20）。
    - Skin Corr 1 (H314) 总和 ≥5% -> 混合物 H314
    - 1% ≤ Skin Corr 1 总和 < 5% -> 混合物 H315（降级）
    - (10 × Skin Corr 1% + Skin Irrit 2%) ≥ 10% -> 混合物 H315
    - Eye Dam 1 (H318) / Eye Irrit 2 (H319/H320) 类似规则（简化：若存在则按加和或继承）
    """
    out: List[str] = []
    skin_corr1_sum = 0.0
    skin_irrit2_sum = 0.0
    eye_dam1_sum = 0.0
    eye_irrit2_sum = 0.0

    for comp in components:
        percent = _get_percent(comp)
        if percent <= 0:
            continue
        h_codes = [_normalize_h(h) for h in _get_h_codes(comp)]
        for h in h_codes:
            if h in SKIN_CORR_1_H:
                skin_corr1_sum += percent
                break
        for h in h_codes:
            if h in SKIN_IRRIT_2_H:
                skin_irrit2_sum += percent
                break
        for h in h_codes:
            if h in EYE_DAM_1_H:
                eye_dam1_sum += percent
                break
        for h in h_codes:
            if h in EYE_IRRIT_2_H:
                eye_irrit2_sum += percent
                break

    if skin_corr1_sum >= 5.0:
        out.append("H314")
    elif skin_corr1_sum >= 1.0:
        out.append("H315")
    elif (10.0 * skin_corr1_sum + skin_irrit2_sum) >= 10.0:
        out.append("H315")

    if eye_dam1_sum >= 3.0:
        out.append("H318")
    elif eye_dam1_sum >= 1.0:
        out.append("H319")
    elif (10.0 * eye_dam1_sum + eye_irrit2_sum) >= 10.0:
        out.append("H319")

    return out


def _cmr_threshold(components: List[Dict[str, Any]]) -> List[str]:
    """
    CMR 阈值法：若某成分含 H350/H340/H360 且浓度 ≥0.1%，混合物继承该 H；
    若含 H351/H341/H361 且浓度 ≥1.0%，混合物继承该 H。
    """
    out: List[str] = []
    for comp in components:
        percent = _get_percent(comp)
        h_codes = [_normalize_h(h) for h in _get_h_codes(comp)]
        for h in h_codes:
            if h in CMR_CAT1_H and percent >= CMR_THRESHOLD_CAT1:
                out.append(h)
            elif h in CMR_CAT2_H and percent >= CMR_THRESHOLD_CAT2:
                out.append(h)
    return out


def _other_h_inherit(
    components: List[Dict[str, Any]],
    exclude: Set[str],
    all_components: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """
    非急性毒、非皮肤/眼、非 CMR 的 H（如环境 H4xx、易燃 H22x、致敏 H317 等），
    可按“含有且浓度超过 cut-off”继承。此处简化为：若某成分有此 H 且 percent>0，
    则混合物包含（或按 cut-off 再筛）。为与现有行为兼容，先做简单并集（仅对含量>0 的成分）。

    水溶液环境（水为最大单一组分且无闪点<60°C 例外）下，跳过易燃/易爆物理 H 继承。
    """
    added: Set[str] = set()
    acute_skin_eye_cmr = (
        set(H_TO_ATE_ORAL) | set(H_TO_ATE_DERMAL) | set(H_TO_ATE_INHALATION)
        | SKIN_CORR_1_H | SKIN_IRRIT_2_H | EYE_DAM_1_H | EYE_IRRIT_2_H
        | CMR_CAT1_H | CMR_CAT2_H
    )
    suppress_physical = False
    physical_h_block: Set[str] = set()
    try:
        from src.aqueous_mixture_rules import (
            PHYSICAL_H_TO_SUPPRESS,
            should_suppress_physical_h,
        )
        ctx = all_components if all_components is not None else components
        if should_suppress_physical_h(ctx):
            suppress_physical = True
            physical_h_block = set(PHYSICAL_H_TO_SUPPRESS)
    except ImportError:
        pass

    for comp in components:
        if _get_percent(comp) <= 0:
            continue
        for h in _get_h_codes(comp):
            hn = _normalize_h(h)
            if hn in exclude or hn in acute_skin_eye_cmr or not re.match(r"^H\d+", hn):
                continue
            if suppress_physical and hn in physical_h_block:
                continue
            added.add(hn)
    return list(added)


def _calculate_mixture_h_codes_legacy(
    components: List[Dict[str, Any]],
    all_components: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """
    旧版加和/并集实现；正常路径由下方 calculate_mixture_h_codes 适配统一引擎。
    """
    if not components:
        return []

    out: Set[str] = set()

    # 逻辑 A：急性毒性 ATE
    for route, h_to_ate, ate_to_h in [
        ("oral", H_TO_ATE_ORAL, _ate_to_h_oral),
        ("dermal", H_TO_ATE_DERMAL, _ate_to_h_dermal),
        ("inhalation", H_TO_ATE_INHALATION, _ate_to_h_inhalation),
    ]:
        h = _acute_toxicity_ate_mixture(components, route, h_to_ate, ate_to_h)
        if h:
            out.add(h)

    # 逻辑 B：皮肤/眼部加和
    for h in _skin_eye_summation(components):
        out.add(h)

    # 逻辑 C：CMR 阈值
    for h in _cmr_threshold(components):
        out.add(h)

    # 其它 H（环境、易燃、致敏等）简单继承；水溶液下抑制易燃/易爆
    for h in _other_h_inherit(components, out, all_components=all_components):
        out.add(h)

    # 稳定排序：按 H 后数字
    def sort_key(x: str):
        m = re.search(r"H(\d+)", x, re.I)
        return (int(m.group(1)), x) if m else (999, x)

    return sorted(out, key=sort_key)


def calculate_mixture_h_codes(
    components: List[Dict[str, Any]],
    all_components: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """兼容旧入口：返回统一 MixtureAssessment 的混合物级 H 代码。"""
    try:
        from src.ghs_regulation_engine import classify_mixture_msds
        result = classify_mixture_msds(components, all_components=all_components)
        h = (result.get("h_statements") or {}).get("GHS")
        if h is None:
            h = result.get("h_codes") or []
        return list(h)
    except Exception:
        return _calculate_mixture_h_codes_legacy(components, all_components=all_components)


def generate_mixture_p_codes(mixture_h_codes: List[str]) -> List[str]:
    """
    由混合物 H 代码生成 P 代码，去重并优选（如 P310 优于 P313）。
    """
    if not mixture_h_codes:
        return []

    try:
        from src.classification.rules import p_codes_for_h
        return p_codes_for_h([_normalize_h(h) for h in mixture_h_codes])

    except Exception:
        pass
    all_p: Set[str] = set()
    for h in mixture_h_codes:
        hn = _normalize_h(h)
        lst = H_TO_CORE_P.get(hn) if H_TO_CORE_P else []
        if lst:
            all_p.update(lst)

    # 优选：若已有 P301+P310 或 P310，则去掉 P313、P301+P312 中与“立即就医”重复意图的通用项（仅保留更具体者）
    # 常规做法：若含 P310，可去掉 P313（因 P310 更严重、已覆盖“立即就医”）
    if "P310" in all_p or "P301+P310" in all_p:
        all_p.discard("P313")
        all_p.discard("P308+P313")
    # 若含 P312，可选去掉 P313（此处保留 P308+P313 因含义不同）；仅去 P313 单条
    if "P312" in all_p or "P301+P312" in all_p:
        all_p.discard("P313")

    return sorted(all_p)


class GHS_CN_MixtureEngine:
    """
    符合 GB/T 16483、GB 30000 的 GHS 混合物加合法判定引擎。
    输入：成分列表，每项 name_cn, percent/mass_percent, h_codes/h_statements, cas。
    输出：混合物 H 代码、P 代码。
    """

    @staticmethod
    def calculate_mixture(
        components: List[Dict[str, Any]],
        all_components: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, List[str]]:
        h = calculate_mixture_h_codes(components, all_components=all_components)
        p = generate_mixture_p_codes(h)
        return {"h_codes": h, "p_codes": p}


# 保持与既有调用方式的兼容：直接导出函数名
def calculate_mixture(
    components: List[Dict[str, Any]],
    all_components: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, List[str]]:
    return GHS_CN_MixtureEngine.calculate_mixture(components, all_components=all_components)


if __name__ == "__main__":
    # 自测：5% H300 物质 + 95% 水 -> 混合物应为 H302 或 H301（毒性降低），不应仍为 H300
    test_comps = [
        {"name_cn": "某毒物", "mass_percent": 5.0, "h_codes": ["H300"], "cas": "0-0-0"},
        {"name_cn": "水", "mass_percent": 95.0, "h_codes": [], "cas": "7732-18-5"},
    ]
    res = calculate_mixture(test_comps)
    h = res.get("h_codes") or []
    p = res.get("p_codes") or []
    assert "H300" not in h or "H302" in h or "H301" in h, "5% H300 + 95% 水应得到 H301/H302，不应仅保留 H300"
    print("混合物 H:", h)
    print("混合物 P:", p)
    print("自测通过：毒性已按加合法降低。")
