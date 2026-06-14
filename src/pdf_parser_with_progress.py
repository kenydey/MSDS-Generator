# -*- coding: utf-8 -*-
"""PDF 解析结果转预览格式：将 EnhancedPDFParseResult 转为 ImportPreviewDialog 所需格式"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .pdf_import_constants import GHS_SECTION_NAMES_ZH, SECTION_FIELDS

# 基于 GHS_SECTION_NAMES_ZH 生成章节名称列表（格式：第N部分 名称）
SECTION_NAMES = [
    f"第{i}部分 {GHS_SECTION_NAMES_ZH.get(i, '')}".strip() or f"第{i}部分"
    for i in range(1, 17)
]


def _truncate(val: Any, max_len: int = 50) -> str:
    """截断值用于展示"""
    s = str(val).strip() if val is not None else ""
    return s[:max_len] + "..." if len(s) > max_len else s


def enhanced_pdf_result_to_preview_format(
    result: Any,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    将 EnhancedPDFParseResult 转为 ImportPreviewDialog 所需格式。

    :param result: EnhancedPDFParseResult
    :param progress_callback: 进度回调，输出 "正在整理第 N 部分..." 等
    :return: {success, message, form_data, raw_text, meta: {sections, ingredients, oel_rows, field_sources}}
    """
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    form_data: Dict[str, Any] = {}
    sections_text: Dict[int, str] = {}
    field_sources: Dict[int, Dict[str, str]] = {}
    ingredients: List[Dict[str, str]] = []
    oel_rows: List[List[str]] = []

    if not result:
        return {
            "success": False,
            "message": "解析结果为空",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "sections_raw": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }

    success = getattr(result, "success", False)
    raw_text = getattr(result, "raw_text", "") or ""
    raw_sections = getattr(result, "raw_sections", {}) or {}
    result_sections = getattr(result, "sections", {}) or {}
    ingredients = list(getattr(result, "ingredients", []) or [])

    _progress("正在整理解析结果...")

    for sec_num in sorted(result_sections.keys()):
        sec_data = result_sections[sec_num]
        if not isinstance(sec_data, dict):
            continue
        fields = sec_data.get("fields") if isinstance(sec_data.get("fields"), dict) else sec_data
        if not isinstance(fields, dict):
            continue

        name = SECTION_NAMES[sec_num - 1] if 1 <= sec_num <= 16 else f"第{sec_num}部分"
        _progress(f"正在整理第 {sec_num} 部分 {name}...")

        parts = []
        for field_name, value in fields.items():
            if field_name == "ingredients":
                continue
            if value is not None and str(value).strip():
                val_str = str(value).strip()
                form_data[field_name] = val_str
                parts.append(f"{field_name}: {val_str}")
                _progress(f"  解析 {field_name}: 从原文提取 -> {_truncate(val_str)}")
        if parts:
            sections_text[sec_num] = "\n".join(parts)

    for sec_num, sec_text in raw_sections.items():
        if not sec_text or not sec_text.strip():
            continue
        field_filter = set(SECTION_FIELDS.get(sec_num, []))
        if not field_filter:
            continue
        try:
            from .keyword_extractor import extract_fields_from_text_with_sources
            _, sources, _ = extract_fields_from_text_with_sources(
                sec_text, field_filter=field_filter
            )
            if sources:
                field_sources[sec_num] = sources
        except Exception:
            pass

    if getattr(result, "product_name", None) and "产品名称" not in form_data:
        form_data["产品名称"] = str(result.product_name)

    return {
        "success": success,
        "message": getattr(result, "message", "") or "",
        "form_data": form_data,
        "raw_text": raw_text,
        "meta": {
            "sections": sections_text,
            "sections_raw": dict(raw_sections) if raw_sections else {},
            "ingredients": ingredients,
            "oel_rows": oel_rows,
            "field_sources": field_sources,
            "parse_meta": {
                "engine_used": getattr(result, "engine_used", "") or "",
                "used_ocr": bool(getattr(result, "used_ocr", False)),
            },
        },
    }


def preview_dict_to_editable(
    preview_dict: Dict[str, Any],
    *,
    source_file: str = "",
) -> Any:
    """preview_dict → EditableParseResult（含置信度评分）。"""
    from .pdf_parse_result_editor import build_editable_from_preview_dict
    from .pdf_import_validator import PDFImportValidator
    from .vendor_import_profile import detect_supplier_from_form_data, get_or_create_profile, load_profile

    meta = preview_dict.setdefault("meta", {})
    if source_file:
        meta["source_file"] = source_file

    form_data = preview_dict.get("form_data") or {}
    supplier = detect_supplier_from_form_data(form_data)
    boosts = {}
    if supplier:
        prof = load_profile(supplier)
        if prof:
            boosts = dict(prof.get("confidence_boosts") or {})

    validator = PDFImportValidator()
    validation = validator.validate_preview_dict(preview_dict, existing_data=None)
    editable = build_editable_from_preview_dict(
        preview_dict,
        score=True,
        validation=validation,
        confidence_boosts=boosts,
    )
    editable.source_file = source_file or meta.get("source_file") or ""
    editable.supplier_name = supplier
    if supplier:
        get_or_create_profile(supplier)
    return editable
