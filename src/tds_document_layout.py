# -*- coding: utf-8 -*-
"""TDS 文档排版常量与字段规范化（PDF / Word 共用）"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal

from src.tds_table_model import is_table_field, normalize_table_field

TDS_SECTION_TITLES = [
    "产品简介", "产品应用", "所需化学品", "使用指导", "槽液控制",
    "设备材料", "储存", "劳动防护及环境保护", "废水处理",
]

TDS_LAYOUT: Dict[str, Any] = {
    "margin_lr_cm": 1.5,
    "margin_top_cm": 1.5,
    "margin_bottom_cm": 2.0,
    "content_width_cm": 18.0,
    "logo_size_cm": 2.1,
    "font_body_pt": 10.5,
    "font_version_pt": 9,
    "font_doc_title_pt": 18,
    "font_product_title_pt": 14,
    "font_section_header_pt": 11,
    "color_version": "#666666",
    "color_doc_title_bg": "#F8F8F8",
    "color_section_header_bg": "#E8E8E8",
    "color_field_label_bg": "#F5F5F5",
    "col_label_cm": 4.5,
    "col_content_cm": 13.5,
    "section_gap_cm": 0.7,
    "border_outer_pt": 2,
    "border_inner_pt": 1,
    "page_break_between_sections": False,
}


def format_version_line(version: str, revision_date: str) -> str:
    """统一版本行文案（全角冒号）。"""
    return f"版本：{version} | 修订日期：{revision_date}"


_MULTI_SPACE_RE = re.compile(r" {2,}")


def is_preformatted_field_value(text: str) -> bool:
    """
    检测字段值是否为空格/制表符对齐的预格式化文本（如使用指导喷淋/浸渍双列）。
    """
    if not text:
        return False
    if "\t" in text:
        return True
    for line in text.splitlines():
        if _MULTI_SPACE_RE.search(line):
            return True
    return False


def field_value_render_mode(text: str) -> Literal["preformatted", "paragraph"]:
    """返回字段值在 PDF/Word 中的渲染模式。"""
    return "preformatted" if is_preformatted_field_value(text) else "paragraph"


def normalize_section_items(fields: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """规范化节内字段列表，保留 text / table 类型。"""
    result: List[Dict[str, Any]] = []
    for item in fields or []:
        if not isinstance(item, dict):
            continue
        if is_table_field(item):
            result.append(normalize_table_field(item))
            continue
        label = (item.get("label") or "").strip()
        value = (item.get("value") or "").strip()
        if not label and not value:
            continue
        result.append({"label": label, "value": value, "type": "text"})
    if not result:
        result.append({"label": "内容", "value": "待填写", "type": "text"})
    return result


def normalize_section_fields(fields: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """兼容旧接口：仅返回文本字段（table 类型跳过）。"""
    result: List[Dict[str, str]] = []
    for item in normalize_section_items(fields):
        if item.get("type") == "table":
            continue
        result.append({
            "label": str(item.get("label") or ""),
            "value": str(item.get("value") or ""),
        })
    if not result:
        result.append({"label": "内容", "value": "待填写"})
    return result


def extract_section_field_list(sections: Dict[str, Any], section_key: str) -> List[Dict[str, Any]]:
    """从 form data sections 提取单节完整字段列表（含 type/table）。"""
    raw = sections.get(section_key) or []
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for f in raw:
        if not isinstance(f, dict):
            continue
        if is_table_field(f):
            out.append(normalize_table_field(dict(f)))
        else:
            out.append({
                "label": str(f.get("label", "")),
                "value": str(f.get("value", "")),
                "type": "text",
            })
    return out
