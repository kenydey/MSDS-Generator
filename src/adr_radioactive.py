# -*- coding: utf-8 -*-
"""ADR 2025 Class 7 通用 A1/A2 与运输指数基础规则。"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_radioactive.json"
NUCLIDE_PATH = BASE_DIR / "chemical_database" / "adr_2025_radionuclides.json"
PACKAGE_PATH = BASE_DIR / "chemical_database" / "adr_2025_class7_package.json"


@lru_cache(maxsize=1)
def _load_nuclides() -> Dict[str, Any]:
    if not NUCLIDE_PATH.exists():
        return {}
    try:
        data = json.loads(NUCLIDE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def package_data() -> Dict[str, Any]:
    if not PACKAGE_PATH.exists():
        return {}
    try:
        data = json.loads(PACKAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def package_paragraphs(section: str = "2.2.7.2.4") -> List[Dict[str, Any]]:
    rows = (package_data().get("sections") or {}).get(section) or []
    return [dict(r) for r in rows]


def lookup_radionuclide(name: str) -> List[Dict[str, Any]]:
    target = str(name or "").strip().lower()
    if not target:
        return []
    out = []
    for row in _load_nuclides().get("rows") or []:
        if not isinstance(row, dict):
            continue
        n = str(row.get("radionuclide") or "").lower()
        if target == n or n.startswith(target + " ") or target in n:
            out.append(dict(row))
    return out


def a1_a2(content: str) -> Dict[str, Any]:
    rows = _load().get("rows") or []
    for row in rows:
        if row.get("content") == content:
            return dict(row)
    return {}


def all_limits() -> List[Dict[str, Any]]:
    return [dict(r) for r in _load().get("rows") or []]


def transport_index(dose_rate_at_1m_mSv_h: Optional[float]) -> Optional[float]:
    """TI = 1 m 处最大剂量率 × 100，向上舍入到 0.1。"""
    if dose_rate_at_1m_mSv_h is None:
        return None
    raw = float(dose_rate_at_1m_mSv_h) * 100.0
    return math.ceil(raw * 10.0 - 1e-9) / 10.0


def package_category(surface_dose_mSv_h: Optional[float],
                     ti: Optional[float]) -> str:
    if surface_dose_mSv_h is None or ti is None:
        return ""
    if ti == 0 and surface_dose_mSv_h <= 0.005:
        return "I-WHITE"
    if ti <= 1 and surface_dose_mSv_h <= 0.5:
        return "II-YELLOW"
    if ti <= 10 and surface_dose_mSv_h <= 2:
        return "III-YELLOW"
    return ""


def fissile_exempt(natural_or_depleted_unirradiated: bool = False,
                   total_fissile_g: Optional[float] = None) -> bool:
    """2.2.7.2.2.1 中部分易裂变排除条件。"""
    if natural_or_depleted_unirradiated:
        return True
    if total_fissile_g is not None and total_fissile_g < 0.25:
        return True
    return False


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Class 7 通用 A1/A2",
        f"通用内容类别：{len(all_limits())}",
        "TI = 1m 剂量率(mSv/h) × 100，向上取 0.1",
    ])


__all__ = [
    "a1_a2", "all_limits", "lookup_radionuclide", "package_data", "package_paragraphs",
    "transport_index", "package_category",
    "fissile_exempt", "summary_text",
]
