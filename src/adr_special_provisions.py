# -*- coding: utf-8 -*-
"""ADR 2025 Chapter 3.3 特殊规定查询与保守分类提示。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_special_provisions.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _token(value: Any) -> str:
    return str(value or "").strip().upper()


def lookup(number: str) -> Optional[Dict[str, Any]]:
    token = _token(number).replace(" ", "")
    if not token:
        return None
    data = _load()
    provisions = data.get("provisions") or {}
    target = token if token in provisions else (data.get("aliases") or {}).get(token)
    if not target or target not in provisions:
        return None
    item = dict(provisions[target])
    item["requested_id"] = token
    item["base_id"] = target
    return item


def for_row(row: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(row, dict):
        return []
    raw = row.get("special_provisions")
    if raw in (None, ""):
        raw = row.get("special_prov")
    if isinstance(raw, (list, tuple)):
        tokens = [str(x) for x in raw]
    else:
        tokens = str(raw or "").replace(",", " ").split()
    out: List[Dict[str, Any]] = []
    for token in tokens:
        item = lookup(token)
        if item:
            out.append(item)
    return out


def classify_text(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"\b(deleted|reserved)\b", low) or "已删除" in low or "保留" in low:
        return "deleted_or_reserved"
    if "not subject to the requirements of adr" in low or "not subject to adr" in low:
        return "not_subject"
    if "prohibited" in low:
        return "prohibited"
    if any(word in low for word in (" shall ", " shall be", " must ", " must be", "required to")):
        return "requirement"
    return "note"


def _conditional(text: str) -> bool:
    low = str(text or "").lower()
    markers = (" when ", " if ", " unless ", " except ", " provided ", " only ",
               " containing ", " containing", " more than ", " less than ", " at or ", " with ")
    return any(marker in f" {low} " for marker in markers) or "(" in low


def evaluate_special_provisions(value: Any) -> Dict[str, Any]:
    """解析 special_provisions 字符串/行；只输出保守提示，不替代逐条法规判断。"""
    if isinstance(value, dict):
        raw = value.get("special_provisions")
        if raw in (None, ""):
            raw = value.get("special_prov")
    else:
        raw = value
    tokens = [x for x in re.split(r"[\s,;]+", str(raw or "").upper()) if x]
    items: List[Dict[str, Any]] = []
    missing: List[str] = []
    for token in tokens:
        item = lookup(token)
        if not item:
            missing.append(token)
            continue
        kind = classify_text(str(item.get("text") or ""))
        conditional = _conditional(str(item.get("text") or ""))
        items.append({
            "id": token,
            "base_id": item.get("id"),
            "page": item.get("page"),
            "kind": kind,
            "conditional": conditional,
            "text": item.get("text") or "",
        })
    hard_prohibited = [x["id"] for x in items if x["kind"] == "prohibited" and not x["conditional"]]
    not_subject = [x["id"] for x in items if x["kind"] == "not_subject" and not x["conditional"]]
    conditional = [x["id"] for x in items if x["conditional"]]
    requirements = [x["id"] for x in items if x["kind"] == "requirement"]
    return {
        "ids": [x["id"] for x in items if x["base_id"] == x["id"]],
        "items": items,
        "missing": missing,
        "hard_prohibited": hard_prohibited,
        "not_subject": not_subject,
        "conditional": conditional,
        "requirements": requirements,
    }


def summary_text() -> str:
    data = _load()
    quality = data.get("quality") or {}
    return "\n".join([
        "ADR 2025 Chapter 3.3 特殊规定",
        f"已解析条款：{quality.get('parsed', 0)}",
        f"Table A 使用编号：{quality.get('used_ids', 0)}",
        f"无原文编号：{quality.get('missing_used', 0)}",
    ])


__all__ = ["lookup", "for_row", "classify_text", "evaluate_special_provisions", "summary_text"]
