# -*- coding: utf-8 -*-
"""运输结果和 golden 回归的稳定审计记录。"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional


def _fingerprint(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def transport_audit_record(info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    info = info or {}
    record = {
        "mode": str(info.get("运输方式代码") or ""),
        "label": str(info.get("运输方式") or ""),
        "status": str(info.get("状态") or ""),
        "un": str(info.get("UN编号") or ""),
        "psn": str(info.get("运输名称") or ""),
        "class": str(info.get("运输危险类别") or ""),
        "pg": str(info.get("包装类别") or ""),
        "rule_version": str(info.get("规则版本") or ""),
        "mode_rule_version": str(info.get("运输方式规则版本") or ""),
        "mode_rule_status": str(info.get("运输方式规则状态") or ""),
        "rule_completeness": str(info.get("规则完整性") or ""),
        "assumption_count": len(info.get("假设") or []),
    }
    return {**record, "fingerprint": _fingerprint(record)}


def multimodal_audit_record(comparison: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    comparison = comparison or {}
    record = {
        "fingerprint": str(comparison.get("fingerprint") or ""),
        "modes": [m.get("mode") for m in (comparison.get("modes") or [])],
        "conflict_count": len(comparison.get("conflicts") or []),
        "conflict_fields": [c.get("field") for c in (comparison.get("conflicts") or [])],
    }
    return {**record, "record_fingerprint": _fingerprint(record)}


__all__ = ["transport_audit_record", "multimodal_audit_record"]
