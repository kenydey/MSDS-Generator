# -*- coding: utf-8 -*-
"""MSDS 导入字段置信度评分（0–1 + 高/中/低 tier）。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.pdf_import_validator import ValidationResult, ValidationWarning
    from src.pdf_parse_result_editor import EditableField, EditableParseResult

ConfidenceTier = Literal["high", "medium", "low"]

HIGH_THRESHOLD = 0.85
MEDIUM_THRESHOLD = 0.60

CAS_PATTERN = re.compile(r"^\d{2,7}-\d{2}-\d$")
H_CODE_PATTERN = re.compile(r"\b(H\d{3}(?:\+\d{3})*)\b", re.IGNORECASE)
P_CODE_PATTERN = re.compile(r"\b(P\d{3}(?:\+\d{3})*)\b", re.IGNORECASE)
EMAIL_PATTERN = re.compile(r"^[\w.\-+]+@[\w.\-]+\.\w+$")


@dataclass
class FieldConfidence:
    score: float
    tier: ConfidenceTier
    reasons: List[str] = field(default_factory=list)


@dataclass
class ParseMeta:
    engine_used: str = ""
    used_ocr: bool = False
    regex_fallback: bool = False
    multiline_extract: bool = False
    profile_keyword_hit: bool = False
    matched_keyword: str = ""


def tier_from_score(score: float) -> ConfidenceTier:
    if score >= HIGH_THRESHOLD:
        return "high"
    if score >= MEDIUM_THRESHOLD:
        return "medium"
    return "low"


def _clamp(score: float) -> float:
    return max(0.0, min(1.0, score))


def _format_valid(field_name: str, value: Any) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    name = field_name or ""
    if "CAS" in name or "cas" in name.lower():
        return bool(CAS_PATTERN.match(text))
    if "H代码" in name or "Hazard" in name:
        return bool(H_CODE_PATTERN.search(text))
    if "P代码" in name or "Precaution" in name:
        return bool(P_CODE_PATTERN.search(text))
    if "Email" in name or "邮箱" in name or "email" in name.lower():
        return bool(EMAIL_PATTERN.match(text))
    return False


def _warning_penalty(warnings: List["ValidationWarning"], field_name: str) -> tuple[float, Optional[str]]:
    for w in warnings:
        if w.field_name != field_name:
            continue
        sev = (w.severity or "medium").lower()
        if sev == "high":
            return 0.25, f"validator_{w.warning_type}"
        if sev == "medium":
            return 0.15, f"validator_{w.warning_type}"
        return 0.10, f"validator_{w.warning_type}"
    return 0.0, None


def score_field(
    field_name: str,
    value: Any,
    *,
    source_text: str = "",
    section_num: int = 0,
    meta: Optional[ParseMeta] = None,
    validation_warnings: Optional[List["ValidationWarning"]] = None,
    confidence_boost: float = 0.0,
) -> FieldConfidence:
    """对单个字段计算置信度。"""
    meta = meta or ParseMeta()
    reasons: List[str] = []
    score = 0.35  # 基础分：有提取值

    val = str(value or "").strip()
    src = (source_text or "").strip()
    if not val:
        return FieldConfidence(0.0, "low", ["empty_value"])

    if meta.matched_keyword and src:
        score += 0.35
        reasons.append("keyword_match")
    elif src:
        score += 0.20
        reasons.append("has_source")

    if val and src and val in src:
        score += 0.20
        reasons.append("value_in_source")

    if _format_valid(field_name, val):
        score += 0.15
        reasons.append("format_valid")

    if meta.profile_keyword_hit:
        score += 0.10
        reasons.append("vendor_profile_keyword")

    if confidence_boost:
        score += confidence_boost
        reasons.append("vendor_confidence_boost")

    if meta.multiline_extract:
        score -= 0.10
        reasons.append("multiline_extract")

    if meta.used_ocr:
        score -= 0.15
        reasons.append("ocr_used")

    if meta.regex_fallback:
        score -= 0.20
        reasons.append("regex_fallback")

    if validation_warnings:
        penalty, reason = _warning_penalty(validation_warnings, field_name)
        if penalty:
            score -= penalty
            if reason:
                reasons.append(reason)

    if not src and not meta.matched_keyword:
        score -= 0.15
        reasons.append("no_source")

    final = _clamp(score)
    return FieldConfidence(final, tier_from_score(final), reasons)


def score_parse_result(
    editable: "EditableParseResult",
    validation: Optional["ValidationResult"] = None,
    *,
    parse_meta: Optional[Dict[str, Any]] = None,
    confidence_boosts: Optional[Dict[str, float]] = None,
) -> None:
    """就地更新 EditableParseResult 中各字段的 confidence / tier / reasons。"""
    parse_meta = parse_meta or {}
    boosts = confidence_boosts or {}
    warnings = list(validation.warnings) if validation else []

    base_meta = ParseMeta(
        engine_used=str(parse_meta.get("engine_used") or ""),
        used_ocr=bool(parse_meta.get("used_ocr")),
        regex_fallback=bool(parse_meta.get("regex_fallback")),
    )

    for section in editable.sections.values():
        for field_obj in section.fields.values():
            matched_kw = ""
            if field_obj.raw_text and "：" in field_obj.raw_text:
                matched_kw = field_obj.raw_text.split("：", 1)[0].strip()
            elif field_obj.raw_text and ":" in field_obj.raw_text:
                matched_kw = field_obj.raw_text.split(":", 1)[0].strip()

            multiline = "\n" in (field_obj.raw_text or "") and len(field_obj.raw_text or "") > 80
            fc = score_field(
                field_obj.name,
                field_obj.value,
                source_text=field_obj.raw_text,
                section_num=field_obj.section_num,
                meta=ParseMeta(
                    engine_used=base_meta.engine_used,
                    used_ocr=base_meta.used_ocr,
                    regex_fallback=base_meta.regex_fallback,
                    multiline_extract=multiline,
                    profile_keyword_hit=bool(parse_meta.get("profile_keyword_hits", {}).get(field_obj.name)),
                    matched_keyword=matched_kw,
                ),
                validation_warnings=warnings,
                confidence_boost=boosts.get(field_obj.name, 0.0),
            )
            field_obj.confidence = fc.score
            field_obj.confidence_tier = fc.tier
            field_obj.confidence_reasons = list(fc.reasons)


def tier_label(tier: ConfidenceTier) -> str:
    return {"high": "高", "medium": "中", "low": "低"}.get(tier, tier)
