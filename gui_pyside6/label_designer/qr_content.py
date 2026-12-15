# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 二维码内容生成
- 模式 A：纯文本摘要（推荐，用于 Segno 二维码）
- 模式 B：MSDS 摘要 Data URL（HTML）
"""

from __future__ import annotations

import base64
import re
from typing import Any, Dict, List

from .ghs_layout import _limit_h_p_codes, _get_section_value, _parse_h_codes, _parse_p_codes
from .hp_text_resolver import resolve_h_code, resolve_p_code

# 纯文本摘要长度限制
_MAX_SUMMARY_CHARS = 500
_P_STATEMENT_MAX_CHARS = 90
_TRUNCATE_NOTE = "\n\n（内容已截断，请参阅完整 MSDS）"

_HTML_TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MSDS</title>
<style>body{{font-family:sans-serif;padding:1em;max-width:600px;margin:0 auto;font-size:14px}}h1{{font-size:1.2em}}.s{{color:#666;margin:.5em 0}}ul{{margin:.3em 0;padding-left:1.2em}}</style></head>
<body><h1>{product_name}</h1><p class="s">CAS: {cas} | 信号词: {signal_word}</p>
<h2>危险说明</h2><ul>{h_items}</ul><h2>防范说明</h2><ul>{p_items}</ul>
<p class="s">应急电话: {emergency_phone}</p></body></html>"""


def _escape_html(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _truncate_line(text: str, max_len: int) -> str:
    """单行超长截断，超出部分加 ..."""
    if not text:
        return ""
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "..."


def build_msds_summary_text(form_data: Dict[str, Any]) -> str:
    """
    根据 form_data 生成纯文本 MSDS 摘要，用于 Segno 二维码。
    文本长度控制在 300–500 字，覆盖产品名、信号词、H/P 说明、供应商、急救电话。
    """
    sections = form_data.get("sections") or {}

    # 产品名称
    product_name = (
        form_data.get("productName")
        or _get_section_value(sections, "section1", ["产品名称"])
        or "产品名称"
    )
    product_name = (product_name or "").strip()

    # 信号词
    signal_word = _get_section_value(sections, "section2", ["信号词"]) or "无"
    signal_word = (signal_word or "").strip() or "无"
    if signal_word not in ("危险", "警告"):
        signal_word = "无"
    if signal_word not in ("危险", "警告"):
        signal_word = "警告"

    # 危险性说明
    h_text = _get_section_value(sections, "section2", ["危险性说明"])
    p_text = _get_section_value(sections, "section2", ["防范说明"])
    h_codes = _parse_h_codes(h_text)
    p_codes = _parse_p_codes(p_text)
    h_top5, p_top5 = _limit_h_p_codes(h_codes, p_codes, 5)

    h_lines: List[str] = []
    for code in (h_top5 or []):
        resolved = resolve_h_code(code)
        if resolved:
            h_lines.append(f"{code}：{resolved}")
        else:
            h_lines.append(code)
    if not h_lines:
        h_lines = ["—"]

    # 防范说明（单条截断，整体控制）
    p_lines: List[str] = []
    for code in (p_top5 or []):
        resolved = resolve_p_code(code)
        line = f"{code}：{resolved}" if resolved else code
        p_lines.append(_truncate_line(line, _P_STATEMENT_MAX_CHARS))
    if not p_lines:
        p_lines = ["—"]

    # 供应商信息
    company = _get_section_value(sections, "section1", ["公司", "公司名称"])
    address = _get_section_value(sections, "section1", ["地址"])
    phone = _get_section_value(sections, "section1", ["电话"])
    email = _get_section_value(sections, "section1", ["Email", "邮箱"])
    supplier_lines: List[str] = []
    for v in [company, address, phone, email]:
        if v and (v or "").strip():
            supplier_lines.append((v or "").strip())
    supplier_block = "\n".join(supplier_lines) if supplier_lines else "—"

    # 24 小时急救电话
    emergency_phone = _get_section_value(
        sections, "section1", ["紧急联络信息", "急救电话", "24小时急救电话", "电话"]
    )
    emergency_phone = (emergency_phone or "").strip() or "未提供"

    # 拼接
    parts = [
        "【产品名称】",
        product_name,
        "",
        "【信号词】",
        signal_word,
        "",
        "【危险性说明】",
        *h_lines,
        "",
        "【防范说明】",
        *p_lines,
        "",
        "【供应商】",
        supplier_block,
        "",
        "【24 小时急救电话】",
        emergency_phone,
    ]
    text = "\n".join(parts)

    # 总长度超限时优先截断 P 说明之后内容，保留产品名、信号词、H 说明
    if len(text) > _MAX_SUMMARY_CHARS:
        max_len = _MAX_SUMMARY_CHARS - len(_TRUNCATE_NOTE)
        if len(text) > max_len:
            # 在合适边界截断（优先截断 P 说明之后）
            cut = text[:max_len].rsplit("\n", 1)
            text = cut[0] if len(cut) > 1 else text[:max_len]
        text += _TRUNCATE_NOTE

    return text.strip()


def _get_cas(sections: Dict) -> str:
    sec3 = sections.get("section3") or []
    for item in sec3:
        label = (item.get("label") or "").strip().lower()
        if "cas" in label or "cas号" in label:
            return (item.get("value") or "").strip()
    sec2 = sections.get("section2") or []
    for item in sec2:
        label = (item.get("label") or "").strip().lower()
        if "cas" in label:
            return (item.get("value") or "").strip()
    return ""


def build_msds_summary_data_url(form_data: Dict[str, Any]) -> str:
    """根据 form_data 生成 data:text/html;base64,... MSDS 摘要 URL"""
    sections = form_data.get("sections") or {}
    product_name = _escape_html(form_data.get("productName") or _get_section_value(sections, "section1", ["产品名称"]) or "产品名称")
    cas = _escape_html(_get_cas(sections))
    signal_word = _escape_html(_get_section_value(sections, "section2", ["信号词"]) or "无")
    emergency_phone = _escape_html(_get_section_value(sections, "section1", ["电话", "紧急联络信息"]) or "")

    h_text = _get_section_value(sections, "section2", ["危险性说明"])
    p_text = _get_section_value(sections, "section2", ["防范说明"])
    h_codes = _parse_h_codes(h_text)
    p_codes = _parse_p_codes(p_text)
    h_top5, p_top5 = _limit_h_p_codes(h_codes, p_codes, 5)

    h_items = "".join(f"<li>{_escape_html(c)}</li>" for c in (h_top5 or ["—"]))
    p_items = "".join(f"<li>{_escape_html(c)}</li>" for c in (p_top5 or ["—"]))

    html = _HTML_TEMPLATE.format(
        product_name=product_name,
        cas=cas or "—",
        signal_word=signal_word,
        h_items=h_items,
        p_items=p_items,
        emergency_phone=emergency_phone or "—",
    )
    b64 = base64.b64encode(html.encode("utf-8")).decode("ascii")
    return f"data:text/html;charset=utf-8;base64,{b64}"
