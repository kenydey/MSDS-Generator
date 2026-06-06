# -*- coding: utf-8 -*-
"""
第十一部分解析器：毒理学信息
"""

from __future__ import annotations

from typing import Dict, Any, Optional
from .base_section_parser import BaseSectionParser


class Section11Parser(BaseSectionParser):
    """第十一部分解析器：毒理学信息"""
    
    def __init__(self):
        super().__init__(section_num=11)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第十一部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields = {}
        
        # LD50
        ld50_patterns = [
            r"LD50[：:]\s*(.+?)(?:\n|$)",
            r"LD\s*50[：:]\s*(.+?)(?:\n|$)",
            r"LD50\s*\([^)]+\)[：:]\s*(.+?)(?:\n|$)",
        ]
        ld50 = self.extract_field_by_pattern(content, ld50_patterns, "LD50")
        if ld50:
            fields["LD50"] = ld50[:500]  # 限制长度
        
        # LC50
        lc50_patterns = [
            r"LC50[：:]\s*(.+?)(?:\n|$)",
            r"LC\s*50[：:]\s*(.+?)(?:\n|$)",
            r"LC50\s*\([^)]+\)[：:]\s*(.+?)(?:\n|$)",
        ]
        lc50 = self.extract_field_by_pattern(content, lc50_patterns, "LC50")
        if lc50:
            fields["LC50"] = lc50[:500]
        
        # 急性毒性
        acute_patterns = [
            r"急性毒性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Acute\s*Toxicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        acute = self.extract_field_by_pattern(content, acute_patterns, "急性毒性")
        if acute:
            fields["急性毒性"] = acute[:2000]  # 限制长度
        
        # 慢性毒性
        chronic_patterns = [
            r"慢性毒性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Chronic\s*Toxicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        chronic = self.extract_field_by_pattern(content, chronic_patterns, "慢性毒性")
        if chronic:
            fields["慢性毒性"] = chronic[:2000]
        
        # 致癌性
        carcinogenicity_patterns = [
            r"致癌性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Carcinogenicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        carcinogenicity = self.extract_field_by_pattern(content, carcinogenicity_patterns, "致癌性")
        if carcinogenicity:
            fields["致癌性"] = carcinogenicity[:2000]
        
        # 致突变性
        mutagenicity_patterns = [
            r"致突变性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Mutagenicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        mutagenicity = self.extract_field_by_pattern(content, mutagenicity_patterns, "致突变性")
        if mutagenicity:
            fields["致突变性"] = mutagenicity[:2000]
        
        # 生殖毒性
        reproductive_patterns = [
            r"生殖毒性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Reproductive\s*Toxicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        reproductive = self.extract_field_by_pattern(content, reproductive_patterns, "生殖毒性")
        if reproductive:
            fields["生殖毒性"] = reproductive[:2000]
        
        return fields
