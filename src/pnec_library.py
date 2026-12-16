# -*- coding: utf-8 -*-
"""本地 PNEC 数据（NORMAN Lowest PNECs）。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "pnec_norman_2026.json"

FIELDS = [
    ("freshwater_ug_l", "淡水", "µg/L"),
    ("marine_ug_l", "海水", "µg/L"),
    ("sediment_ug_kg_dw", "沉积物", "µg/kg dw"),
    ("biota_fish_ug_kg_ww", "鱼类", "µg/kg ww"),
    ("marine_biota_fish_ug_kg_ww", "海洋鱼类", "µg/kg ww"),
    ("biota_mollusc_ug_kg_ww", "软体动物", "µg/kg ww"),
    ("marine_biota_mollusc_ug_kg_ww", "海洋软体动物", "µg/kg ww"),
]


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


def rows_for_component(cas: str = "", name: str = "") -> List[Dict[str, str]]:
    cas_n = _norm(cas)
    name_n = _norm(name)
    out: List[Dict[str, str]] = []
    for row in _load().get("rows") or []:
        if not isinstance(row, dict):
            continue
        rcas = _norm(row.get("cas"))
        rname = _norm(row.get("name"))
        cas_match = bool(cas_n and rcas and cas_n == rcas)
        cas_conflict = bool(cas_n and rcas and cas_n != rcas)
        name_match = bool(len(name_n) >= 3 and rname and (name_n == rname or name_n in rname or rname in name_n))
        if not (cas_match or (name_match and not cas_conflict)):
            continue
        for key, label, unit in FIELDS:
            value = str(row.get(key) or "").strip()
            if not value:
                continue
            out.append({
                "组分名称": str(row.get("name") or name),
                "CAS No.": str(row.get("cas") or cas),
                "数据类型": "PNEC",
                "终点": label,
                "数值": value,
                "单位": unit,
                "来源": "NORMAN Lowest PNEC (2026)",
            })
    return out


def dataset_summary() -> Dict[str, Any]:
    data = _load()
    return {"rows": len(data.get("rows") or []), "source": str(data.get("source") or ""), "url": str(data.get("url") or "")}


__all__ = ["rows_for_component", "dataset_summary"]
