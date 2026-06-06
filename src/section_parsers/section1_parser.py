# -*- coding: utf-8 -*-
"""
第一部分解析器：化学品及企业标识
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
from .base_section_parser import BaseSectionParser


class Section1Parser(BaseSectionParser):
    """第一部分解析器：化学品及企业标识"""
    
    def __init__(self):
        super().__init__(section_num=1)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第一部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields = {}
        
        # 产品名称
        product_name_patterns = [
            r"产品名称[：:]\s*(.+?)(?:\n|$)",
            r"Product\s*Name[：:]\s*(.+?)(?:\n|$)",
            r"Chemical\s*Name[：:]\s*(.+?)(?:\n|$)",
            r"物质名称[：:]\s*(.+?)(?:\n|$)",
        ]
        product_name = self.extract_field_by_pattern(content, product_name_patterns, "产品名称")
        if product_name:
            fields["产品名称"] = product_name
        
        # CAS号（可能多个）
        cas_patterns = [
            r"CAS[号\s]*[：:]\s*(\d{2,7}-\d{2}-\d)",
            r"CAS\s*No[：:]\s*(\d{2,7}-\d{2}-\d)",
            r"CAS\s*Number[：:]\s*(\d{2,7}-\d{2}-\d)",
        ]
        cas_numbers = self.extract_field_by_pattern(content, cas_patterns, "CAS号", multi_value=True)
        if cas_numbers:
            # 验证CAS号
            valid_cas = [cas for cas in cas_numbers if self.validate_cas_number(cas)]
            if valid_cas:
                fields["CAS号"] = valid_cas[0] if len(valid_cas) == 1 else valid_cas
                if len(valid_cas) > 1:
                    fields["CAS号列表"] = valid_cas
        
        # 分子式
        molecular_formula_patterns = [
            r"分子式[：:]\s*([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*)*)",
            r"Molecular\s*Formula[：:]\s*([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*)*)",
        ]
        molecular_formula = self.extract_field_by_pattern(content, molecular_formula_patterns, "分子式")
        if molecular_formula:
            fields["分子式"] = molecular_formula
        
        # 分子量
        molecular_weight_patterns = [
            r"分子量[：:]\s*([0-9.]+)",
            r"Molecular\s*Weight[：:]\s*([0-9.]+)",
            r"MW[：:]\s*([0-9.]+)",
        ]
        molecular_weight = self.extract_field_by_pattern(content, molecular_weight_patterns, "分子量")
        if molecular_weight:
            fields["分子量"] = molecular_weight
        
        # 公司信息
        company_patterns = [
            r"公司[：:]\s*(.+?)(?:\n|地址|电话|$)",
            r"Company[：:]\s*(.+?)(?:\n|Address|Phone|$)",
            r"制造商[：:]\s*(.+?)(?:\n|地址|电话|$)",
            r"Manufacturer[：:]\s*(.+?)(?:\n|Address|Phone|$)",
        ]
        company = self.extract_field_by_pattern(content, company_patterns, "公司名称")
        if company:
            fields["公司名称"] = company
        
        # 地址
        address_patterns = [
            r"地址[：:]\s*(.+?)(?:\n|电话|邮编|$)",
            r"Address[：:]\s*(.+?)(?:\n|Phone|Postal|$)",
        ]
        address = self.extract_field_by_pattern(content, address_patterns, "地址")
        if address:
            fields["地址"] = address
        
        # 电话
        phone_patterns = [
            r"电话[：:]\s*([+\d\s-]+)",
            r"Phone[：:]\s*([+\d\s-]+)",
            r"Tel[：:]\s*([+\d\s-]+)",
        ]
        phone = self.extract_field_by_pattern(content, phone_patterns, "电话")
        if phone:
            fields["电话"] = phone
        
        # 紧急联系电话
        emergency_patterns = [
            r"紧急联系电话[：:]\s*([+\d\s-]+)",
            r"Emergency\s*Phone[：:]\s*([+\d\s-]+)",
        ]
        emergency_phone = self.extract_field_by_pattern(content, emergency_patterns, "紧急联系电话")
        if emergency_phone:
            fields["紧急联系电话"] = emergency_phone
        
        return fields
