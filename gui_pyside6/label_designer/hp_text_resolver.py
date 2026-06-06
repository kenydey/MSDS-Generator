# -*- coding: utf-8 -*-
"""
H/P 代码转中文全文
从 hpstatements/hpstatements-zh.json 加载，键格式 latest/zh/H302
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Optional

_HP_CACHE: Optional[Dict[str, str]] = None


def _load_hp_statements() -> Dict[str, str]:
    global _HP_CACHE
    if _HP_CACHE is not None:
        return _HP_CACHE
    root = Path(__file__).resolve().parent.parent.parent
    path = root / "hpstatements" / "hpstatements-zh.json"
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                _HP_CACHE = data.get("statements") or {}
        except Exception:
            _HP_CACHE = {}
    else:
        _HP_CACHE = {}
    return _HP_CACHE


def _resolve_code(code: str, stmts: Dict[str, str]) -> str:
    """通用解析：只返回文本，不拼接代码编号"""
    if not code or not str(code).strip():
        return ""
    code = str(code).strip().upper()
    key_full = f"latest/zh/{code}"
    if key_full in stmts:
        text = stmts[key_full]
        return text if text else code
    parts = re.split(r"\s*\+\s*", code)
    result = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        key = f"latest/zh/{part}"
        text = stmts.get(key, "")
        if text:
            result.append(text)
        else:
            result.append(part)
    return " ".join(result)


def resolve_h_code(code: str) -> str:
    """
    将 H 代码转为中文全文。
    组合码如 H302+H312 先查完整键，无则拆分为多个分别查表后拼接。
    """
    return _resolve_code(code, _load_hp_statements())


def resolve_p_code(code: str) -> str:
    """
    将 P 代码转为中文全文。
    组合码如 P301+P312 先查完整键，无则拆分为多个分别查表后拼接。
    """
    return _resolve_code(code, _load_hp_statements())
