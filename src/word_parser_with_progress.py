# -*- coding: utf-8 -*-
"""Word 解析（带进度回调）：支持 .doc/.docx，COM 转换旧格式，实时进度反馈；Word 表格解析增强 CAS/浓度"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .word_com_converter import convert_doc_to_docx, is_com_available


def _parse_ingredients_table(rows: List[List[str]]) -> List[Dict[str, str]]:
    """解析成分表：根据表头识别列，返回 [{chinese_name, english_name, cas_number, concentration}, ...]"""
    if not rows:
        return []
    header = [str(c or "").strip().lower() for c in rows[0]]
    col_map: Dict[str, int] = {}
    for i, h in enumerate(header):
        if "英文" in h or "english" in h or "chemical name" in h or "substance" in h or "component" in h:
            col_map["english"] = i
        elif "中文" in h or "chinese" in h or "名称" in h or "组分名称" in h or "化学名称" in h or "物质名称" in h or "物质" in h:
            col_map["chinese"] = i
        elif "cas" in h or "cas号" in h or "cas no" in h or "cas#" in h:
            col_map["cas"] = i
        elif "浓度" in h or "含量" in h or "content" in h or "concentration" in h or "%" in h or "质量分数" in h or "w/w" in h or "wt.%" in h or "w/w%" in h or "含量%" in h or "含量(%)" in h:
            col_map["concentration"] = i
    out: List[Dict[str, str]] = []
    data_start = 1 if len(header) > 1 and any(h for h in header) else 0
    for row in rows[data_start:]:
        if not row or not any(c for c in row):
            continue
        chinese = str(row[col_map["chinese"]] or "").strip() if "chinese" in col_map else ""
        english = str(row[col_map["english"]] or "").strip() if "english" in col_map else ""
        cas = str(row[col_map["cas"]] or "").strip() if "cas" in col_map else ""
        concentration = str(row[col_map["concentration"]] or "").strip() if "concentration" in col_map else ""
        if not col_map:
            chinese = str(row[0] or "").strip()
            english = str(row[1] or "").strip() if len(row) > 1 else ""
            cas = str(row[2] or "").strip() if len(row) > 2 else ""
            concentration = str(row[3] or "").strip() if len(row) > 3 else ""
        if chinese or english or cas:
            out.append({"chinese_name": chinese, "english_name": english, "cas_number": cas, "concentration": concentration})
    return out


def _parse_oel_table(rows: List[List[str]]) -> List[List[str]]:
    """解析 OEL 表：返回 [[comp, cas, limit, typ, remark], ...]"""
    if not rows:
        return []
    header = [str(c or "").strip() for c in rows[0]]
    col_map: Dict[str, int] = {}
    for i, h in enumerate(header):
        h_lower = h.lower()
        if "组分" in h or "comp" in h_lower or "物质" in h or "组分名称" in h or "化学名称" in h or "component" in h_lower:
            col_map["comp"] = i
        elif "cas" in h_lower or "cas号" in h or "cas no" in h or "cas#" in h:
            col_map["cas"] = i
        elif "限值" in h or "limit" in h_lower or "twa" in h_lower or "stel" in h_lower or "pc-twa" in h_lower or "pc-stel" in h_lower or "时间加权" in h or "短时间接触" in h or "容许浓度" in h:
            col_map["limit"] = col_map.get("limit", i)
            if "stel" in h_lower or "短时间" in h:
                col_map["stel"] = i
        elif "类型" in h or "type" in h_lower or "备注类型" in h:
            col_map["typ"] = i
        elif "备注" in h or "remark" in h_lower or "note" in h_lower:
            col_map["remark"] = i
    out: List[List[str]] = []
    data_start = 1
    for row in rows[data_start:]:
        if not row or not any(c for c in row):
            continue
        comp = str(row[col_map["comp"]] or "").strip() if "comp" in col_map else str(row[0] or "").strip()
        cas = str(row[col_map["cas"]] or "").strip() if "cas" in col_map else (str(row[1] or "").strip() if len(row) > 1 else "")
        limit_val = str(row[col_map["limit"]] or "").strip() if "limit" in col_map else (str(row[2] or "").strip() if len(row) > 2 else "")
        stel_val = str(row[col_map["stel"]] or "").strip() if "stel" in col_map else ""
        limit = f"{limit_val} / PC-STEL: {stel_val}" if limit_val and stel_val else (limit_val or stel_val)
        typ = str(row[col_map["typ"]] or "").strip() if "typ" in col_map else (str(row[3] or "").strip() if len(row) > 3 else "")
        remark = str(row[col_map["remark"]] or "").strip() if "remark" in col_map else (str(row[4] or "").strip() if len(row) > 4 else "")
        if comp or cas or limit:
            out.append([comp, cas, limit, typ, remark])
    return out


def _extract_tables_from_docx(docx_path: Path) -> List[List[List[str]]]:
    """从 docx 提取所有表格为 List[List[List[str]]]（每个表格为行列表）"""
    try:
        from docx import Document
        doc = Document(docx_path)
        tables = []
        for table in doc.tables:
            rows = []
            for row in table.rows:
                cells = [str(c.text or "").strip() for c in row.cells]
                rows.append(cells)
            if rows:
                tables.append(rows)
        return tables
    except Exception:
        return []


def _msds_result_to_preview_format(result: Any) -> Dict[str, Any]:
    """将 MSDSParseResult 转为 ImportPreviewDialog 所需格式"""
    form_data: Dict[str, Any] = {}
    sections: Dict[int, str] = {}
    ingredients: List[Dict[str, str]] = list(result.ingredients) if result.ingredients else []
    oel_rows: List[List[str]] = []

    for sec_num, sec_data in (result.sections or {}).items():
        if isinstance(sec_data, dict):
            parts = []
            for k, v in sec_data.items():
                if v is not None and str(v).strip():
                    form_data[k] = str(v).strip()
                    parts.append(f"{k}: {v}")
            if parts:
                sections[sec_num] = "\n".join(parts)
        elif sec_data:
            sections[sec_num] = str(sec_data)

    if result.product_name and "产品名称" not in form_data:
        form_data["产品名称"] = result.product_name

    field_sources: Dict[int, Dict[str, str]] = {}
    if hasattr(result, "field_sources") and result.field_sources:
        field_sources = dict(result.field_sources)

    return {
        "success": bool(result.sections or result.product_name or result.ingredients or result.cas_numbers),
        "message": result.message or "",
        "form_data": form_data,
        "raw_text": result.raw_text or "",
        "meta": {
            "sections": sections,
            "ingredients": ingredients,
            "oel_rows": oel_rows,
            "field_sources": field_sources,
        },
    }


def parse_word_msds_with_progress(
    path: Path,
    progress_callback: Callable[[str], None],
) -> Dict[str, Any]:
    """
    解析 Word MSDS 文档，带进度回调。

    :param path: .doc 或 .docx 文件路径
    :param progress_callback: 进度回调，接收进度文案
    :return: 与 parse_uploaded_file 一致：success, form_data, raw_text, meta（含 sections, ingredients, oel_rows）
    """
    path = Path(path).resolve()
    if not path.exists():
        return {"success": False, "message": f"文件不存在: {path}", "form_data": {}, "raw_text": "", "meta": {}}

    suffix = path.suffix.lower()
    if suffix not in (".doc", ".docx"):
        return {"success": False, "message": "仅支持 Word 文件 (.doc, .docx)", "form_data": {}, "raw_text": "", "meta": {}}

    progress_callback("正在启动 Word 转换引擎...")
    parse_path: Optional[Path] = None
    temp_docx: Optional[Path] = None

    if suffix == ".doc" and is_com_available():
        progress_callback("正在将 .doc 转换为 .docx...")
        temp_docx = convert_doc_to_docx(path)
        if temp_docx and temp_docx.exists():
            parse_path = temp_docx
        else:
            temp_docx = None

    if parse_path is None:
        parse_path = path

    try:
        from .msds_parser import MSDSParser, MSDSParseResult
        from .word_msds_adapter import extract_word_text

        for i in range(1, 17):
            progress_callback(f"正在解析第 {i} 部分...")

        text, table_count, engine, meta = extract_word_text(parse_path)
        if not text or len(text.strip()) < 20:
            try:
                from .parsers.doc_parser import DocParser
                parser = DocParser()
                pr = parser.parse(parse_path)
                if pr.success and pr.raw_text and len(pr.raw_text.strip()) >= 20:
                    text = pr.raw_text
                    engine = "DocParser"
            except Exception:
                pass

        if not text or len(text.strip()) < 20:
            return {
                "success": False,
                "message": "未能提取到有效文本",
                "form_data": {},
                "raw_text": text or "",
                "meta": {},
            }

        msds_parser = MSDSParser()
        result = msds_parser.parse_text(text)
        result.raw_text = text
        if result.sections or result.product_name or result.cas_numbers or result.ingredients:
            result.success = True
            result.message = f"解析成功（{engine}" + (f"，{table_count} 个表格" if table_count > 0 else "") + "）"
        else:
            result.message = f"已提取文本（{engine}），但未能识别到结构化 MSDS 内容"

        out = _msds_result_to_preview_format(result)
        out["meta"]["sections"] = out["meta"].get("sections", {})
        out["meta"]["ingredients"] = out["meta"].get("ingredients", [])
        out["meta"]["oel_rows"] = out["meta"].get("oel_rows", [])

        tables = _extract_tables_from_docx(parse_path)
        ing_keywords = ("cas", "浓度", "含量", "组分", "成分", "化学名称", "concentration")
        oel_keywords = ("twa", "stel", "限值", "职业接触", "pc-twa", "pc-stel", "时间加权", "短时间接触")
        for tbl in tables:
            if not tbl or len(tbl) < 2:
                continue
            header_str = " ".join(str(c) for row in tbl[:2] for c in row).lower()
            if any(kw in header_str for kw in ing_keywords):
                parsed = _parse_ingredients_table(tbl)
                if parsed:
                    out["meta"]["ingredients"] = parsed
            if any(kw in header_str for kw in oel_keywords):
                parsed = _parse_oel_table(tbl)
                if parsed:
                    out["meta"]["oel_rows"] = parsed

        return out
    finally:
        if temp_docx and temp_docx.exists():
            try:
                os.remove(temp_docx)
            except Exception:
                pass
