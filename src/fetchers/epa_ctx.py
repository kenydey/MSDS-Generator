# -*- coding: utf-8 -*-
"""
EPA ctx-python 适配器（Layer 2 毒理/生态）：CAS → DTXSID → ToxValDB 毒理/生态数据，
映射到 merged 与 ToxRecord / EcoTestRecord，仅补全缺失字段。
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional

# 进程内内存缓存：fetch_epa_hazard_by_cas 结果，key=cas，value=结果副本，最多 512 条
_EPA_HAZARD_CACHE: Dict[str, Dict[str, Any]] = {}
_EPA_CACHE_MAX = 512

try:
    from src.api_keys import get_ctx_api_key
except ImportError:
    get_ctx_api_key = lambda: None

_CTX_AVAILABLE = False
_Chemical = _Hazard = None
try:
    import ctxpy as _ctxpy
    _Chemical = getattr(_ctxpy, "Chemical", None)
    _Hazard = getattr(_ctxpy, "Hazard", None)
    _CTX_AVAILABLE = bool(_Chemical and _Hazard)
except ImportError:
    pass


def _looks_like_cas(s: str) -> bool:
    return bool(s and re.match(r"^\d{2,7}-\d{2}-\d$", (s or "").strip()))


def _cas_to_dtxsid(cas: str, api_key: Optional[str] = None) -> Optional[str]:
    """CAS → DTXSID，使用 ctx Chemical.search(by='equals', query=cas)。"""
    if not _CTX_AVAILABLE or not _Chemical or not (cas or "").strip():
        return None
    cas = cas.strip()
    if not _looks_like_cas(cas):
        return None
    try:
        chem = _Chemical(x_api_key=api_key) if api_key else _Chemical()
        result = chem.search(by="equals", query=cas)
        if isinstance(result, list) and result and isinstance(result[0], dict):
            d = result[0]
            return d.get("dtxsid") or d.get("DTXSID")
        return None
    except Exception:
        return None


def fetch_epa_hazard_by_cas(cas: str, api_key: Optional[str] = None) -> Dict[str, Any]:
    """
    根据 CAS 拉取 EPA ToxValDB 毒理/生态数据，映射到 merged 兼容结构。
    返回字段示例：ld50_oral, ld50_dermal, lc50_inhalation, detailed_oral, detailed_dermal,
    detailed_inhalation, fish, daphnia, algae, source: "epa_ctx"；仅补全 merged 中尚为空的项。
    """
    cas_norm = (cas or "").strip()
    if cas_norm and cas_norm in _EPA_HAZARD_CACHE:
        return copy.deepcopy(_EPA_HAZARD_CACHE[cas_norm])
    out: Dict[str, Any] = {
        "ld50_oral": None,
        "ld50_dermal": None,
        "lc50_inhalation": None,
        "detailed_oral": [],
        "detailed_dermal": [],
        "detailed_inhalation": [],
        "fish": [],
        "daphnia": [],
        "algae": [],
        "source": "epa_ctx",
        "_error": None,
    }
    key = get_ctx_api_key() if get_ctx_api_key else None
    if not key:
        key = api_key
    if not key or not _CTX_AVAILABLE or not _Chemical or not _Hazard:
        out["_error"] = "ctx 未配置或不可用"
        return out
    dtxsid = _cas_to_dtxsid(cas_norm or cas, key)
    if not dtxsid:
        out["_error"] = "未解析到 DTXSID"
        return out
    try:
        haz = _Hazard(x_api_key=key)
        # ToxValDB 全部：human + eco 等
        df = haz.search_toxvaldb(by="all", dtxsid=dtxsid)
        if df is None or (hasattr(df, "empty") and df.empty):
            return out
        # 常见列名：endpoint, value, unit, species, duration, studyType, humanEcoNt 等
        rows = df.to_dict("records") if hasattr(df, "to_dict") else []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            human_eco = str(row.get("humanEcoNt") or row.get("humanecoNt") or "").strip().lower()
            endpoint = str(row.get("endpoint") or row.get("Endpoint") or "").strip().upper()
            val = row.get("value") or row.get("Value") or row.get("toxVal") or row.get("tox_value")
            unit = str(row.get("unit") or row.get("Unit") or "mg/kg").strip()
            species = str(row.get("species") or row.get("Species") or "大鼠").strip()
            duration = str(row.get("duration") or row.get("Duration") or "").strip()
            rec = {"value": str(val).strip() if val is not None else "", "unit": unit, "species": species, "duration": duration}
            if human_eco == "human" or endpoint:
                if "LD50" in endpoint and "ORAL" in (str(row.get("route") or "")).upper():
                    out["detailed_oral"].append(rec)
                    if not out["ld50_oral"] and rec.get("value"):
                        out["ld50_oral"] = f"{rec['value']} {rec['unit']}"
                elif "LD50" in endpoint and (("DERMAL" in (str(row.get("route") or "")).upper() or "SKIN" in endpoint)):
                    out["detailed_dermal"].append(rec)
                    if not out["ld50_dermal"] and rec.get("value"):
                        out["ld50_dermal"] = f"{rec['value']} {rec['unit']}"
                elif "LC50" in endpoint or "INHAL" in (str(row.get("route") or "")).upper():
                    out["detailed_inhalation"].append(rec)
                    if not out["lc50_inhalation"] and rec.get("value"):
                        out["lc50_inhalation"] = f"{rec['value']} {rec['unit']}"
            if human_eco == "eco":
                eco_rec = {
                    "endpoint": endpoint or "LC50",
                    "value": str(val).strip() if val is not None else "",
                    "unit": unit if unit else "mg/L",
                    "duration": duration,
                    "species": species,
                }
                if "FISH" in species.upper() or "FISH" in (str(row.get("species") or "")).upper():
                    out["fish"].append(eco_rec)
                elif "DAPHNIA" in species.upper() or "DAPHNIA" in (str(row.get("species") or "")).upper():
                    out["daphnia"].append(eco_rec)
                elif "ALGA" in species.upper() or "ALGAE" in species.upper():
                    out["algae"].append(eco_rec)
        if cas_norm and not out.get("_error"):
            if len(_EPA_HAZARD_CACHE) >= _EPA_CACHE_MAX:
                _EPA_HAZARD_CACHE.pop(next(iter(_EPA_HAZARD_CACHE)))
            _EPA_HAZARD_CACHE[cas_norm] = copy.deepcopy(out)
        return out
    except Exception as e:
        out["_error"] = str(e)
        return out


def merge_epa_into_merged(merged: Dict[str, Any], epa: Dict[str, Any]) -> None:
    """将 EPA 返回的字段仅补全 merged 中尚为空的项（不覆盖已有）。"""
    if not epa or epa.get("_error"):
        return
    for key in ("ld50_oral", "ld50_dermal", "lc50_inhalation"):
        if epa.get(key) and merged.get(key) is None:
            merged[key] = epa[key]
    for key in ("detailed_oral", "detailed_dermal", "detailed_inhalation"):
        if epa.get(key) and not merged.get(key):
            merged[key] = list(epa[key])
    for key in ("fish", "daphnia", "algae"):
        if epa.get(key) and not merged.get(key):
            merged[key] = list(epa[key])
