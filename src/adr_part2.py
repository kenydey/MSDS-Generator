# -*- coding: utf-8 -*-
"""ADR 2025 Part 2 分类文本/规则查询。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_part2.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def paragraph(paragraph_id: str) -> Optional[Dict[str, Any]]:
    for item in _load().get("paragraphs") or []:
        if str(item.get("id") or "") == str(paragraph_id):
            return dict(item)
    return None


def class_paragraphs(class_code: str) -> List[Dict[str, Any]]:
    prefix = (str(class_code or "") or "").strip()
    mapping = {
        "1": "2.2.1", "2": "2.2.2", "3": "2.2.3",
        "4.1": "2.2.41", "4.2": "2.2.42", "4.3": "2.2.43",
        "5.1": "2.2.51", "5.2": "2.2.52",
        "6.1": "2.2.61", "6.2": "2.2.62",
        "7": "2.2.7", "8": "2.2.8", "9": "2.2.9",
    }
    pid = mapping.get(prefix)
    if not pid:
        return []
    return [
        dict(p) for p in (_load().get("paragraphs") or [])
        if str(p.get("id") or "") == pid or str(p.get("id") or "").startswith(pid + ".")
    ]


def precedence_items() -> List[Dict[str, Any]]:
    return list((_load().get("precedence") or {}).get("items") or [])


def tables() -> List[Dict[str, Any]]:
    return list(_load().get("tables") or [])


def summary_text() -> str:
    data = _load()
    paragraphs = data.get("paragraphs") or []
    tables = data.get("tables") or []
    return "\n".join([
        "ADR 2025 Part 2 解析",
        f"页数：{len(data.get('pages') or [])}",
        f"段落：{len(paragraphs)}",
        f"表格：{len(tables)}",
        f"优先顺序条款：{len(precedence_items())} 项",
        f"Class 6.1 起点页：{(data.get('class_criteria') or {}).get('6.1', {}).get('start_page')}",
    ])


__all__ = [
    "paragraph", "class_paragraphs", "precedence_items", "tables", "summary_text",
]
