# -*- coding: utf-8 -*-
"""供应商 MSDS 导入校对模板：关键词覆盖与校正规则持久化。"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.tds_database import normalize_product_name


def _profiles_dir(base: Optional[Path] = None) -> Path:
    root = base or Path(__file__).resolve().parent.parent / "chemical_database"
    d = root / "vendor_import_profiles"
    d.mkdir(parents=True, exist_ok=True)
    return d


def normalize_supplier_key(name: str) -> str:
    """归一化供应商名称作为 profile 文件名 key。"""
    text = normalize_product_name(name)
    if not text:
        return "unknown"
    safe = re.sub(r'[<>:"/\\|?*\s]', "_", text)
    return safe[:80] or "unknown"


def _default_profile(supplier_name: str) -> Dict[str, Any]:
    return {
        "supplier_name": supplier_name,
        "normalized_key": normalize_supplier_key(supplier_name),
        "keyword_overrides": [],
        "section_header_patterns": {},
        "field_corrections": [],
        "confidence_boosts": {},
        "last_used": "",
        "stats": {"imports": 0, "corrections": 0},
    }


def profile_path(supplier_name: str, base: Optional[Path] = None) -> Path:
    return _profiles_dir(base) / f"{normalize_supplier_key(supplier_name)}.json"


def load_profile(supplier_name: str, base: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    if not (supplier_name or "").strip():
        return None
    path = profile_path(supplier_name, base)
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_profile(profile: Dict[str, Any], base: Optional[Path] = None) -> Path:
    name = (profile.get("supplier_name") or "").strip() or "unknown"
    profile = deepcopy(profile)
    profile["normalized_key"] = normalize_supplier_key(name)
    profile["last_used"] = datetime.now().isoformat()
    path = profile_path(name, base)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    return path


def merge_keyword_map(base_map: List[dict], profile: Optional[Dict[str, Any]]) -> List[dict]:
    """将供应商 keyword_overrides 合并进基础 keyword_map（同 field 追加 keywords）。"""
    if not profile:
        return list(base_map)
    merged = deepcopy(base_map)
    field_index = {m.get("field"): m for m in merged if m.get("field")}
    for override in profile.get("keyword_overrides") or []:
        field = (override.get("field") or "").strip()
        kws = override.get("keywords") or []
        if not field or not kws:
            continue
        if field in field_index:
            existing = field_index[field].setdefault("keywords", [])
            for kw in kws:
                if kw not in existing:
                    existing.append(kw)
        else:
            entry = {"field": field, "keywords": list(kws)}
            merged.append(entry)
            field_index[field] = entry
    return merged


def detect_supplier_from_form_data(form_data: Dict[str, Any]) -> str:
    for key in ("公司", "供应商", "Manufacturer", "Supplier", "Company", "公司名称", "供应商名称"):
        val = (form_data.get(key) or "").strip()
        if val:
            return val
    return ""


def learn_from_corrections(
    profile: Dict[str, Any],
    corrections: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    从校对 diff 学习：corrections 每项含 section, field, original, final, source_text。
    """
    profile = deepcopy(profile)
    stats = profile.setdefault("stats", {"imports": 0, "corrections": 0})
    overrides = profile.setdefault("keyword_overrides", [])
    field_corrections = profile.setdefault("field_corrections", [])
    boosts = profile.setdefault("confidence_boosts", {})

    for c in corrections:
        field = (c.get("field") or "").strip()
        original = str(c.get("original") or "").strip()
        final = str(c.get("final") or "").strip()
        source = (c.get("source_text") or "").strip()
        if not field or original == final:
            continue
        stats["corrections"] = int(stats.get("corrections") or 0) + 1

        # 从 source 提取可能的新 keyword
        if source:
            for sep in ("：", ":"):
                if sep in source:
                    kw = source.split(sep, 1)[0].strip()
                    if kw and len(kw) <= 40:
                        _append_keyword_override(overrides, field, kw)
                    break

        # 记录校正模式
        entry = {
            "section": c.get("section"),
            "field": field,
            "source_pattern": source[:120] if source else "",
            "times_seen": 1,
        }
        _merge_field_correction(field_corrections, entry)

        # 用户确认过的字段小幅 boost
        boosts[field] = min(0.15, float(boosts.get(field) or 0) + 0.03)

    profile["keyword_overrides"] = overrides
    profile["field_corrections"] = field_corrections
    profile["confidence_boosts"] = boosts
    return profile


def _append_keyword_override(overrides: List[dict], field: str, keyword: str) -> None:
    for o in overrides:
        if o.get("field") == field:
            kws = o.setdefault("keywords", [])
            if keyword not in kws:
                kws.append(keyword)
            return
    overrides.append({"field": field, "keywords": [keyword]})


def _merge_field_correction(existing: List[dict], entry: Dict[str, Any]) -> None:
    for e in existing:
        if e.get("field") == entry.get("field") and e.get("source_pattern") == entry.get("source_pattern"):
            e["times_seen"] = int(e.get("times_seen") or 0) + 1
            return
    existing.append(entry)


def get_or_create_profile(supplier_name: str, base: Optional[Path] = None) -> Dict[str, Any]:
    prof = load_profile(supplier_name, base)
    if prof:
        stats = prof.setdefault("stats", {"imports": 0, "corrections": 0})
        stats["imports"] = int(stats.get("imports") or 0) + 1
        return prof
    return _default_profile(supplier_name)


def list_profiles(base: Optional[Path] = None) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for path in sorted(_profiles_dir(base).glob("*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                out.append(data)
        except Exception:
            continue
    return out
