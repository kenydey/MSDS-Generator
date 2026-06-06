# -*- coding: utf-8 -*-
"""中文轨道 PDF 解析：PyMuPDF4LLM + Camelot Lattice + pdfplumber 补丁（GB/T 标准）"""

from __future__ import annotations

import logging
import re

_log = logging.getLogger(__name__)
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .base import ParseResult

# 可选依赖
_pymupdf4llm_available = False
_camelot_available = False
try:
    import pymupdf4llm
    _pymupdf4llm_available = True
except ImportError:
    pass
try:
    import camelot
    _camelot_available = True
except ImportError:
    pass
try:
    import pdfplumber
except ImportError:
    pdfplumber = None
try:
    import pandas as pd
except ImportError:
    pd = None

# GB/T 16 章节正则（适配 Markdown ## 标题）
_GB_T_SECTION_PATTERNS: Dict[int, str] = {
    1: r"(?:^|\n)(?:#+\s*)?(?:第\s*1\s*部分|1)[\s\.:：、]+(?:化学品|Chemical)",
    2: r"(?:^|\n)(?:#+\s*)?(?:第\s*2\s*部分|2)[\s\.:：、]+(?:危险性|Hazard)",
    3: r"(?:^|\n)(?:#+\s*)?(?:第\s*3\s*部分|3)[\s\.:：、]+(?:成分|Composition)",
    4: r"(?:^|\n)(?:#+\s*)?(?:第\s*4\s*部分|4)[\s\.:：、]+(?:急救|First.*Aid)",
    5: r"(?:^|\n)(?:#+\s*)?(?:第\s*5\s*部分|5)[\s\.:：、]+(?:消防|Fire)",
    6: r"(?:^|\n)(?:#+\s*)?(?:第\s*6\s*部分|6)[\s\.:：、]+(?:泄漏|Accidental)",
    7: r"(?:^|\n)(?:#+\s*)?(?:第\s*7\s*部分|7)[\s\.:：、]+(?:操作|Handling)",
    8: r"(?:^|\n)(?:#+\s*)?(?:第\s*8\s*部分|8)[\s\.:：、]+(?:接触|Exposure)",
    9: r"(?:^|\n)(?:#+\s*)?(?:第\s*9\s*部分|9)[\s\.:：、]+(?:理化|Physical)",
    10: r"(?:^|\n)(?:#+\s*)?(?:第\s*10\s*部分|10)[\s\.:：、]+(?:稳定性|Stability)",
    11: r"(?:^|\n)(?:#+\s*)?(?:第\s*11\s*部分|11)[\s\.:：、]+(?:毒理学|Toxicological)",
    12: r"(?:^|\n)(?:#+\s*)?(?:第\s*12\s*部分|12)[\s\.:：、]+(?:生态|Ecological)",
    13: r"(?:^|\n)(?:#+\s*)?(?:第\s*13\s*部分|13)[\s\.:：、]+(?:废弃|Disposal)",
    14: r"(?:^|\n)(?:#+\s*)?(?:第\s*14\s*部分|14)[\s\.:：、]+(?:运输|Transport)",
    15: r"(?:^|\n)(?:#+\s*)?(?:第\s*15\s*部分|15)[\s\.:：、]+(?:法规|Regulatory)",
    16: r"(?:^|\n)(?:#+\s*)?(?:第\s*16\s*部分|16)[\s\.:：、]+(?:其他|Other)",
}


def _split_by_section_patterns(md_text: str, patterns: Dict[int, str]) -> Dict[int, str]:
    """按正则匹配切分 Markdown 文本为章节。"""
    if not md_text or not patterns:
        return {}
    positions: Dict[int, int] = {}
    for section_num, pat in patterns.items():
        try:
            m = re.search(pat, md_text, re.IGNORECASE)
            if m:
                positions[section_num] = m.start()
        except re.error:
            continue
    if not positions:
        return {}
    result: Dict[int, str] = {}
    sorted_nums = sorted(positions.keys())
    for i, section_num in enumerate(sorted_nums):
        start = positions[section_num]
        end = positions[sorted_nums[i + 1]] if i + 1 < len(sorted_nums) else len(md_text)
        block = md_text[start:end].strip()
        if block:
            result[section_num] = block
    return result


def stage_1_structure(
    pdf_path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Dict[int, str]:
    """第一阶段：PyMuPDF4LLM 全文结构化，返回 sections 骨架。"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    if not _pymupdf4llm_available:
        return {}
    _progress("阶段1: PyMuPDF4LLM 转 Markdown...")
    try:
        md_text = pymupdf4llm.to_markdown(str(pdf_path))
        if md_text and md_text.strip():
            sections = _split_by_section_patterns(md_text, _GB_T_SECTION_PATTERNS)
            _progress(f"阶段1: 识别到 {len(sections)} 个章节")
            return sections
    except Exception:
        pass
    return {}


def _extract_tables_fallback(
    pdf_path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """table_cascade_extractor 不可用时的本地级联：L1 pdfplumber → L2 Camelot → L3 img2table，Final 返回 L1。"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    ingredient_keywords = ("CAS", "浓度", "含量", "组分", "成分", "组分名称", "化学名称", "质量分数", "w/w", "wt.%")
    physchem_keywords = ("沸点", "熔点", "闪点", "Boiling", "Melting", "Flash", "密度", "Density")
    oel_keywords = ("职业接触限值", "OEL", "PC-TWA", "PC-STEL", "TWA", "STEL", "MAC", "限值", "时间加权", "短时间接触", "容许浓度", "TLV")

    def _valid(t: Any, kws: tuple) -> bool:
        if t is None or pd is None:
            return False
        try:
            s = t.to_string()
            return any(kw in s for kw in kws)
        except Exception:
            return False

    _progress("L1: pdfplumber 表格提取...")
    ingredients_df, physchem_df, oel_df = stage_3_patch(pdf_path, None, None, None, progress_callback=progress_callback)

    _progress("L2: Camelot 表格提取...")
    cam_ing, cam_phys, cam_oel = None, None, None
    try:
        cam_ing, cam_phys, cam_oel = stage_2_tables(pdf_path, progress_callback=progress_callback)
    except Exception as e:
        _log.debug("Camelot 不可用，跳过: %s", e)

    if cam_ing is not None and not _valid(ingredients_df, ingredient_keywords):
        ingredients_df = cam_ing
    if cam_phys is not None and not _valid(physchem_df, physchem_keywords):
        physchem_df = cam_phys
    if cam_oel is not None and not _valid(oel_df, oel_keywords):
        oel_df = cam_oel

    try:
        from img2table.document import PDF as Img2TablePDF
        _progress("L3: img2table 表格提取...")
        for page_idx in range(min(8, 20)):
            try:
                doc = Img2TablePDF(pdf_path, pages=[page_idx], pdf_text_extraction=True)
                extracted = doc.extract_tables(ocr=None)
                tables = extracted.get(page_idx, [])
                for tbl in tables:
                    try:
                        df = getattr(tbl, "df", None)
                        if df is None or (pd is not None and df.empty):
                            continue
                        s = df.to_string()
                        if (ingredients_df is None or not _valid(ingredients_df, ingredient_keywords)) and any(kw in s for kw in ingredient_keywords):
                            ingredients_df = df
                        if (physchem_df is None or not _valid(physchem_df, physchem_keywords)) and any(kw in s for kw in physchem_keywords):
                            physchem_df = df
                        if (oel_df is None or not _valid(oel_df, oel_keywords)) and any(kw in s for kw in oel_keywords):
                            oel_df = df
                    except Exception:
                        continue
            except Exception:
                continue
    except ImportError:
        pass
    except Exception as e:
        _log.debug("img2table 不可用，跳过: %s", e)

    return ingredients_df, physchem_df, oel_df


def stage_2_tables(
    pdf_path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """第二阶段：Camelot Lattice 表格提取。返回 (ingredients_df, physchem_df, oel_df)。"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    if not _camelot_available or pd is None:
        return None, None, None
    _progress("阶段2: Camelot 表格提取...")
    ingredients_df = None
    physchem_df = None
    oel_df = None
    try:
        tables = camelot.read_pdf(str(pdf_path), pages="1-8", flavor="lattice", line_scale=40)
        physchem_keywords = ("沸点", "熔点", "闪点", "Boiling", "Melting", "Flash", "密度", "Density")
        ingredient_keywords = (
            "CAS", "浓度", "含量", "组分", "成分", "组分名称", "化学名称",
            "质量分数", "w/w", "wt.%", "chinese", "english", "concentration",
        )
        oel_keywords = (
            "职业接触限值", "OEL", "PC-TWA", "PC-STEL", "TWA", "STEL", "MAC",
            "限值", "组分", "Occupational", "时间加权", "短时间接触", "容许浓度",
            "TLV-TWA", "TLV-STEL",
        )
        oel_secondary = (
            "职业接触", "OEL", "PC-TWA", "TWA", "限值", "时间加权", "短时间接触", "TLV",
        )
        for table in tables:
            try:
                df = table.df
                table_str = df.to_string()
                if any(kw in table_str for kw in ingredient_keywords):
                    if ingredients_df is None:
                        ingredients_df = df.replace(r"\n", "", regex=True).copy()
                if any(kw in table_str for kw in physchem_keywords):
                    if physchem_df is None:
                        physchem_df = df.replace(r"\n", "", regex=True).copy()
                if any(kw in table_str for kw in oel_keywords) and any(kw in table_str for kw in oel_secondary):
                    if oel_df is None:
                        oel_df = df.replace(r"\n", "", regex=True).copy()
            except Exception:
                continue
    except Exception as e:
        err_msg = str(e)
        if "ghostscript" in err_msg.lower() or "Ghostscript" in err_msg:
            _log.warning("Camelot 需要 Ghostscript，请将 ghostscript/bin 加入 PATH：%s", e)
    if ingredients_df is not None or physchem_df is not None or oel_df is not None:
        _progress("阶段2: 表格提取完成")
    return ingredients_df, physchem_df, oel_df


def stage_3_patch(
    pdf_path: Path,
    ingredients_df: Optional[Any],
    physchem_df: Optional[Any],
    oel_df: Optional[Any] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """第三阶段：pdfplumber 补丁（L1 模拟 Lattice：lines 优先，text 兜底），处理无边框表格。"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    if not pdfplumber or pd is None:
        return ingredients_df, physchem_df, oel_df
    _progress("阶段3: pdfplumber 补丁（无边框表格）...")
    ingredient_keywords = ("CAS", "浓度", "含量", "组分", "成分", "组分名称", "化学名称", "质量分数", "w/w", "wt.%")
    physchem_keywords = ("沸点", "熔点", "闪点", "Boiling", "Melting")
    oel_keywords = ("职业接触限值", "OEL", "PC-TWA", "PC-STEL", "TWA", "STEL", "MAC", "限值", "时间加权", "短时间接触", "容许浓度", "TLV-TWA", "TLV-STEL")
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages[:8]:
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
                    try:
                        tbs = page.extract_tables()
                    except Exception:
                        tbs = []
                if not tbs:
                    continue
                for table in tbs:
                    if not table or not any(c for row in table for c in row):
                        continue
                    table_str = " ".join(str(c or "") for row in table for c in row)
                    if ingredients_df is None and any(kw in table_str for kw in ingredient_keywords):
                        ingredients_df = pd.DataFrame(table)
                    if physchem_df is None and any(kw in table_str for kw in physchem_keywords):
                        physchem_df = pd.DataFrame(table)
                    if oel_df is None and any(kw in table_str for kw in oel_keywords):
                        oel_df = pd.DataFrame(table)
    except Exception:
        pass
    return ingredients_df, physchem_df, oel_df


def _df_to_ingredients(ingredients_df: Any) -> List[Dict[str, str]]:
    """将成分 DataFrame 转为 [{chinese_name, english_name, cas_number, concentration}, ...]"""
    if ingredients_df is None or pd is None:
        return []
    try:
        rows = ingredients_df.values.tolist()
    except Exception:
        return []
    if not rows:
        return []
    header = [str(c or "").strip().lower() for c in rows[0]]
    col_map: Dict[str, int] = {}
    for i, h in enumerate(header):
        if "中文" in h or "chinese" in h or "名称" in h or "组分名称" in h or "化学名称" in h or "物质名称" in h or "物质" in h:
            col_map["chinese"] = i
        elif "英文" in h or "english" in h or "chemical name" in h or "substance" in h or "component" in h:
            col_map["english"] = i
        elif "cas" in h or "cas号" in h or "cas no" in h or "cas#" in h:
            col_map["cas"] = i
        elif "浓度" in h or "含量" in h or "content" in h or "concentration" in h or "%" in h or "质量分数" in h or "w/w" in h or "wt.%" in h or "w/w%" in h or "含量%" in h or "含量(%)" in h:
            col_map["concentration"] = i
    out: List[Dict[str, str]] = []
    data_start = 1
    for row in rows[data_start:]:
        if not row or not any(str(c) for c in row):
            continue
        row = [str(c or "").strip() for c in row]
        chinese = row[col_map["chinese"]] if "chinese" in col_map and col_map["chinese"] < len(row) else ""
        english = row[col_map["english"]] if "english" in col_map and col_map["english"] < len(row) else ""
        cas = row[col_map["cas"]] if "cas" in col_map and col_map["cas"] < len(row) else ""
        concentration = row[col_map["concentration"]] if "concentration" in col_map and col_map["concentration"] < len(row) else ""
        if not col_map:
            chinese = row[0] if len(row) > 0 else ""
            english = row[1] if len(row) > 1 else ""
            cas = row[2] if len(row) > 2 else ""
            concentration = row[3] if len(row) > 3 else ""
        if chinese or english or cas:
            out.append({
                "chinese_name": chinese,
                "english_name": english,
                "cas_number": cas,
                "concentration": concentration,
            })
    return out


def _df_to_oel_rows(oel_df: Any) -> List[List[str]]:
    """将 OEL DataFrame 转为 [[comp, cas, limit, typ, remark], ...]。"""
    if oel_df is None or pd is None:
        return []
    try:
        rows = oel_df.values.tolist()
    except Exception:
        return []
    if not rows:
        return []
    header = [str(c or "").strip() for c in rows[0]]
    col_map: Dict[str, int] = {}
    for i, h in enumerate(header):
        h_lower = h.lower()
        if "组分" in h or "comp" in h_lower or "物质" in h or "组分名称" in h or "化学名称" in h or "物质名称" in h or "component" in h_lower:
            col_map["comp"] = i
        elif "cas" in h_lower or "cas号" in h or "cas no" in h or "cas#" in h:
            col_map["cas"] = i
        elif "限值" in h or "limit" in h_lower or "twa" in h_lower or "stel" in h_lower or "pc-twa" in h_lower or "pc-stel" in h_lower or "时间加权" in h or "短时间接触" in h or "容许浓度" in h:
            if "stel" in h_lower or "短时间" in h:
                col_map["stel"] = i
                if "limit" not in col_map:
                    col_map["limit"] = i
            else:
                col_map["limit"] = i
        elif "类型" in h or "type" in h_lower or "备注类型" in h:
            col_map["typ"] = i
        elif "备注" in h or "remark" in h_lower or "note" in h_lower:
            col_map["remark"] = i
    out: List[List[str]] = []
    for row in rows[1:]:
        if not row or not any(str(c) for c in row):
            continue
        row = [str(c or "").strip() for c in row]
        comp = row[col_map["comp"]] if "comp" in col_map and col_map["comp"] < len(row) else (row[0] if row else "")
        cas = row[col_map["cas"]] if "cas" in col_map and col_map["cas"] < len(row) else (row[1] if len(row) > 1 else "")
        limit_val = row[col_map["limit"]] if "limit" in col_map and col_map["limit"] < len(row) else (row[2] if len(row) > 2 else "")
        stel_val = row[col_map["stel"]] if "stel" in col_map and col_map["stel"] < len(row) else ""
        limit = f"{limit_val} / PC-STEL: {stel_val}" if limit_val and stel_val else (limit_val or stel_val)
        typ = row[col_map["typ"]] if "typ" in col_map and col_map["typ"] < len(row) else (row[3] if len(row) > 3 else "")
        remark = row[col_map["remark"]] if "remark" in col_map and col_map["remark"] < len(row) else (row[4] if len(row) > 4 else "")
        if comp or cas or limit:
            out.append([comp, cas, limit, typ, remark])
    return out


def _df_to_physchem_form_data(physchem_df: Any) -> Dict[str, str]:
    """将理化性质 DataFrame 转为 form_data 键值。"""
    if physchem_df is None or pd is None:
        return {}
    out: Dict[str, str] = {}
    try:
        rows = physchem_df.values.tolist()
    except Exception:
        return {}
    keyword_map = {
        "沸点": "沸点", "boiling": "沸点", "熔点": "熔点", "melting": "熔点",
        "闪点": "闪点", "flash": "闪点", "密度": "密度", "density": "密度",
        "外观": "外观", "appearance": "外观", "气味": "气味", "ph": "pH值", "溶解": "溶解性",
    }
    for row in rows:
        if not row or len(row) < 2:
            continue
        header = str(row[0] or "").strip()
        value = str(row[1] if len(row) > 1 else "").strip()
        if not header or not value:
            continue
        for kw, field in keyword_map.items():
            if kw.lower() in header.lower():
                if field not in out or not out[field]:
                    out[field] = value
                break
    return out


def parse_chinese_pdf(
    path: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Optional[ParseResult]:
    """第四阶段：合并输出。解析 GB/T 中文 MSDS，返回 ParseResult 或 None。"""
    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    if not path.exists():
        return None
    sections: Dict[int, str] = {}
    raw_text = ""
    form_data: Dict[str, Any] = {}

    if _pymupdf4llm_available:
        sections = stage_1_structure(path, progress_callback=progress_callback)
        try:
            raw_text = pymupdf4llm.to_markdown(str(path))
        except Exception:
            raw_text = ""

    if not raw_text and pdfplumber:
        try:
            with pdfplumber.open(path) as pdf:
                parts = [p.extract_text() or "" for p in pdf.pages]
                raw_text = "\n".join(parts)
        except Exception:
            pass

    if not sections and raw_text:
        from .pdf_parser import _SECTION_PATTERNS as _PATTERNS
        lines = raw_text.split("\n")
        positions: Dict[int, int] = {}
        for section_num, patterns in _PATTERNS:
            if section_num in positions:
                continue
            for pat in patterns:
                try:
                    prog = re.compile(pat, re.IGNORECASE)
                    for i, line in enumerate(lines):
                        if prog.search(line):
                            positions[section_num] = i
                            break
                    if section_num in positions:
                        break
                except re.error:
                    continue
        if positions:
            sorted_nums = sorted(positions.keys())
            for i, section_num in enumerate(sorted_nums):
                start = positions[section_num]
                end = positions[sorted_nums[i + 1]] if i + 1 < len(sorted_nums) else len(lines)
                block = "\n".join(lines[start:end]).strip()
                if block:
                    sections[section_num] = block

    if sections:
        try:
            from ..keyword_extractor import extract_fields_from_text_with_sources
            from ..pdf_import_constants import GHS_SECTION_NAMES_ZH, SECTION_FIELDS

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
                            _trunc = str(v).strip()
                            if len(_trunc) > 50:
                                _trunc = _trunc[:50] + "..."
                            _progress(f"  解析 {f}: 从原文提取 -> {_trunc}")
            if not form_data:
                from ..keyword_extractor import extract_fields_from_text
                full_text = "\n\n".join(sections.values())
                form_data = extract_fields_from_text(full_text) or {}
        except Exception:
            if sections:
                try:
                    from ..keyword_extractor import extract_fields_from_text
                    full_text = "\n\n".join(sections.values())
                    form_data = extract_fields_from_text(full_text) or {}
                except Exception:
                    pass
    if not form_data and raw_text:
        try:
            from ..keyword_extractor import extract_fields_from_text
            form_data = extract_fields_from_text(raw_text) or {}
        except Exception:
            pass

    _progress("表格提取（L1 pdfplumber → L2 Camelot → L3 img2table）...")
    try:
        from .table_cascade_extractor import extract_tables_cascade
        ingredients_df, physchem_df, oel_df = extract_tables_cascade(path, progress_callback=progress_callback)
    except ImportError:
        ingredients_df, physchem_df, oel_df = _extract_tables_fallback(path, progress_callback)

    ingredients = _df_to_ingredients(ingredients_df)
    oel_rows = _df_to_oel_rows(oel_df)
    _log.debug("chinese_pdf_pipeline: ingredients=%d, oel_rows=%d", len(ingredients or []), len(oel_rows or []))
    physchem_data = _df_to_physchem_form_data(physchem_df)
    for k, v in physchem_data.items():
        if v and (k not in form_data or not form_data[k]):
            form_data[k] = v

    if ingredients:
        if "成分信息" not in form_data:
            form_data["成分信息"] = ""
        for ing in ingredients:
            parts = [ing.get("chinese_name", ""), ing.get("english_name", ""), ing.get("cas_number", ""), ing.get("concentration", "")]
            form_data["成分信息"] += " | ".join(str(p) for p in parts if p) + "\n"

    if not form_data and not sections:
        return None

    meta: Dict[str, Any] = {
        "sections": sections,
        "ingredients": ingredients,
        "oel_rows": oel_rows,
        "source": "chinese_gbt",
    }
    return ParseResult(
        raw_text=raw_text,
        form_data=form_data,
        success=True,
        message="中文轨道解析成功",
        meta=meta,
    )


def is_chinese_pipeline_available() -> bool:
    """检查中文流水线依赖是否可用。"""
    return _pymupdf4llm_available or _camelot_available
