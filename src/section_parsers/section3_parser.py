# -*- coding: utf-8 -*-
"""
第三部分解析器：组成/成分信息
重点：表格提取
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
import re
from .base_section_parser import BaseSectionParser


class Section3Parser(BaseSectionParser):
    """第三部分解析器：组成/成分信息"""
    
    def __init__(self):
        super().__init__(section_num=3)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第三部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields = {}
        
        # 提取CAS号列表
        cas_pattern = r"\b(\d{2,7}-\d{2}-\d)\b"
        cas_matches = re.findall(cas_pattern, content)
        if cas_matches:
            valid_cas = [cas for cas in cas_matches if self.validate_cas_number(cas)]
            if valid_cas:
                fields["cas_numbers"] = list(set(valid_cas))
        
        # 尝试提取表格形式的成分信息
        ingredients = self._extract_ingredients_from_table(content)
        if not ingredients:
            # 如果表格提取失败，尝试文本模式提取
            ingredients = self._extract_ingredients_from_text(content)
        
        if ingredients:
            fields["ingredients"] = ingredients
        
        return fields
    
    def _extract_ingredients_from_table(self, content: str) -> List[Dict[str, Any]]:
        """
        从表格中提取成分信息
        
        :param content: 部分内容
        :return: 成分列表
        """
        ingredients = []
        
        # 查找表格（通过表头识别）
        header_patterns = [
            r"成分|Ingredient",
            r"CAS|CAS号",
            r"含量|Concentration",
            r"中文名称|Chinese\s*Name",
            r"英文名称|English\s*Name",
        ]
        
        table_rows = self.extract_table_data(content, header_patterns)
        
        for row in table_rows:
            ingredient: Dict[str, Any] = {}
            
            # 从表格行中提取信息
            row_text = " ".join(row.values())
            
            # 提取CAS号
            cas_match = re.search(r"(\d{2,7}-\d{2}-\d)", row_text)
            if cas_match:
                cas = cas_match.group(1)
                if self.validate_cas_number(cas):
                    ingredient["cas_number"] = cas
            
            # 提取中文名称（包含中文字符）
            chinese_match = re.search(r"([\u4e00-\u9fff]+(?:[\u4e00-\u9fff\s]+)*)", row_text)
            if chinese_match:
                ingredient["chinese_name"] = self.clean_value(chinese_match.group(1))
            
            # 提取英文名称（字母单词）
            english_match = re.search(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)", row_text)
            if english_match:
                ingredient["english_name"] = self.clean_value(english_match.group(1))
            
            # 提取含量（百分比）
            conc_match = re.search(r"(\d+\.?\d*)\s*%", row_text)
            if conc_match:
                ingredient["concentration"] = conc_match.group(1) + "%"
            
            # 提取危险性类别
            hazard_match = re.search(
                r"(Acute\s*Tox\.?\s*\d+|Carc\.?\s*\d+|Skin\s*Sens\.?\s*\d+)",
                row_text,
                re.IGNORECASE
            )
            if hazard_match:
                ingredient["hazard_category"] = hazard_match.group(1)
            
            # 如果至少有一个字段，添加到列表
            if ingredient:
                ingredients.append(ingredient)
        
        return ingredients
    
    def _extract_ingredients_from_text(self, content: str) -> List[Dict[str, Any]]:
        """
        从文本中提取成分信息（非表格格式）
        
        :param content: 部分内容
        :return: 成分列表
        """
        ingredients = []
        lines = content.split('\n')
        
        # 查找包含CAS号的行
        for i, line in enumerate(lines):
            cas_match = re.search(r"(\d{2,7}-\d{2}-\d)", line)
            if cas_match:
                cas = cas_match.group(1)
                if not self.validate_cas_number(cas):
                    continue
                
                ingredient: Dict[str, Any] = {"cas_number": cas}
                
                # 尝试从当前行和前后行提取信息
                context_lines = lines[max(0, i-1):min(len(lines), i+2)]
                context_text = " ".join(context_lines)
                
                # 提取中文名称
                chinese_match = re.search(r"([\u4e00-\u9fff]+(?:[\u4e00-\u9fff\s]+)*)", context_text)
                if chinese_match:
                    ingredient["chinese_name"] = self.clean_value(chinese_match.group(1))
                
                # 提取英文名称
                english_match = re.search(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)", context_text)
                if english_match:
                    ingredient["english_name"] = self.clean_value(english_match.group(1))
                
                # 提取含量
                conc_match = re.search(r"(\d+\.?\d*)\s*%", context_text)
                if conc_match:
                    ingredient["concentration"] = conc_match.group(1) + "%"
                
                if ingredient:
                    ingredients.append(ingredient)
        
        return ingredients
