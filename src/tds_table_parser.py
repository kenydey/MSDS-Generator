# -*- coding: utf-8 -*-
"""将空格/制表符对齐的 TDS 参数文本解析为结构化表格"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from src.tds_table_model import DEFAULT_COLUMNS, empty_table_data, normalize_table_data

_MULTI_SPLIT_RE = re.compile(r"(?:\t| {2,})")
_HEADER_KEYWORDS = ("喷淋", "浸渍")


def _split_parts(line: str) -> List[str]:
    return [p.strip() for p in _MULTI_SPLIT_RE.split(line.strip()) if p.strip()]


def _is_header_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped or ":" in stripped or "：" in stripped:
        return False
    return all(kw in stripped for kw in _HEADER_KEYWORDS)


def _parse_header_columns(line: str) -> List[str]:
    parts = _split_parts(line)
    cols = [p for p in parts if p]
    if len(cols) >= 2:
        return cols
    return list(DEFAULT_COLUMNS)


def _parse_data_line(line: str, n_cols: int) -> Optional[Dict[str, Any]]:
    stripped = line.strip()
    if not stripped:
        return None
    m = re.match(r"^(.+?)[:：]\s*(.*)$", stripped)
    if not m:
        return None
    label = m.group(1).strip()
    rest = m.group(2)
    values = _split_parts(rest)
    if len(values) >= n_cols:
        values = values[:n_cols]
    else:
        while len(values) < n_cols:
            values.append("")
    return {"label": label, "values": values}


def _parse_block_lines(lines: List[str]) -> Optional[Dict[str, Any]]:
    columns: List[str] = list(DEFAULT_COLUMNS)
    rows: List[Dict[str, Any]] = []
    title = ""
    started = False

    for line in lines:
        if not line.strip():
            continue
        if _is_header_line(line):
            columns = _parse_header_columns(line)
            started = True
            continue
        row = _parse_data_line(line, len(columns))
        if row:
            rows.append(row)
            started = True

    if not started or not rows:
        return None
    return {"title": title, "columns": columns, "rows": rows}


def parse_preformatted_to_table(text: str) -> Optional[Dict[str, Any]]:
    """
    解析预格式化双列参数文本为 table dict（含 blocks / footer_text）。
    失败返回 None。
    """
    if not text or not text.strip():
        return None

    lines = text.splitlines()
    blocks: List[Dict[str, Any]] = []
    current_block_lines: List[str] = []
    footer_lines: List[str] = []
    in_table = False
    after_last_block = False

    def _flush_block() -> None:
        nonlocal in_table, after_last_block
        if not current_block_lines:
            return
        block = _parse_block_lines(current_block_lines)
        if block:
            blocks.append(block)
            in_table = True
            after_last_block = True
        current_block_lines.clear()

    for line in lines:
        if not line.strip():
            if current_block_lines:
                _flush_block()
            continue
        if _is_header_line(line):
            if current_block_lines:
                _flush_block()
            current_block_lines.append(line)
            after_last_block = False
            continue
        if current_block_lines or (":" in line or "：" in line):
            if after_last_block and not current_block_lines and not _is_header_line(line):
                footer_lines.append(line)
                continue
            current_block_lines.append(line)
        elif in_table:
            footer_lines.append(line)

    if current_block_lines:
        _flush_block()

    if not blocks:
        return None

    return normalize_table_data({
        "blocks": blocks,
        "footer_text": "\n".join(footer_lines).strip(),
    })


def try_migrate_text_field_to_table(
    field: Dict[str, Any],
    *,
    section_key: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """将纯文本字段尝试转为 type=table 字段；失败返回 None。"""
    if field.get("type") == "table":
        return normalize_table_field_dict(field)
    value = str(field.get("value") or "").strip()
    if not value:
        return None
    table = parse_preformatted_to_table(value)
    if not table:
        return None
    return {
        "label": str(field.get("label") or "").strip(),
        "type": "table",
        "table": table,
    }


def normalize_table_field_dict(field: Dict[str, Any]) -> Dict[str, Any]:
    from src.tds_table_model import normalize_table_field

    return normalize_table_field(field)
