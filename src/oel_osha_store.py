# -*- coding: utf-8 -*-
"""读取 OSHA Annotated PEL Tables 的 SQLite 结果。"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "chemical_database" / "oel_osha_annotated.sqlite3"


def _norm(s: Any) -> str:
    return re.sub(r"[\s\-_/]+", "", str(s or "").strip().upper())


@lru_cache(maxsize=1)
def _meta() -> Dict[str, str]:
    if not DB_PATH.exists():
        return {}
    try:
        conn = sqlite3.connect(str(DB_PATH))
        rows = conn.execute("SELECT key,value FROM meta").fetchall()
        conn.close()
        return {str(k): str(v) for k, v in rows}
    except Exception:
        return {}


@lru_cache(maxsize=1)
def _load() -> List[Dict[str, str]]:
    if not DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT table_name,row_index,substance,cas,source,limit_type,limit_text,source_url "
            "FROM oel_limits"
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except Exception:
        return []


def clear_cache() -> None:
    _load.cache_clear()
    _meta.cache_clear()


def dataset_summary() -> Dict[str, Any]:
    rows = _load()
    by_source: Dict[str, int] = {}
    for row in rows:
        src = str(row.get("source") or "未知")
        by_source[src] = by_source.get(src, 0) + 1
    return {"rows": len(rows), "by_source": by_source, **_meta()}


def rows_for_component(cas: str = "", name: str = "") -> List[Dict[str, str]]:
    cas_n = _norm(cas)
    name_n = _norm(name)
    out: List[Dict[str, str]] = []
    for row in _load():
        rcas = _norm(row.get("cas"))
        rname = _norm(row.get("substance"))
        if cas_n and rcas and cas_n == rcas:
            match = True
        elif not cas_n and name_n and rname and (name_n == rname or name_n in rname or rname in name_n):
            match = True
        else:
            match = False
        if not match:
            continue
        out.append({
            "组分名称": str(row.get("substance") or name),
            "CAS No.": str(row.get("cas") or cas),
            "标准来源": str(row.get("source") or ""),
            "区域": "美国",
            "标准版本": "OSHA Annotated PELs",
            "类型": str(row.get("limit_type") or ""),
            "限值": str(row.get("limit_text") or ""),
            "临界效应": "",
            "备注": f"{row.get('table_name') or ''} 表；{row.get('source_url') or ''}",
        })
    return out


__all__ = ["rows_for_component", "dataset_summary", "clear_cache"]
