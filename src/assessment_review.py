# -*- coding: utf-8 -*-
"""混合物评估结果的审核/签核辅助（不依赖 GUI）。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from src.classification.models import MixtureAssessment


@dataclass
class ReviewItem:
    severity: str  # blocking / warning / info
    code: str
    section: str
    message: str
    detail: str = ""


@dataclass
class ReviewReport:
    items: List[ReviewItem] = field(default_factory=list)
    fingerprint: str = ""

    @property
    def blocking(self) -> List[ReviewItem]:
        return [i for i in self.items if i.severity == "blocking"]

    @property
    def warnings(self) -> List[ReviewItem]:
        return [i for i in self.items if i.severity == "warning"]

    @property
    def info(self) -> List[ReviewItem]:
        return [i for i in self.items if i.severity == "info"]

    @property
    def review_required(self) -> bool:
        return bool(self.blocking or self.warnings)

    def summary_text(self) -> str:
        if not self.items:
            return "未发现需要人工确认的审核项。"
        labels = {"blocking": "阻止", "warning": "警告", "info": "提示"}
        lines = []
        for item in self.items:
            lines.append(
                f"[{labels.get(item.severity, item.severity)}] {item.section} "
                f"({item.code}): {item.message}"
            )
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fingerprint": self.fingerprint,
            "review_required": self.review_required,
            "blocking": [i.__dict__ for i in self.blocking],
            "warnings": [i.__dict__ for i in self.warnings],
            "info": [i.__dict__ for i in self.info],
        }


def assessment_fingerprint(assessment: MixtureAssessment) -> str:
    try:
        payload = assessment.to_dict()
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        raw = str(assessment)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_review_report(
    assessment: Optional[MixtureAssessment],
    transport_info: Optional[Dict[str, Any]] = None,
    oel_rows: Optional[List[Dict[str, Any]]] = None,
    mode_comparison: Optional[Dict[str, Any]] = None,
) -> ReviewReport:
    report = ReviewReport()
    if assessment is None:
        report.items.append(ReviewItem(
            "blocking", "no-assessment", "审核", "未生成统一混合物评估结果，不能自动确认分类/运输结论",
        ))
        return report
    report.fingerprint = assessment_fingerprint(assessment)

    def add(severity: str, code: str, section: str, message: str, detail: str = "") -> None:
        report.items.append(ReviewItem(severity, code, section, message, detail))

    if not assessment.input_valid:
        add("blocking", "invalid-input", "第1/2节", "成分浓度或输入数据无效，必须修正后重新评估")
    if assessment.concentration_sum and abs(assessment.concentration_sum - 100.0) > 0.5:
        add(
            "warning", "concentration-sum", "第3节",
            f"成分质量百分比合计为 {assessment.concentration_sum:.2f}%，不是 100%",
        )
    for warning in assessment.warnings or []:
        add("warning", "assessment-warning", "第2/11/12/14节", str(warning))
    for item in assessment.unresolved or []:
        add("warning", "unresolved", "第2/14节", str(item))
    for hazard in assessment.hazards or []:
        if str(hazard.confidence or "").lower() in ("estimated", "insufficient"):
            add(
                "warning", "estimated-hazard", "第2节",
                f"{hazard.hazard_class} 为暂定/估计结论（{hazard.confidence}），需核对试验数据",
            )
        for note in hazard.notes or []:
            add("warning", "hazard-note", "第2节", f"{hazard.hazard_class}: {note}")

    transport = transport_info if transport_info is not None else (assessment.transport or {})
    status = str((transport or {}).get("状态") or "")
    if status == "provisional":
        add("warning", "transport-provisional", "第14节", "运输结论为暂定，需按实测物性/运输方式人工确认")
    elif status == "not_determinable":
        add("warning", "transport-unknown", "第14节", "运输信息数据不足，无法判定")
    elif status == "requires_input":
        missing = "、".join(str(x) for x in ((transport or {}).get("缺失试验数据") or []))
        add("blocking", "transport-input-missing", "第14节",
            "缺少混合物试验数据，需补充后重新计算" + (f"：{missing}" if missing else ""))
    for assumption in (transport or {}).get("假设") or []:
        add("warning", "transport-assumption", "第14节", str(assumption))
    if "尚未完整收录" in str((transport or {}).get("规则完整性") or ""):
        add("info", "transport-coverage", "第14节", str((transport or {}).get("规则完整性")))
    if isinstance(mode_comparison, dict):
        conflicts = mode_comparison.get("conflicts") or []
        for c in conflicts:
            add("warning", "multimodal-conflict", "第14节", str(c.get("message") or "多模式不一致"))
        fp = str(mode_comparison.get("fingerprint") or "")
        add("info", "multimodal-compare", "第14节",
            f"多模式比较已生成（指纹 {fp[:16]}）；各模式结果独立，不互相替代")

    phys = assessment.physical_properties or {}
    if isinstance(phys, dict) and phys:
        if phys.get("source"):
            add("info", "physical-source", "第2节", f"混合物试验数据来源：{phys.get('source')}")
            if phys.get("report_id"):
                add("info", "physical-report", "第2节", f"混合物试验报告编号：{phys.get('report_id')}")
        else:
            add("warning", "physical-source-missing", "第2节", "已提供混合物试验数据但未填写来源/试验报告，需人工核对")
    if not assessment.hazards:
        add("warning", "no-hazard", "第2节", "当前数据未形成任何 GHS 危险性分类，请确认是否为真实无危害或数据缺失")
    if assessment.label.text_source and "GB" not in str(assessment.label.text_source):
        add("warning", "text-source", "第2节", f"H/P 文本来源不是 GB 文本：{assessment.label.text_source}")

    rows = oel_rows if oel_rows is not None else (assessment.oel_rows or [])
    missing_oel = [r for r in rows or [] if str(r.get("限值") or "").strip() == "无资料"]
    if missing_oel:
        add("info", "oel-missing", "第8节", f"{len(missing_oel)} 个组分未检索到 OEL，已标注“无资料”")

    # 去重（同一 warning 可能由多个路径重复产生）
    seen = set()
    unique: List[ReviewItem] = []
    for item in report.items:
        key = (item.severity, item.code, item.section, item.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    report.items = unique
    return report


def form_fingerprint(form_data: Dict[str, Any]) -> str:
    """表单快照指纹；用于发现签核后又被编辑的数据。"""
    try:
        raw = json.dumps(form_data or {}, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        raw = str(form_data)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def make_review_ack(
    report: ReviewReport,
    user: str = "",
    note: str = "",
    form_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """生成可核对 fingerprint 的签核记录。"""
    ack = {
        "fingerprint": report.fingerprint,
        "user": (user or "").strip(),
        "note": (note or "").strip(),
    }
    if form_data is not None:
        ack["form_fingerprint"] = form_fingerprint(form_data)
    return ack


def review_ack_matches(report: ReviewReport, ack: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(ack, dict):
        return False
    return bool(report.fingerprint) and str(ack.get("fingerprint") or "") == report.fingerprint


__all__ = [
    "ReviewItem", "ReviewReport", "build_review_report",
    "assessment_fingerprint", "form_fingerprint", "make_review_ack", "review_ack_matches",
]
