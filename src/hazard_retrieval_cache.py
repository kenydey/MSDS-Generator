# -*- coding: utf-8 -*-
"""
危险化学品检索结果持久化缓存
key = CAS 或规范化名称，value = 合并后的检索结果 + 时间戳，TTL 可配置
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

_CACHE_DIR = Path(__file__).resolve().parent.parent / "chemical_database"
_CACHE_FILE = _CACHE_DIR / "retrieval_cache.json"
_DEFAULT_TTL_DAYS = 7
_LOCK = threading.Lock()

_CAS_PATTERN = re.compile(r"^\d{2,7}-\d{2}-\d$")


def _cache_key(identifier: str) -> str:
    """与 msds_auto_generator 一致的规范化 key"""
    s = (identifier or "").strip()
    if not s:
        return ""
    if _CAS_PATTERN.match(s):
        return s
    return s.lower()


def _load_all() -> Dict[str, Any]:
    if not _CACHE_FILE.exists():
        return {"version": 1, "entries": {}}
    try:
        with open(_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"version": 1, "entries": {}}


def _save_all(data: Dict[str, Any]) -> None:
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(_CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def is_expired(entry: Dict[str, Any], ttl_days: int = _DEFAULT_TTL_DAYS) -> bool:
    """检查缓存项是否过期"""
    ts = entry.get("ts")
    if not ts:
        return True
    try:
        if isinstance(ts, (int, float)):
            dt = datetime.fromtimestamp(ts)
        else:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return datetime.now() - dt > timedelta(days=ttl_days)
    except Exception:
        return True


def get(identifier: str, ttl_days: int = _DEFAULT_TTL_DAYS) -> Optional[Dict[str, Any]]:
    """
    从持久化缓存读取检索结果；未命中或过期返回 None。
    """
    key = _cache_key(identifier)
    if not key:
        return None
    with _LOCK:
        data = _load_all()
        entries = data.get("entries") or {}
        entry = entries.get(key)
        if not entry or not isinstance(entry, dict):
            return None
        if is_expired(entry, ttl_days):
            del entries[key]
            _save_all(data)
            return None
        return entry.get("data")


def set_(identifier: str, data: Dict[str, Any]) -> None:
    """将检索结果写入持久化缓存"""
    key = _cache_key(identifier)
    if not key:
        return
    with _LOCK:
        all_data = _load_all()
        entries = all_data.get("entries") or {}
        entries[key] = {"data": data, "ts": datetime.now().isoformat()}
        all_data["entries"] = entries
        _save_all(all_data)
