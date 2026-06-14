# -*- coding: utf-8 -*-
"""TDS 参数表字段数据模型（使用指导 / 槽液控制）"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional

DEFAULT_COLUMNS = ["喷淋", "浸渍"]

DEFAULT_USAGE_ROWS = [
    "槽液温度",
    "处理时间",
    "喷淋压力",
    "配槽",
    "表面活性剂",
    "清洗点数",
]


def empty_table_block(
    columns: Optional[List[str]] = None,
    row_labels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    cols = list(columns or DEFAULT_COLUMNS)
    labels = list(row_labels or DEFAULT_USAGE_ROWS)
    return {
        "title": "",
        "columns": cols,
        "rows": [{"label": lbl, "values": [""] * len(cols)} for lbl in labels],
    }


def empty_table_data(
    columns: Optional[List[str]] = None,
    row_labels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return {
        "blocks": [empty_table_block(columns, row_labels)],
        "footer_text": "",
    }


def is_table_field(item: Dict[str, Any]) -> bool:
    return isinstance(item, dict) and item.get("type") == "table" and isinstance(item.get("table"), dict)


def _normalize_block(block: Dict[str, Any]) -> Dict[str, Any]:
    columns = [str(c).strip() for c in (block.get("columns") or DEFAULT_COLUMNS) if str(c).strip()]
    if not columns:
        columns = list(DEFAULT_COLUMNS)
    n_cols = len(columns)

    rows_out: List[Dict[str, Any]] = []
    for row in block.get("rows") or []:
        if not isinstance(row, dict):
            continue
        label = str(row.get("label") or "").strip()
        values = [str(v).strip() for v in (row.get("values") or [])]
        while len(values) < n_cols:
            values.append("")
        rows_out.append({"label": label, "values": values[:n_cols]})

    if not rows_out:
        rows_out = [{"label": lbl, "values": [""] * n_cols} for lbl in DEFAULT_USAGE_ROWS]

    return {
        "title": str(block.get("title") or "").strip(),
        "columns": columns,
        "rows": rows_out,
    }


def normalize_table_data(table: Dict[str, Any]) -> Dict[str, Any]:
    blocks_in = table.get("blocks") or []
    blocks = [_normalize_block(b) for b in blocks_in if isinstance(b, dict)]
    if not blocks:
        blocks = [empty_table_block()]
    return {
        "blocks": blocks,
        "footer_text": str(table.get("footer_text") or "").strip(),
    }


def normalize_table_field(field: Dict[str, Any]) -> Dict[str, Any]:
    label = str(field.get("label") or "").strip()
    table = normalize_table_data(field.get("table") or {})
    return {
        "label": label,
        "type": "table",
        "table": table,
    }


def validate_table_field(field: Dict[str, Any]) -> bool:
    if not is_table_field(field):
        return False
    table = field.get("table") or {}
    blocks = table.get("blocks") or []
    if not blocks:
        return False
    for block in blocks:
        cols = block.get("columns") or []
        if not cols:
            return False
        n = len(cols)
        for row in block.get("rows") or []:
            values = row.get("values") or []
            if len(values) != n:
                return False
    return True


def table_field_to_export_blocks(field: Dict[str, Any]) -> List[Dict[str, Any]]:
    """供 PDF/Word 导出使用的规范化 block 列表。"""
    normalized = normalize_table_field(field)
    return deepcopy(normalized["table"]["blocks"])


def make_table_field(label: str, table: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return normalize_table_field({
        "label": label,
        "type": "table",
        "table": table or empty_table_data(),
    })


def table_field_to_text(field: Dict[str, Any]) -> str:
    """将 type=table 字段序列化为可读纯文本（section5 回退展示用）。"""
    if not is_table_field(field):
        return str(field.get("value") or "").strip()

    normalized = normalize_table_field(field)
    table = normalized.get("table") or {}
    parts: List[str] = []

    for block in table.get("blocks") or []:
        title = (block.get("title") or "").strip()
        if title:
            parts.append(title)
        columns = block.get("columns") or []
        if columns:
            parts.append("".join(f"{col:>20}" for col in columns).strip())
        for row in block.get("rows") or []:
            label = (row.get("label") or "").strip()
            values = row.get("values") or []
            if not label and not any(values):
                continue
            line = f"{label}:" if label else ""
            if values:
                value_str = "    ".join(str(v).strip() for v in values if str(v).strip())
                line = f"{line} {value_str}".strip() if line else value_str
            if line:
                parts.append(line)
        parts.append("")

    footer = (table.get("footer_text") or "").strip()
    if footer:
        parts.append(footer)

    return "\n".join(parts).strip()
