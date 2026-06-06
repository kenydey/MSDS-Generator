# -*- coding: utf-8 -*-
"""PDF 解析：双轨制（英文 Tungsten + 中文 GB/T 流水线）+ 通用 pdfplumber 兜底"""

from __future__ import annotations

import json
import logging
import re

_log = logging.getLogger(__name__)
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseParser, ParseResult
from ..pdf_import_constants import SECTION_FIELDS

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

# 英文轨道：Tungsten (Sigma-Aldrich)
_tungsten_available = False
try:
    from tungsten import SigmaAldrichSdsParser, SigmaAldrichFieldMapper, SdsQueryFieldName
    _tungsten_available = True
except ImportError:
    SigmaAldrichSdsParser = None
    SigmaAldrichFieldMapper = None
    SdsQueryFieldName = None

# 中文轨道：GB/T 流水线
_chinese_pipeline_available = False
try:
    from .chinese_pdf_pipeline import parse_chinese_pdf, is_chinese_pipeline_available
    _chinese_pipeline_available = is_chinese_pipeline_available()
except ImportError:
    parse_chinese_pdf = None

TUNGSTEN_MIN_SCORE = 3

# 使用 pdf_import_constants.SECTION_FIELDS（已导入为 SECTION_FIELDS）
_SECTION_FIELDS = SECTION_FIELDS

# 16 部分标题识别正则（支持中英文变体）
_SECTION_PATTERNS: List[Tuple[int, List[str]]] = [
    (1, [
        r"第一部分\s*[：:]\s*化学品及企业标识",
        r"第\s*1\s*部分\s*[：:]\s*化学品",
        r"1\.\s*化学品及企业标识",
        r"1\.\s*Identification",
        r"Section\s*1[：:]\s*Identification",
    ]),
    (2, [
        r"第二部分\s*[：:]\s*危险性概述",
        r"第\s*2\s*部分\s*[：:]\s*危险性",
        r"2\.\s*危险性概述",
        r"2\.\s*Hazard.*Identification",
    ]),
    (3, [
        r"第三部分\s*[：:]\s*(?:组成|组分)/成分",
        r"第\s*3\s*部分\s*[：:]\s*组成",
        r"3\.\s*Composition",
        r"3\.\s*组成",
    ]),
    (4, [
        r"第四部分\s*[：:]\s*急救措施",
        r"4\.\s*First.*Aid",
        r"4\.\s*急救",
    ]),
    (5, [
        r"第五部分\s*[：:]\s*消防措施",
        r"5\.\s*Fire.*Fighting",
        r"5\.\s*消防",
    ]),
    (6, [
        r"第六部分\s*[：:]\s*泄漏应急措施",
        r"6\.\s*Accidental.*Release",
        r"6\.\s*泄漏",
    ]),
    (7, [
        r"第七部分\s*[：:]\s*操作处置与储存",
        r"7\.\s*Handling.*Storage",
        r"7\.\s*操作",
    ]),
    (8, [
        r"第八部分\s*[：:]\s*接触控制和个体防护",
        r"8\.\s*Exposure.*Controls",
        r"8\.\s*接触",
    ]),
    (9, [
        r"第九部分\s*[：:]\s*理化性质",
        r"第\s*9\s*部分\s*[：:]\s*理化",
        r"9\.\s*Physical.*Chemical",
        r"9\.\s*理化",
    ]),
    (10, [
        r"第十部分\s*[：:]\s*稳定性和反应性",
        r"10\.\s*Stability.*Reactivity",
        r"10\.\s*稳定性",
    ]),
    (11, [
        r"第十一部分\s*[：:]\s*毒理学信息",
        r"第\s*11\s*部分\s*[：:]\s*毒理学",
        r"11\.\s*Toxicological",
        r"11\.\s*毒理学",
    ]),
    (12, [
        r"第十二部分\s*[：:]\s*生态学信息",
        r"12\.\s*Ecological",
        r"12\.\s*生态",
    ]),
    (13, [
        r"第十三部分\s*[：:]\s*废弃处置",
        r"13\.\s*Disposal",
        r"13\.\s*废弃",
    ]),
    (14, [
        r"第十四部分\s*[：:]\s*运输信息",
        r"14\.\s*Transport",
        r"14\.\s*运输",
    ]),
    (15, [
        r"第十五部分\s*[：:]\s*法规信息",
        r"15\.\s*Regulatory",
        r"15\.\s*法规",
    ]),
    (16, [
        r"第十六部分\s*[：:]\s*其他信息",
        r"16\.\s*Other",
        r"16\.\s*其他",
    ]),
]


def _is_likely_chinese_pdf(path: Path) -> bool:
    """检测 PDF 是否为中文文档：抽取首几页文本，统计中文字符占比。"""
    if not path.exists():
        return False
    sample = ""
    try:
        if pdfplumber:
            with pdfplumber.open(path) as pdf:
                for i, page in enumerate(pdf.pages[:3]):
                    if i >= 3:
                        break
                    t = page.extract_text()
                    if t:
                        sample += t
        if (not sample or len(sample) < 50) and PyPDF2:
            with open(path, "rb") as f:
                r = PyPDF2.PdfReader(f)
                for i in range(min(3, len(r.pages))):
                    t = r.pages[i].extract_text()
                    if t:
                        sample += t
    except Exception:
        return False
    if not sample or len(sample.strip()) < 30:
        return False
    cjk_count = sum(1 for c in sample if "\u4e00" <= c <= "\u9fff")
    total = sum(1 for c in sample if not c.isspace() and c.isprintable())
    if total < 20:
        return False
    return (cjk_count / total) >= 0.05


def _score_tungsten_result(form_data: Dict[str, Any], meta: Dict[str, Any]) -> float:
    """Tungsten 解析结果质量评分。"""
    score = 0.0
    if form_data.get("产品名称") or form_data.get("Product Name"):
        score += 2
    if form_data.get("CAS号") or form_data.get("CAS Number"):
        score += 2
    if meta.get("ingredients"):
        score += 2
    if len(form_data) >= 3:
        score += 1
    return score


class TungstenAdapter:
    """将 Tungsten (Sigma-Aldrich) 输出适配为系统标准 ParseResult。"""

    def parse(self, path: Path) -> Optional[ParseResult]:
        """解析 PDF，返回 ParseResult 或 None。"""
        if not _tungsten_available or not SigmaAldrichSdsParser or not SigmaAldrichFieldMapper or not SdsQueryFieldName:
            return None
        field_map = [
            (SdsQueryFieldName.PRODUCT_NAME, "产品名称"),
            (SdsQueryFieldName.CAS_NUMBER, "CAS号"),
            (SdsQueryFieldName.SUPPLIER_ADDRESS, "地址"),
            (SdsQueryFieldName.SUPPLIER_TELEPHONE, "电话"),
            (SdsQueryFieldName.EMERGENCY_TELEPHONE, "紧急联络信息"),
            (SdsQueryFieldName.SIGNAL_WORD, "信号词"),
            (SdsQueryFieldName.SUBSTANCE_CLASSIFICATION, "GHS危险性类别"),
        ]
        try:
            parser = SigmaAldrichSdsParser()
            mapper = SigmaAldrichFieldMapper()
            with open(path, "rb") as f:
                sds = parser.parse_to_ghs_sds(f)
            if not sds:
                return None
            data = json.loads(sds.dumps())
            form_data: Dict[str, Any] = {}
            for field_enum, field_name in field_map:
                try:
                    val = mapper.get_field(field_enum, data)
                    if val is not None and str(val).strip():
                        form_data[field_name] = str(val).strip()
                except Exception:
                    pass
            statements = None
            try:
                statements = mapper.get_field(SdsQueryFieldName.STATEMENTS, data)
                if statements:
                    form_data["危险性说明"] = ", ".join(statements) if isinstance(statements, list) else str(statements)
            except Exception:
                pass
            raw_text = json.dumps(data, ensure_ascii=False, indent=2)
            sections: Dict[int, str] = {}
            if "sections" in data:
                for i, sec in enumerate(data.get("sections", []), 1):
                    if isinstance(sec, dict) and sec.get("title"):
                        sections[i] = json.dumps(sec, ensure_ascii=False)
            meta: Dict[str, Any] = {"sections": sections, "source": "tungsten"}
            if form_data.get("CAS号"):
                meta["ingredients"] = [{
                    "chinese_name": form_data.get("产品名称", ""),
                    "english_name": "",
                    "cas_number": form_data.get("CAS号", ""),
                    "concentration": "",
                }]
            score = _score_tungsten_result(form_data, meta)
            if score >= TUNGSTEN_MIN_SCORE and form_data:
                return ParseResult(
                    raw_text=raw_text,
                    form_data=form_data,
                    success=True,
                    message="Tungsten 解析成功",
                    meta=meta,
                )
        except Exception:
            pass
        return None


class PDFParser(BaseParser):
    supported_extensions = [".pdf"]

    def parse(self, path: str | Path) -> ParseResult:
        path = Path(path)
        if not path.exists():
            return ParseResult(success=False, message=f"文件不存在: {path}")

        is_chinese = _is_likely_chinese_pdf(path)

        # 中文 PDF 优先走中文轨道（成分表、OEL 表提取更完整）
        if is_chinese and _chinese_pipeline_available and parse_chinese_pdf:
            try:
                result = parse_chinese_pdf(path)
                if result and (result.form_data or (result.meta and result.meta.get("sections"))):
                    meta = result.meta or {}
                    meta["source"] = "chinese_gbt"
                    _log.debug(
                        "PDFParser: chinese_gbt 返回 ingredients=%d oel_rows=%d",
                        len(meta.get("ingredients") or []),
                        len(meta.get("oel_rows") or []),
                    )
                    return ParseResult(
                        raw_text=result.raw_text or "",
                        form_data=result.form_data or {},
                        success=True,
                        message="中文 GB/T 解析成功",
                        meta=meta,
                    )
            except Exception:
                pass

        # Step 1: 英文轨道 - Tungsten（非中文或中文轨道失败时）
        if _tungsten_available:
            try:
                result = TungstenAdapter().parse(path)
                if result and result.success and result.form_data:
                    score = _score_tungsten_result(result.form_data, result.meta or {})
                    if score >= TUNGSTEN_MIN_SCORE:
                        meta = result.meta or {}
                        meta["source"] = "tungsten"
                        form_data = result.form_data
                        # 补充成分表、OEL 表：Tungsten 通常不提取表格
                        if not meta.get("oel_rows") or (meta.get("ingredients") and len(meta["ingredients"]) <= 1):
                            try:
                                tables = self._extract_tables(path)
                                if tables:
                                    self._merge_tables_to_form_data(tables, form_data, meta)
                            except Exception:
                                pass
                        _log.debug(
                            "PDFParser: tungsten 返回 ingredients=%d oel_rows=%d",
                            len(meta.get("ingredients") or []),
                            len(meta.get("oel_rows") or []),
                        )
                        return ParseResult(
                            raw_text=result.raw_text or "",
                            form_data=form_data,
                            success=True,
                            message="Tungsten 解析成功",
                            meta=meta,
                        )
            except Exception:
                pass

        # Step 2: 中文轨道 - GB/T 流水线（非中文 PDF 或 Tungsten 失败时也尝试）
        if _chinese_pipeline_available and parse_chinese_pdf:
            try:
                result = parse_chinese_pdf(path)
                if result and (result.form_data or (result.meta and result.meta.get("sections"))):
                    meta = result.meta or {}
                    meta["source"] = "chinese_gbt"
                    _log.debug(
                        "PDFParser: chinese_gbt(备选) 返回 ingredients=%d oel_rows=%d",
                        len(meta.get("ingredients") or []),
                        len(meta.get("oel_rows") or []),
                    )
                    return ParseResult(
                        raw_text=result.raw_text or "",
                        form_data=result.form_data or {},
                        success=True,
                        message="中文 GB/T 解析成功",
                        meta=meta,
                    )
            except Exception:
                pass

        # Step 3: 通用 pdfplumber 兜底
        raw_text, pages, _ = self._extract_text(path)
        self._last_page_count = pages
        if not raw_text.strip():
            return ParseResult(
                raw_text=raw_text,
                success=False,
                message="PDF 未能提取到有效文本（可能为扫描件或加密；可安装 PyMuPDF、pdfminer.six、pytesseract 以增强解析）",
            )

        sections = self._segment_sections(raw_text)
        form_data: Dict[str, Any] = {}

        if sections:
            for section_idx, section_text in sections.items():
                field_keywords = self._compile_keywords(section_idx)
                extracted = self._extract_field_value(section_text, field_keywords)
                for k, v in extracted.items():
                    if v and (k not in form_data or not form_data[k]):
                        form_data[k] = v
        else:
            from ..keyword_extractor import extract_fields_from_text
            form_data = extract_fields_from_text(raw_text)

        tables: Dict[int, List] = {}
        meta: Dict[str, Any] = {"pages": pages, "sections": sections, "tables": tables, "source": "generic_fallback"}
        if pdfplumber:
            tables = self._extract_tables(path)
            meta["tables"] = tables
            if tables:
                self._merge_tables_to_form_data(tables, form_data, meta)

        _log.debug(
            "PDFParser: generic_fallback 返回 ingredients=%d oel_rows=%d",
            len(meta.get("ingredients") or []),
            len(meta.get("oel_rows") or []),
        )
        return ParseResult(
            raw_text=raw_text,
            form_data=form_data,
            success=True,
            message="PDF 解析成功",
            meta=meta,
        )

    def _segment_sections(self, full_text: str) -> Dict[int, str]:
        """
        使用正则识别 16 个部分标题，将全文切分为章节。
        返回 Dict[section_idx, section_text]。
        """
        lines = full_text.split("\n")
        positions: Dict[int, int] = {}

        for section_num, patterns in _SECTION_PATTERNS:
            if section_num in positions:
                continue
            for pat in patterns:
                try:
                    prog = re.compile(pat, re.IGNORECASE)
                except re.error:
                    continue
                for i, line in enumerate(lines):
                    if prog.search(line):
                        positions[section_num] = i
                        break
                if section_num in positions:
                    break

        if not positions:
            return {}

        result: Dict[int, str] = {}
        sorted_nums = sorted(positions.keys())
        for i, section_num in enumerate(sorted_nums):
            start = positions[section_num]
            end = positions[sorted_nums[i + 1]] if i + 1 < len(sorted_nums) else len(lines)
            block = "\n".join(lines[start:end]).strip()
            if block:
                result[section_num] = block
        return result

    def _compile_keywords(self, section_idx: int) -> List[Tuple[str, List[str]]]:
        """
        按 section 从 keyword_map + DEFAULT_FIELDS 取关键词，并按长度降序（Longest Match First）。
        返回 List[(field_name, sorted_keywords)]。
        """
        from ..keyword_extractor import load_keyword_map

        DEFAULT_FIELDS = _SECTION_FIELDS
        keyword_map = load_keyword_map()
        field_names = DEFAULT_FIELDS.get(section_idx, [])
        field_to_keywords: Dict[str, List[str]] = {}
        for m in keyword_map:
            f = m.get("field")
            if f in field_names:
                kws = m.get("keywords", [])
                if kws:
                    field_to_keywords[f] = sorted(kws, key=len, reverse=True)

        out: List[Tuple[str, List[str]]] = []
        for fn in field_names:
            if fn in field_to_keywords:
                out.append((fn, field_to_keywords[fn]))
        return out

    def _extract_field_value(
        self,
        section_text: str,
        field_keywords: List[Tuple[str, List[str]]],
    ) -> Dict[str, str]:
        """
        贪婪捕获：找到所有关键词在文本中的位置作为锚点，
        字段 A 的值 = (字段 A 锚点结束) 到 (下一个最近锚点开始) 之间的文本。
        """
        anchors: List[Tuple[int, int, str]] = []

        for field_name, keywords in field_keywords:
            for kw in keywords:
                if not kw:
                    continue
                try:
                    pattern = re.compile(re.escape(kw), re.IGNORECASE)
                except re.error:
                    continue
                for m in pattern.finditer(section_text):
                    anchors.append((m.start(), m.end(), field_name))
                    break

        anchors.sort(key=lambda x: x[0])
        seen_fields: set = set()
        unique_anchors: List[Tuple[int, int, str]] = []
        for start, end, field in anchors:
            if field not in seen_fields:
                seen_fields.add(field)
                unique_anchors.append((start, end, field))

        result: Dict[str, str] = {}
        for i, (start, end, field) in enumerate(unique_anchors):
            next_start = unique_anchors[i + 1][0] if i + 1 < len(unique_anchors) else len(section_text)
            value = section_text[end:next_start]
            value = self._clean_value(value)
            if value and (field not in result or not result[field]):
                result[field] = value

        return result

    def _clean_value(self, s: str) -> str:
        s = s.strip()
        s = re.sub(r"^[：:\s]+", "", s)
        s = re.sub(r"\n{3,}", "\n\n", s)
        return s.strip()

    def _extract_tables(self, path: Path) -> Dict[int, List]:
        """
        提取第 3、8、9 部分的表格数据。
        第 3 部分：成分表（中文名、英文名、CAS、浓度）
        第 8 部分：职业接触限值表（组分名称、CAS、限值、类型、备注）
        第 9 部分：理化性质表（沸点、熔点、闪点等）
        分类优先级：sec9 > sec8 > sec3；sec3 需显式匹配成分表关键词。
        """
        if not pdfplumber:
            return {}
        sec9_keywords = {"沸点", "熔点", "闪点", "密度", "外观", "气味", "ph", "pH", "溶解", "Boiling", "Melting", "Flash", "Density", "Appearance"}
        sec8_keywords = {"组分", "限值", "职业接触", "OEL", "Oes", "Oel", "MAC", "PC-TWA", "PC-STEL", "类型", "备注", "TWA", "STEL",
                        "职业接触限值", "时间加权", "短时间接触", "TLV", "PEL", "Occupational", "容许浓度", "OELs", "组分名称", "物质名称"}
        sec3_keywords = {"CAS", "浓度", "含量", "组分", "成分", "中文名", "英文名", "化学名称", "组分名称",
                        "chinese", "english", "concentration", "ingredient", "composition"}
        tables_by_section: Dict[int, List] = {}
        try:
            with pdfplumber.open(path) as pdf:
                sec3_rows: List[List[str]] = []
                sec8_rows: List[List[str]] = []
                sec9_rows: List[List[str]] = []
                for page in pdf.pages:
                    tbs = page.extract_tables()
                    if not tbs or not any(tb for tb in tbs if tb):
                        try:
                            tbs = page.extract_tables({
                                "vertical_strategy": "text",
                                "horizontal_strategy": "text",
                                "snap_tolerance": 3,
                            })
                        except Exception:
                            pass
                    if tbs:
                        for tb in tbs:
                            if not tb:
                                continue
                            head_text = " ".join(str(c or "") for c in (tb[0] if tb else []))
                            head2 = " ".join(str(c or "") for c in (tb[1] if len(tb) > 1 else []))
                            full_text = head_text + " " + head2 + " " + " ".join(str(c or "") for row in tb for c in row)
                            full_lower = full_text.lower()
                            head_lower = head_text.lower()
                            is_sec9 = any(h in head_text or h in head2 for h in sec9_keywords)
                            is_sec8 = not is_sec9 and any(
                                h in head_text or h in head2 or h in head_lower or h.lower() in full_lower
                                for h in sec8_keywords
                            )
                            is_sec3 = not is_sec9 and not is_sec8 and any(
                                h in head_text or h in head2 or h in full_text or h.lower() in full_lower
                                for h in sec3_keywords
                            )
                            for row in tb:
                                if row and any(c for c in row if c):
                                    clean = [str(c or "").strip() for c in row]
                                    if is_sec9:
                                        sec9_rows.append(clean)
                                    elif is_sec8:
                                        sec8_rows.append(clean)
                                    elif is_sec3:
                                        sec3_rows.append(clean)
                if sec3_rows:
                    tables_by_section[3] = sec3_rows
                if sec8_rows:
                    tables_by_section[8] = sec8_rows
                if sec9_rows:
                    tables_by_section[9] = sec9_rows
        except Exception:
            pass
        return tables_by_section

    def _parse_ingredients_table(self, rows: List[List[str]]) -> List[Dict[str, str]]:
        """解析成分表：根据表头识别列，返回 [{chinese_name, english_name, cas_number, concentration}, ...]"""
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
                out.append({
                    "chinese_name": chinese,
                    "english_name": english,
                    "cas_number": cas,
                    "concentration": concentration,
                })
        return out

    def _parse_oel_table(self, rows: List[List[str]]) -> List[List[str]]:
        """解析 OEL 表：返回 [[comp, cas, limit, typ, remark], ...]"""
        if not rows:
            return []
        header = [str(c or "").strip() for c in rows[0]]
        col_map: Dict[str, int] = {}
        twa_col, stel_col = None, None
        for i, h in enumerate(header):
            h_lower = h.lower()
            if "组分" in h or "comp" in h_lower or "物质" in h or "组分名称" in h or "化学名称" in h or "物质名称" in h or "component" in h_lower:
                col_map["comp"] = i
            elif "cas" in h_lower or "cas号" in h or "cas no" in h or "cas#" in h:
                col_map["cas"] = i
            elif "限值" in h or "limit" in h_lower or "twa" in h_lower or "stel" in h_lower or "pc-twa" in h_lower or "pc-stel" in h_lower or "时间加权" in h or "短时间接触" in h or "容许浓度" in h:
                if "stel" in h_lower or "短时间" in h:
                    stel_col = i
                    col_map["stel"] = i
                    if "limit" not in col_map:
                        col_map["limit"] = i
                else:
                    twa_col = i
                    col_map["limit"] = i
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

    def _merge_tables_to_form_data(
        self,
        tables: Dict[int, List],
        form_data: Dict[str, Any],
        meta: Dict[str, Any],
    ) -> None:
        """将表格数据合并到 form_data，并填充 meta 中的 ingredients、oel_rows。"""
        if 3 in tables:
            ingredients = self._parse_ingredients_table(tables[3])
            if ingredients:
                meta["ingredients"] = ingredients
            for row in tables[3]:
                if len(row) >= 2 and (row[0] or row[1]):
                    if "成分信息" not in form_data:
                        form_data["成分信息"] = ""
                    form_data["成分信息"] += " | ".join(str(c) for c in row if c) + "\n"
        if 8 in tables:
            oel_rows = self._parse_oel_table(tables[8])
            if oel_rows:
                meta["oel_rows"] = oel_rows
        if 9 in tables:
            for row in tables[9]:
                if row and any(c for c in row):
                    header = str(row[0] or "").strip()
                    value = str(row[1] if len(row) > 1 else "").strip()
                    if header and value:
                        if header not in form_data or not form_data[header]:
                            form_data[header] = value

    def _extract_text(self, path: Path) -> tuple[str, int, str]:
        """
        多引擎提取：优先 SDS 适配器（pdfplumber→PyPDF2→PyMuPDF→pdfminer + OCR），
        否则仅 pdfplumber → PyPDF2。
        :return: (raw_text, page_count, engine_used)
        """
        try:
            from ..sds_parser_adapter import extract_pdf_text_with_ocr
            text, pages, engine, _ = extract_pdf_text_with_ocr(path)
            if text and text.strip():
                return text, pages, engine
        except ImportError:
            pass
        text = ""
        pages = 0
        if pdfplumber:
            with pdfplumber.open(path) as pdf:
                pages = len(pdf.pages)
                parts = [p.extract_text() for p in pdf.pages if p.extract_text()]
                text = "\n".join(parts)
        if (not text or not text.strip()) and PyPDF2:
            with open(path, "rb") as f:
                r = PyPDF2.PdfReader(f)
                pages = len(r.pages)
                parts = [p.extract_text() for p in r.pages if p.extract_text()]
                text = "\n".join(parts)
        return (text or "").strip(), pages, "pdfplumber" if pdfplumber else "PyPDF2"
