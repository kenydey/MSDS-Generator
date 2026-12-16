# -*- coding: utf-8 -*-
"""审核中心的数据查询/版本比较辅助函数（无 Qt 依赖）。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _company(rec: Dict[str, Any]) -> str:
    return str(rec.get("公司名称") or rec.get("company_name") or rec.get("company") or "")


def _product(rec: Dict[str, Any]) -> str:
    return str(rec.get("产品名称") or rec.get("product_name") or rec.get("productName") or "")


def _version(rec: Dict[str, Any]) -> str:
    return str(rec.get("版本号") or rec.get("version") or "")


def _revision(rec: Dict[str, Any]) -> str:
    return str(rec.get("修订日期") or rec.get("revision_date") or rec.get("revisionDate") or "")


def record_key(rec: Dict[str, Any]) -> tuple:
    return (_company(rec), _product(rec), _version(rec), _revision(rec))


def sorted_records(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(rows or [], key=record_key, reverse=True)


def versions_for(rows: List[Dict[str, Any]], company: str, product: str) -> List[Dict[str, Any]]:
    company = str(company or "").strip()
    product = str(product or "").strip()
    out = [
        r for r in rows or []
        if _company(r).strip() == company and _product(r).strip() == product
    ]
    return sorted(out, key=record_key, reverse=True)


def approval_summary(rec: Dict[str, Any]) -> str:
    approval = rec.get("review_approval") or {}
    if not isinstance(approval, dict) or not approval:
        return "未签核"
    parts = []
    if approval.get("user"):
        parts.append(f"审核人 {approval['user']}")
    if approval.get("approved_at"):
        parts.append(f"时间 {approval['approved_at']}")
    if approval.get("note"):
        parts.append(f"备注 {approval['note']}")
    return "；".join(parts) or "已有签核记录"


def _snapshot(rec: Dict[str, Any]) -> Optional[Any]:
    from src.classification.models import MixtureAssessment
    snap = rec.get("assessment_snapshot") or {}
    return MixtureAssessment.from_dict(snap) if isinstance(snap, dict) and snap else None


def compare_records(old_rec: Dict[str, Any], new_rec: Dict[str, Any]) -> Dict[str, Any]:
    """返回两个数据库记录的字段、GHS、运输等差异。"""
    from src.audit_log import diff_form_data
    from src.msds_database import record_to_form_data

    old_fd = record_to_form_data(old_rec)
    new_fd = record_to_form_data(new_rec)
    changes = diff_form_data(old_fd, new_fd)

    old_a, new_a = _snapshot(old_rec), _snapshot(new_rec)
    labels: Dict[str, Any] = {}
    if old_a is not None and new_a is not None:
        labels = {
            "H代码": (sorted(old_a.label.h_codes), sorted(new_a.label.h_codes)),
            "P代码": (sorted(old_a.label.p_codes), sorted(new_a.label.p_codes)),
            "信号词": (old_a.label.signal_word, new_a.label.signal_word),
            "GHS分类": (sorted(old_a.label.classifications), sorted(new_a.label.classifications)),
            "运输": (
                {k: old_a.transport.get(k) for k in ("UN编号", "运输危险类别", "包装类别", "状态")},
                {k: new_a.transport.get(k) for k in ("UN编号", "运输危险类别", "包装类别", "状态")},
            ),
        }
    return {
        "old": old_rec,
        "new": new_rec,
        "form_changes": changes,
        "assessment_changes": {
            k: {"old": v[0], "new": v[1]} for k, v in labels.items() if v[0] != v[1]
        },
    }


__all__ = [
    "record_key", "sorted_records", "versions_for", "approval_summary",
    "compare_records",
]
