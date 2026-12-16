# -*- coding: utf-8 -*-
"""本地公开 OEL 交叉数据集（OSHA/NIOSH/ACGIH/EH40/EU）。

数据文件：chemical_database/oel_crosswalk_2026.json。
来源：SmartQHSE, Occupancy Exposure Limits Crosswalk 2026,
DOI 10.5281/zenodo.20446747, CC BY 4.0。
仅作为补充来源；使用前应按现行标准/法规核对。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "oel_crosswalk_2026.json"


def _norm(s: Any) -> str:
    return re.sub(r"[\s\-_/]+", "", str(s or "").strip().upper())


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def source_info() -> Dict[str, str]:
    data = _load()
    return {
        "source": str(data.get("source") or ""),
        "doi": str(data.get("dataset_doi") or ""),
        "license": str(data.get("license") or ""),
        "version": str(data.get("version") or ""),
        "note": str(data.get("note") or ""),
    }


def rows_for_component(cas: str = "", name: str = "") -> List[Dict[str, str]]:
    cas_n = _norm(cas)
    name_n = _norm(name)
    out: List[Dict[str, str]] = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        row_cas = _norm(row.get("CAS No."))
        row_name = _norm(row.get("组分名称"))
        if cas_n and row_cas and row_cas == cas_n:
            out.append(dict(row))
        elif not cas_n and name_n and row_name and (name_n == row_name or name_n in row_name or row_name in name_n):
            out.append(dict(row))
    return out


def dataset_summary() -> Dict[str, Any]:
    rows = _load().get("rows") or []
    by_source: Dict[str, int] = {}
    for r in rows:
        if isinstance(r, dict):
            src = str(r.get("标准来源") or "未知")
            by_source[src] = by_source.get(src, 0) + 1
    return {"rows": len(rows), "by_source": by_source, **source_info()}


__all__ = ["rows_for_component", "source_info", "dataset_summary"]
