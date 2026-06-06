# -*- coding: utf-8 -*-
"""
第二部分解析器：危险性概述
重点：GHS分类、H/P代码
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
import re
from .base_section_parser import BaseSectionParser


class Section2Parser(BaseSectionParser):
    """第二部分解析器：危险性概述"""
    
    def __init__(self):
        super().__init__(section_num=2)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第二部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields = {}
        
        # GHS分类
        ghs_patterns = [
            r"GHS\s*危险性类别[：:]\s*(.+?)(?:\n\n|\n信号词|\n[A-Z]|$)",
            r"GHS\s*Classification[：:]\s*(.+?)(?:\n\n|\nSignal|\n[A-Z]|$)",
            r"危险性类别[：:]\s*(.+?)(?:\n\n|\n信号词|\n[A-Z]|$)",
        ]
        ghs_classification = self.extract_field_by_pattern(
            content,
            ghs_patterns,
            "GHS分类"
        )
        if ghs_classification:
            # 清理GHS分类文本（限制长度）
            ghs_classification = ghs_classification[:500] if len(ghs_classification) > 500 else ghs_classification
            fields["GHS分类"] = ghs_classification
        
        # 信号词
        signal_word_patterns = [
            r"信号词[：:]\s*(危险|警告|Danger|Warning)",
            r"Signal\s*Word[：:]\s*(危险|警告|Danger|Warning)",
        ]
        signal_word = self.extract_field_by_pattern(content, signal_word_patterns, "信号词")
        if signal_word:
            fields["信号词"] = signal_word
        
        # H代码（危险性说明）
        h_statements = self._extract_h_statements(content)
        if h_statements:
            fields["危险性说明"] = "\n".join(h_statements)
            # 同时保存结构化的H代码列表
            h_codes = [self._extract_h_code(stmt) for stmt in h_statements]
            h_codes = [code for code in h_codes if code]
            if h_codes:
                fields["H代码列表"] = list(set(h_codes))
        
        # P代码（防范说明）
        p_statements = self._extract_p_statements(content)
        if p_statements:
            fields["防范说明"] = p_statements
            # 同时保存结构化的P代码列表
            p_codes = [self._extract_p_code(stmt) for stmt in p_statements.split('\n') if stmt.strip()]
            p_codes = [code for code in p_codes if code]
            if p_codes:
                fields["P代码列表"] = list(set(p_codes))
        
        # 象形图
        pictogram_patterns = [
            r"象形图[：:]\s*(.+?)(?:\n|$)",
            r"Pictogram[：:]\s*(.+?)(?:\n|$)",
        ]
        pictogram = self.extract_field_by_pattern(content, pictogram_patterns, "象形图")
        if pictogram:
            fields["象形图"] = pictogram
        
        return fields
    
    def _extract_h_statements(self, content: str) -> List[str]:
        """
        提取H代码及其描述
        
        :param content: 文本内容
        :return: H代码列表，格式：["H302 吞咽有害。", ...]
        """
        h_statements = []
        
        # 模式1: H302 吞咽有害。
        pattern1 = r"\b(H\d{3}(?:\+\d{3})?)\s+([^H\n]+?)(?=\n|H\d{3}|$)"
        matches1 = re.finditer(pattern1, content, re.IGNORECASE)
        for m in matches1:
            h_code = m.group(1).upper()
            desc = self.clean_value(m.group(2))
            if desc:
                h_statements.append(f"{h_code} {desc}")
        
        # 模式2: 如果模式1没找到，尝试查找单独的H代码
        if not h_statements:
            h_codes = re.findall(r"\b(H\d{3}(?:\+\d{3})?)\b", content, re.IGNORECASE)
            # 尝试从本地数据库获取描述
            try:
                from ...hazard_statement_database import HazardStatementDatabase
                db = HazardStatementDatabase()
                for h_code in h_codes:
                    h_code_upper = h_code.upper()
                    desc = db.lookup_description(h_code_upper)
                    if desc:
                        h_statements.append(f"{h_code_upper} {desc}")
                    else:
                        h_statements.append(h_code_upper)
            except Exception:
                # 如果数据库不可用，只返回代码
                h_statements = [h.upper() for h in h_codes]
        
        # 去重并保持顺序
        seen = set()
        unique_statements = []
        for stmt in h_statements:
            h_code_match = re.search(r'H\d{3}(?:\+\d{3})?', stmt, re.IGNORECASE)
            if h_code_match:
                h_code = h_code_match.group(0).upper()
                if h_code not in seen:
                    seen.add(h_code)
                    unique_statements.append(stmt)
        
        return unique_statements
    
    def _extract_p_statements(self, content: str) -> str:
        """
        提取P代码及其描述，按类别分组
        
        :param content: 文本内容
        :return: 格式化的防范说明文本
        """
        p_by_category: Dict[str, List[str]] = {
            "预防措施": [],
            "事故响应": [],
            "安全储存": [],
            "废弃处置": [],
        }
        
        # 匹配P代码及其描述
        pattern1 = r"\b(P\d{3}(?:\+\d{3})?)\s+([^P\n]+?)(?=\n|P\d{3}|预防措施|事故响应|安全储存|废弃处置|$)"
        matches1 = re.finditer(pattern1, content, re.IGNORECASE)
        
        p_statements_map: Dict[str, str] = {}
        for m in matches1:
            p_code = m.group(1).upper()
            desc = self.clean_value(m.group(2))
            if desc:
                p_statements_map[p_code] = desc
        
        # 如果模式1没找到，尝试从本地数据库获取
        if not p_statements_map:
            p_codes = re.findall(r"\b(P\d{3}(?:\+\d{3})?)\b", content, re.IGNORECASE)
            try:
                from ...precaution_statement_database import PrecautionStatementDatabase
                db = PrecautionStatementDatabase()
                for p_code in p_codes:
                    p_code_upper = p_code.upper()
                    desc = db.lookup_description(p_code_upper)
                    if desc:
                        p_statements_map[p_code_upper] = desc
            except Exception:
                pass
        
        # 按类别分组P代码
        for p_code, desc in p_statements_map.items():
            category = self._classify_p_code(p_code)
            if category in p_by_category:
                p_by_category[category].append(f"{p_code} {desc}")
        
        # 构建格式化文本
        result_parts = []
        for category, statements in p_by_category.items():
            if statements:
                result_parts.append(category)
                result_parts.extend(statements)
                result_parts.append("")  # 空行分隔
        
        return "\n".join(result_parts).strip()
    
    def _classify_p_code(self, p_code: str) -> str:
        """
        根据P代码分类到防范类别
        
        :param p_code: P代码（如P201, P260, P301+P312等）
        :return: 类别名称
        """
        p_num_match = re.search(r'P(\d{3})', p_code.upper())
        if not p_num_match:
            return "预防措施"
        
        p_num = int(p_num_match.group(1))
        
        # P2xx: 预防措施
        if 200 <= p_num < 300:
            return "预防措施"
        # P3xx: 事故响应
        elif 300 <= p_num < 400:
            return "事故响应"
        # P4xx: 安全储存
        elif 400 <= p_num < 500:
            return "安全储存"
        # P5xx: 废弃处置
        elif 500 <= p_num < 600:
            return "废弃处置"
        else:
            return "预防措施"
    
    def _extract_h_code(self, statement: str) -> Optional[str]:
        """从H语句中提取H代码"""
        match = re.search(r'\b(H\d{3}(?:\+\d{3})?)\b', statement, re.IGNORECASE)
        return match.group(1).upper() if match else None
    
    def _extract_p_code(self, statement: str) -> Optional[str]:
        """从P语句中提取P代码"""
        match = re.search(r'\b(P\d{3}(?:\+\d{3})?)\b', statement, re.IGNORECASE)
        return match.group(1).upper() if match else None
