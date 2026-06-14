# -*- coding: utf-8 -*-
"""MSDS 导入校对审计日志（append-only JSONL）。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def _audit_file(base: Optional[Path] = None) -> Path:
    root = base or Path(__file__).resolve().parent.parent / "chemical_database"
    root.mkdir(parents=True, exist_ok=True)
    return root / "import_audit_log.jsonl"


def append_audit_record(
    *,
    source_file: str = "",
    supplier: str = "",
    action: str = "apply",
    applied_fields: Optional[List[Dict[str, Any]]] = None,
    summary: Optional[str] = None,
    base: Optional[Path] = None,
) -> None:
    record = {
        "timestamp": datetime.now().isoformat(),
        "source_file": source_file,
        "supplier": supplier,
        "action": action,
        "applied_fields": applied_fields or [],
        "summary": summary or "",
    }
    path = _audit_file(base)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def field_audit_entry(
    field_name: str,
    *,
    old_value: Any = "",
    new_value: Any = "",
    confidence: float = 0.0,
    tier: str = "",
    user_action: str = "apply",
    section_num: int = 0,
) -> Dict[str, Any]:
    return {
        "section_num": section_num,
        "field_name": field_name,
        "old_value": str(old_value or ""),
        "new_value": str(new_value or ""),
        "confidence": confidence,
        "tier": tier,
        "user_action": user_action,
    }
