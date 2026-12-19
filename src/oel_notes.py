# -*- coding: utf-8 -*-
"""第 8 部分职业接触限值备注的清洗与来源拼接。"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Optional


def _clean_part(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    # 网页抓取的审计信息保存在 row 的独立字段里，不进入显示备注。
    if "抓取" in text or re.search(r"https?://", text, re.I):
        return ""
    if re.fullmatch(r"Z-\d+\s*表", text, re.I):
        return re.sub(r"\s*表$", "", text).strip()
    return text


def clean_oel_remark(remark: Any, row: Optional[Dict[str, Any]] = None) -> str:
    """去掉抓取时间/URL、清理表标注，并避免旧数据重复包含来源字段。"""
    text = str(remark or "").strip()
    if not text:
        return ""
    row = row or {}
    meta = {
        str(row.get(k) or "").strip()
        for k in ("标准来源", "区域", "标准版本", "临界效应")
        if str(row.get(k) or "").strip()
    }
    parts: list[str] = []
    for semi in re.split(r"[；;]", text):
        for piece in re.split(r"\s*\|\s*", semi):
            piece = _clean_part(piece)
            if not piece:
                continue
            if meta and piece in meta:
                continue
            if piece not in parts:
                parts.append(piece)
    return " | ".join(parts)


def format_oel_note(row: Dict[str, Any]) -> str:
    """生成 5 列第 8 部分备注：来源 | 区域 | 版本 | 临界效应 | 表号。"""
    row = row or {}
    parts = [
        str(row.get("标准来源") or "").strip(),
        str(row.get("区域") or "").strip(),
        str(row.get("标准版本") or "").strip(),
        str(row.get("临界效应") or "").strip(),
    ]
    remark = clean_oel_remark(row.get("备注"), row)
    note_parts = [p for p in parts if p]
    if remark:
        note_parts.append(remark)
    return " | ".join(note_parts)


__all__ = ["clean_oel_remark", "format_oel_note"]
