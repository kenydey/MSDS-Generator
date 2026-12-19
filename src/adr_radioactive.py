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


def limits_for_radionuclide(name: str, generic_category: str = "beta_gamma_only") -> Dict[str, Any]:
    """优先取具体核素 A1/A2；无匹配时回退通用表并明确 basis。"""
    target = str(name or "").strip().lower()
    rows = lookup_radionuclide(name)
    exact = [r for r in rows if str(r.get("radionuclide") or "").strip().lower() == target]
    hit = exact[0] if len(exact) == 1 else (rows[0] if len(rows) == 1 else None)
    if hit:
        return {"status": "matched", "basis": "具体核素表", "radionuclide": hit.get("radionuclide"),
                "a1_tbq": hit.get("a1_tbq"), "a2_tbq": hit.get("a2_tbq"),
                "exempt_concentration_bq_g": hit.get("exempt_concentration_bq_g")}
    generic = a1_a2(generic_category)
    if generic:
        return {"status": "generic", "basis": f"通用类别 {generic_category}", "radionuclide": "",
                "a1_tbq": generic.get("A1_TBq"), "a2_tbq": generic.get("A2_TBq"),
                "exempt_concentration_bq_g": generic.get("exempt_concentration_Bq_g")}
    return {"status": "not_found", "basis": "无具体核素或通用类别数据"}


def type_a_assessment(activity_tbq: Optional[float], limits: Dict[str, Any],
                      special_form: bool = False) -> Dict[str, Any]:
    """Type A 包件活动活度限值：特殊形式用 A1，其他形式用 A2。"""
    if activity_tbq is None:
        return {"status": "not_determinable", "basis": "缺少 activity_tbq"}
    limit = limits.get("a1_tbq") if special_form else limits.get("a2_tbq")
    if limit is None:
        return {"status": "not_determinable", "basis": "缺少 A1/A2"}
    ok = float(activity_tbq) <= float(limit)
    return {"status": "within_limit" if ok else "exceeds_limit",
            "basis": f"Type A {'特殊形式 A1' if special_form else '其他形式 A2'} limit={limit} TBq",
            "activity_tbq": float(activity_tbq), "limit_tbq": float(limit)}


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
    "a1_a2", "all_limits", "lookup_radionuclide", "limits_for_radionuclide",
    "type_a_assessment", "package_data", "package_paragraphs",
    "transport_index", "package_category", "fissile_exempt", "summary_text",
]
