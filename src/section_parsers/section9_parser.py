# -*- coding: utf-8 -*-
"""
第九部分解析器：理化性质
"""

from __future__ import annotations

from typing import Dict, Any, Optional
from .base_section_parser import BaseSectionParser


class Section9Parser(BaseSectionParser):
    """第九部分解析器：理化性质"""
    
    def __init__(self):
        super().__init__(section_num=9)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第九部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields = {}
        
        # 沸点
        boiling_point_patterns = [
            r"沸点[：:]\s*([0-9.]+)\s*[℃°C]",
            r"Boiling\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            r"BP[：:]\s*([0-9.]+)\s*[℃°C]",
        ]
        boiling_point = self.extract_field_by_pattern(content, boiling_point_patterns, "沸点")
        if boiling_point:
            # 转换温度单位（如果需要）
            fields["沸点"] = self.convert_temperature(boiling_point + " ℃", "℃", "℃") or boiling_point + " ℃"
        
        # 熔点
        melting_point_patterns = [
            r"熔点[：:]\s*([0-9.]+)\s*[℃°C]",
            r"Melting\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            r"MP[：:]\s*([0-9.]+)\s*[℃°C]",
        ]
        melting_point = self.extract_field_by_pattern(content, melting_point_patterns, "熔点")
        if melting_point:
            fields["熔点"] = self.convert_temperature(melting_point + " ℃", "℃", "℃") or melting_point + " ℃"
        
        # 闪点
        flash_point_patterns = [
            r"闪点[：:]\s*([0-9.]+)\s*[℃°C]",
            r"Flash\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            r"FP[：:]\s*([0-9.]+)\s*[℃°C]",
        ]
        flash_point = self.extract_field_by_pattern(content, flash_point_patterns, "闪点")
        if flash_point:
            fields["闪点"] = self.convert_temperature(flash_point + " ℃", "℃", "℃") or flash_point + " ℃"
        
        # 密度
        density_patterns = [
            r"密度[：:]\s*([0-9.]+)\s*(?:g/cm³|g/ml|kg/m³)",
            r"Density[：:]\s*([0-9.]+)",
        ]
        density = self.extract_field_by_pattern(content, density_patterns, "密度")
        if density:
            fields["密度"] = density
        
        # 分子量（如果第一部分没有）
        molecular_weight_patterns = [
            r"分子量[：:]\s*([0-9.]+)",
            r"Molecular\s*Weight[：:]\s*([0-9.]+)",
            r"MW[：:]\s*([0-9.]+)",
        ]
        molecular_weight = self.extract_field_by_pattern(content, molecular_weight_patterns, "分子量")
        if molecular_weight:
            fields["分子量"] = molecular_weight
        
        # 外观
        appearance_patterns = [
            r"外观[：:]\s*(.+?)(?:\n|沸点|熔点|$)",
            r"Appearance[：:]\s*(.+?)(?:\n|Boiling|Melting|$)",
        ]
        appearance = self.extract_field_by_pattern(content, appearance_patterns, "外观")
        if appearance:
            fields["外观"] = appearance[:200]
        
        # 水溶性
        solubility_patterns = [
            r"水溶性[：:]\s*(.+?)(?:\n|$)",
            r"Water\s*Solubility[：:]\s*(.+?)(?:\n|$)",
        ]
        solubility = self.extract_field_by_pattern(content, solubility_patterns, "水溶性")
        if solubility:
            fields["水溶性"] = solubility[:200]
        
        # pH值
        ph_patterns = [
            r"pH[值\s]*[：:]\s*([0-9.]+)",
            r"pH\s*[：:]\s*([0-9.]+)",
        ]
        ph = self.extract_field_by_pattern(content, ph_patterns, "pH值")
        if ph:
            # 验证pH值范围（通常0-14）
            valid, ph_num = self.validate_numeric_value(ph, min_val=0, max_val=14)
            if valid and ph_num is not None:
                fields["pH值"] = str(ph_num)
        
        return fields
