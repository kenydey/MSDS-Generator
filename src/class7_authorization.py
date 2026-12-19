# -*- coding: utf-8 -*-
"""Class 7 主管机关批准证书与 fissile/CSI 包装评估的保守检查。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

CERT_REQUIRED = {
    "special_arrangement": [
        "certificate_type", "authority", "issue_date", "expiry_date", "regulations",
        "statement", "packaging_description", "authorized_content", "operational_controls",
        "compensatory_measures", "emergency_arrangements", "management_system", "signature",
    ],
    "design": [
        "certificate_type", "authority", "issue_date", "expiry_date", "regulations",
        "statement", "package_identification", "packaging_description", "drawings",
        "authorized_content", "containment_system", "operational_controls",
        "emergency_arrangements", "management_system", "signature",
    ],
    "shipment": [
        "certificate_type", "authority", "issue_date", "expiry_date", "regulations",
        "statement", "operational_controls", "package_design_ref", "actual_content",
        "emergency_arrangements", "management_system", "signature",
    ],
}

CERT_OPTIONAL_FISSILE = [
    "fissile_csi", "fissile_supporting_docs", "criticality_safety_assessment",
    "void_space_assumptions", "irradiation_allowance", "ambient_temperature_range",
]


def assess_authorization_certificate(certificate: Optional[Dict[str, Any]], kind: str = "special_arrangement",
                                     shipment_date: Optional[str] = None,
                                     actual_mode: Optional[str] = None) -> Dict[str, Any]:
    """检查批准证书的必备字段、有效期和运输方式；不认证签名/主管机关真伪。"""
    if not isinstance(certificate, dict) or not certificate:
        return {"status": "not_determinable", "missing": [], "basis": "未提供主管机关批准证书内容"}
    required = CERT_REQUIRED.get(kind, CERT_REQUIRED["special_arrangement"])
    if kind == "special_arrangement":
        modes = certificate.get("approved_modes") or certificate.get("modes")
        missing = [f for f in required if certificate.get(f) in (None, "", [], {})]
        if not modes:
            missing.append("approved_modes")
    else:
        missing = [f for f in required if certificate.get(f) in (None, "", [], {})]
    if missing:
        return {"status": "incomplete", "missing": missing, "basis": "批准证书缺少必备字段"}
    if shipment_date and str(shipment_date) > str(certificate.get("expiry_date")):
        return {"status": "expired", "missing": [], "basis": "批准证书已过期"}
    modes = certificate.get("approved_modes") or certificate.get("modes")
    if actual_mode and modes and str(actual_mode) not in [str(x) for x in modes]:
        return {"status": "mode_not_approved", "missing": [], "basis": "实际运输方式不在批准证书范围内"}
    if kind == "special_arrangement":
        required_statement = "does not relieve the consignor"
        if required_statement not in str(certificate.get("statement") or "").lower():
            return {"status": "incomplete", "missing": ["statement wording"], "basis": "特殊安排证书缺少规定的声明"}
    return {"status": "valid", "missing": [], "basis": f"{kind} 证书核心字段、有效期和运输方式检查通过"}


def assess_fissile_package(exception: Optional[Dict[str, Any]] = None,
                           n_normal: Optional[float] = None,
                           n_accident: Optional[float] = None,
                           package_csi: Optional[float] = None,
                           other_packages_csi: Optional[Sequence[float]] = None,
                           smallest_dimension_cm: Optional[float] = None,
                           seal_present: Optional[bool] = None,
                           approval_reference: Optional[str] = None,
                           criticality_analysis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """组合 2.2.7.2.3.5 例外、6.4.11 的 CSI 及 FISSILE 包装基础条件。"""
    if isinstance(exception, dict) and exception.get("status") == "excepted":
        return {"status": "excepted", "basis": "满足 2.2.7.2.3.5 例外，不按 FISSILE 条目",
                "exceptions": list(exception.get("exceptions") or [])}
    if criticality_analysis is not None:
        from src.adr_radioactive import criticality_analysis_assessment
        analysis = criticality_analysis_assessment(criticality_analysis)
        if analysis.get("status") != "accepted":
            return {"status": "criticality_evidence_" + str(analysis.get("status")),
                    "analysis": analysis, "basis": analysis.get("basis")}
        package_csi = analysis.get("csi")
    if package_csi is None:
        from src.adr_radioactive import criticality_safety_index
        csi_result = criticality_safety_index(n_normal, n_accident)
        package_csi = csi_result.get("csi")
    if package_csi is None:
        return {"status": "not_determinable", "basis": "缺少 package CSI 或可计算的 N_normal/N_accident"}
    if smallest_dimension_cm is not None and float(smallest_dimension_cm) < 10:
        return {"status": "failed", "basis": "FISSILE 包件最小外部尺寸 < 10 cm"}
    if seal_present is False:
        return {"status": "failed", "basis": "FISSILE 包件缺少不可轻易破坏的封记"}
    others = [float(x) for x in (other_packages_csi or []) if x is not None]
    total = float(package_csi) + sum(others)
    if total > 50.0:
        if approval_reference:
            return {"status": "approved_over_50", "total_csi": total, "approval_reference": approval_reference,
                    "basis": "CSI 合计 >50，但提供了主管机关批准/特殊安排引用"}
        return {"status": "approval_required", "total_csi": total,
                "basis": "CSI 合计 >50，需要主管机关批准或特殊安排"}
    return {"status": "within_limit", "total_csi": total, "package_csi": float(package_csi),
            "basis": "CSI 合计 <=50，FISSILE 包装基础条件满足"}


__all__ = ["CERT_REQUIRED", "assess_authorization_certificate", "assess_fissile_package"]
