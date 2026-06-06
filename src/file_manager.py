# -*- coding: utf-8 -*-
"""文件管理：上传与解析调度，支持 .doc/.docx、.pdf、.json、.txt"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .parsers import (
    BaseParser,
    DocParser,
    JSONParser,
    PDFParser,
    ParseResult,
    TXTParser,
)

# 支持解析的格式
SUPPORTED_EXTENSIONS = (".doc", ".docx", ".pdf", ".json", ".txt")
SUPPORTED_EXTENSIONS_READABLE = "Word (.doc, .docx)、PDF (.pdf)、JSON (.json)、文本 (.txt)"


def _parsers() -> list[BaseParser]:
    return [DocParser(), PDFParser(), JSONParser(), TXTParser()]


def get_parser_for(path: str | Path) -> BaseParser | None:
    """根据文件扩展名返回对应解析器"""
    p = Path(path)
    ext = p.suffix.lower()
    for parser in _parsers():
        if parser.accepts(path):
            return parser
    return None


def is_supported(path: str | Path) -> bool:
    """是否支持解析该文件"""
    return get_parser_for(path) is not None


def parse_file(path: str | Path) -> ParseResult:
    """
    解析已存在的文件。支持：
    - Word (.doc, .docx)：智能识别关键词并填入对应字段
    - PDF (.pdf)：提取文本内容进行解析
    - JSON (.json)：直接加载为表单数据
    - 文本 (.txt)：解析纯文本内容

    返回 ParseResult，包含 raw_text、form_data、success、message、meta。
    """
    path = Path(path)
    if not path.exists():
        return ParseResult(success=False, message=f"文件不存在: {path}")
    if not path.is_file():
        return ParseResult(success=False, message=f"不是文件: {path}")

    parser = get_parser_for(path)
    if not parser:
        return ParseResult(
            success=False,
            message=f"不支持该格式，仅支持 {SUPPORTED_EXTENSIONS_READABLE}",
        )

    return parser.parse(path)


def parse_uploaded_file(
    file_path: str | Path,
    *,
    keyword_map_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    面向上传场景：解析文件并返回统一结构，便于填入表单。

    :param file_path: 已保存的上传文件路径
    :param keyword_map_path: 可选，关键词映射配置路径（默认使用项目根目录 keyword_map.json）
    :return: {
        "success": bool,
        "message": str,
        "form_data": dict,
        "raw_text": str,
        "meta": dict,
    }
    """
    if keyword_map_path is not None:
        from .keyword_extractor import set_keyword_map_path
        try:
            set_keyword_map_path(keyword_map_path)
            r = parse_file(file_path)
        finally:
            set_keyword_map_path(None)
    else:
        r = parse_file(file_path)
    return {
        "success": r.success,
        "message": r.message,
        "form_data": r.form_data,
        "raw_text": r.raw_text,
        "meta": r.meta,
    }
