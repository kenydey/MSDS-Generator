# -*- coding: utf-8 -*-
"""MSDS 导出前完整性校验（含 GB/T 16483-2008 4.2/4.7）。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from src.pdf_import_constants import (
    GHS_SECTION_NAMES_ZH,
    RECOMMENDED_FIELD_LABELS,
    SECTION_FIELDS,
    is_acceptable_field_value,
    resolve_section_field,
)

Severity = Literal["error", "warn"]


@dataclass
class ValidationIssue:
    section: str
    field: str
    message: str
    severity: Severity = "error"


@dataclass
class ValidationResult:
    issues: List[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    @property
    def errors(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warn"]

    def summary_text(self) -> str:
        lines = []
        for i in self.issues:
            tag = "错误" if i.severity == "error" else "警告"
            lines.append(f"[{tag}] {i.section} - {i.field}: {i.message}")
        return "\n".join(lines) if lines else "校验通过"


def compliance_strict() -> bool:
    return os.environ.get("COMPLIANCE_STRICT", "0").strip().lower() in ("1", "true", "yes")


def _compliance_severity(default: Severity = "warn") -> Severity:
    return "error" if compliance_strict() else default


def _section_items(form_data: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    sections = form_data.get("sections") or {}
    items = sections.get(key) or []
    return items if isinstance(items, list) else []


def _field_value(items: List[Dict[str, Any]], label: str) -> str:
    return resolve_section_field(items, label)


def _safe_mass(v: Any) -> float:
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


def _section3_has_content(form_data: Dict[str, Any]) -> bool:
    s3 = _section_items(form_data, "section3")
    for row in s3:
        label = (row.get("label") or "").strip()
        val = str(row.get("value") or "").strip()
        if label in ("中文名称", "英文名称", "CAS号", "浓度", "物质/混合物", "成分信息") and val:
            return True
    ing_list = form_data.get("ingredients") or []
    return bool(ing_list)


def compute_section_completion(form_data: Dict[str, Any]) -> Dict[int, float]:
    """计算第 1–15 节完成度（0.0–1.0）。"""
    form_data = form_data or {}
    out: Dict[int, float] = {}
    for sec_num in range(1, 16):
        key = f"section{sec_num}"
        items = _section_items(form_data, key)
        fields = SECTION_FIELDS.get(sec_num, [])
        if sec_num == 3:
            out[sec_num] = 1.0 if _section3_has_content(form_data) else 0.0
            continue
        if not fields:
            out[sec_num] = 1.0
            continue
        required = [f for f in fields if f not in RECOMMENDED_FIELD_LABELS]
        if not required:
            out[sec_num] = 1.0
            continue
        filled = sum(
            1 for f in required
            if is_acceptable_field_value(_field_value(items, f))
        )
        out[sec_num] = filled / len(required)
    return out


def _validate_gb16483_section_fields(form_data: Dict[str, Any], result: ValidationResult) -> None:
    """GB/T 16483-2008 4.2：第 1–15 节小项不可空白。"""
    sev = _compliance_severity("warn")
    for sec_num in range(1, 16):
        sec_name = GHS_SECTION_NAMES_ZH.get(sec_num, f"第{sec_num}节")
        section_label = f"第{sec_num}节"
        items = _section_items(form_data, f"section{sec_num}")
        if sec_num == 3:
            if not _section3_has_content(form_data):
                result.issues.append(ValidationIssue(
                    section_label, "组成/成分", f"{sec_name}缺少成分信息", sev,
                ))
            continue
        for field_label in SECTION_FIELDS.get(sec_num, []):
            if field_label in RECOMMENDED_FIELD_LABELS:
                continue
            val = _field_value(items, field_label)
            if not is_acceptable_field_value(val):
                result.issues.append(ValidationIssue(
                    section_label, field_label,
                    "须填写内容或「无资料/不适用」", sev,
                ))


def _validate_gb16483_header(form_data: Dict[str, Any], result: ValidationResult) -> None:
    """GB/T 16483-2008 4.7：导出页眉需品名、SDS 编号、修订日期。"""
    sev = _compliance_severity("warn")
    s1 = _section_items(form_data, "section1")
    product = (form_data.get("productName") or _field_value(s1, "产品名称") or "").strip()
    if not product:
        result.issues.append(ValidationIssue("导出页眉", "品名", "未填写产品名称", sev))
    sds_no = _field_value(s1, "SDS编号").strip()
    if not sds_no:
        result.issues.append(ValidationIssue("导出页眉", "SDS编号", "未填写（16483 4.7 要求页眉含 SDS 编号）", sev))
    rev = (form_data.get("revisionDate") or "").strip()
    if not rev:
        result.issues.append(ValidationIssue("导出页眉", "修订日期", "未填写修订日期", sev))


def validate_msds_for_export(
    form_data: Dict[str, Any],
    ingredients: Optional[List[Dict[str, Any]]] = None,
    company_config: Optional[Dict[str, Any]] = None,
    assessment: Any = None,
    review_ack: Optional[Dict[str, Any]] = None,
) -> ValidationResult:
    """导出/交付前校验 MSDS 数据完整性。"""
    result = ValidationResult()
    form_data = form_data or {}
    company_config = company_config or {}

    s1 = _section_items(form_data, "section1")
    s2 = _section_items(form_data, "section2")
    s3 = _section_items(form_data, "section3")
    s9 = _section_items(form_data, "section9")
    s14 = _section_items(form_data, "section14")

    product_name = (form_data.get("productName") or _field_value(s1, "产品名称") or "").strip()
    if not product_name:
        result.issues.append(ValidationIssue("第1节", "产品名称", "未填写", "error"))

    company = _field_value(s1, "公司").strip()
    if not company:
        result.issues.append(ValidationIssue("第1节", "公司", "未填写供应商/公司名称", "error"))

    emergency = _field_value(s1, "应急咨询电话")
    if not emergency:
        result.issues.append(ValidationIssue("第1节", "应急咨询电话", "未填写", "warn"))

    ghs_class = _field_value(s2, "GHS危险性类别") or _field_value(s2, "危险性类别")
    h_stmt = _field_value(s2, "H语句") or _field_value(s2, "危险性说明")
    signal = _field_value(s2, "信号词").strip()
    if not ghs_class and not h_stmt:
        result.issues.append(ValidationIssue("第2节", "GHS/H语句", "至少需填写 GHS 分类或 H 语句", "error"))
    if not signal:
        result.issues.append(ValidationIssue("第2节", "信号词", "未填写", "warn"))

    ing_list = ingredients if ingredients is not None else form_data.get("ingredients") or []
    hazardous_ings = [
        ing for ing in ing_list
        if (ing.get("hazard_status") or "") == "危险化学品"
    ]
    if hazardous_ings:
        for ing in hazardous_ings:
            cas = (ing.get("cas_number") or ing.get("cas") or "").strip()
            name = (ing.get("chinese_name") or ing.get("name_cn") or "").strip()
            conc = (ing.get("concentration") or ing.get("mass_percent") or "").strip()
            if not cas:
                result.issues.append(ValidationIssue("第3节", "CAS号", f"危险成分 {name or '?'} 缺少 CAS", "error"))
            if not name:
                result.issues.append(ValidationIssue("第3节", "名称", f"CAS {cas or '?'} 缺少中文名", "warn"))
            if not conc:
                result.issues.append(ValidationIssue("第3节", "浓度", f"{name or cas} 缺少浓度", "error"))

    if ing_list:
        total = sum(_safe_mass(ing.get("concentration") or ing.get("mass_percent")) for ing in ing_list)
        if total > 0 and (total < 95 or total > 105):
            result.issues.append(ValidationIssue(
                "成分表", "浓度总和", f"当前约 {total:.1f}%，建议 95–105%", "warn",
            ))

    appearance = _field_value(s9, "外观").strip()
    flash = _field_value(s9, "闪点").strip()
    ph = _field_value(s9, "pH值").strip()
    if not appearance and not flash and not ph:
        result.issues.append(ValidationIssue(
            "第9节", "理化特性", "至少填写外观、闪点或 pH 之一", "warn",
        ))

    s14_all_text = " ".join(str(x.get("value") or "") for x in s14 if isinstance(x, dict))
    if any(marker in s14_all_text for marker in ("待补充混合物试验数据", "待补充试验数据", "未发现危险货物分类依据，需人工确认")):
        result.issues.append(ValidationIssue(
            "第14节", "运输分类", "第14部分仍缺少明确的运输分类结果，请补充混合物试验数据并重新计算后再导出", "error",
        ))
    un_no = _field_value(s14, "联合国危险货物编号(UN号)").strip()
    if un_no and not re.match(r"^UN\s?\d{4}$", un_no, re.I) and "不适用" not in un_no and "待补充" not in un_no:
        result.issues.append(ValidationIssue("第14节", "UN编号", f"格式可能不正确: {un_no}", "warn"))

    try:
        from src.transport_regulations_mapper import validate_transport_fields
        for msg in validate_transport_fields(s14):
            result.issues.append(ValidationIssue("第14节", "运输查表", msg, "warn"))
    except ImportError:
        pass

    logo = (form_data.get("logo_path") or company_config.get("logo_path") or "").strip()
    if not logo:
        result.issues.append(ValidationIssue("导出", "Logo", "未设置公司 Logo", "warn"))

    _validate_gb16483_section_fields(form_data, result)
    _validate_gb16483_header(form_data, result)

    # 如果当前表单来自统一混合物评估，接入跨章节一致性与审核/签核门禁。
    if assessment is not None:
        try:
            from src.sds_consistency import build_consistency_report
            consistency = build_consistency_report(form_data, assessment, ingredients=ing_list)
            for item in consistency.issues:
                if item.severity == "error":
                    result.issues.append(ValidationIssue(item.section, item.field, item.message, "error"))
                elif item.severity == "warn":
                    result.issues.append(ValidationIssue(item.section, item.field, item.message, "warn"))
        except Exception:
            pass

    if assessment is not None:
        try:
            from src.assessment_review import (
                build_review_report, form_fingerprint, review_ack_matches,
            )
            report = build_review_report(assessment)
            if report.blocking:
                result.issues.append(ValidationIssue(
                    "审核", "阻塞项",
                    "存在阻塞项：" + "；".join(i.message for i in report.blocking[:5]),
                    "error",
                ))
            if report.warnings:
                ack_ok = review_ack_matches(report, review_ack)
                if (
                    ack_ok and isinstance(review_ack, dict)
                    and review_ack.get("form_fingerprint")
                    and review_ack.get("form_fingerprint") != form_fingerprint(form_data)
                ):
                    ack_ok = False
                if not ack_ok:
                    result.issues.append(ValidationIssue(
                        "审核", "签核",
                        "存在待确认的评估警告，请先完成审核签核："
                        + "；".join(i.message for i in report.warnings[:5]),
                        "error",
                    ))
        except Exception:
            pass

    return result
