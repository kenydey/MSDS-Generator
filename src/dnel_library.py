# -*- coding: utf-8 -*-
"""本地 DNEL 吸入数据（DGUV DNEL list, November 2026, 用户提供）。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "dnel_dguv_2026.json"
EXTRA_PATH = BASE_DIR / "chemical_database" / "dnel_extra_2026.json"
ECHA_PATH = BASE_DIR / "chemical_database" / "dnel_echa_2026.json"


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


@lru_cache(maxsize=1)
def _load_echa() -> Dict[str, Any]:
    if not ECHA_PATH.exists():
        return {}
    try:
        data = json.loads(ECHA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def _load_extra() -> Dict[str, Any]:
    if not EXTRA_PATH.exists():
        return {}
    try:
        data = json.loads(EXTRA_PATH.read_text(encoding="utf-8"))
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
        row_cas = _norm(row.get("CAS"))
        row_name = _norm(row.get("Name"))
        match = (cas_n and row_cas and cas_n == row_cas) or (
            not cas_n and name_n and row_name and (name_n == row_name or name_n in row_name or row_name in name_n)
        )
        if not match:
            continue
        for key, label in (
            ("DNEL inhalation local", "吸入-局部"),
            ("DNEL inhalation systemic", "吸入-系统"),
        ):
            value = str(row.get(key) or "").strip()
            if not value:
                continue
            out.append({
                "组分名称": str(row.get("Name") or name),
                "CAS No.": str(row.get("CAS") or cas),
                "数据类型": "DNEL",
                "终点": label,
                "数值": value,
                "单位": "mg/m³",
                "来源": "DGUV DNEL list (2026-11)",
            })
    # 可选补充：经口 / 经皮 DNEL（ECHA 等来源可写入 dnel_extra_2026.json）。
    for row in _load_extra().get("rows") or []:
        if not isinstance(row, dict):
            continue
        row_cas = _norm(row.get("CAS") or row.get("cas"))
        row_name = _norm(row.get("Name") or row.get("name"))
        match = (cas_n and row_cas and cas_n == row_cas) or (
            len(name_n) >= 3 and row_name and (name_n == row_name or name_n in row_name or row_name in name_n)
        )
        if not match:
            continue
        for key, label in (("DNEL oral", "经口"), ("DNEL dermal", "经皮")):
            value = str(row.get(key) or "").strip()
            if not value:
                continue
            out.append({
                "组分名称": str(row.get("Name") or row.get("name") or name),
                "CAS No.": str(row.get("CAS") or row.get("cas") or cas),
                "数据类型": "DNEL",
                "终点": label,
                "数值": value,
                "单位": str(row.get("unit") or "mg/kg bw/day"),
                "来源": str(row.get("source") or "补充 DNEL"),
            })
    # ECHA 注册卷宗：经口/经皮/吸入 DNEL（含工人/一般人群、长期/急性、局部/系统）。
    for row in _load_echa().get("rows") or []:
        if not isinstance(row, dict):
            continue
        row_cas = _norm(row.get("CAS") or row.get("cas"))
        row_name = _norm(row.get("Name") or row.get("name"))
        match = (cas_n and row_cas and cas_n == row_cas) or (
            len(name_n) >= 3 and row_name and (name_n == row_name or name_n in row_name or row_name in name_n)
        )
        if not match:
            continue
        route = str(row.get("route") or "").strip().lower()
        route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}.get(route, route or "未知途径")
        effect = str(row.get("effect") or "").strip().lower()
        effect_label = {"local": "局部", "systemic": "系统"}.get(effect, effect or "")
        endpoint = f"{route_label}-{effect_label}".strip("-")
        population = str(row.get("population") or "").strip()
        duration = str(row.get("duration") or "").strip()
        value = str(row.get("value") or "").strip()
        if not value:
            continue
        out.append({
            "组分名称": str(row.get("Name") or row.get("name") or name),
            "CAS No.": str(row.get("CAS") or row.get("cas") or cas),
            "数据类型": "DNEL",
            "终点": endpoint,
            "数值": value,
            "单位": str(row.get("unit") or "mg/kg bw/day"),
            "来源": "ECHA CHEM REACH registration dossier",
            "备注": "；".join(x for x in (population, duration, str(row.get("registration_number") or "")) if x),
        })
    return out


def dataset_summary() -> Dict[str, Any]:
    data = _load()
    return {
        "rows": len(data.get("rows") or []),
        "source": str(data.get("source") or ""),
        "version": str(data.get("version") or ""),
    }


__all__ = ["rows_for_component", "dataset_summary"]
