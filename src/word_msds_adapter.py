# -*- coding: utf-8 -*-
"""
Word MSDS 解析适配器：格式自适应、双语支持、多引擎 Word 提取、表格与图片处理。
提供统一接口，供 MSDS 生成程序「从 Word 导入」使用。
"""

from __future__ import annotations

import subprocess
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 多引擎 Word 文本提取
_DOCX_LIB = _DOCX2TXT = _MAMMOTH = _PYPANDOC = _ANTIWORD = None

try:
    from docx import Document
    _DOCX_LIB = Document
except ImportError:
    pass

try:
    import docx2txt
    _DOCX2TXT = docx2txt
except ImportError:
    pass

try:
    import mammoth
    _MAMMOTH = mammoth
except ImportError:
    pass

try:
    import pypandoc
    _PYPANDOC = pypandoc
except ImportError:
    pass

try:
    _ANTIWORD_CMD = shutil.which("antiword")
    _ANTIWORD = bool(_ANTIWORD_CMD)
except Exception:
    _ANTIWORD = None
    _ANTIWORD_CMD = None


def extract_word_text(path: Path) -> Tuple[str, int, str, Dict[str, Any]]:
    """
    多引擎 Word 文本提取。顺序：python-docx → docx2txt → mammoth → pypandoc → antiword (.doc)。
    :return: (raw_text, table_count, engine_used, metadata)
    """
    path = Path(path)
    if not path.exists():
        return "", 0, "", {}
    
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _extract_docx_multiengine(path)
    elif suffix == ".doc":
        return _extract_doc_multiengine(path)
    else:
        return "", 0, "", {}


def _extract_docx_multiengine(path: Path) -> Tuple[str, int, str, Dict[str, Any]]:
    """多引擎提取 .docx"""
    text = ""
    table_count = 0
    engine = ""
    meta: Dict[str, Any] = {}
    
    # 1. python-docx（最可靠，支持表格）
    if _DOCX_LIB:
        try:
            doc = _DOCX_LIB(path)
            parts = []
            table_count = len(doc.tables)
            for p in doc.paragraphs:
                t = p.text.strip()
                if t:
                    parts.append(t)
            for table in doc.tables:
                rows = []
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        rows.append("\t".join(cells))
                if rows:
                    parts.append("\n".join(rows))
            extracted_text = "\n".join(parts)
            # 如果提取的文本足够长，使用它
            if extracted_text and len(extracted_text.strip()) >= 20:
                text = extracted_text
                engine = "python-docx"
                meta["paragraphs"] = len(doc.paragraphs)
                meta["tables"] = table_count
        except Exception as e:
            # 记录错误但继续尝试其他引擎
            pass
    
    # 2. docx2txt（快速，保留格式）- 如果python-docx失败或文本太短
    if (not text or len(text.strip()) < 50) and _DOCX2TXT:
        try:
            extracted_text = _DOCX2TXT.process(path)
            if extracted_text and len(extracted_text.strip()) >= 20:
                text = extracted_text
                engine = "docx2txt"
                table_count = text.count("\t") // 3  # 粗略估算表格行数
        except Exception:
            pass
    
    # 3. mammoth（保留格式，HTML 转换）
    if (not text or len(text.strip()) < 50) and _MAMMOTH:
        try:
            result = _MAMMOTH.extract_raw_text(path)
            if result.value and len(result.value.strip()) >= 20:
                text = result.value
                engine = "mammoth"
        except Exception:
            pass
    
    # 4. pypandoc（需 pandoc，支持多种格式）
    if (not text or len(text.strip()) < 50) and _PYPANDOC:
        try:
            extracted_text = _PYPANDOC.convert_file(str(path), "plain", format="docx")
            if extracted_text and len(extracted_text.strip()) >= 20:
                text = extracted_text
                engine = "pypandoc"
        except Exception:
            pass
    
    return (text or "").strip(), table_count, engine, meta


def _extract_doc_multiengine(path: Path) -> Tuple[str, int, str, Dict[str, Any]]:
    """多引擎提取 .doc（旧格式）"""
    text = ""
    table_count = 0
    engine = ""
    meta: Dict[str, Any] = {}
    
    # 1. antiword（Linux/Unix，需安装）
    if _ANTIWORD and _ANTIWORD_CMD:
        try:
            import subprocess
            result = subprocess.run(
                [_ANTIWORD_CMD, str(path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0 and result.stdout:
                text = result.stdout
                engine = "antiword"
        except Exception:
            pass
    
    # 2. pypandoc（需 pandoc）
    if (not text or len(text.strip()) < 50) and _PYPANDOC:
        try:
            text = _PYPANDOC.convert_file(str(path), "plain", format="doc")
            if text and text.strip():
                engine = "pypandoc"
        except Exception:
            pass
    
    # 3. LibreOffice（通过 doc_parser）
    if (not text or len(text.strip()) < 50):
        try:
            from .parsers.doc_parser import DocParser
            parser = DocParser()
            result = parser.parse(path)
            if result.success and result.raw_text:
                text = result.raw_text
                engine = "LibreOffice"
        except Exception:
            pass
    
    return (text or "").strip(), table_count, engine, meta


def parse_word_msds(path: str | Path) -> Any:
    """
    解析 MSDS/SDS Word 文档：多引擎提取 + MSDS 结构化解析。
    返回 MSDSParseResult，与 parse_msds_file 一致。
    """
    from .msds_parser import MSDSParser, MSDSParseResult

    path = Path(path)
    if not path.exists():
        return MSDSParseResult(success=False, message=f"文件不存在: {path}")
    
    suffix = path.suffix.lower()
    if suffix not in (".doc", ".docx"):
        return MSDSParseResult(success=False, message="仅支持 Word 文件 (.doc, .docx)")

    text, table_count, engine, meta = extract_word_text(path)
    if not text or len(text.strip()) < 20:
        # 如果多引擎都失败，尝试使用doc_parser作为最后手段
        try:
            from .parsers.doc_parser import DocParser
            parser = DocParser()
            parse_result = parser.parse(path)
            if parse_result.success and parse_result.raw_text and len(parse_result.raw_text.strip()) >= 20:
                text = parse_result.raw_text
                engine = "DocParser"
        except Exception:
            pass
        
        # 如果仍然没有文本，返回包含raw_text的结果（即使为空），让调用者可以尝试其他方法
        if not text or len(text.strip()) < 20:
            engines_hint = "python-docx、docx2txt、mammoth、pypandoc"
            if suffix == ".doc":
                engines_hint += "、antiword 或 LibreOffice"
            # 返回raw_text（即使为空），让调用者可以尝试通用解析器
            return MSDSParseResult(
                raw_text=text or "",
                success=False,
                message=f"未能提取到有效文本（可安装 {engines_hint} 以增强解析）",
            )

    parser = MSDSParser()
    result = parser.parse_text(text)
    result.raw_text = text
    
    # 即使parse_text返回success=False，只要有sections或product_name等，也标记为成功
    if result.sections or result.product_name or result.cas_numbers or result.ingredients:
        result.success = True
        msg = f"解析成功（{engine}"
        if table_count > 0:
            msg += f"，{table_count} 个表格"
        msg += "）"
        result.message = msg
    elif not result.success:
        # 如果解析失败，但至少提取到了文本，返回包含raw_text的结果
        result.raw_text = text
        result.message = f"已提取文本（{engine}），但未能识别到结构化MSDS内容"
    
    return result
