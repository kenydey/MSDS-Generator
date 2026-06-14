# -*- coding: utf-8 -*-
"""
PDF 导入编排器：统一入口，语种判定 → 中文轨道 (PyMuPDF4LLM + Camelot) / 英文轨道 (Tungsten)
→ 输出与 ImportPreviewDialog 兼容的 preview_dict
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .pdf_import_constants import GHS_SECTION_NAMES_ZH, SECTION_FIELDS


def _truncate(val: Any, max_len: int = 50) -> str:
    """截断值用于展示"""
    s = str(val).strip() if val is not None else ""
    return s[:max_len] + "..." if len(s) > max_len else s


def _parse_result_to_preview_dict(
    result: Any,
    raw_text: str = "",
    sections: Optional[Dict[int, str]] = None,
    ingredients: Optional[List[Dict[str, str]]] = None,
    oel_rows: Optional[List[List[str]]] = None,
    field_sources: Optional[Dict[int, Dict[str, str]]] = None,
    message: str = "",
) -> Dict[str, Any]:
    """
    将 ParseResult 或类似结构转为 ImportPreviewDialog 所需 preview_dict。
    """
    form_data = getattr(result, "form_data", {}) or {}
    if not isinstance(form_data, dict):
        form_data = {}
    meta = getattr(result, "meta", {}) or {}
    raw_text = raw_text or getattr(result, "raw_text", "") or ""
    sections = sections or meta.get("sections") or {}
    ingredients = ingredients if ingredients is not None else (meta.get("ingredients") or [])
    oel_rows = oel_rows if oel_rows is not None else (meta.get("oel_rows") or [])
    field_sources = field_sources or {}

    # 构建 sections_text: Dict[int, str] 用于预览
    sections_text: Dict[int, str] = {}
    for sec_num in range(1, 17):
        field_names = SECTION_FIELDS.get(sec_num, [])
        parts = []
        for fn in field_names:
            v = form_data.get(fn)
            if v is not None and str(v).strip():
                parts.append(f"{fn}: {str(v).strip()}")
        if parts:
            sections_text[sec_num] = "\n".join(parts)
        elif sec_num in sections and isinstance(sections.get(sec_num), str):
            sections_text[sec_num] = str(sections[sec_num])[:500]

    return {
        "success": bool(form_data or ingredients or sections),
        "message": message or "解析成功",
        "form_data": form_data,
        "raw_text": raw_text,
        "meta": {
            "sections": sections_text,
            "sections_raw": dict(sections) if sections else {},
            "ingredients": ingredients,
            "oel_rows": oel_rows,
            "field_sources": field_sources,
        },
    }


def _run_chinese_track(
    path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Optional[Dict[str, Any]]:
    """中文轨道：PyMuPDF4LLM + Camelot + keyword_map"""
    try:
        from .parsers.chinese_pdf_pipeline import parse_chinese_pdf, is_chinese_pipeline_available
        if not is_chinese_pipeline_available():
            return None
        result = parse_chinese_pdf(path, progress_callback=progress_callback)
        if not result or (not result.form_data and not (result.meta and result.meta.get("sections"))):
            return None
        return _parse_result_to_preview_dict(
            result,
            message="中文 GB/T 解析成功",
        )
    except Exception:
        return None


def _run_english_track(
    path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Optional[Dict[str, Any]]:
    """英文轨道：Tungsten 优先，失败时 PyMuPDF4LLM + SectionSplitter + keyword_map"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    # 1. 尝试 Tungsten
    try:
        from .parsers.pdf_parser import TungstenAdapter, _score_tungsten_result, TUNGSTEN_MIN_SCORE
        result = TungstenAdapter().parse(path)
        if result and result.success and result.form_data:
            score = _score_tungsten_result(result.form_data, result.meta or {})
            if score >= TUNGSTEN_MIN_SCORE:
                _progress("Tungsten 解析成功")
                return _parse_result_to_preview_dict(result, message="Tungsten 解析成功")
    except Exception:
        pass

    # 2. 降级：PyMuPDF4LLM → SectionSplitter → keyword_map
    _progress("Tungsten 未命中，使用 PyMuPDF4LLM + keyword_map...")
    try:
        import pymupdf4llm
    except ImportError:
        _progress("PyMuPDF4LLM 不可用")
        return None

    try:
        md_text = pymupdf4llm.to_markdown(str(path))
        if not md_text or len(md_text.strip()) < 50:
            return None
        _progress("PyMuPDF4LLM 转 Markdown 完成")

        from .section_splitter import SectionSplitter
        splitter = SectionSplitter()
        section_infos = splitter.identify_sections(md_text, use_multiple_modes=True)
        sections: Dict[int, str] = {}
        for sec_num, info in section_infos.items():
            if info.raw_content:
                sections[sec_num] = info.raw_content

        if not sections:
            return None

        from .keyword_extractor import extract_fields_from_text_with_sources
        form_data: Dict[str, Any] = {}
        field_sources: Dict[int, Dict[str, str]] = {}

        for sec_num in sorted(sections.keys()):
            sec_text = sections[sec_num]
            name = GHS_SECTION_NAMES_ZH.get(sec_num, f"第{sec_num}部分")
            _progress(f"正在解析第 {sec_num} 部分 {name}...")
            field_filter = set(SECTION_FIELDS.get(sec_num, []))
            if field_filter:
                fields, sources, _ = extract_fields_from_text_with_sources(
                    sec_text, field_filter=field_filter
                )
                for f, v in fields.items():
                    if v is not None and str(v).strip():
                        form_data[f] = str(v).strip()
                        field_sources.setdefault(sec_num, {})[f] = sources.get(f, "")
                        _progress(f"  解析 {f}: 从原文提取 -> {_truncate(v)}")

        return _parse_result_to_preview_dict(
            type("_", (), {"form_data": form_data, "meta": {}, "raw_text": md_text})(),
            raw_text=md_text,
            sections=sections,
            field_sources=field_sources,
            message="英文 Markdown + keyword_map 解析成功",
        )
    except Exception:
        return None


def import_pdf_with_progress(
    path: str | Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    统一 PDF 导入入口：语种判定 → 选择轨道 → 输出 preview_dict。

    :param path: PDF 文件路径
    :param progress_callback: 进度回调
    :return: { success, message, form_data, raw_text, meta: { sections, ingredients, oel_rows, field_sources } }
    """
    path = Path(path)
    if not path.exists():
        return {
            "success": False,
            "message": f"文件不存在: {path}",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "sections_raw": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }

    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    _progress(f"开始解析 PDF: {path.name}")

    # 1. 语种判定
    try:
        from .parsers.pdf_parser import _is_likely_chinese_pdf
        is_chinese = _is_likely_chinese_pdf(path)
    except Exception:
        is_chinese = False

    _progress("检测到中文 MSDS，走 GB/T 轨道" if is_chinese else "检测到英文 MSDS，走 Tungsten 轨道")

    # 2. 选择轨道
    result: Optional[Dict[str, Any]] = None
    if is_chinese:
        result = _run_chinese_track(path, progress_callback)
        if not result:
            _progress("中文轨道失败，尝试英文轨道...")
            result = _run_english_track(path, progress_callback)
    else:
        result = _run_english_track(path, progress_callback)
        if not result:
            _progress("英文轨道失败，尝试中文轨道...")
            result = _run_chinese_track(path, progress_callback)

    # 3. fallback: enhanced_pdf_importer
    if not result or not result.get("success"):
        _progress("主轨道失败，尝试 enhanced_pdf_importer...")
        try:
            from .enhanced_pdf_importer import import_pdf_enhanced
            from .pdf_parser_with_progress import enhanced_pdf_result_to_preview_format

            ep_result = import_pdf_enhanced(
                path,
                progress_callback=progress_callback,
                use_ocr=True,
            )
            if ep_result.success and (ep_result.sections or ep_result.ingredients or ep_result.product_name):
                result = enhanced_pdf_result_to_preview_format(ep_result, progress_callback=progress_callback)
        except Exception:
            pass

    if result and result.get("success"):
        _progress(result.get("message", "解析完成"))
        return result

    return {
        "success": False,
        "message": "PDF 解析失败，已尝试所有解析方式",
        "form_data": {},
        "raw_text": "",
        "meta": {"sections": {}, "sections_raw": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
    }


def preview_dict_to_editable(preview_dict: Dict[str, Any], *, source_file: str = "") -> Any:
    from .pdf_parser_with_progress import preview_dict_to_editable as _impl
    return _impl(preview_dict, source_file=source_file)
