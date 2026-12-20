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


def _norm_name(s: Any) -> str:
    s = re.sub(r"[\-_/]+", " ", str(s or "").strip().lower())
    return re.sub(r"\s+", " ", s).strip()


def _name_matches(name_n: str, rname: str) -> bool:
    if not name_n or not rname or len(name_n) < 3:
        return False
    if name_n == rname or name_n in rname or rname in name_n:
        return True
    # 去掉 Z-2/Z-3 名称中的脚注/括号说明后再比较。
    base = re.sub(r"\([^)]*\)", " ", rname)
    base = re.sub(r"\s+", " ", base).strip()
    if base and (base == name_n or base in name_n or name_n in base):
        return True
    # 中英文并列传入时，只允许有辨识度的英文词回退；禁止 mixture/vapor/acid
    # 这类通用词导致同 CAS 的另一物质被误匹配。
    generic = {"mixture", "vapor", "vapour", "acid", "solution", "liquid", "solid", "gas",
               "powder", "dust", "aqueous", "technical", "pure", "commercial", "compound",
               "substance", "material", "chemical", "product", "grade", "form", "other"}
    for token in re.split(r"[^a-z0-9]+", name_n):
        if len(token) >= 5 and token not in generic and token in rname:
            return True
    return False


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
    name_n = _norm_name(name)
    out: List[Dict[str, str]] = []
    for row in _load():
        rcas = _norm(row.get("cas"))
        rname = _norm_name(row.get("substance"))
        cas_match = bool(cas_n and rcas and cas_n == rcas)
        cas_conflict = bool(cas_n and rcas and cas_n != rcas)
        name_match = _name_matches(name_n, rname)
        # Z-2/Z-3 表没有 CAS 列；此时即使配方有 CAS，也必须按名称回退匹配。
        match = cas_match or (name_match and not cas_conflict)
        if not match:
            continue
        fetched = _meta().get("fetched_at", "")
        out.append({
            "组分名称": str(row.get("substance") or name),
            # 原始表 CAS 为空时不能把输入 CAS 冒充到该源行上。
            "CAS No.": str(row.get("cas") or ""),
            "标准来源": str(row.get("source") or ""),
            "区域": "美国",
            "标准版本": "OSHA Annotated PELs",
            "类型": str(row.get("limit_type") or ""),
            "限值": str(row.get("limit_text") or ""),
            "临界效应": "",
            "备注": str(row.get("table_name") or ""),
            # 抓取时间/URL 保留作数据审计，不进第 8 部分显示备注。
            "来源URL": str(row.get("source_url") or ""),
            "抓取时间": fetched,
        })
    return out


__all__ = ["rows_for_component", "dataset_summary", "clear_cache"]
