# -*- coding: utf-8 -*-
"""全字段编辑/保存/导出审计日志（JSONL）。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_SENSITIVE_KEYS = {"password", "api_key", "secret", "token", "CAS_COMMON_CHEMISTRY_API_KEY", "EPA_CTX_API_KEY"}


def _audit_path(base: Optional[Path] = None) -> Path:
    root = base or Path(__file__).resolve().parent.parent / "chemical_database"
    return root / "audit_log.jsonl"


def _is_sensitive(field: str) -> bool:
    fl = field.lower()
    return any(s in fl for s in _SENSITIVE_KEYS)


def diff_form_data(old: Dict[str, Any], new: Dict[str, Any], prefix: str = "") -> List[Dict[str, str]]:
    """浅层 diff form_data 顶层与 sections 字段。"""
    changes: List[Dict[str, str]] = []
    all_keys = set(old.keys()) | set(new.keys())
    for key in all_keys:
        if _is_sensitive(key):
            continue
        ov, nv = old.get(key), new.get(key)
        if key == "sections" and isinstance(ov, dict) and isinstance(nv, dict):
            for sk in set(ov.keys()) | set(nv.keys()):
                oitems, nitems = ov.get(sk), nv.get(sk)
                if oitems != nitems:
                    changes.append({
                        "field": f"{prefix}sections.{sk}",
                        "old": _truncate(str(oitems)),
                        "new": _truncate(str(nitems)),
                    })
        elif ov != nv:
            changes.append({
                "field": f"{prefix}{key}",
                "old": _truncate(str(ov)),
                "new": _truncate(str(nv)),
            })
    return changes


def _truncate(s: str, max_len: int = 500) -> str:
    s = s or ""
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


def append_audit(
    event_type: str,
    doc_type: str,
    doc_id: str,
    user: str,
    changes: Optional[List[Dict[str, str]]] = None,
    extra: Optional[Dict[str, Any]] = None,
    base: Optional[Path] = None,
) -> None:
    """追加审计记录。"""
    record = {
        "time": datetime.now().isoformat(),
        "event_type": event_type,
        "doc_type": doc_type,
        "doc_id": doc_id,
        "user": (user or "").strip() or "未知",
        "changes": changes or [],
        "extra": extra or {},
    }
    try:
        from src import remote_backend
        if remote_backend.is_remote_enabled():
            rows = remote_backend.load_document("audit_log.json", [])
            if not isinstance(rows, list):
                rows = []
            rows.append(record)
            remote_backend.save_document("audit_log.json", rows)
            return
    except Exception:
        pass
    path = _audit_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_audit_log(
    base: Optional[Path] = None,
    doc_type: Optional[str] = None,
    doc_id: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """读取审计日志（最新在前）。"""
    try:
        from src import remote_backend
        if remote_backend.is_remote_enabled():
            rows = remote_backend.load_document("audit_log.json", [])
            if not isinstance(rows, list):
                rows = []
            filtered = []
            for rec in rows:
                if not isinstance(rec, dict):
                    continue
                if doc_type and rec.get("doc_type") != doc_type:
                    continue
                if doc_id and rec.get("doc_id") != doc_id:
                    continue
                filtered.append(rec)
            filtered.reverse()
            return filtered[:limit]
    except Exception:
        pass
    path = _audit_path(base)
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    if doc_type and rec.get("doc_type") != doc_type:
                        continue
                    if doc_id and rec.get("doc_id") != doc_id:
                        continue
                    rows.append(rec)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    rows.reverse()
    return rows[:limit]
