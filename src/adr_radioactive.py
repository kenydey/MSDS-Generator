# -*- coding: utf-8 -*-
"""ADR 2025 Class 7 通用 A1/A2 与运输指数基础规则。"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_radioactive.json"
NUCLIDE_PATH = BASE_DIR / "chemical_database" / "adr_2025_radionuclides.json"
PACKAGE_PATH = BASE_DIR / "chemical_database" / "adr_2025_class7_package.json"


@lru_cache(maxsize=1)
def _load_nuclides() -> Dict[str, Any]:
    if not NUCLIDE_PATH.exists():
        return {}
    try:
        data = json.loads(NUCLIDE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def package_data() -> Dict[str, Any]:
    if not PACKAGE_PATH.exists():
        return {}
    try:
        data = json.loads(PACKAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def package_paragraphs(section: str = "2.2.7.2.4") -> List[Dict[str, Any]]:
    rows = (package_data().get("sections") or {}).get(section) or []
    return [dict(r) for r in rows]


def lookup_radionuclide(name: str) -> List[Dict[str, Any]]:
    target = str(name or "").strip().lower()
    if not target:
        return []
    out = []
    for row in _load_nuclides().get("rows") or []:
        if not isinstance(row, dict):
            continue
        n = str(row.get("radionuclide") or "").lower()
        if target == n or n.startswith(target + " ") or target in n:
            out.append(dict(row))
    return out


def a1_a2(content: str) -> Dict[str, Any]:
    rows = _load().get("rows") or []
    for row in rows:
        if row.get("content") == content:
            return dict(row)
    return {}


def all_limits() -> List[Dict[str, Any]]:
    return [dict(r) for r in _load().get("rows") or []]


def transport_index(dose_rate_at_1m_mSv_h: Optional[float]) -> Optional[float]:
    """TI = 1 m 处最大剂量率 × 100，向上舍入到 0.1。"""
    if dose_rate_at_1m_mSv_h is None:
        return None
    raw = float(dose_rate_at_1m_mSv_h) * 100.0
    return math.ceil(raw * 10.0 - 1e-9) / 10.0


def package_category(surface_dose_mSv_h: Optional[float],
                     ti: Optional[float]) -> str:
    if surface_dose_mSv_h is None or ti is None:
        return ""
    if ti == 0 and surface_dose_mSv_h <= 0.005:
        return "I-WHITE"
    if ti <= 1 and surface_dose_mSv_h <= 0.5:
        return "II-YELLOW"
    if ti <= 10 and surface_dose_mSv_h <= 2:
        return "III-YELLOW"
    return ""


def limits_for_radionuclide(name: str, generic_category: str = "beta_gamma_only") -> Dict[str, Any]:
    """优先取具体核素 A1/A2；无匹配时回退通用表并明确 basis。"""
    target = str(name or "").strip().lower()
    rows = lookup_radionuclide(name)
    exact = [r for r in rows if str(r.get("radionuclide") or "").strip().lower() == target]
    hit = exact[0] if len(exact) == 1 else (rows[0] if len(rows) == 1 else None)
    if hit:
        return {"status": "matched", "basis": "具体核素表", "radionuclide": hit.get("radionuclide"),
                "a1_tbq": hit.get("a1_tbq"), "a2_tbq": hit.get("a2_tbq"),
                "exempt_concentration_bq_g": hit.get("exempt_concentration_bq_g")}
    generic = a1_a2(generic_category)
    if generic:
        return {"status": "generic", "basis": f"通用类别 {generic_category}", "radionuclide": "",
                "a1_tbq": generic.get("A1_TBq"), "a2_tbq": generic.get("A2_TBq"),
                "exempt_concentration_bq_g": generic.get("exempt_concentration_Bq_g")}
    return {"status": "not_found", "basis": "无具体核素或通用类别数据"}


def type_a_assessment(activity_tbq: Optional[float], limits: Dict[str, Any],
                      special_form: bool = False) -> Dict[str, Any]:
    """Type A 包件活动活度限值：特殊形式用 A1，其他形式用 A2。"""
    if activity_tbq is None:
        return {"status": "not_determinable", "basis": "缺少 activity_tbq"}
    limit = limits.get("a1_tbq") if special_form else limits.get("a2_tbq")
    if limit is None:
        return {"status": "not_determinable", "basis": "缺少 A1/A2"}
    ok = float(activity_tbq) <= float(limit)
    return {"status": "within_limit" if ok else "exceeds_limit",
            "basis": f"Type A {'特殊形式 A1' if special_form else '其他形式 A2'} limit={limit} TBq",
            "activity_tbq": float(activity_tbq), "limit_tbq": float(limit)}


EXCEPTED_LIMIT_FACTORS: Dict[str, Dict[str, Any]] = {
    ("solid", "special_form"): {"unit": "A1", "instrument_item": 1e-2, "instrument_package": 1.0, "material_package": 1e-3},
    ("solid", "other"): {"unit": "A2", "instrument_item": 1e-2, "instrument_package": 1.0, "material_package": 1e-3},
    ("liquid", "other"): {"unit": "A2", "instrument_item": 1e-3, "instrument_package": 1e-1, "material_package": 1e-4},
    ("gas", "tritium"): {"unit": "A2", "instrument_item": 2e-2, "instrument_package": 2e-1, "material_package": 2e-2},
    ("gas", "special_form"): {"unit": "A1", "instrument_item": 1e-3, "instrument_package": 1e-2, "material_package": 1e-3},
    ("gas", "other"): {"unit": "A2", "instrument_item": 1e-3, "instrument_package": 1e-2, "material_package": 1e-3},
}


def excepted_package_limit(limits: Dict[str, Any], physical_state: str,
                           form: str, contents_kind: str = "material") -> Dict[str, Any]:
    """Table 2.2.7.2.4.1.2 excepted package activity limit（单位 TBq）。"""
    state = str(physical_state or "").strip().lower()
    f = str(form or "other").strip().lower().replace(" ", "_")
    if state == "liquid":
        f = "other"
    key = (state, f)
    row = EXCEPTED_LIMIT_FACTORS.get(key)
    if not row:
        return {"status": "not_determinable", "basis": f"未支持的状态/形式组合 {state}/{form}"}
    unit = row["unit"]
    base = limits.get("a1_tbq") if unit == "A1" else limits.get("a2_tbq")
    if base is None:
        return {"status": "not_determinable", "basis": f"缺少 {unit}"}
    kind = str(contents_kind or "material").lower()
    factor_key = {
        "material": "material_package", "substance": "material_package",
        "instrument": "instrument_package", "instrument_package": "instrument_package",
        "instrument_item": "instrument_item", "item": "instrument_item",
    }.get(kind)
    if factor_key is None:
        return {"status": "not_determinable", "basis": f"未知内容物类型 {contents_kind}，需按 2.2.7.2.4.1.2 核对"}
    factor = row[factor_key]
    return {"status": "matched", "unit": unit, "factor": factor,
            "limit_tbq": float(base) * float(factor), "basis": f"Table 2.2.7.2.4.1.2 {state}/{f}/{kind}"}


def assess_excepted_package(limits: Dict[str, Any], physical_state: str, form: str,
                            contents_kind: str, activity_tbq: Optional[float],
                            surface_dose_usv_h: Optional[float] = None,
                            empty_package: bool = False,
                            natural_uranium_article: bool = False,
                            uf6_mass_kg: Optional[float] = None) -> Dict[str, Any]:
    if surface_dose_usv_h is not None and float(surface_dose_usv_h) > 5.0:
        return {"status": "failed", "basis": "外表面剂量率 > 5 μSv/h"}
    if empty_package or natural_uranium_article:
        return {"status": "passed", "basis": "空包件或天然/贫化铀/天然钍制品条件"}
    if uf6_mass_kg is not None and float(uf6_mass_kg) >= 0.1:
        return {"status": "failed", "basis": "UN 3507 要求每个包件 UF6 少于 0.1 kg"}
    lim = excepted_package_limit(limits, physical_state, form, contents_kind)
    if lim.get("status") != "matched" or activity_tbq is None:
        return {"status": "not_determinable", "basis": lim.get("basis") or "缺少 activity_tbq",
                "limit": lim}
    ok = float(activity_tbq) <= float(lim["limit_tbq"])
    return {"status": "passed" if ok else "failed", "basis": f"活动 <= {lim['limit_tbq']:g} TBq" if ok else "活动超过例外包件限值",
            "activity_tbq": float(activity_tbq), "limit": lim}


def type_a_mixture_assessment(components: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Type A 多核素：Σ特殊形式 Bi/A1i + Σ其他形式 Cj/A2j <= 1。"""
    total = 0.0
    missing = []
    for item in components or []:
        try:
            activity = float(item.get("activity_tbq", 0))
        except (TypeError, ValueError):
            missing.append("activity_tbq")
            continue
        special = bool(item.get("special_form"))
        limit = item.get("a1_tbq") if special else item.get("a2_tbq")
        if limit in (None, ""):
            missing.append("a1_tbq/a2_tbq")
            continue
        total += activity / float(limit)
    if missing:
        return {"status": "not_determinable", "basis": "缺少 " + "/".join(dict.fromkeys(missing))}
    return {"status": "within_limit" if total <= 1.0 else "exceeds_limit",
            "sum_ratio": round(total, 6), "basis": "Type A 多核素 ΣB/A1 + ΣC/A2 <= 1"}


def uf6_package_assignment(fissile: bool = False, fissile_excepted: bool = False,
                           mass_kg: Optional[float] = None) -> Dict[str, Any]:
    if mass_kg is None:
        return {"status": "not_determinable", "un": "", "basis": "缺少 UF6 每包件质量"}
    if float(mass_kg) >= 0.1 and fissile and not fissile_excepted:
        un = "2977"
    elif float(mass_kg) < 0.1:
        un = "3507"
    else:
        un = "2978"
    return {"status": "matched", "un": un, "basis": "ADR 2.2.7.2.4.5",
            "requirements": ["固态", "内压不超过大气压", "质量符合包件设计", "留空率不小于 5%"]}


def assess_type_b_or_c(package_type: str, certificate_matches: bool = False,
                       certificate: Optional[Dict[str, Any]] = None,
                       shipment_date: Optional[str] = None,
                       actual_mode: Optional[str] = None) -> Dict[str, Any]:
    kind = str(package_type or "").strip().upper()
    if kind not in ("B(U)", "B(M)", "C"):
        return {"status": "not_determinable", "basis": "不是 Type B(U)/B(M)/C"}
    if certificate is not None:
        from src.class7_authorization import assess_authorization_certificate
        cert = assess_authorization_certificate(certificate, "design", shipment_date, actual_mode)
        if cert.get("status") == "valid":
            return {"status": "authorized", "package_type": kind, "certificate": cert,
                    "basis": "按主管机关设计批准证书和内容物批准条件"}
        return {"status": "certificate_" + str(cert.get("status")), "package_type": kind,
                "certificate": cert, "basis": cert.get("basis")}
    if certificate_matches:
        return {"status": "authorized", "package_type": kind,
                "basis": "按主管机关设计批准证书和内容物批准条件"}
    return {"status": "not_determinable", "basis": "缺少匹配的 competent authority certificate of approval"}


def assess_package(package_type: str, **kwargs: Any) -> Dict[str, Any]:
    """Class 7 2.2.7.2.4 的顶层包装分类入口。

    结果只使用已提供的数据；LSA/SCO、证书/主管机关信息缺失时保持
    not_determinable，不把未知包装类型当成 Type A。
    """
    kind = str(package_type or "").strip().upper().replace("_", " ")
    if kind in ("EXCEPTED", "EXCEPTED PACKAGE", "例外包件"):
        return assess_excepted_package(**kwargs)
    if kind in ("TYPE A", "A", "TYPE A PACKAGE"):
        components = kwargs.get("components")
        if components is not None:
            return type_a_mixture_assessment(components)
        limits = kwargs.get("limits") or {}
        return type_a_assessment(kwargs.get("activity_tbq"), limits, bool(kwargs.get("special_form")))
    if kind in ("B(U)", "B(M)", "C", "TYPE B(U)", "TYPE B(M)", "TYPE C"):
        return assess_type_b_or_c(kind.replace("TYPE ", ""), bool(kwargs.get("certificate_matches")),
                                  kwargs.get("certificate"), kwargs.get("shipment_date"), kwargs.get("actual_mode"))
    if kind in ("UF6", "URANIUM HEXAFLUORIDE"):
        return uf6_package_assignment(kwargs.get("fissile", False),
                                      kwargs.get("fissile_excepted", False),
                                      kwargs.get("mass_kg"))
    if kind in ("LSA", "SCO"):
        group = kwargs.get("group") or kwargs.get("lsa_group") or kwargs.get("sco_group") or ""
        if group:
            return un_for_industrial_group(str(group), bool(kwargs.get("fissile", False)),
                                            bool(kwargs.get("fissile_excepted", True)))
        return {"status": "not_determinable", "basis": f"{kind} 需要先确定 LSA/SCO 组别"}
    if kind == "SPECIAL ARRANGEMENT":
        return assess_special_arrangement(
            kwargs.get("approval_reference"), kwargs.get("competent_authority"),
            kwargs.get("valid_until"), kwargs.get("assessment_date"),
            kwargs.get("approved_modes"), kwargs.get("actual_mode"),
        )
    return {"status": "not_determinable", "basis": f"未知 Class 7 包装类型：{package_type}"}


Z_TABLE = [(1.5, 2200.0), (5.0, 850.0), (10.0, 660.0), (20.0, 580.0), (100.0, 450.0)]


def z_for_enrichment(enrichment_pct: float) -> Optional[float]:
    """ADR 2025 Table 6.4.11.2；包件含多个富集度时调用者应传最高富集度。"""
    try:
        value = float(enrichment_pct)
    except (TypeError, ValueError):
        return None
    for ceiling, z in Z_TABLE:
        if value <= ceiling:
            return z
    return None


def fissile_exception_csi(kind: str, u235_g: float, other_fissile_g: float = 0.0,
                          enrichment_pct: Optional[float] = None) -> Dict[str, Any]:
    """ADR 6.4.11.2(a)/(b)/(c) 的 CSI 简化公式（不是任意 N 计算）。"""
    k = str(kind or "").strip().lower()
    try:
        u = float(u235_g)
        other = float(other_fissile_g or 0.0)
    except (TypeError, ValueError):
        return {"status": "not_determinable", "basis": "缺少 U-235/其他裂变核素质量"}
    if u < 0 or other < 0:
        return {"status": "not_determinable", "basis": "裂变核素质量不能为负"}
    if k in ("a", "b"):
        if enrichment_pct is None:
            return {"status": "not_determinable", "basis": "缺少最高 U-235 富集度"}
        z = z_for_enrichment(enrichment_pct)
        if z is None:
            return {"status": "not_determinable", "basis": "富集度不在 Z 表范围 0–100% 内"}
        factor = 5.0 if k == "a" else 2.0
        csi = 50.0 * factor * (u / z + other / 280.0)
        return {"status": "matched", "csi": csi, "z": z, "factor": factor,
                "basis": f"ADR 6.4.11.2({k}) CSI = 50×{factor:g}×(U-235/Z + 其他裂变核素/280)"}
    if k == "c":
        csi = 50.0 * 2.0 * (u / 450.0 + other / 280.0)
        return {"status": "matched", "csi": csi, "z": 450.0, "factor": 2.0,
                "basis": "ADR 6.4.11.2(c) CSI = 50×2×(U-235/450 + 其他裂变核素/280)"}
    return {"status": "not_determinable", "basis": "未知 6.4.11.2 例外种类 a/b/c"}


def moderator_condition_assessment(moderator_mass_g: Optional[float], fissile_mass_g: Optional[float],
                                   concentration_g_per_1000g: Optional[float] = None,
                                   beryllium_in_copper_alloy_pct: Optional[float] = None) -> Dict[str, Any]:
    """ADR 6.4.11.2(d) 的慢化剂/铍/石墨/氘质量限制。"""
    if concentration_g_per_1000g is not None and float(concentration_g_per_1000g) <= 1.0:
        return {"status": "satisfied", "basis": "(d) 慢化剂总浓度不超过 1 g/1000 g"}
    if moderator_mass_g is None or fissile_mass_g is None:
        return {"status": "not_determinable", "basis": "缺少慢化剂或裂变核素总质量"}
    m = float(moderator_mass_g)
    if beryllium_in_copper_alloy_pct is not None and float(beryllium_in_copper_alloy_pct) <= 4.0:
        pass  # 铜合金中的铍可不计入；调用者应传入已扣除铜合金铍后的质量
    if m <= float(fissile_mass_g):
        return {"status": "satisfied", "basis": "(d) 慢化剂总质量不大于裂变核素质量"}
    return {"status": "failed", "basis": "(d) 慢化剂总质量大于裂变核素质量"}


def assess_6_4_11_2_exception(kind: str, csi: float, smallest_dimension_cm: Optional[float] = None,
                              retained_contents: Optional[bool] = None,
                              preserves_dimension_cm: Optional[float] = None,
                              prevents_10cm_cube: Optional[bool] = None,
                              total_fissile_g: Optional[float] = None,
                              moderator: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """检查 ADR 6.4.11.2 (a)/(b)/(c) 的尺寸、试验后完整性、CSI 与(d)条件。"""
    k = str(kind or "").strip().lower()
    if k not in ("a", "b", "c"):
        return {"status": "not_determinable", "basis": "未知 6.4.11.2 例外种类"}
    checks = []
    checks.append(("smallest_dimension_cm", smallest_dimension_cm,
                   None if smallest_dimension_cm is None else float(smallest_dimension_cm) >= (30.0 if k == "b" else 10.0)))
    if k in ("b", "c"):
        checks.append(("retained_contents", retained_contents, None if retained_contents is None else retained_contents is True))
        checks.append(("preserves_dimension_cm", preserves_dimension_cm,
                       None if preserves_dimension_cm is None else float(preserves_dimension_cm) >= (30.0 if k == "b" else 10.0)))
        checks.append(("prevents_10cm_cube", prevents_10cm_cube, None if prevents_10cm_cube is None else prevents_10cm_cube is True))
    if k in ("a", "b"):
        checks.append(("csi_le_10", csi, None if csi is None else float(csi) <= 10.0))
    if k == "c":
        checks.append(("total_fissile_le_15g", total_fissile_g,
                       None if total_fissile_g is None else float(total_fissile_g) <= 15.0))
    if moderator is not None:
        checks.append(("moderator_d", moderator,
                       None if moderator.get("status") == "not_determinable" else moderator.get("status") == "satisfied"))
    if any(c[2] is False for c in checks):
        return {"status": "failed", "checks": [{"name": n, "value": v, "passed": p} for n, v, p in checks],
                "basis": "6.4.11.2 例外条件未全部满足"}
    if any(c[1] is None or c[2] is None for c in checks):
        return {"status": "not_determinable", "checks": [{"name": n, "value": v, "passed": p} for n, v, p in checks],
                "basis": "6.4.11.2 例外条件不完整"}
    return {"status": "excepted", "checks": [{"name": n, "value": v, "passed": p} for n, v, p in checks],
            "basis": f"符合 ADR 6.4.11.2({k}) 例外；仍需满足 6.4.11.1 的其他要求"}


def plutonium_exception_assessment(plutonium_mass_g: Optional[float],
                                   fissile_pu_fraction_pct: Optional[float] = None,
                                   uranium_mass_g: Optional[float] = None) -> Dict[str, Any]:
    """ADR 6.4.11.3：<=1000 g Pu、易裂变 Pu <=20%、U <=1% Pu 质量。"""
    if plutonium_mass_g is None or fissile_pu_fraction_pct is None:
        return {"status": "not_determinable", "basis": "缺少钚质量或易裂变钚质量分数"}
    pu = float(plutonium_mass_g)
    if pu > 1000.0:
        return {"status": "not_excepted", "basis": "钚质量 >1000 g"}
    if float(fissile_pu_fraction_pct) > 20.0:
        return {"status": "not_excepted", "basis": "易裂变钚质量分数 >20%"}
    u = 0.0 if uranium_mass_g is None else float(uranium_mass_g)
    if u > 0.01 * pu:
        return {"status": "not_excepted", "basis": "铀质量 >1% 的钚质量"}
    csi = 50.0 * 2.0 * pu / 1000.0
    return {"status": "excepted", "csi": csi, "basis": "ADR 6.4.11.3 钚例外；CSI=50×2×钚质量/1000"}


def criticality_analysis_assessment(record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """接受合格临界安全分析证据并计算 CSI；不执行中子输运求解。"""
    rec = record if isinstance(record, dict) else {}
    required = ["method", "code_name", "code_version", "isotopic_composition", "geometry",
                "moderation", "reflection", "report_id", "qualified_by", "approved_method",
                "n_normal", "n_accident"]
    missing = [k for k in required if rec.get(k) in (None, "", [], {})]
    if missing:
        return {"status": "not_determinable", "missing": missing,
                "basis": "缺少合格临界安全分析证据"}
    if rec.get("approved_method") is not True:
        return {"status": "not_accepted", "missing": [], "basis": "所用方法未标明为批准/认可方法"}
    csi = criticality_safety_index(rec.get("n_normal"), rec.get("n_accident"))
    if csi.get("status") != "matched":
        return {"status": "not_accepted", "missing": [], "basis": csi.get("basis")}
    return {"status": "accepted", "csi": csi["csi"], "n": csi.get("n"),
            "report_id": rec.get("report_id"), "basis": csi.get("basis")}


def fissile_exception_assessment(
    u235_enrichment_pct: Optional[float] = None,
    pu_u233_pct_of_u235: Optional[float] = None,
    homogeneous: Optional[bool] = None,
    lattice_arrangement: Optional[bool] = None,
    uranyl_nitrate_liquid: Optional[bool] = None,
    n_u_ratio: Optional[float] = None,
    u235_g_per_package: Optional[float] = None,
    total_fissile_g_per_package: Optional[float] = None,
    total_fissile_g: Optional[float] = None,
    consignment_limit_met: Optional[bool] = None,
    cv33_d_requirements_met: Optional[bool] = None,
    cv33_e_requirements_met: Optional[bool] = None,
    cv33_b_requirements_met: Optional[bool] = None,
    subcritical_verified: Optional[bool] = None,
) -> Dict[str, Any]:
    """ADR 2.2.7.2.3.5 (a)-(f) 易裂变例外初筛；不完整的数值不推定例外。"""
    exceptions: List[str] = []
    unknown: List[str] = []

    if u235_enrichment_pct is not None and pu_u233_pct_of_u235 is not None:
        if u235_enrichment_pct <= 1.0 and pu_u233_pct_of_u235 <= 1.0 and homogeneous is True and lattice_arrangement is not True:
            exceptions.append("2.2.7.2.3.5(a)")
        elif u235_enrichment_pct <= 1.0 and homogeneous is False:
            unknown.append("(a) 需确认裂变核素均匀分布")
    if uranyl_nitrate_liquid is True and u235_enrichment_pct is not None and pu_u233_pct_of_u235 is not None and n_u_ratio is not None:
        if u235_enrichment_pct <= 2.0 and pu_u233_pct_of_u235 <= 0.002 and n_u_ratio >= 2.0:
            exceptions.append("2.2.7.2.3.5(b)")
    if u235_enrichment_pct is not None and u235_g_per_package is not None and pu_u233_pct_of_u235 is not None:
        if (u235_enrichment_pct <= 5.0 and u235_g_per_package <= 3.5
                and pu_u233_pct_of_u235 <= 1.0 and consignment_limit_met is True):
            exceptions.append("2.2.7.2.3.5(c)")
    if total_fissile_g_per_package is not None:
        d_ok = cv33_d_requirements_met if cv33_d_requirements_met is not None else consignment_limit_met
        if total_fissile_g_per_package <= 2.0 and d_ok is True:
            exceptions.append("2.2.7.2.3.5(d)")
        if total_fissile_g_per_package <= 45.0 and cv33_e_requirements_met is True:
            exceptions.append("2.2.7.2.3.5(e)")
    if (cv33_b_requirements_met is True and subcritical_verified is True
            and consignment_limit_met is not False):
        exceptions.append("2.2.7.2.3.5(f)")
    if exceptions:
        return {"status": "excepted", "exceptions": exceptions, "unknown": unknown,
                "basis": "满足 ADR 2.2.7.2.3.5 的至少一项例外；仍需按 7.5.11 CV33 (4.3) 执行"}
    if unknown:
        return {"status": "not_determinable", "exceptions": [], "unknown": unknown, "basis": "例外条件不完整"}
    return {"status": "not_excepted", "exceptions": [], "unknown": [], "basis": "未证明满足 2.2.7.2.3.5 例外；需按 FISSILE 条目/6.4.11 评估"}


def criticality_safety_index(n_normal: Optional[float], n_accident: Optional[float]) -> Dict[str, Any]:
    """ADR 6.4.11.14: CSI = 50 / min(N_normal, N_accident)，N=∞时 CSI=0。"""
    if n_normal is None or n_accident is None:
        return {"status": "not_determinable", "csi": None, "basis": "缺少正常/事故条件的 N 值"}
    vals = [float(n_normal), float(n_accident)]
    if any(math.isinf(v) for v in vals):
        n = min(vals)
        if math.isinf(n):
            return {"status": "matched", "csi": 0.0, "n": n, "basis": "N 为无限，CSI=0"}
    n = min(vals)
    if not math.isfinite(n) or n <= 0:
        return {"status": "not_determinable", "csi": None, "basis": "N 值无效"}
    return {"status": "matched", "csi": 50.0 / n, "n": n,
            "basis": "ADR 6.4.11.14 CSI = 50 / min(N正常, N事故)"}


def criticality_summary(csi_values: List[Optional[float]], limit: float = 50.0) -> Dict[str, Any]:
    values = [float(v) for v in csi_values if v is not None]
    if any(v is None for v in csi_values) or not values:
        return {"status": "not_determinable", "total": None, "basis": "存在缺失 CSI"}
    total = sum(values)
    return {"status": "within_limit" if total <= limit else "exceeds_limit", "total": total,
            "limit": limit, "basis": "CSI 合计 <= 50；超过 50 需主管机关批准/特殊安排"}


def assess_special_arrangement(approval_reference: Optional[str] = None,
                               competent_authority: Optional[str] = None,
                               valid_until: Optional[str] = None,
                               assessment_date: Optional[str] = None,
                               approved_modes: Optional[List[str]] = None,
                               actual_mode: Optional[str] = None) -> Dict[str, Any]:
    """特殊安排仅在有主管机关批准引用时放行；不完整信息保持不确定。"""
    if not str(approval_reference or "").strip():
        return {"status": "not_determinable", "basis": "特殊安排需要主管机关批准/证书引用"}
    if valid_until and assessment_date and str(assessment_date) > str(valid_until):
        return {"status": "expired", "basis": "主管机关批准已过期", "approval_reference": approval_reference}
    if approved_modes and actual_mode and str(actual_mode) not in [str(x) for x in approved_modes]:
        return {"status": "mode_not_approved", "basis": "实际运输方式不在特殊安排批准范围内",
                "approval_reference": approval_reference}
    return {"status": "authorized_special_arrangement", "basis": "按主管机关特殊安排批准执行",
            "approval_reference": str(approval_reference), "competent_authority": competent_authority or ""}


def special_form_test_assessment(dimension_mm: Optional[float] = None,
                                 capsule: bool = False,
                                 capsule_destroy_to_open: Optional[bool] = None,
                                 impact_passed: Optional[bool] = None,
                                 percussion_passed: Optional[bool] = None,
                                 bending_passed: Optional[bool] = None,
                                 heat_passed: Optional[bool] = None,
                                 leaching_bq: Optional[float] = None,
                                 leak_rate_acceptable: Optional[bool] = None,
                                 unilateral_approval: Optional[bool] = None) -> Dict[str, Any]:
    """ADR 2.2.7.2.3.3 的特殊形式试验条件；只返回可审计的 checklist 结论。"""
    checks: List[Dict[str, Any]] = []

    def add(name: str, value: Any, passed: Optional[bool], basis: str) -> None:
        checks.append({"name": name, "value": value, "passed": passed, "basis": basis})

    if dimension_mm is None:
        add("dimension_mm", None, None, "至少一个尺寸 >= 5 mm")
    else:
        add("dimension_mm", dimension_mm, float(dimension_mm) >= 5.0, "至少一个尺寸 >= 5 mm")
    if capsule:
        add("capsule_destroy_to_open", capsule_destroy_to_open, capsule_destroy_to_open,
            "密封胶囊只能通过破坏打开")
    for name, value, basis in (
        ("impact_passed", impact_passed, "冲击试验不破裂"),
        ("percussion_passed", percussion_passed, "撞击试验不破裂"),
        ("bending_passed", bending_passed, "弯曲试验不破裂"),
        ("heat_passed", heat_passed, "800 °C/10 min 不熔化、不分散"),
    ):
        add(name, value, value if isinstance(value, bool) else None, basis)
    if leaching_bq is not None:
        add("leaching_bq", leaching_bq, float(leaching_bq) <= 2000.0, "浸出液活度 <= 2 kBq")
    elif leak_rate_acceptable is not None:
        add("leak_rate_acceptable", leak_rate_acceptable, leak_rate_acceptable,
            "密封源泄漏率不超过主管机关接受阈值")
    else:
        add("leaching_bq/leak_rate", None, None, "缺少浸出或泄漏率结果")
    if unilateral_approval is not None:
        add("unilateral_approval", unilateral_approval, unilateral_approval, "特殊形式设计需单方批准")
    failed = [c for c in checks if c["passed"] is False]
    unknown = [c for c in checks if c["passed"] is None]
    if failed:
        status = "failed"
    elif unknown:
        status = "not_determinable"
    else:
        status = "passed"
    return {"status": status, "checks": checks,
            "approval_required": True,
            "basis": "ADR 2.2.7.2.3.3.1/2 special form 试验条件"}


def classify_lsa(specific_activity_bq_g: Optional[float] = None,
                 a2_tbq: Optional[float] = None,
                 state: str = "solid",
                 lsa_i_ore_or_natural: bool = False,
                 lsa_i_a2_unlimited: bool = False,
                 lsa_i_specific_limit_bq_g: Optional[float] = None,
                 exempt_concentration_bq_g: Optional[float] = None,
                 tritium_tbq_per_l: Optional[float] = None,
                 solid_distributed: bool = False,
                 is_powder: bool = False) -> Dict[str, Any]:
    """按 2.2.7.2.3.1 的 LSA-I/II/III 阈值分类。"""
    st = str(state or "solid").strip().lower()
    if lsa_i_ore_or_natural or lsa_i_a2_unlimited:
        return {"status": "matched", "group": "LSA-I", "basis": "LSA-I 矿/天然铀钍或 A2 unlimited"}
    if lsa_i_specific_limit_bq_g is not None:
        specific_limit = float(lsa_i_specific_limit_bq_g)
    elif exempt_concentration_bq_g is not None:
        specific_limit = 30.0 * float(exempt_concentration_bq_g)
    else:
        specific_limit = None
    if specific_limit is not None and specific_activity_bq_g is not None and float(specific_activity_bq_g) <= specific_limit:
        return {"status": "matched", "group": "LSA-I", "basis": "estimated average specific activity 满足 LSA-I 条件"}
    if tritium_tbq_per_l is not None and float(tritium_tbq_per_l) <= 0.8:
        return {"status": "matched", "group": "LSA-II", "basis": "水/氚浓度 <= 0.8 TBq/l"}
    if a2_tbq is not None and specific_activity_bq_g is not None:
        a2_bq_g = float(a2_tbq) * 1e12
        factor = 1e-5 if st == "liquid" else 1e-4
        if float(specific_activity_bq_g) <= factor * a2_bq_g:
            return {"status": "matched", "group": "LSA-II", "basis": f"比活度 <= {factor:g} A2/g（{st}）"}
        if st == "solid" and solid_distributed and not is_powder and float(specific_activity_bq_g) <= 2e-3 * a2_bq_g:
            return {"status": "matched", "group": "LSA-III", "basis": "固体分布均匀、非粉末且比活度 <= 2e-3 A2/g"}
    return {"status": "not_determinable", "basis": "缺少比活度/A2 或 LSA 条件不足"}


def classify_sco(non_fixed_accessible_bq_cm2: Optional[float],
                 fixed_accessible_bq_cm2: Optional[float],
                 total_inaccessible_bq_cm2: Optional[float],
                 alpha_other: bool = False,
                 sco3_large_object: bool = False,
                 sco3_sealed_and_dry: bool = False) -> Dict[str, Any]:
    """按 2.2.7.2.3.2 的 SCO-I/II/III 表面污染阈值分类。"""
    if None in (non_fixed_accessible_bq_cm2, fixed_accessible_bq_cm2, total_inaccessible_bq_cm2):
        return {"status": "not_determinable", "basis": "缺少表面污染测量值"}
    nf, fx, inh = map(float, (non_fixed_accessible_bq_cm2, fixed_accessible_bq_cm2, total_inaccessible_bq_cm2))
    if alpha_other:
        i_limits = (0.4, 4e3, 4e3)
        ii_limits = (40, 8e4, 8e4)
        iii_limits = (0.4, 8e4)
    else:
        i_limits = (4, 4e4, 4e4)
        ii_limits = (400, 8e5, 8e5)
        iii_limits = (4, 8e5)
    if nf <= i_limits[0] and fx <= i_limits[1] and inh <= i_limits[2]:
        return {"status": "matched", "group": "SCO-I", "basis": "满足 SCO-I 污染限值"}
    if nf <= ii_limits[0] and fx <= ii_limits[1] and inh <= ii_limits[2]:
        return {"status": "matched", "group": "SCO-II", "basis": "满足 SCO-II 污染限值"}
    if sco3_large_object and sco3_sealed_and_dry and nf <= iii_limits[0] and inh <= iii_limits[1]:
        return {"status": "matched", "group": "SCO-III", "basis": "大型密封干燥物体满足 SCO-III 限值"}
    return {"status": "not_determinable", "basis": "超过 SCO-I/II 限值且未满足 SCO-III 条件"}


def un_for_industrial_group(group: str, fissile: bool = False, fissile_excepted: bool = True) -> Dict[str, Any]:
    kind = str(group or "").strip().upper()
    if kind in ("LSA-I", "LSA I"):
        if fissile and not fissile_excepted:
            return {"status": "not_determinable", "un": "", "basis": "LSA-I 无独立 FISSILE 条目，需按 2.2.7.2.3.5 评估"}
        return {"status": "matched", "un": "2912", "basis": "LSA-I 非易裂变/易裂变例外"}
    maps = {"LSA-II": ("3321", "3324"), "LSA-III": ("3322", "3325"),
            "SCO-I": ("2913", "3326"), "SCO-II": ("2913", "3326")}
    if kind in maps:
        nonfissile, fission = maps[kind]
        if fissile and not fissile_excepted:
            return {"status": "matched", "un": fission, "basis": f"{kind} FISSILE"}
        return {"status": "matched", "un": nonfissile, "basis": f"{kind} 非易裂变/易裂变例外"}
    if kind == "SCO-III":
        if fissile and not fissile_excepted:
            return {"status": "not_determinable", "un": "", "basis": "SCO-III 无独立 FISSILE 条目"}
        return {"status": "matched", "un": "2913", "basis": "SCO-III 非易裂变/易裂变例外"}
    return {"status": "not_determinable", "un": "", "basis": "未知 LSA/SCO 组别"}


def fissile_exempt(natural_or_depleted_unirradiated: bool = False,
                   total_fissile_g: Optional[float] = None) -> bool:
    """2.2.7.2.2.1 中部分易裂变排除条件。"""
    if natural_or_depleted_unirradiated:
        return True
    if total_fissile_g is not None and total_fissile_g < 0.25:
        return True
    return False


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Class 7 通用 A1/A2",
        f"通用内容类别：{len(all_limits())}",
        "TI = 1m 剂量率(mSv/h) × 100，向上取 0.1",
    ])


__all__ = [
    "a1_a2", "all_limits", "lookup_radionuclide", "limits_for_radionuclide",
    "type_a_assessment", "type_a_mixture_assessment", "excepted_package_limit",
    "assess_excepted_package", "uf6_package_assignment", "assess_type_b_or_c",
    "assess_package",
    "package_data", "package_paragraphs", "transport_index", "package_category",
    "fissile_exempt", "summary_text",
]
