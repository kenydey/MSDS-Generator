# -*- coding: utf-8 -*-
"""MSDS结构化解析：识别16个GHS部分并提取关键信息"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 16个GHS部分的标题模式（中英文，格式自适应）
SECTION_PATTERNS = {
    1: [
        r"第一部分\s*[：:]\s*化学品及企业标识",
        r"第\s*1\s*部分\s*[：:]\s*化学品及企业标识",
        r"1\.\s*Identification", r"1\s*Identification",
        r"Section\s*1[：:]\s*Identification",
        r"Part\s*1[：:]\s*Identification",
    ],
    2: [
        r"第二部分\s*[：:]\s*危险性概述",
        r"第\s*2\s*部分\s*[：:]\s*危险性概述",
        r"2\.\s*Hazard", r"2\s*Hazard", r"Hazards?\s*identification",
        r"Section\s*2[：:]\s*Hazard.*Identification",
        r"Part\s*2[：:]\s*Hazard.*Identification",
    ],
    3: [
        r"第三部分\s*[：:]\s*组成/成分信息",
        r"第三部分\s*[：:]\s*组分/成分信息",
        r"第\s*3\s*部分\s*[：:]\s*组成/成分信息",
        r"3\.\s*Composition", r"3\s*Composition", r"Composition.*ingredients",
        r"Section\s*3[：:]\s*Composition",
        r"Part\s*3[：:]\s*Composition",
    ],
    4: [
        r"第四部分\s*[：:]\s*急救措施",
        r"第\s*4\s*部分\s*[：:]\s*急救措施",
        r"4\.\s*First", r"4\s*First", r"First\s*Aid",
        r"Section\s*4[：:]\s*First.*Aid",
        r"Part\s*4[：:]\s*First.*Aid",
    ],
    5: [
        r"第五部分\s*[：:]\s*消防措施",
        r"第\s*5\s*部分\s*[：:]\s*消防措施",
        r"5\.\s*Fire", r"5\s*Fire", r"Fire\s*fighting",
        r"Section\s*5[：:]\s*Fire.*Fighting",
        r"Part\s*5[：:]\s*Fire.*Fighting",
    ],
    6: [
        r"第六部分\s*[：:]\s*泄漏应急措施",
        r"第\s*6\s*部分\s*[：:]\s*泄漏应急措施",
        r"6\.\s*Accidental", r"6\s*Accidental", r"Accidental\s*release",
        r"Section\s*6[：:]\s*Accidental.*Release",
        r"Part\s*6[：:]\s*Accidental.*Release",
    ],
    7: [
        r"第七部分\s*[：:]\s*操作处置与储存",
        r"第\s*7\s*部分\s*[：:]\s*操作处置与储存",
        r"7\.\s*Handling", r"7\s*Handling", r"Handling.*storage",
        r"Section\s*7[：:]\s*Handling.*Storage",
        r"Part\s*7[：:]\s*Handling.*Storage",
    ],
    8: [
        r"第八部分\s*[：:]\s*接触控制和个体防护",
        r"第\s*8\s*部分\s*[：:]\s*接触控制和个体防护",
        r"8\.\s*Exposure", r"8\s*Exposure", r"Exposure.*controls",
        r"Section\s*8[：:]\s*Exposure.*Controls",
        r"Part\s*8[：:]\s*Exposure.*Controls",
    ],
    9: [
        r"第九部分\s*[：:]\s*理化性质",
        r"第\s*9\s*部分\s*[：:]\s*理化性质",
        r"9\.\s*Physical", r"9\s*Physical", r"Physical.*chemical",
        r"Section\s*9[：:]\s*Physical.*Chemical",
        r"Part\s*9[：:]\s*Physical.*Chemical",
    ],
    10: [
        r"第十部分\s*[：:]\s*稳定性和反应性",
        r"第\s*10\s*部分\s*[：:]\s*稳定性和反应性",
        r"10\.\s*Stability", r"10\s*Stability", r"Stability.*reactivity",
        r"Section\s*10[：:]\s*Stability.*Reactivity",
        r"Part\s*10[：:]\s*Stability.*Reactivity",
    ],
    11: [
        r"第十一部分\s*[：:]\s*毒理学信息",
        r"第\s*11\s*部分\s*[：:]\s*毒理学信息",
        r"11\.\s*Toxicological", r"11\s*Toxicological", r"Toxicological",
        r"Section\s*11[：:]\s*Toxicological",
        r"Part\s*11[：:]\s*Toxicological",
    ],
    12: [
        r"第十二部分\s*[：:]\s*生态学信息",
        r"第\s*12\s*部分\s*[：:]\s*生态学信息",
        r"12\.\s*Ecological", r"12\s*Ecological",
        r"Section\s*12[：:]\s*Ecological",
        r"Part\s*12[：:]\s*Ecological",
    ],
    13: [
        r"第十三部分\s*[：:]\s*废弃处置",
        r"第\s*13\s*部分\s*[：:]\s*废弃处置",
        r"13\.\s*Disposal", r"13\s*Disposal",
        r"Section\s*13[：:]\s*Disposal",
        r"Part\s*13[：:]\s*Disposal",
    ],
    14: [
        r"第十四部分\s*[：:]\s*运输信息",
        r"第\s*14\s*部分\s*[：:]\s*运输信息",
        r"14\.\s*Transport", r"14\s*Transport",
        r"Section\s*14[：:]\s*Transport",
        r"Part\s*14[：:]\s*Transport",
    ],
    15: [
        r"第十五部分\s*[：:]\s*法规信息",
        r"第\s*15\s*部分\s*[：:]\s*法规信息",
        r"15\.\s*Regulatory", r"15\s*Regulatory",
        r"Section\s*15[：:]\s*Regulatory",
        r"Part\s*15[：:]\s*Regulatory",
    ],
    16: [
        r"第十六部分\s*[：:]\s*其他信息",
        r"第\s*16\s*部分\s*[：:]\s*其他信息",
        r"16\.\s*Other", r"16\s*Other",
        r"Section\s*16[：:]\s*Other",
        r"Part\s*16[：:]\s*Other",
    ],
}


# 与 section_widget 一致的默认字段（用于 keyword_map 按 section 过滤）
DEFAULT_FIELDS: Dict[int, List[str]] = {
    1: ["产品名称", "公司", "地址", "电话", "Email", "紧急联络信息"],
    2: ["紧急情况概述", "GHS危险性类别", "信号词", "标签要素", "GHS象形图", "危险性说明", "防范说明", "分类依据说明"],
    3: ["物质/混合物", "CAS号", "浓度", "成分信息"],
    4: ["吸入", "皮肤接触", "眼睛接触", "食入", "对保护施救者的忠告", "对医生的特别提示"],
    5: ["灭火方法和灭火剂", "特别危险性", "特殊灭火方法", "保护消防人员特殊的防护装备"],
    6: ["作业人员防护措施、防护装备和应急处置程序", "环境保护措施、泄露处置方法", "防止发生次生危害的预防措施"],
    7: ["操作处置", "储存"],
    8: ["工程控制", "职业接触限值", "个体防护设备", "呼吸系统防护", "眼睛防护", "手防护", "皮肤和身体防护", "特殊条件下的特殊防护措施"],
    9: ["外观", "气味", "pH值", "熔点", "沸点", "闪点", "密度", "溶解性"],
    10: ["稳定性", "危险反应性", "应避免的条件", "不相容的物质", "危险的分解产物"],
    11: ["急性毒性", "皮肤刺激或腐蚀", "眼睛刺激或腐蚀", "呼吸或皮肤过敏", "生殖细胞突变性", "致癌性", "生殖毒性", "特异性靶器官系统毒性一次接触", "特异性靶器官系统毒性反复接触", "吸入危害"],
    12: ["生态毒性", "持久性和降解性", "生物累积性", "土壤中的迁移性"],
    13: ["废弃处置前应参阅法规", "废弃物的性质", "残余废弃物", "受污染的容器和包装"],
    14: ["UN编号", "运输名称", "运输危险类别", "包装类别", "包装标志", "IATA包装说明", "IMDG信息", "环境危害与海洋污染物", "运输注意事项", "运输分类", "包装组"],
    15: ["适用法规"],
    16: ["参考文献", "编写和修订信息", "缩略语和首字母缩写", "免责申明"],
}


@dataclass
class MSDSParseResult:
    """MSDS解析结果：包含16个部分的结构化数据"""
    sections: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    product_name: Optional[str] = None
    cas_numbers: List[str] = field(default_factory=list)
    ingredients: List[Dict[str, Any]] = field(default_factory=list)
    success: bool = True
    message: str = ""
    raw_text: str = ""
    field_sources: Dict[int, Dict[str, str]] = field(default_factory=dict)


class MSDSParser:
    """MSDS结构化解析器：识别16个GHS部分并提取关键信息"""

    def __init__(self):
        self.section_patterns = {}
        for section_num, patterns in SECTION_PATTERNS.items():
            compiled = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in patterns]
            self.section_patterns[section_num] = compiled

    def parse_text(self, text: str) -> MSDSParseResult:
        """
        解析MSDS文本，识别16个部分并提取关键信息
        
        :param text: MSDS文档的文本内容
        :return: MSDSParseResult包含结构化数据
        """
        result = MSDSParseResult(raw_text=text)
        
        if not text or not text.strip():
            result.success = False
            result.message = "文本内容为空"
            return result

        # 识别各部分位置
        section_positions = self._identify_sections(text)
        
        # 提取各部分内容
        for section_num in range(1, 17):
            content = self._extract_section_content(text, section_num, section_positions)
            if content:
                parsed, sources = self._parse_section(section_num, content)
                if parsed:
                    result.sections[section_num] = parsed
                    if sources:
                        result.field_sources[section_num] = sources
        
        # 如果没有识别到任何部分，尝试从全文提取字段（无 field_sources）
        if not result.sections:
            for sec_num, parser in [
                (1, self._parse_section1),
                (2, self._parse_section2),
                (3, self._parse_section3),
                (9, self._parse_section9),
                (11, self._parse_section11),
                (14, self._parse_section14),
            ]:
                got = parser(text)
                if got:
                    result.sections[sec_num] = got
            result.sections = {k: v for k, v in result.sections.items() if v}

        # 提取关键信息
        result.product_name = self._extract_product_name(text, result.sections.get(1, {}))
        result.cas_numbers = self._extract_cas_numbers(text, result.sections.get(3, {}))
        result.ingredients = self._extract_ingredients(result.sections.get(3, {}))

        # 如果提取到了任何内容，标记为成功
        if result.sections or result.product_name or result.cas_numbers or result.ingredients:
            result.success = True
            result.message = f"成功解析 {len(result.sections)} 个部分"
        else:
            result.success = False
            result.message = "未能识别到MSDS结构化内容"

        return result

    def _identify_sections(self, text: str) -> Dict[int, int]:
        """识别各部分在文本中的位置（行号或字符位置）"""
        positions: Dict[int, int] = {}
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            for section_num, patterns in self.section_patterns.items():
                if section_num in positions:
                    continue
                for pattern in patterns:
                    if pattern.search(line):
                        positions[section_num] = i
                        break
        
        return positions

    def _extract_section_content(self, text: str, section_num: int, positions: Dict[int, int]) -> str:
        """提取指定部分的内容"""
        lines = text.split('\n')
        start_pos = positions.get(section_num)
        if start_pos is None:
            return ""
        
        # 查找下一个部分的开始位置
        end_pos = len(lines)
        for next_section in range(section_num + 1, 17):
            if next_section in positions:
                end_pos = positions[next_section]
                break
        
        # 提取该部分的内容
        content_lines = lines[start_pos:end_pos]
        return '\n'.join(content_lines)

    def _parse_section(self, section_num: int, content: str) -> Tuple[Dict[str, Any], Dict[str, str]]:
        """解析特定部分的内容，提取字段。返回 (parsed_dict, sources_dict)。"""
        result: Dict[str, Any] = {}
        sources: Dict[str, str] = {}
        field_filter = set(DEFAULT_FIELDS.get(section_num, []))

        try:
            from .keyword_extractor import extract_fields_from_text_with_sources
            kw_fields, kw_sources, _ = extract_fields_from_text_with_sources(
                content, field_filter=field_filter
            )
            if kw_fields:
                result.update(kw_fields)
                sources.update(kw_sources)
        except Exception:
            pass

        # 对 1、2、3、9、11、14 部分：keyword_map 无结果时 fallback 到正则
        if not result:
            if section_num == 1:
                result.update(self._parse_section1(content))
            elif section_num == 2:
                result.update(self._parse_section2(content))
            elif section_num == 3:
                result.update(self._parse_section3(content))
            elif section_num == 9:
                result.update(self._parse_section9(content))
            elif section_num == 11:
                result.update(self._parse_section11(content))
            elif section_num == 14:
                result.update(self._parse_section14(content))
            elif section_num in (4, 5, 6, 7, 8, 10, 12, 13, 15, 16):
                result["content"] = content.strip()

        return result, sources

    def _parse_section1(self, content: str) -> Dict[str, Any]:
        """解析第一部分：化学品及企业标识"""
        result = {}
        patterns = {
            "产品名称": [r"产品名称[：:]\s*(.+)", r"Product\s*Name[：:]\s*(.+)", r"Chemical\s*Name[：:]\s*(.+)"],
            "公司": [r"公司[：:]\s*(.+)", r"Company[：:]\s*(.+)"],
            "地址": [r"地址[：:]\s*(.+)", r"Address[：:]\s*(.+)"],
            "电话": [r"电话[：:]\s*(.+)", r"Phone[：:]\s*(.+)"],
            "Email": [r"Email[：:]\s*(.+)", r"E-mail[：:]\s*(.+)"],
        }
        for field, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE)
                if m:
                    result[field] = m.group(1).strip()
                    break
        return result

    def _parse_section2(self, content: str) -> Dict[str, Any]:
        """解析第二部分：危险性概述（含 GHS 象形图、H/P 语句）"""
        result = {}
        patterns = {
            "GHS危险性类别": [
                r"GHS\s*危险性类别[：:]\s*(.+)",
                r"GHS\s*Classification[：:]\s*(.+)",
                r"危险性类别[：:]\s*(.+)",
                r"Hazard\s*class(?:ification)?[：:]\s*(.+)",
            ],
            "信号词": [
                r"信号词[：:]\s*(.+)",
                r"Signal\s*Word[：:]\s*(.+)",
                r"Signal\s*word[：:]\s*(.+)",
            ],
            "危险性说明": [
                r"危险性说明[：:]\s*(.+)",
                r"Hazard\s*Statement[：:]\s*(.+)",
                r"Hazard\s*statement[：:]\s*(.+)",
            ],
            "防范说明": [
                r"防范说明[：:]\s*(.+)",
                r"Precautionary\s*Statement[：:]\s*(.+)",
                r"Precautionary\s*statement[：:]\s*(.+)",
            ],
        }
        for field, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
                if m:
                    val = m.group(1).strip()
                    val = re.sub(r'\s+', ' ', val)
                    if len(val) < 500:  # 避免抓取过长噪声
                        result[field] = val
                    break
        # GHS H/P 语句：H225, P210, H302, H314 等
        h_codes = re.findall(r"\b(H\d{3}(?:\+\d{3})?)\b", content)
        p_codes = re.findall(r"\b(P\d{3}(?:\+\d{3})?)\b", content)
        if h_codes:
            result["H代码"] = "; ".join(dict.fromkeys(h_codes))
        if p_codes:
            result["P代码"] = "; ".join(dict.fromkeys(p_codes))
        # GHS 象形图：GHS02, GHS06 等
        pictograms = re.findall(r"\b(GHS\d{2})\b", content, re.IGNORECASE)
        if pictograms:
            result["GHS象形图"] = "; ".join(dict.fromkeys(pictograms))
        return result

    def _parse_section3(self, content: str) -> Dict[str, Any]:
        """解析第三部分：组成/成分信息"""
        result = {}
        # 提取CAS号
        cas_pattern = re.compile(r"CAS[号\s]*[：:]\s*(\d{2,7}-\d{2}-\d)", re.IGNORECASE)
        cas_matches = cas_pattern.findall(content)
        if cas_matches:
            result["cas_numbers"] = list(set(cas_matches))
        
        # 提取成分信息（表格形式）
        ingredients = self._extract_ingredients_from_table(content)
        if ingredients:
            result["ingredients"] = ingredients
        
        return result

    def _parse_section9(self, content: str) -> Dict[str, Any]:
        """解析第九部分：理化性质"""
        result = {}
        patterns = {
            "沸点": [r"沸点[：:]\s*([0-9.]+)\s*[℃°C]", r"Boiling\s*Point[：:]\s*([0-9.]+)\s*[℃°C]"],
            "熔点": [r"熔点[：:]\s*([0-9.]+)\s*[℃°C]", r"Melting\s*Point[：:]\s*([0-9.]+)\s*[℃°C]"],
            "闪点": [r"闪点[：:]\s*([0-9.]+)\s*[℃°C]", r"Flash\s*Point[：:]\s*([0-9.]+)\s*[℃°C]"],
            "密度": [r"密度[：:]\s*([0-9.]+)\s*(?:g/cm³|g/ml|kg/m³)", r"Density[：:]\s*([0-9.]+)"],
            "分子量": [r"分子量[：:]\s*([0-9.]+)", r"Molecular\s*Weight[：:]\s*([0-9.]+)"],
        }
        for field, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE)
                if m:
                    result[field] = m.group(1).strip()
                    break
        return result

    def _parse_section11(self, content: str) -> Dict[str, Any]:
        """解析第十一部分：毒理学信息"""
        result = {}
        patterns = {
            "急性毒性": [r"急性毒性[：:]\s*(.+)", r"Acute\s*Toxicity[：:]\s*(.+)"],
            "LD50": [r"LD50[：:]\s*(.+)", r"LD\s*50[：:]\s*(.+)"],
            "LC50": [r"LC50[：:]\s*(.+)", r"LC\s*50[：:]\s*(.+)"],
        }
        for field, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE | re.MULTILINE)
                if m:
                    val = m.group(1).strip()
                    val = re.sub(r'\s+', ' ', val)
                    result[field] = val
                    break
        return result

    def _parse_section14(self, content: str) -> Dict[str, Any]:
        """解析第十四部分：运输信息"""
        result = {}
        patterns = {
            "UN编号": [r"UN[号\s]*[：:]\s*([A-Z]{2,4}\d{4})", r"UN\s*No[：:]\s*([A-Z]{2,4}\d{4})"],
            "运输分类": [r"运输分类[：:]\s*(.+)", r"Transport\s*Classification[：:]\s*(.+)"],
            "包装组": [r"包装组[：:]\s*(.+)", r"Packing\s*Group[：:]\s*(.+)"],
        }
        for field, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE)
                if m:
                    result[field] = m.group(1).strip()
                    break
        return result

    def _extract_product_name(self, text: str, section1: Dict[str, Any]) -> Optional[str]:
        """提取产品名称"""
        if "产品名称" in section1:
            return section1["产品名称"]
        # 尝试从文本开头提取
        lines = text.split('\n')[:10]
        for line in lines:
            if re.search(r"产品名称|Product\s*Name|Chemical\s*Name", line, re.IGNORECASE):
                m = re.search(r"[：:]\s*(.+)", line)
                if m:
                    return m.group(1).strip()
        return None

    def _extract_cas_numbers(self, text: str, section3: Dict[str, Any]) -> List[str]:
        """提取所有CAS号"""
        cas_list = []
        if "cas_numbers" in section3:
            cas_list.extend(section3["cas_numbers"])
        # 从全文搜索CAS号
        cas_pattern = r"\b(\d{2,7}-\d{2}-\d)\b"
        matches = re.findall(cas_pattern, text)
        cas_list.extend(matches)
        return list(set(cas_list))

    def _extract_ingredients(self, section3: Dict[str, Any]) -> List[Dict[str, Any]]:
        """提取成分信息"""
        if "ingredients" in section3:
            return section3["ingredients"]
        return []

    def _extract_ingredients_from_table(self, content: str) -> List[Dict[str, Any]]:
        """从表格中提取成分信息"""
        ingredients = []
        lines = content.split('\n')
        
        # 查找表格行（包含CAS号的行）
        for i, line in enumerate(lines):
            cas_match = re.search(r"(\d{2,7}-\d{2}-\d)", line)
            if cas_match:
                cas = cas_match.group(1)
                # 尝试提取中文名称、英文名称、含量
                parts = re.split(r'\s+|\t', line.strip())
                ingredient = {"cas_number": cas}
                
                # 查找中文名称（通常包含中文字符）
                for part in parts:
                    if re.search(r'[\u4e00-\u9fff]', part) and part != cas:
                        if "chinese_name" not in ingredient:
                            ingredient["chinese_name"] = part
                
                # 查找英文名称（通常为字母）
                for part in parts:
                    if re.match(r'^[A-Za-z\s]+$', part) and len(part) > 2:
                        if "english_name" not in ingredient:
                            ingredient["english_name"] = part
                
                # 查找含量（百分比）
                conc_match = re.search(r"(\d+\.?\d*)\s*%", line)
                if conc_match:
                    ingredient["concentration"] = conc_match.group(1) + "%"
                
                if ingredient:
                    ingredients.append(ingredient)
        
        return ingredients


def parse_msds_file(file_path: str | Path) -> MSDSParseResult:
    """
    解析MSDS文件（PDF/Word/JSON/TXT），返回结构化数据。
    PDF 使用 SDS Parser 适配器（多引擎 + 可选 OCR），Word 使用 Word MSDS 适配器（多引擎），
    JSON 使用 JSON MSDS 适配器（智能映射），其余格式走 file_manager。
    """
    from .file_manager import parse_file

    path = Path(file_path)
    if not path.exists():
        return MSDSParseResult(success=False, message=f"文件不存在: {path}")

    # PDF：走 SDS Parser 适配器（多引擎 pdfplumber/PyPDF2/PyMuPDF/pdfminer + 可选 OCR）
    if path.suffix.lower() == ".pdf":
        try:
            from .sds_parser_adapter import parse_sds_pdf
            result = parse_sds_pdf(path)
            if result:
                # 如果成功解析到sections，直接返回
                if result.success and result.sections:
                    return result
                # 如果有raw_text但sections为空，尝试用MSDSParser解析raw_text
                if result.raw_text and len(result.raw_text.strip()) >= 20:
                    msds_parser = MSDSParser()
                    parsed_result = msds_parser.parse_text(result.raw_text)
                    parsed_result.raw_text = result.raw_text
                    # 合并原始result的sections（如果有）
                    if result.sections:
                        parsed_result.sections.update(result.sections)
                    # 如果解析到了内容，标记为成功
                    if parsed_result.sections or parsed_result.product_name or parsed_result.cas_numbers:
                        parsed_result.success = True
                        parsed_result.message = f"解析成功（识别到 {len(parsed_result.sections)} 个部分）"
                    return parsed_result
        except ImportError:
            pass  # 回退到通用解析
        except Exception as e:
            # 适配器出错，回退到通用解析
            pass

    # Word：走 Word MSDS 适配器（多引擎 python-docx/docx2txt/mammoth/pypandoc/antiword）
    if path.suffix.lower() in (".doc", ".docx"):
        try:
            from .word_msds_adapter import parse_word_msds
            result = parse_word_msds(path)
            if result:
                # 如果成功解析到sections，直接返回
                if result.success and result.sections:
                    return result
                # 如果有raw_text但sections为空，尝试用MSDSParser解析raw_text
                if result.raw_text and len(result.raw_text.strip()) >= 20:
                    msds_parser = MSDSParser()
                    parsed_result = msds_parser.parse_text(result.raw_text)
                    parsed_result.raw_text = result.raw_text
                    # 合并原始result的sections（如果有）
                    if result.sections:
                        parsed_result.sections.update(result.sections)
                    # 如果解析到了内容，标记为成功
                    if parsed_result.sections or parsed_result.product_name or parsed_result.cas_numbers:
                        parsed_result.success = True
                        parsed_result.message = f"解析成功（识别到 {len(parsed_result.sections)} 个部分）"
                    return parsed_result
        except ImportError:
            pass  # 回退到通用解析
        except Exception as e:
            # 适配器出错，回退到通用解析
            pass

    # JSON：走 JSON MSDS 适配器（智能字段映射）
    if path.suffix.lower() == ".json":
        try:
            from .json_msds_adapter import parse_json_msds
            result = parse_json_msds(path)
            if result:
                # 如果成功解析到sections，直接返回
                if result.success and result.sections:
                    return result
                # 如果有raw_text但sections为空，尝试用MSDSParser解析raw_text
                if result.raw_text and len(result.raw_text.strip()) >= 20:
                    msds_parser = MSDSParser()
                    parsed_result = msds_parser.parse_text(result.raw_text)
                    parsed_result.raw_text = result.raw_text
                    # 合并原始result的sections（如果有）
                    if result.sections:
                        parsed_result.sections.update(result.sections)
                    # 如果解析到了内容，标记为成功
                    if parsed_result.sections or parsed_result.product_name or parsed_result.cas_numbers:
                        parsed_result.success = True
                        parsed_result.message = f"解析成功（识别到 {len(parsed_result.sections)} 个部分）"
                    return parsed_result
        except ImportError:
            pass  # 回退到通用解析
        except Exception as e:
            # 适配器出错，回退到通用解析
            pass

    # 使用现有解析器提取文本（通用回退）
    parse_result = parse_file(path)
    if not parse_result.success:
        return MSDSParseResult(
            success=False,
            message=parse_result.message,
            raw_text=parse_result.raw_text,
        )

    # 使用MSDS解析器进行结构化解析
    msds_parser = MSDSParser()
    result = msds_parser.parse_text(parse_result.raw_text)
    result.raw_text = parse_result.raw_text

    # 合并form_data到sections
    if parse_result.form_data:
        for key, value in parse_result.form_data.items():
            if key in ["产品名称", "Product Name", "product_name", "chemical_name"]:
                result.sections.setdefault(1, {})["产品名称"] = value
            elif "GHS" in key or "危险性" in key or "hazard" in key.lower():
                result.sections.setdefault(2, {})[key] = value
            elif "CAS" in key or "成分" in key or "ingredient" in key.lower():
                result.sections.setdefault(3, {})[key] = value
            elif "密度" in key or "沸点" in key or "熔点" in key or "闪点" in key or "density" in key.lower() or "boiling" in key.lower():
                result.sections.setdefault(9, {})[key] = value
            elif "LD50" in key or "LC50" in key or "毒性" in key or "toxicity" in key.lower():
                result.sections.setdefault(11, {})[key] = value
            elif "UN" in key or "运输" in key or "transport" in key.lower():
                result.sections.setdefault(14, {})[key] = value
            else:
                # 其他字段放入第一部分
                result.sections.setdefault(1, {})[key] = value

    # 如果解析到了内容，标记为成功
    if result.sections or result.product_name or result.cas_numbers or result.ingredients:
        result.success = True
        result.message = f"解析成功（识别到 {len(result.sections)} 个部分）"
    else:
        result.success = False
        result.message = "未能识别到MSDS结构化内容"

    return result
