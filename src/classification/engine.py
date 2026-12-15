# -*- coding: utf-8 -*-
"""混合物分类核心引擎。

本模块是第 2/11/12 部分、GHS 标签、自动填写和后续运输模块的共同输入。
它优先使用混合物实测数据，其次使用成分分类/浓度加和与阈值法；缺少
必要数据时返回明确警告，不自动等权、不把“未分类”当成“无危害”。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .models import ComponentProfile, HazardResult, MixtureAssessment
from .rules import (
    ACUTE_THRESHOLDS,
    H_FALLBACK_ZH,
    H_TO_ACUTE_FALLBACK,
    acute_category_from_ate,
    acute_h_from_category,
    classification_entries_from_component,
    extract_h_codes,
    hazard_label_meta,
    label_h_codes,
    merge_signal_words,
    normalize_h_code,
    p_codes_for_h,
    split_classification_text,
)

# ---------------------------------------------------------------------------
# 基础解析
# ---------------------------------------------------------------------------
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_UNIT_RE = re.compile(r"(mg\s*/\s*(?:kg|L)|mg\s*kg[-_]?1|mg\s*L[-_]?1|ppmV|ppm|g\s*/\s*kg|g\s*/\s*L)", re.I)


def _parse_percent(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    s = str(value).strip().replace("%", "").replace("％", "")
    if not s:
        return None
    m = _NUM_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_number_unit(value: Any, default_unit: str) -> Tuple[Optional[float], str]:
    """解析 LD50/LC50；保留原单位，无法识别的单位返回原值+空单位。"""
    if value is None:
        return None, default_unit
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value), default_unit
    s = str(value).strip()
    if not s:
        return None, default_unit
    m = _NUM_RE.search(s.replace(",", ""))
    if not m:
        return None, default_unit
    try:
        num = float(m.group(0))
    except ValueError:
        return None, default_unit
    um = _UNIT_RE.search(s)
    unit = um.group(0).lower().replace(" ", "") if um else default_unit
    unit = unit.replace("mg/kg", "mg/kg").replace("mgkg-1", "mg/kg").replace("mgkg_1", "mg/kg")
    unit = unit.replace("mg/l", "mg/L").replace("mgl-1", "mg/L").replace("mgl_1", "mg/L")
    if unit in ("g/kg", "g/ kg"):
        num *= 1000.0
        unit = "mg/kg"
    if unit in ("g/l", "g/ l"):
        num *= 1000.0
        unit = "mg/L"
    if unit == "ppm":
        unit = "ppm"
    return num, unit


def _normalize_state(value: Any) -> str:
    s = str(value or "").strip().lower()
    if s in ("gas", "气体"):
        return "gas"
    if s in ("liquid", "液体"):
        return "liquid"
    if s in ("solid", "固体"):
        return "solid"
    if s in ("aerosol", "气溶胶"):
        return "aerosol"
    if s in ("vapor", "vapour", "蒸气", "蒸汽"):
        return "vapor"
    if s in ("dust_mist", "dust", "mist", "粉尘", "烟雾"):
        return "dust_mist"
    return ""


def _inhalation_form_for_state(state: str) -> str:
    if state == "gas":
        return "gas"
    if state == "liquid":
        return "vapor"
    if state in ("solid", "aerosol", "dust_mist"):
        return "dust_mist"
    return ""


def _split_section2_categories(text: Any) -> List[str]:
    return split_classification_text(text)


def _raw_value(raw: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in raw and raw.get(key) not in (None, ""):
            return raw.get(key)
    return None


def _parse_acute_endpoints(raw: Dict[str, Any], state: str, warnings: List[str]) -> List[Dict[str, Any]]:
    """从 raw 中提取实测急性毒性值，不伪造具体动物/物种。"""
    out: List[Dict[str, Any]] = []
    specs = [
        ("oral", ("ld50_oral", "ld50_oral_mgkg"), "mg/kg"),
        ("dermal", ("ld50_dermal", "ld50_dermal_mgkg"), "mg/kg"),
        ("inhalation", ("lc50_inhalation", "lc50_inhalation_mg_l"), "mg/L"),
    ]
    for route, keys, default_unit in specs:
        value = _raw_value(raw, *keys)
        if value is None:
            continue
        num, unit = _parse_number_unit(value, default_unit)
        if num is None:
            continue
        form = ""
        if route == "inhalation":
            text = str(value)
            lower = text.lower()
            if "vapor" in lower or "蒸气" in text:
                form = "vapor"
            elif "dust" in lower or "mist" in lower or "粉尘" in text or "烟雾" in text:
                form = "dust_mist"
            elif "gas" in lower or "气体" in text:
                form = "gas"
            if not form:
                form = _inhalation_form_for_state(state)
            if not form:
                warnings.append("吸入 LC50 存在但无法确定气体/蒸气/粉尘形态，未用于分类")
                continue
            if unit not in ("mg/L", "ppm"):
                warnings.append(f"吸入 LC50 单位 {unit} 不是 mg/L 或 ppm，未用于分类")
                continue
            # 暴露时间：仅接受 4h 或未注明；其它时长需要按标准换算。
            duration = None
            dm = re.search(r"(\d+(?:\.\d+)?)\s*h", str(value), re.I)
            if dm:
                try:
                    duration = float(dm.group(1))
                except ValueError:
                    duration = None
            if duration is not None and abs(duration - 4.0) > 1e-6:
                warnings.append(f"吸入 LC50 标注 {duration:g}h，未按 4h 换算，未用于分类")
                continue
            out.append({
                "route": "inhalation", "value": num, "unit": unit,
                "form": form, "duration_h": duration,
                "source": "raw.lc50_inhalation", "estimated": False,
            })
        else:
            if unit != "mg/kg":
                warnings.append(f"{route} LD50 单位 {unit} 不是 mg/kg，未用于分类")
                continue
            out.append({
                "route": route, "value": num, "unit": "mg/kg",
                "form": "", "duration_h": None,
                "source": f"raw.{keys[0]}", "estimated": False,
            })
    return out


def _component_from_dict(
    index: int,
    ing: Dict[str, Any],
    per_data: Optional[Dict[str, Any]],
    warnings: List[str],
) -> ComponentProfile:
    ing = ing or {}
    pid = per_data or {}
    raw = pid.get("raw") or ing.get("raw") or {}
    sec2 = pid.get("section2") or ing.get("section2") or {}
    if not isinstance(raw, dict):
        raw = {}
    if not isinstance(sec2, dict):
        sec2 = {}

    name_cn = str(ing.get("chinese_name") or ing.get("name_cn") or raw.get("name_cn") or "").strip()
    name_en = str(ing.get("english_name") or ing.get("name_en") or raw.get("name_en") or "").strip()
    cas = str(ing.get("cas_number") or ing.get("cas") or raw.get("cas_number") or raw.get("cas") or "").strip()
    mp = _parse_percent(ing.get("mass_percent"))
    if mp is None:
        mp = _parse_percent(ing.get("concentration"))
    if mp is None:
        mp = _parse_percent(ing.get("percent"))
    if mp is None:
        warnings.append(f"成分 {name_cn or name_en or cas or index} 缺少质量百分比")
    if mp is not None and (mp < 0 or mp > 100):
        warnings.append(f"成分 {name_cn or name_en or cas} 质量百分比超出 0–100：{mp}")
        mp = None

    state = _normalize_state(
        raw.get("physical_state") or raw.get("state") or ing.get("physical_state")
    )

    # 分类来源：raw 列表 + section2 文本；去重后交给解析器。
    classifications: List[str] = []
    raw_classes = raw.get("ghs_classification_list") or raw.get("ghs_classification") or []
    if isinstance(raw_classes, dict):
        raw_classes = [k for k, v in raw_classes.items() if v]
    if isinstance(raw_classes, str):
        raw_classes = _split_section2_categories(raw_classes)
    for c in raw_classes or []:
        if c and str(c).strip():
            classifications.append(str(c).strip())
    classifications.extend(_split_section2_categories(sec2.get("GHS危险性类别") or sec2.get("GHS分类")))

    h_codes: List[str] = []
    h_codes.extend(extract_h_codes(raw.get("h_codes") or raw.get("h_statements") or []))
    for key in ("H代码", "危险性说明"):
        h_codes.extend(extract_h_codes(sec2.get(key) or ""))
    if not h_codes and sec2:
        h_codes.extend(extract_h_codes(" ".join(str(v) for v in sec2.values() if isinstance(v, str))))
    h_codes = list(dict.fromkeys(h_codes))

    entries, parse_warnings = classification_entries_from_component(classifications, h_codes)
    warnings.extend(parse_warnings)
    for e in entries:
        if e.get("hazard_key") == "acute" and not e.get("route"):
            warnings.append(
                f"成分 {name_cn or name_en or cas or index} 的急性毒性分类未注明途径，"
                "且没有 H 代码可补全；未用于自动分类"
            )

    endpoints = _parse_acute_endpoints(raw, state, warnings)

    eco: Dict[str, Any] = {}
    for key, target in (("aquatic_acute", "acute"), ("aquatic_chronic", "chronic")):
        for e in entries:
            if e.get("hazard_key") == key:
                try:
                    eco[target] = int(str(e.get("category") or "").strip())
                except ValueError:
                    pass
                break
    m_factor = None
    for key in ("m_factor", "aquatic_m_factor", "M_factor"):
        if raw.get(key) not in (None, ""):
            val = _parse_percent(raw.get(key))
            if val is not None and val > 0:
                m_factor = val
                break
    if m_factor is None:
        for key in ("m_factor", "aquatic_m_factor"):
            if ing.get(key) not in (None, ""):
                val = _parse_percent(ing.get(key))
                if val is not None and val > 0:
                    m_factor = val
                    break
    eco["m_factor"] = m_factor
    eco["source"] = "raw/classification"
    if m_factor is not None:
        eco["m_factor_source"] = "raw"

    return ComponentProfile(
        index=index,
        chinese_name=name_cn,
        english_name=name_en,
        cas=cas,
        mass_percent=mp,
        physical_state=state,
        classifications=classifications,
        class_entries=entries,
        h_codes=h_codes,
        acute_endpoints=endpoints,
        eco_data=eco,
        m_factor=m_factor,
        warnings=[],
    )


# ---------------------------------------------------------------------------
# 危险判定
# ---------------------------------------------------------------------------
def _hazard_result(
    hazard_key: str,
    classification: str,
    category: str,
    h_codes: Sequence[str],
    basis: Sequence[str],
    contributions: Sequence[Dict[str, Any]],
    *,
    route: str = "",
    form: str = "",
    confidence: str = "derived",
    notes: Sequence[str] = (),
) -> HazardResult:
    meta = {"hazard_key": hazard_key, "category": category, "route": route, "form": form}
    signal, pictograms = hazard_label_meta(meta)
    h_clean = [c for c in dict.fromkeys(normalize_h_code(x) for x in h_codes if x)]
    return HazardResult(
        hazard_key=hazard_key,
        hazard_class=classification,
        category=category,
        route=route,
        form=form,
        h_codes=h_clean,
        signal_word=signal,
        pictograms=pictograms,
        p_codes=p_codes_for_h(h_clean),
        basis=list(basis),
        contributions=list(contributions),
        confidence=confidence,
        notes=list(notes),
    )


def _component_acute_entry(c: ComponentProfile, route: str, form: str = "") -> Optional[Dict[str, Any]]:
    for e in c.class_entries:
        if e.get("hazard_key") != "acute":
            continue
        # 急性毒性必须按途径分类；源数据没有途径且 H 代码也没能补全时，
        # 不在三个途径上同时猜测。
        if not e.get("route") or e.get("route") != route:
            continue
        if route == "inhalation":
            e_form = e.get("form") or ""
            if e_form:
                if form and e_form != form:
                    continue
            elif form:
                # 源分类只写“吸入”未写形态时，只能用成分物态推断；物态未知
                # 则不能把同一类别同时算作气体/蒸气/粉尘。
                if _inhalation_form_for_state(c.physical_state) != form:
                    continue
        elif form and e.get("form") and e.get("form") != form:
            continue
        if e.get("category"):
            return e
    return None


def _actual_endpoint(c: ComponentProfile, route: str, form: str = "") -> Optional[Dict[str, Any]]:
    for ep in c.acute_endpoints:
        if ep.get("route") != route:
            continue
        if route == "inhalation" and form and ep.get("form") != form:
            continue
        return ep
    return None


def _category_ate(route: str, form: str, category: str) -> Optional[float]:
    table_key = form if route == "inhalation" else route
    thresholds, _ = ACUTE_THRESHOLDS.get(table_key, ([], ""))
    try:
        idx = int(str(category).upper()[0]) - 1
    except Exception:
        return None
    if 0 <= idx < len(thresholds):
        return thresholds[idx]
    return None


def _assess_acute(
    components: List[ComponentProfile],
    warnings: List[str],
) -> Tuple[List[HazardResult], Dict[str, Any]]:
    results: List[HazardResult] = []
    detail: Dict[str, Any] = {
        "oral": None,
        "dermal": None,
        "inhalation": {"gas": None, "vapor": None, "dust_mist": None},
    }

    def _evaluate(route: str, form: str = "") -> None:
        sum_ci_atei = 0.0
        contributions: List[Dict[str, Any]] = []
        unit = "mg/kg"
        if route == "inhalation":
            _, unit = ACUTE_THRESHOLDS.get(form, ([], "mg/L"))
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            # 1) 实测值优先；2) 否则使用源分类类别的转换 ATE；3) 都没有则跳过。
            actual = _actual_endpoint(c, route, form)
            cat_entry = _component_acute_entry(c, route, form)
            if actual and actual.get("value") is not None:
                ate = float(actual["value"])
                source = actual.get("source") or "actual"
                category = acute_category_from_ate(ate, route, form)
                unit = actual.get("unit") or unit
            elif cat_entry and cat_entry.get("category"):
                ate = _category_ate(route, form, str(cat_entry.get("category")))
                source = "converted_ate"
                category = str(cat_entry.get("category"))
                if not ate:
                    warnings.append(
                        f"成分 {c.chinese_name or c.cas} 的 {route}/{form or ''} 分类缺少可用 ATE"
                    )
                    continue
            else:
                continue
            if not ate or ate <= 0:
                continue
            if category is None:
                # 有实测值但超出目录覆盖范围（例如类别 5）；不生成类别 1-4 结论。
                continue
            sum_ci_atei += c.mass_percent / ate
            contributions.append({
                "component": c.chinese_name or c.english_name or c.cas,
                "cas": c.cas,
                "mass_percent": c.mass_percent,
                "ate": ate,
                "unit": unit,
                "category": category,
                "source": source,
            })

        if sum_ci_atei <= 0:
            return
        ate_mix = 100.0 / sum_ci_atei
        category = acute_category_from_ate(ate_mix, route, form)
        if not category:
            return
        h = acute_h_from_category(route, category)
        if not h:
            return
        route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
        if route == "inhalation":
            route_label += f"（{ {'gas':'气体','vapor':'蒸气','dust_mist':'粉尘/烟雾'}.get(form, form) }）"
        basis = [
            f"GB 30000.18：100/ATE_mix = Σ(Ci/ATEi) = {sum_ci_atei:.4f} → ATE_mix={ate_mix:.4f} {unit}",
            f"分类：Acute Tox. {category}（{route_label}）",
        ]
        results.append(_hazard_result(
            "acute", f"Acute Tox. {category}", category, [h], basis, contributions,
            route=route, form=form, confidence="derived",
        ))
        info = {
            "ate": ate_mix,
            "unit": unit,
            "classification": f"Acute Tox. {category}",
            "category": category,
            "h_code": h,
            "route": route,
            "form": form,
            "contributions": contributions,
        }
        if route == "inhalation":
            detail["inhalation"][form] = info
        else:
            detail[route] = info

    _evaluate("oral")
    _evaluate("dermal")
    for form in ("gas", "vapor", "dust_mist"):
        _evaluate("inhalation", form)
    return results, detail


def _assess_skin_eye(components: List[ComponentProfile]) -> List[HazardResult]:
    skin_corr = 0.0
    skin_irrit = 0.0
    eye_dam = 0.0
    eye_irrit = 0.0
    corr_cats: List[str] = []
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        for e in c.class_entries:
            if e.get("hazard_key") == "skin_corr":
                skin_corr += c.mass_percent
                corr_cats.append(str(e.get("category") or "").upper())
            elif e.get("hazard_key") == "skin_irrit":
                skin_irrit += c.mass_percent
            elif e.get("hazard_key") == "eye_dam":
                eye_dam += c.mass_percent
            elif e.get("hazard_key") == "eye_irrit":
                eye_irrit += c.mass_percent

    out: List[HazardResult] = []
    if skin_corr >= 5.0:
        sub = "1A" if "1A" in corr_cats else "1B" if "1B" in corr_cats else "1C" if "1C" in corr_cats else "1"
        out.append(_hazard_result(
            "skin_corr", f"Skin Corr. {sub}", sub, ["H314"],
            [f"GB 30000.19：皮肤腐蚀类别1合计 {skin_corr:.2f}% ≥ 5%"],
            [{"skin_corr_percent": skin_corr, "skin_irrit_percent": skin_irrit}],
        ))
    elif skin_corr >= 1.0 or (10.0 * skin_corr + skin_irrit) >= 10.0:
        out.append(_hazard_result(
            "skin_irrit", "Skin Irrit. 2", "2", ["H315"],
            [f"GB 30000.19：皮肤腐蚀合计 {skin_corr:.2f}% / 皮肤刺激合计 {skin_irrit:.2f}% 达到皮肤刺激类别2"],
            [{"skin_corr_percent": skin_corr, "skin_irrit_percent": skin_irrit}],
        ))

    eye_source = skin_corr + eye_dam
    if eye_source >= 3.0:
        out.append(_hazard_result(
            "eye_dam", "Eye Dam. 1", "1", ["H318"],
            [f"GB 30000.20：皮肤腐蚀+眼损伤类别1合计 {eye_source:.2f}% ≥ 3%"],
            [{"skin_corr_percent": skin_corr, "eye_dam_percent": eye_dam}],
        ))
    elif (10.0 * eye_source + eye_irrit) >= 10.0:
        out.append(_hazard_result(
            "eye_irrit", "Eye Irrit. 2", "2", ["H319"],
            [f"GB 30000.20：10×(皮肤腐蚀+眼损伤) + 眼刺激 = {10.0 * eye_source + eye_irrit:.2f}% ≥ 10%"],
            [{"skin_corr_percent": skin_corr, "eye_dam_percent": eye_dam, "eye_irrit_percent": eye_irrit}],
        ))
    return out


def _has_entry(c: ComponentProfile, key: str, categories: Optional[Iterable[str]] = None) -> Optional[Dict[str, Any]]:
    cats = {str(x).upper() for x in categories} if categories else None
    for e in c.class_entries:
        if e.get("hazard_key") != key:
            continue
        if cats is not None and str(e.get("category") or "").upper() not in cats:
            continue
        return e
    return None


def _assess_cmr(components: List[ComponentProfile]) -> List[HazardResult]:
    out: List[HazardResult] = []
    specs = [
        ("carc", "Carc.", "H350", "H351", 0.1, 1.0),
        ("muta", "Muta.", "H340", "H341", 0.1, 1.0),
        # 生殖毒性类别2的混合物临界值为0.1%（GB 30000.24 / GHS 3.7）。
        ("repr", "Repr.", "H360", "H361", 0.1, 0.1),
    ]
    for key, prefix, h1, h2, cut1, cut2 in specs:
        cat1 = 0.0
        cat2 = 0.0
        cat1_cats: List[str] = []
        cat1_h: List[str] = []
        cat2_h: List[str] = []
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                cat = str(e.get("category") or "").upper()
                if cat.startswith("1"):
                    cat1 += c.mass_percent
                    if cat in ("1A", "1B"):
                        cat1_cats.append(cat)
                    cat1_h.extend(e.get("h_codes") or [])
                elif cat.startswith("2"):
                    cat2 += c.mass_percent
                    cat2_h.extend(e.get("h_codes") or [])
        if cat1 >= cut1:
            sub = "1A" if "1A" in cat1_cats else "1B" if "1B" in cat1_cats else "1"
            h = list(dict.fromkeys(cat1_h or [h1]))
            out.append(_hazard_result(
                key, f"{prefix} {sub}", sub, h,
                [f"GB 30000：{prefix}类别1组分合计 {cat1:.2f}% ≥ {cut1}%"],
                [{"class_1_percent": cat1, "class_2_percent": cat2}],
            ))
        elif cat2 >= cut2:
            h = list(dict.fromkeys(cat2_h or [h2]))
            out.append(_hazard_result(
                key, f"{prefix} 2", "2", h,
                [f"GB 30000：{prefix}类别2组分合计 {cat2:.2f}% ≥ {cut2}%"],
                [{"class_1_percent": cat1, "class_2_percent": cat2}],
            ))
    return out


def _assess_stot_sens_asp(components: List[ComponentProfile], mixture_properties: Optional[Dict[str, Any]]) -> List[HazardResult]:
    out: List[HazardResult] = []
    # STOT SE 1/2、STOT RE 1/2：类别 1/2 组分合计 ≥1%。
    for key, prefix in (("stot_se", "STOT SE"), ("stot_re", "STOT RE")):
        sums = {"1": 0.0, "2": 0.0, "3": 0.0}
        hs: Dict[str, List[str]] = {"1": [], "2": [], "3": []}
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                cat = str(e.get("category") or "").upper()
                if cat in sums:
                    sums[cat] += c.mass_percent
                    hs[cat].extend(e.get("h_codes") or [])
        if key == "stot_se":
            # 类别 3 的 20% 门槛与类别 1/2 的 1% 要分别判断。
            if sums["1"] >= 1.0:
                out.append(_hazard_result("stot_se", "STOT SE 1", "1", list(dict.fromkeys(hs["1"] or ["H370"])),
                                          [f"STOT SE 类别1组分合计 {sums['1']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["2"] >= 1.0:
                out.append(_hazard_result("stot_se", "STOT SE 2", "2", list(dict.fromkeys(hs["2"] or ["H371"])),
                                          [f"STOT SE 类别2组分合计 {sums['2']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["3"] >= 20.0:
                out.append(_hazard_result("stot_se", "STOT SE 3", "3", list(dict.fromkeys(hs["3"] or ["H335"])),
                                          [f"STOT SE 类别3组分合计 {sums['3']:.2f}% ≥ 20%"], [{"sums": sums}]))
        else:
            if sums["1"] >= 1.0:
                out.append(_hazard_result("stot_re", "STOT RE 1", "1", list(dict.fromkeys(hs["1"] or ["H372"])),
                                          [f"STOT RE 类别1组分合计 {sums['1']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["2"] >= 1.0:
                out.append(_hazard_result("stot_re", "STOT RE 2", "2", list(dict.fromkeys(hs["2"] or ["H373"])),
                                          [f"STOT RE 类别2组分合计 {sums['2']:.2f}% ≥ 1%"], [{"sums": sums}]))
    # 皮肤/呼吸致敏：0.1% 的混合物分类临界值。
    for key, prefix, h in (("skin_sens", "Skin Sens.", "H317"), ("resp_sens", "Resp. Sens.", "H334")):
        total = 0.0
        subcats: List[str] = []
        hlist: List[str] = []
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                total += c.mass_percent
                subcats.append(str(e.get("category") or "").upper())
                hlist.extend(e.get("h_codes") or [])
        if total >= 0.1:
            if key == "resp_sens":
                sub = "1A" if "1A" in subcats else "1B" if "1B" in subcats else "1"
                out.append(_hazard_result(key, f"{prefix} {sub}", sub, list(dict.fromkeys(hlist or [h])),
                                          [f"{prefix} 类别1组分合计 {total:.2f}% ≥ 0.1%"], [{"total_percent": total}]))
            else:
                sub = "1A" if "1A" in subcats else "1B" if "1B" in subcats else "1"
                out.append(_hazard_result(key, f"{prefix} {sub}", sub, list(dict.fromkeys(hlist or [h])),
                                          [f"{prefix} 类别1组分合计 {total:.2f}% ≥ 0.1%"], [{"total_percent": total}]))
    # 吸入危害：类别 1 组分合计 ≥10%，并需运动黏度 ≤20.5 mm²/s。
    asp_total = 0.0
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        for e in c.class_entries:
            if e.get("hazard_key") == "asp" and e.get("category") == "1":
                asp_total += c.mass_percent
    if asp_total >= 10.0:
        viscosity = None
        if isinstance(mixture_properties, dict):
            for k in ("kinematic_viscosity", "viscosity", "kinematic_viscosity_mm2_s"):
                if mixture_properties.get(k) not in (None, ""):
                    viscosity = _parse_percent(mixture_properties.get(k))
                    break
        if viscosity is None:
            out.append(_hazard_result("asp", "Asp. Tox. 1", "1", ["H304"],
                                      [f"吸入危害类别1组分合计 {asp_total:.2f}% ≥ 10%；运动黏度未提供，按待确认处理"],
                                      [{"total_percent": asp_total}], confidence="estimated",
                                      notes=["运动黏度未知，需确认 ≤20.5 mm²/s"]))
        elif viscosity <= 20.5:
            out.append(_hazard_result("asp", "Asp. Tox. 1", "1", ["H304"],
                                      [f"吸入危害类别1组分合计 {asp_total:.2f}% ≥ 10%，运动黏度 {viscosity:g} mm²/s ≤ 20.5"],
                                      [{"total_percent": asp_total, "viscosity": viscosity}]))
        else:
            # 不满足黏度条件，不分类。
            pass
    return out


def _assess_aquatic(components: List[ComponentProfile], warnings: List[str]) -> Tuple[List[HazardResult], Dict[str, Any]]:
    acute = {"1": 0.0, "2": 0.0, "3": 0.0}
    chronic = {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0}
    m_used = False
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        m = c.m_factor if c.m_factor is not None else 1.0
        if c.eco_data.get("acute") in (1, 2, 3):
            cat = str(c.eco_data["acute"])
            acute[cat] += c.mass_percent * (m if cat == "1" else 1.0)
            if cat == "1" and c.m_factor is None:
                warnings.append(f"成分 {c.chinese_name or c.cas} 缺少 M 因子，暂按 1 计算")
        if c.eco_data.get("chronic") in (1, 2, 3, 4):
            cat = str(c.eco_data["chronic"])
            chronic[cat] += c.mass_percent * (m if cat == "1" else 1.0)
            if cat == "1" and c.m_factor is None:
                warnings.append(f"成分 {c.chinese_name or c.cas} 缺少 M 因子，暂按 1 计算")

    out: List[HazardResult] = []
    detail: Dict[str, Any] = {"acute": {"sums": acute}, "chronic": {"sums": chronic}}

    # GHS 4.1.3.5.5 的急性和慢性加和门槛。
    acute_1 = acute["1"]
    acute_2 = 10.0 * acute["1"] + acute["2"]
    acute_3 = 100.0 * acute["1"] + 10.0 * acute["2"] + acute["3"]
    if acute_1 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 1", "1", ["H400"],
                                  ["GB 30000.28：急性类别1 Σ(C×M) ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    elif acute_2 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 2", "2", ["H401"],
                                  ["GB 30000.28：10×Σ(C1×M)+ΣC2 ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    elif acute_3 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 3", "3", ["H402"],
                                  ["GB 30000.28：100×Σ(C1×M)+10×ΣC2+ΣC3 ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    detail["acute"].update({"w2": acute_2, "w3": acute_3})

    chronic_1 = chronic["1"]
    chronic_2 = 10.0 * chronic["1"] + chronic["2"]
    chronic_3 = 100.0 * chronic["1"] + 10.0 * chronic["2"] + chronic["3"]
    if chronic_1 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 1", "1", ["H410"],
                                  ["GB 30000.28：慢性类别1 Σ(C×M) ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    elif chronic_2 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 2", "2", ["H411"],
                                  ["GB 30000.28：10×Σ(C1×M)+ΣC2 ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    elif chronic_3 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 3", "3", ["H412"],
                                  ["GB 30000.28：100×Σ(C1×M)+10×ΣC2+ΣC3 ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    detail["chronic"].update({"w2": chronic_2, "w3": chronic_3})
    return out, detail


def _assess_physical(
    components: List[ComponentProfile],
    mixture_properties: Optional[Dict[str, Any]],
    warnings: List[str],
) -> List[HazardResult]:
    out: List[HazardResult] = []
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
    if fp is not None:
        if fp < 23 and bp is not None and bp <= 35:
            out.append(_hazard_result("flam_liq", "Flam. Liq. 1", "1", ["H224"],
                                      ["混合物实测闪点 <23℃ 且初始沸点 ≤35℃"], [{"flash_point": fp, "boiling_point": bp}]))
        elif fp < 23 and bp is not None and bp > 35:
            out.append(_hazard_result("flam_liq", "Flam. Liq. 2", "2", ["H225"],
                                      ["混合物实测闪点 <23℃ 且初始沸点 >35℃"], [{"flash_point": fp, "boiling_point": bp}]))
        elif 23 <= fp <= 60:
            out.append(_hazard_result("flam_liq", "Flam. Liq. 3", "3", ["H226"],
                                      ["混合物实测闪点 23–60℃"], [{"flash_point": fp, "boiling_point": bp}]))
        elif 60 < fp <= 93:
            out.append(_hazard_result("flam_liq", "Flam. Liq. 4", "4", ["H227"],
                                      ["混合物实测闪点 60–93℃"], [{"flash_point": fp, "boiling_point": bp}]))
    elif any(c.class_entries and any(e.get("unsupported_physical") for e in c.class_entries) for c in components):
        warnings.append("配方含物理危害成分，但缺少混合物实测闪点/初沸点等数据；物理危害未自动分类")
    # 其它物理危害（爆炸物、氧化剂、气溶胶等）需要混合物试验/架桥数据，
    # 不从成分分类并集推断。
    return out


def _make_label(assessment: MixtureAssessment) -> None:
    # 汇总每个危险结论；标签顺序：健康/物理/环境中的类别顺序由 hazard 结果保留。
    entries = [h.to_dict() for h in assessment.hazards]
    # 标签 H 已做省略；内部 hazard 列表保留完整结果。
    all_h: List[str] = []
    for h in assessment.hazards:
        all_h.extend(h.h_codes)
    display_h = label_h_codes(all_h)
    signal = merge_signal_words(h.signal_word for h in assessment.hazards)
    pics = []
    from .rules import pictogram_precedence
    pics = pictogram_precedence(entries)
    # P 代码按实际显示的 H 及危险结论汇总；用 H 顺序稳定排序。
    p_codes = p_codes_for_h(display_h)
    # 分类去重（按出现顺序）。
    classifications = list(dict.fromkeys(h.hazard_class for h in assessment.hazards))
    texts = []
    for h in assessment.hazards:
        try:
            from src.ghs_classification_zh import translate_ghs_classification
            txt = translate_ghs_classification(h.hazard_class) or h.hazard_class
        except Exception:
            txt = h.hazard_class
        if h.hazard_key == "acute" and h.route:
            route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}.get(h.route, h.route)
            if h.route == "inhalation" and h.form:
                route_label += f"·{'气体' if h.form == 'gas' else '蒸气' if h.form == 'vapor' else '粉尘/烟雾'}"
            txt = f"{txt}（{route_label}）"
        texts.append(txt)
    texts = list(dict.fromkeys(t for t in texts if t))
    assessment.label.classifications = classifications
    assessment.label.classification_texts = texts
    assessment.label.h_codes = display_h
    assessment.label.p_codes = p_codes
    assessment.label.signal_word = signal
    assessment.label.pictograms = pics
    assessment.label.text_source = "GB 30000/GB 15258 中文文本"

    # 文本渲染：延迟导入，避免在无 GUI/缺数据环境下导入失败。
    try:
        from src.ghs_text_renderer import get_default_renderer
        renderer = get_default_renderer()
        assessment.label.text_source = getattr(renderer, "zh_source", assessment.label.text_source)
        norm_h = renderer._normalize_code_list(display_h) if hasattr(renderer, "_normalize_code_list") else display_h
        h_texts = renderer.render_statement(norm_h, lang="ZH")
        h_lines = []
        for code, txt in zip(norm_h, h_texts):
            txt = (txt or "").strip()
            if not txt or "未收录" in txt:
                txt = H_FALLBACK_ZH.get(code, "")
            if txt:
                h_lines.append(f"{code} {txt}")
        assessment.label.h_statements = "\n".join(h_lines)
    except Exception:
        try:
            from src.ghs_classifier import H_CODE_DESCRIPTIONS
            assessment.label.h_statements = "\n".join(
                f"{code} {H_CODE_DESCRIPTIONS.get(code, '')}".strip() for code in display_h
            )
        except Exception:
            assessment.label.h_statements = "\n".join(display_h)
    try:
        from src.ghs_text_renderer import get_default_renderer
        renderer = get_default_renderer()
        p_texts = renderer.render_statement(p_codes, lang="ZH")
        assessment.label.p_statements = "\n".join(
            f"{code} {(txt or '').strip()}" for code, txt in zip(p_codes, p_texts) if (txt or "").strip()
        )
    except Exception:
        try:
            from src.ghs_classifier import P_CODE_DESCRIPTIONS
            assessment.label.p_statements = "\n".join(
                f"{code} {P_CODE_DESCRIPTIONS.get(code, '')}".strip() for code in p_codes
            )
        except Exception:
            assessment.label.p_statements = "\n".join(p_codes)


def assess_mixture(
    ingredients: Sequence[Dict[str, Any]],
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
    profile: str = "CN_GB30000",
) -> MixtureAssessment:
    """对完整配方进行统一评估。

    ingredients 为配方表（至少包含名称/CAS/concentration 或 mass_percent）；
    per_ingredient_data 为与 ingredients 对齐的检索结果（raw/section2）。
    不自动补全缺失百分比；总和不在 100% 附近时会返回 input_valid=False。
    """
    assessment = MixtureAssessment(profile_id=profile)
    warnings: List[str] = []
    components: List[ComponentProfile] = []
    for i, ing in enumerate(ingredients or []):
        pid = per_ingredient_data[i] if per_ingredient_data and i < len(per_ingredient_data) else {}
        c = _component_from_dict(i, ing or {}, pid, warnings)
        components.append(c)
    assessment.components = components

    known = [c.mass_percent for c in components if c.mass_percent is not None]
    total = sum(known) if known else 0.0
    assessment.concentration_sum = round(total, 4)
    if not components:
        warnings.append("配方为空，无法进行混合物分类")
        assessment.input_valid = False
    elif not known:
        warnings.append("所有成分均缺少质量百分比，无法进行加和分类")
        assessment.input_valid = False
    elif abs(total - 100.0) > 1.0:
        warnings.append(f"成分质量百分比合计为 {total:.2f}%，不等于 100%；未自动等权，分类结果需人工核对")
        # 不强行等权；仍按真实百分比计算，便于用户看到部分结果并修正配方。
        assessment.input_valid = False

    if components:
        acute_results, acute_detail = _assess_acute(components, warnings)
        assessment.acute_toxicity = acute_detail
        assessment.hazards.extend(acute_results)
        assessment.hazards.extend(_assess_skin_eye(components))
        assessment.hazards.extend(_assess_cmr(components))
        assessment.hazards.extend(_assess_stot_sens_asp(components, mixture_properties))
        aquatic_results, eco_detail = _assess_aquatic(components, warnings)
        assessment.hazards.extend(aquatic_results)
        assessment.ecotoxicity = eco_detail
        assessment.hazards.extend(_assess_physical(components, mixture_properties, warnings))

    # 未支持的物理分类和未识别分类保留为待确认，不把成分并集当结论。
    for c in components:
        for e in c.class_entries:
            if e.get("unsupported_physical"):
                assessment.unresolved.append(
                    f"成分 {c.chinese_name or c.cas} 的物理危害 '{e.get('classification')}' 需混合物试验/架桥数据"
                )
    assessment.warnings = list(dict.fromkeys(warnings + [w for c in components for w in c.warnings]))
    _make_label(assessment)
    return assessment
