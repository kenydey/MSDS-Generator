# -*- coding: utf-8 -*-
"""文档审核工作流：draft / in_review / published / obsolete。"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Tuple

DocStatus = Literal["draft", "in_review", "published", "obsolete"]
WorkflowAction = Literal["submit_review", "approve", "reject", "obsolete", "reopen"]

_VALID_TRANSITIONS: Dict[DocStatus, Dict[WorkflowAction, DocStatus]] = {
    "draft": {"submit_review": "in_review"},
    "in_review": {"approve": "published", "reject": "draft"},
    "published": {"obsolete": "obsolete", "reopen": "draft"},
    "obsolete": {"reopen": "draft"},
}

_ACTION_LABELS = {
    "submit_review": "提交审核",
    "approve": "批准发布",
    "reject": "退回草稿",
    "obsolete": "标记废止",
    "reopen": "重新编辑",
}


def get_record_status(record: Dict[str, Any]) -> DocStatus:
    s = (record.get("status") or "draft").strip().lower()
    if s in ("draft", "in_review", "published", "obsolete"):
        return s  # type: ignore[return-value]
    return "draft"


def available_actions(status: DocStatus) -> List[WorkflowAction]:
    return list(_VALID_TRANSITIONS.get(status, {}).keys())


def transition(
    record: Dict[str, Any],
    action: WorkflowAction,
    user_name: str,
    comment: str = "",
) -> Tuple[Dict[str, Any], str]:
    """
    执行状态流转，返回 (更新后的 record, 中文动作描述)。
    失败时 raise ValueError。
    """
    rec = deepcopy(record)
    current = get_record_status(rec)
    next_status = _VALID_TRANSITIONS.get(current, {}).get(action)
    if not next_status:
        raise ValueError(f"当前状态「{current}」不允许操作「{_ACTION_LABELS.get(action, action)}」")
    rec["status"] = next_status
    log: List[Dict[str, Any]] = list(rec.get("workflow_log") or [])
    log.append({
        "time": datetime.now().isoformat(),
        "user": (user_name or "").strip() or "未知",
        "action": action,
        "from_status": current,
        "to_status": next_status,
        "comment": (comment or "").strip(),
    })
    rec["workflow_log"] = log
    return rec, _ACTION_LABELS.get(action, action)


def status_display(status: DocStatus) -> str:
    return {
        "draft": "草稿",
        "in_review": "审核中",
        "published": "已发布",
        "obsolete": "已废止",
    }.get(status, status)
