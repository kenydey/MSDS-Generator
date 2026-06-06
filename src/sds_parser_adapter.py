# -*- coding: utf-8 -*-
"""
SDS Parser 适配器：格式自适应、双语支持、多引擎 PDF 提取、可选 OCR。
提供统一接口，供 MSDS 生成程序「从 PDF 导入」使用。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 多引擎 PDF 文本提取
_PDFPLUMBER = _PYPDF2 = _PYMUPDF = _PDFMINER = None
try:
    import pdfplumber
    _PDFPLUMBER = pdfplumber
except ImportError:
    pass
try:
    import PyPDF2
    _PYPDF2 = PyPDF2
except ImportError:
    pass
try:
    import fitz  # PyMuPDF
    _PYMUPDF = fitz
except ImportError:
    pass
try:
    from pdfminer.high_level import extract_text as pdfminer_extract_text
    _PDFMINER = True
except ImportError:
    _PDFMINER = False
    pdfminer_extract_text = None

# 可选 OCR
_PYTESSERACT = _PIL = None
try:
    import pytesseract
    _PYTESSERACT = pytesseract
except ImportError:
    pass
try:
    from PIL import Image
    _PIL = Image
except ImportError:
    pass


def extract_pdf_text(path: Path) -> Tuple[str, int, str]:
    """
    多引擎 PDF 文本提取。顺序：pdfplumber → PyPDF2 → PyMuPDF → pdfminer.six。
    :return: (raw_text, page_count, engine_used)
    """
    path = Path(path)
    if not path.exists() or not path.suffix.lower() == ".pdf":
        return "", 0, ""

    text = ""
    pages = 0
    engine = ""

    if _PDFPLUMBER:
        try:
            with _PDFPLUMBER.open(path) as pdf:
                pages = len(pdf.pages)
                parts = []
                for p in pdf.pages:
                    t = p.extract_text()
                    if t:
                        parts.append(t)
                text = "\n".join(parts)
                engine = "pdfplumber"
        except Exception:
            pass

    if (not text or not text.strip()) and _PYPDF2:
        try:
            with open(path, "rb") as f:
                r = _PYPDF2.PdfReader(f)
                pages = len(r.pages)
                parts = []
                for p in r.pages:
                    t = p.extract_text()
                    if t:
                        parts.append(t)
                text = "\n".join(parts)
                engine = "PyPDF2"
        except Exception:
            pass

    if (not text or not text.strip()) and _PYMUPDF:
        try:
            doc = _PYMUPDF.open(path)
            pages = len(doc)
            parts = [doc.load_page(i).get_text() for i in range(pages)]
            doc.close()
            text = "\n".join(p for p in parts if p)
            engine = "PyMuPDF"
        except Exception:
            pass

    if (not text or not text.strip()) and _PDFMINER and pdfminer_extract_text:
        try:
            out = pdfminer_extract_text(str(path))
            text = (out or "").strip()
            if text:
                engine = "pdfminer"
                try:
                    if _PYPDF2:
                        with open(path, "rb") as f:
                            pages = len(_PYPDF2.PdfReader(f).pages)
                    else:
                        pages = 0
                except Exception:
                    pages = 0
        except Exception:
            pass

    return (text or "").strip(), pages, engine


def ocr_pdf_images(path: Path) -> str:
    """
    可选 OCR：将 PDF 转为图像后 OCR。需 pytesseract + Pillow + PyMuPDF，且系统安装 Tesseract。
    """
    if not _PYTESSERACT or not _PIL or not _PYMUPDF:
        return ""
    try:
        doc = _PYMUPDF.open(path)
        parts = []
        for i in range(len(doc)):
            page = doc.load_page(i)
            pix = page.get_pixmap(dpi=150, alpha=False)
            try:
                img = _PIL.Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            except Exception:
                buf = pix.tobytes("png")
                from io import BytesIO
                img = _PIL.Image.open(BytesIO(buf)).convert("RGB")
            s = _PYTESSERACT.image_to_string(img, lang="chi_sim+eng")
            if s and s.strip():
                parts.append(s.strip())
        doc.close()
        return "\n".join(parts)
    except Exception:
        return ""


def extract_pdf_text_with_ocr(path: Path) -> Tuple[str, int, str, bool]:
    """
    先多引擎提取文本；若无有效文本，尝试 OCR。
    :return: (raw_text, page_count, engine_used, used_ocr)
    """
    text, pages, engine = extract_pdf_text(path)
    used_ocr = False
    if not text or len(text.strip()) < 50:
        ocr_text = ocr_pdf_images(path)
        if ocr_text and len(ocr_text.strip()) > 20:
            text = ocr_text
            used_ocr = True
            engine = "pytesseract"
    return text, pages, engine, used_ocr


def parse_sds_pdf(path: str | Path) -> Any:
    """
    解析 MSDS/SDS PDF：多引擎提取 + 可选 OCR，再跑 MSDS 结构化解析。
    返回 MSDSParseResult，与 parse_msds_file 一致。
    """
    from .msds_parser import MSDSParser, MSDSParseResult

    path = Path(path)
    if not path.exists():
        return MSDSParseResult(success=False, message=f"文件不存在: {path}")
    if path.suffix.lower() != ".pdf":
        return MSDSParseResult(success=False, message="仅支持 PDF 文件")

    text, page_count, engine, used_ocr = extract_pdf_text_with_ocr(path)
    if not text or not text.strip():
        return MSDSParseResult(
            raw_text="",
            success=False,
            message="未能提取到有效文本（可为扫描版 PDF，请安装 pytesseract 与 Tesseract OCR 以支持 OCR）",
        )

    parser = MSDSParser()
    result = parser.parse_text(text)
    result.raw_text = text
    if result.success:
        result.message = f"解析成功（{engine}" + (" + OCR" if used_ocr else "") + f"，共 {page_count} 页）"
    return result
