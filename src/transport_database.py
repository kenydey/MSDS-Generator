# -*- coding: utf-8 -*-
"""GB 12268-2025 危险货物品名表查询。

完整表由 `scripts/extract_gb12268_ocr.py` 从标准 PDF 的表格页提取并整理为
`chemical_database/gb12268_2025.json`。运行时不依赖 PDF 或 OCR 环境。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
GB12268_PATH = BASE_DIR / "chemical_database" / "gb12268_2025.json"
GB6944_PATH = BASE_DIR / "chemical_database" / "gb6944_2025.json"


def normalize_un(value: Any) -> str:
    s = str(value or "").upper().replace("UN", "").replace(" ", "").strip()
    s = s.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))
    if re.fullmatch(r"\d{1,4}", s):
        return s.zfill(4)
    return ""


@lru_cache(maxsize=1)
def _load_rows() -> List[Dict[str, Any]]:
    if not GB12268_PATH.exists():
        return []
    try:
        data = json.loads(GB12268_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = data.get("rows") if isinstance(data, dict) else None
    if isinstance(rows, list):
        out = []
        for r in rows:
            if isinstance(r, dict):
                rec = dict(r)
                un = normalize_un(rec.get("un"))
                if un:
                    rec["un"] = un
                    out.append(rec)
        if out:
            return out
    entries = data.get("entries") if isinstance(data, dict) else None
    if isinstance(entries, dict):
        out = []
        for key, value in entries.items():
            if isinstance(value, dict):
                rec = dict(value)
                rec["un"] = normalize_un(rec.get("un") or key)
                if rec["un"]:
                    out.append(rec)
        return out
    return []


@lru_cache(maxsize=1)
def _load_entries() -> Dict[str, List[Dict[str, Any]]]:
    by_un: Dict[str, List[Dict[str, Any]]] = {}
    for rec in _load_rows():
        by_un.setdefault(rec["un"], []).append(rec)
    return by_un


def get_entries(un_number: Any) -> List[Dict[str, Any]]:
    return list(_load_entries().get(normalize_un(un_number), []))


def get_entry(
    un_number: Any,
    pg: Optional[str] = None,
    name: str = "",
    state: str = "",
) -> Optional[Dict[str, Any]]:
    rec, _, _ = select_entry(un_number, pg=pg, name=name, state=state)
    return dict(rec) if rec is not None else None


def select_entry(
    un_number: Any,
    pg: Optional[str] = None,
    name: str = "",
    state: str = "",
) -> tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], bool]:
    """在同一 UN 的多个条目中选择，并返回是否仍存在歧义。

    只按 PG 选择不足以处理 UN 2031（浓度）和 UN 2215（熔融/固体）等
    同一 PG 下名称/状态不同的条目。无法唯一确定时返回 None + ambiguous=True，
    调用方必须保留候选并标记为暂定。
    """
    rows = _load_entries().get(normalize_un(un_number), [])
    if not rows:
        return None, [], False
    candidates = list(rows)
    pg_norm = str(pg or "").strip().upper()
    if pg_norm:
        narrowed = [r for r in candidates if str(r.get("pg") or "").strip().upper() == pg_norm]
        if narrowed:
            candidates = narrowed
    if len(candidates) == 1:
        return dict(candidates[0]), candidates, False

    name_norm = _norm_name(name)
    state_l = str(state or "").strip().lower()
    scores: List[tuple[int, Dict[str, Any]]] = []
    for rec in candidates:
        cn = _norm_name(rec.get("name_cn"))
        en = _norm_name(rec.get("name_en"))
        score = 0
        if name_norm and (name_norm == cn or name_norm == en):
            score += 100
        elif name_norm and (name_norm in cn or cn in name_norm or name_norm in en or en in name_norm):
            score += 40
        if state_l:
            text = f"{cn} {en}"
            if state_l in ("liquid", "液体") and any(k in text for k in ("熔融", "MOLTEN", "液体", "LIQUID")):
                score += 20
            if state_l in ("solid", "固体") and "熔融" not in text and "MOLTEN" not in text:
                score += 20
        scores.append((score, rec))
    if name_norm or state_l:
        best = max(x[0] for x in scores)
        top = [r for sc, r in scores if sc == best]
        if best > 0 and len(top) == 1:
            return dict(top[0]), candidates, False
        if best <= 0:
            return None, candidates, True
        return None, top, True
    # 无名称/状态可区分时不能静默取首条。
    return None, candidates, True


@lru_cache(maxsize=1)
def _by_class_index() -> Dict[str, List[Dict[str, Any]]]:
    by_class: Dict[str, List[Dict[str, Any]]] = {}
    for rec in _load_rows():
        cls = str(rec.get("class") or "").strip()
        if cls:
            by_class.setdefault(cls, []).append(rec)
            # 兼容 Class 1 的“1.1”等写法。
            root = cls.split(".")[0]
            if root != cls:
                by_class.setdefault(root, []).append(rec)
    return by_class


def get_entries_by_class(class_code: Any, limit: int = 50) -> List[Dict[str, Any]]:
    cls = str(class_code or "").strip()
    rows = _by_class_index().get(cls, [])
    if not rows and cls:
        rows = [
            rec for rec in _load_rows()
            if str(rec.get("class") or "").strip() == cls
            or str(rec.get("class") or "").strip().startswith(cls)
        ]
    return [dict(r) for r in rows[:max(0, limit)]]


def _norm_name(s: Any) -> str:
    return re.sub(r"[\s，,。．.；;、()（）/\\\-]+", "", str(s or "").upper())


@lru_cache(maxsize=1)
def _name_index() -> Dict[str, str]:
    index: Dict[str, str] = {}

    def add(name: Any, un: str) -> None:
        n = _norm_name(name)
        if n and n not in index:
            index[n] = un

    for un, rows in _load_entries().items():
        for e in rows:
            for key in ("name_cn", "name_en"):
                raw = str(e.get(key) or "")
                add(raw, un)
                # 正式运输名称常见形式：“乙醇(酒精)或乙醇溶液(酒精溶液)”
                # 和 “ETHANOL (ETHYL ALCOHOL) or ETHANOL SOLUTION ...”。
                parts = re.split(r"\s+or\s+|或", raw)
                for part in parts:
                    add(part, un)
                    base = re.sub(r"\([^)]*\)|（[^）]*）", "", part)
                    add(base, un)
                    for inside in re.findall(r"\(([^)]*)\)|（([^）]*)）", part):
                        for token in re.split(r"[,，;；/]+", " ".join(x for x in inside if x)):
                            add(token, un)
    return index


def find_entry_by_name(name: str, pg: Optional[str] = None, state: str = "") -> Optional[Dict[str, Any]]:
    un = _name_index().get(_norm_name(name))
    if not un:
        return None
    rec, _, _ = select_entry(un, pg=pg, name=name, state=state)
    return dict(rec) if rec is not None else None


@lru_cache(maxsize=1)
def load_gb6944() -> Dict[str, Any]:
    if not GB6944_PATH.exists():
        return {}
    try:
        data = json.loads(GB6944_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def class_name(class_code: str) -> str:
    data = load_gb6944()
    classes = data.get("classes") if isinstance(data, dict) else []
    if not isinstance(classes, list):
        return ""
    for item in classes:
        if not isinstance(item, dict):
            continue
        if str(item.get("class") or "") == str(class_code):
            return str(item.get("name") or "")
    return ""


__all__ = [
    "normalize_un", "get_entry", "get_entries", "get_entries_by_class", "select_entry", "find_entry_by_name",
    "load_gb6944", "class_name",
]
