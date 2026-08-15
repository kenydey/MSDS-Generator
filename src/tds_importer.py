# -*- coding: utf-8 -*-
"""TDS 文件导入：Word 结构化 + PDF/文本分段解析"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .tds_section_aliases import (
    TDS_SECTION_TITLES,
    find_section_positions,
    get_canonical_title,
    match_section_key,
    normalize_section_heading,
)
from .tds_table_parser import try_migrate_text_field_to_table

try:
    from docx import Document
except ImportError:
    Document = None

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import PyPDF2
except ImportError:
    PyPDF2 = None


@dataclass
class TdsImportResult:
    success: bool
    message: str = ""
    product_name: str = ""
    version: str = ""
    revision_date: str = ""
    sections: Dict[str, List[Dict[str, str]]] = field(default_factory=dict)
    matched_sections: List[str] = field(default_factory=list)
    raw_text: str = ""
    engine: str = ""


def _empty_sections() -> Dict[str, List[Dict[str, str]]]:
    out = {}
    for i, title in enumerate(TDS_SECTION_TITLES, start=1):
        out[f"section{i}"] = []
    return out


def _extract_metadata(text: str) -> tuple[str, str, str]:
    product_name = ""
    version = ""
    revision_date = ""

    ver_m = re.search(
        r"版本\s*[:：]\s*([\d.]+)\s*[|｜]\s*修订日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})",
        text,
    )
    if ver_m:
        version = ver_m.group(1).strip()
        revision_date = ver_m.group(2).strip()

    if not version:
        vm = re.search(r"版本\s*[:：]\s*([\d.]+)", text)
        if vm:
            version = vm.group(1).strip()
    if not revision_date:
        dm = re.search(r"修订日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})", text)
        if dm:
            revision_date = dm.group(1).strip()

    tds_m = re.search(r"产品使用说明书\s*[\(（]?\s*TDS\s*[\)）]?", text)
    if tds_m:
        after = text[tds_m.end(): tds_m.end() + 200]
        for line in after.split("\n"):
            line = line.strip()
            if not line:
                continue
            if "版本" in line or "修订日期" in line:
                continue
            if len(line) < 80 and "产品使用说明书" not in line:
                product_name = line
                break

    return product_name, version, revision_date


def _clean_section_body(body: str, section_key: str) -> str:
    lines = []
    canonical = get_canonical_title(section_key)
    for line in body.split("\n"):
        s = line.strip()
        if not s:
            continue
        norm = normalize_section_heading(s)
        if norm and match_section_key(s) == section_key and len(s) < 40:
            continue
        if s == canonical:
            continue
        lines.append(s)
    return "\n".join(lines).strip()


def _finalize_section_fields(
    section_key: str,
    fields: List[Dict[str, str]],
) -> List[Dict[str, Any]]:
    """section4/5：尝试将预格式化文本转为 type=table。"""
    if section_key not in ("section4", "section5"):
        return fields
    out: List[Dict[str, Any]] = []
    for item in fields:
        migrated = try_migrate_text_field_to_table(item, section_key=section_key)
        out.append(migrated if migrated else dict(item))
    return out


def _parse_text_sections(text: str) -> Dict[str, List[Dict[str, str]]]:
    sections = _empty_sections()
    positions = find_section_positions(text)
    if not positions:
        return sections

    for idx, (pos, key, _line) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(text)
        body = text[pos:end]
        first_nl = body.find("\n")
        if first_nl >= 0:
            body = body[first_nl + 1:]
        body = _clean_section_body(body, key)
        if body:
            canonical = get_canonical_title(key)
            fields = [{"label": canonical, "value": body}]
            sections[key] = _finalize_section_fields(key, fields)

    return sections


def _parse_docx_structural(path: Path) -> Optional[TdsImportResult]:
    if Document is None:
        return None
    try:
        doc = Document(str(path))
    except Exception:
        return None

    sections = _empty_sections()
    matched: List[str] = []
    raw_parts: List[str] = []

    for table in doc.tables:
        rows = table.rows
        if not rows:
            continue
        header_cells = rows[0].cells
        header_text = " ".join(c.text.strip() for c in header_cells if c.text.strip())
        section_key = match_section_key(header_text)
        if not section_key:
            continue

        canonical = get_canonical_title(section_key)
        fields: List[Dict[str, str]] = []
        raw_parts.append(header_text)

        for row in rows[1:]:
            cells = [c.text.strip() for c in row.cells]
            cells = [c for c in cells if c]
            if not cells:
                continue
            if len(cells) >= 2:
                label, value = cells[0], cells[1]
                if label in ("内容",) and not value:
                    continue
                fields.append({"label": label or canonical, "value": value})
                raw_parts.append(f"{label}\t{value}")
            elif len(cells) == 1:
                fields.append({"label": canonical, "value": cells[0]})
                raw_parts.append(cells[0])

        if fields:
            sections[section_key] = _finalize_section_fields(section_key, fields)
            if section_key not in matched:
                matched.append(section_key)

    if not matched:
        return None

    full_text = "\n".join(raw_parts)
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            full_text += "\n" + t

    product_name, version, revision_date = _extract_metadata(full_text)
    return TdsImportResult(
        success=True,
        message=f"Word 结构化解析成功，识别 {len(matched)}/9 节",
        product_name=product_name,
        version=version,
        revision_date=revision_date,
        sections=sections,
        matched_sections=matched,
        raw_text=full_text,
        engine="docx_structural",
    )


def _extract_word_text(path: Path) -> str:
    try:
        from .word_msds_adapter import extract_word_text
        text, _tc, _eng, _meta = extract_word_text(path)
        if text and text.strip():
            return text
    except ImportError:
        pass
    try:
        from .parsers.doc_parser import DocParser
        result = DocParser().parse(path)
        if result.success and result.raw_text:
            return result.raw_text
    except ImportError:
        pass
    if Document and path.suffix.lower() == ".docx":
        try:
            doc = Document(str(path))
            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        parts.append("\t".join(cells))
            return "\n".join(parts)
        except Exception:
            pass
    return ""


def _extract_pdf_text(path: Path) -> str:
    parts: List[str] = []
    if pdfplumber:
        try:
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text() or ""
                    if t.strip():
                        parts.append(t)
            if parts:
                return "\n\n".join(parts)
        except Exception:
            pass
    if PyPDF2:
        try:
            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    t = page.extract_text() or ""
                    if t.strip():
                        parts.append(t)
            if parts:
                return "\n\n".join(parts)
        except Exception:
            pass
    return ""


def _parse_text_track(text: str, engine: str) -> TdsImportResult:
    if not text or len(text.strip()) < 20:
        return TdsImportResult(
            success=False,
            message="未能提取有效文本。扫描版 PDF 暂不支持，请使用 Word 文件。",
            raw_text=text or "",
            engine=engine,
        )

    sections = _parse_text_sections(text)
    matched = [k for k, v in sections.items() if v]
    product_name, version, revision_date = _extract_metadata(text)

    if len(matched) < 1:
        return TdsImportResult(
            success=False,
            message="未能识别 TDS 章节标题，请确认文件格式或手动填写。",
            product_name=product_name,
            version=version,
            revision_date=revision_date,
            sections=sections,
            matched_sections=matched,
            raw_text=text,
            engine=engine,
        )

    msg = f"文本解析成功，识别 {len(matched)}/9 节"
    if len(matched) < 3:
        msg += "（匹配较少，请在预览中核对）"

    return TdsImportResult(
        success=True,
        message=msg,
        product_name=product_name,
        version=version,
        revision_date=revision_date,
        sections=sections,
        matched_sections=matched,
        raw_text=text,
        engine=engine,
    )


def parse_tds_file(path: str | Path) -> TdsImportResult:
    path = Path(path)
    if not path.exists():
        return TdsImportResult(success=False, message=f"文件不存在: {path}")

    suffix = path.suffix.lower()
    if suffix in (".docx", ".doc"):
        if suffix == ".docx":
            structural = _parse_docx_structural(path)
            if structural and structural.matched_sections:
                return structural
        text = _extract_word_text(path)
        eng = "docx_text" if suffix == ".docx" else "doc_text"
        return _parse_text_track(text, eng)

    if suffix == ".pdf":
        text = _extract_pdf_text(path)
        return _parse_text_track(text, "pdf_text")

    return TdsImportResult(success=False, message=f"不支持的文件格式: {suffix}")


def merge_import_into_form_data(
    current: Dict[str, Any],
    imported: TdsImportResult,
    *,
    overwrite: bool,
    selected_section_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """合并导入结果到当前表单数据"""
    out = dict(current)
    sections = dict(out.get("sections") or {})
    for i in range(1, 10):
        key = f"section{i}"
        if key not in sections:
            sections[key] = [{"label": get_canonical_title(key), "value": ""}]

    keys_to_apply = selected_section_keys or imported.matched_sections
    for key in keys_to_apply:
        new_fields = imported.sections.get(key) or []
        if not new_fields:
            continue
        old_fields = sections.get(key) or []
        has_old = any((f.get("value") or "").strip() for f in old_fields if isinstance(f, dict))
        if has_old and not overwrite:
            continue
        sections[key] = new_fields

    out["sections"] = sections

    def _is_empty_meta(field: str, value: str) -> bool:
        v = (value or "").strip()
        if not v:
            return True
        if field == "productName" and v == "产品名称":
            return True
        if field == "version" and v == "1.0":
            return False  # 1.0 may be intentional default
        return False

    def _fill_meta(field: str, value: str):
        if not value:
            return
        if overwrite or _is_empty_meta(field, out.get(field) or ""):
            out[field] = value

    _fill_meta("productName", imported.product_name)
    _fill_meta("version", imported.version)
    _fill_meta("revisionDate", imported.revision_date)
    return out
