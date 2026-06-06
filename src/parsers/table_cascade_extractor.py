# -*- coding: utf-8 -*-
"""四级级联表格提取器：Plumber → Camelot → img2table，按页遍历直到第九部分"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

# 可选依赖
try:
    import pdfplumber
except ImportError:
    pdfplumber = None
try:
    import camelot
    _camelot_available = True
except ImportError:
    _camelot_available = False
try:
    from img2table.document import PDF as Img2TablePDF
    _img2table_available = True
except ImportError:
    _img2table_available = False
try:
    import pandas as pd
except ImportError:
    pd = None

# 第九部分标题正则（用于判定停止页）
_SECTION9_PATTERNS = [
    r"第九部分\s*[：:]\s*理化",
    r"第\s*9\s*部分\s*[：:]\s*理化",
    r"9\.\s*Physical.*Chemical",
    r"9\.\s*理化",
]

# Valid Table 关键词
_INGREDIENT_KEYWORDS = (
    "CAS", "浓度", "含量", "组分", "成分", "组分名称", "化学名称",
    "质量分数", "w/w", "wt.%", "chinese", "english", "concentration",
)
_OEL_KEYWORDS = (
    "职业接触限值", "OEL", "PC-TWA", "PC-STEL", "TWA", "STEL", "MAC",
    "限值", "时间加权", "短时间接触", "容许浓度", "TLV",
)
_PHYSCHEM_KEYWORDS = ("沸点", "熔点", "闪点", "Boiling", "Melting", "Flash", "密度", "Density")


def _get_pages_until_section9(pdf_path: Path) -> int:
    """返回需扫描的页数：直到检索到第九部分或到达该部分。至少 5 页，最多 20 页。"""
    if not pdfplumber or not pdf_path.exists():
        return 5
    try:
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages[:20]):
                text = page.extract_text() or ""
                for pat in _SECTION9_PATTERNS:
                    try:
                        if re.search(pat, text, re.IGNORECASE):
                            return min(i + 1, 20)
                    except re.error:
                        continue
            return min(max(total, 5), 20)
    except Exception:
        return 5


def _is_valid_ingredient_table(table_str: str) -> bool:
    return any(kw in table_str for kw in _INGREDIENT_KEYWORDS)


def _is_valid_oel_table(table_str: str) -> bool:
    """放宽验证：满足任一 OEL 相关关键词即可。"""
    return any(kw in table_str for kw in _OEL_KEYWORDS)


def _is_valid_physchem_table(table_str: str) -> bool:
    return any(kw in table_str for kw in _PHYSCHEM_KEYWORDS)


def _list_to_df(rows: List[List[str]]) -> Optional[Any]:
    """将 List[List[str]] 转为 DataFrame。"""
    if not pd or not rows or not any(row and any(c for c in row if c) for row in rows):
        return None
    try:
        return pd.DataFrame(rows)
    except Exception:
        return None


def _plumber_extract_page(pdf_path: Path, page_idx: int) -> List[Any]:
    """Level 1: pdfplumber 提取单页表格（模拟 Lattice：lines 优先，text 兜底），返回 [DataFrame, ...]。"""
    if not pdfplumber or pd is None:
        return []
    result: List[Any] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            if page_idx >= len(pdf.pages):
                return []
            page = pdf.pages[page_idx]
            tbs = None
            try:
                tbs = page.extract_tables({
                    "vertical_strategy": "lines",
                    "horizontal_strategy": "lines",
                    "snap_tolerance": 3,
                })
            except Exception:
                pass
            if not tbs or not any(tb for tb in tbs if tb):
                try:
                    tbs = page.extract_tables({
                        "vertical_strategy": "text",
                        "horizontal_strategy": "text",
                        "snap_tolerance": 3,
                    })
                except Exception:
                    pass
            if not tbs or not any(tb for tb in tbs if tb):
                tbs = page.extract_tables()
            for tb in tbs or []:
                if tb and any(c for row in tb for c in row if c):
                    df = _list_to_df([[str(c or "").strip() for c in row] for row in tb])
                    if df is not None:
                        result.append(df)
    except Exception:
        pass
    return result


def _camelot_extract_page(pdf_path: Path, page_idx: int) -> List[Any]:
    """Level 2: Camelot 提取单页表格，返回 [DataFrame, ...]。"""
    if not _camelot_available or pd is None:
        return []
    result: List[Any] = []
    try:
        page_str = str(page_idx + 1)
        tables = camelot.read_pdf(str(pdf_path), pages=page_str, flavor="lattice", line_scale=40)
        for table in tables:
            try:
                df = table.df
                if df is not None and not df.empty:
                    try:
                        df = df.replace(r"\n", "", regex=True)
                    except Exception:
                        pass
                    result.append(df)
            except Exception:
                continue
    except Exception:
        pass
    return result


def _img2table_extract_page(pdf_path: Path, page_idx: int) -> List[Any]:
    """Level 3: img2table 提取单页表格，返回 [DataFrame, ...]。ocr=None 无结果时尝试 pytesseract（扫描件）。"""
    if not _img2table_available or pd is None:
        return []
    result: List[Any] = []
    try:
        doc = Img2TablePDF(pdf_path, pages=[page_idx], pdf_text_extraction=True)
        extracted = doc.extract_tables(ocr=None)
        tables = extracted.get(page_idx, [])
        for tbl in tables:
            try:
                df = getattr(tbl, "df", None)
                if df is not None and not df.empty:
                    result.append(df)
            except Exception:
                continue
    except Exception:
        pass
    if not result:
        try:
            doc = Img2TablePDF(pdf_path, pages=[page_idx], pdf_text_extraction=True)
            extracted = doc.extract_tables(ocr="pytesseract")
            tables = extracted.get(page_idx, [])
            for tbl in tables:
                try:
                    df = getattr(tbl, "df", None)
                    if df is not None and not df.empty:
                        result.append(df)
                except Exception:
                    continue
        except Exception:
            pass
    return result


def _extract_one_type(
    pdf_path: Path,
    table_type: str,
    max_pages: int,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[Any], Optional[Any]]:
    """
    对某一表类型执行级联提取。
    table_type: "ingredient" | "oel" | "physchem"
    返回 (valid_df, fallback_df)。valid_df 为通过验证的结果，fallback_df 为 L1 兜底。
    """
    if pd is None:
        return None, None
    is_valid = _is_valid_ingredient_table if table_type == "ingredient" else (
        _is_valid_oel_table if table_type == "oel" else _is_valid_physchem_table
    )
    fallback_df: Optional[Any] = None
    type_names = {"ingredient": "成分表", "oel": "职业接触限值表", "physchem": "理化性质表"}
    name = type_names.get(table_type, table_type)
    reported_l2 = reported_l3 = False

    for page_idx in range(max_pages):
        if page_idx == 0 and progress_callback:
            progress_callback(f"表格提取: {name} L1 pdfplumber...")
        for df in _plumber_extract_page(pdf_path, page_idx):
            try:
                table_str = df.to_string()
            except Exception:
                continue
            if fallback_df is None:
                fallback_df = df
            if is_valid(table_str):
                return df, fallback_df

        if _camelot_available:
            if progress_callback and not reported_l2:
                progress_callback(f"表格提取: {name} L2 Camelot...")
                reported_l2 = True
            for df in _camelot_extract_page(pdf_path, page_idx):
                try:
                    table_str = df.to_string()
                except Exception:
                    continue
                if is_valid(table_str):
                    return df, fallback_df

        if _img2table_available:
            if progress_callback and not reported_l3:
                progress_callback(f"表格提取: {name} L3 img2table...")
                reported_l3 = True
            for df in _img2table_extract_page(pdf_path, page_idx):
                try:
                    table_str = df.to_string()
                except Exception:
                    continue
                if is_valid(table_str):
                    return df, fallback_df

    return None, fallback_df


def extract_tables_cascade(
    pdf_path: Path,
    max_pages: Optional[int] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """
    四级级联表格提取。返回 (ingredients_df, physchem_df, oel_df)。
    页数由 _get_pages_until_section9 动态确定，或由 max_pages 指定。
    progress_callback: 可选，在 L1/L2/L3 切换时输出进度信息。
    """
    if not pdf_path.exists() or pd is None:
        return None, None, None
    n = max_pages if max_pages is not None else _get_pages_until_section9(pdf_path)
    n = max(5, min(n, 20))

    ingredients_df: Optional[Any] = None
    physchem_df: Optional[Any] = None
    oel_df: Optional[Any] = None

    valid_ing, fallback_ing = _extract_one_type(pdf_path, "ingredient", n, progress_callback)
    ingredients_df = valid_ing if valid_ing is not None else fallback_ing

    valid_oel, fallback_oel = _extract_one_type(pdf_path, "oel", n, progress_callback)
    oel_df = valid_oel if valid_oel is not None else fallback_oel

    valid_phys, fallback_phys = _extract_one_type(pdf_path, "physchem", n, progress_callback)
    physchem_df = valid_phys if valid_phys is not None else fallback_phys

    return ingredients_df, physchem_df, oel_df
