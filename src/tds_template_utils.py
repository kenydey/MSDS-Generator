# -*- coding: utf-8 -*-
"""TDS 文件模板解析（页边距、字体），供导出器与 helper 共用。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from src.tds_document_layout import TDS_LAYOUT


def resolve_font_candidates_from_template(
    template: Optional[Dict[str, Any]],
) -> Optional[List[Path]]:
    """从文件模板解析 ReportLab/Word 字体候选路径。"""
    if not template:
        return None
    for key in ("font_path", "font_cn_path"):
        val = (template.get(key) or "").strip()
        if val and Path(val).exists():
            return [Path(val)]
    font_cn = (template.get("font_cn") or "").strip()
    if font_cn:
        try:
            from src.template_manager import resolve_font_path

            fp = resolve_font_path(font_cn)
            if fp and Path(fp).exists():
                return [Path(fp)]
        except Exception:
            pass
    return None


def margins_cm_from_template(template: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """从文件模板读取页边距（cm），缺省用 TDS_LAYOUT。"""
    defaults = {
        "top": float(TDS_LAYOUT["margin_top_cm"]),
        "bottom": float(TDS_LAYOUT["margin_bottom_cm"]),
        "left": float(TDS_LAYOUT["margin_lr_cm"]),
        "right": float(TDS_LAYOUT["margin_lr_cm"]),
    }
    if not template:
        return defaults

    key_map = {
        "top": "page_margin_top",
        "bottom": "page_margin_bottom",
        "left": "page_margin_left",
        "right": "page_margin_right",
    }
    out = dict(defaults)
    for side, tkey in key_map.items():
        raw = template.get(tkey)
        if raw is None or str(raw).strip() == "":
            continue
        try:
            out[side] = float(str(raw).strip())
        except ValueError:
            pass
    return out
