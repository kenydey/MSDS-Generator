# -*- coding: utf-8 -*-
"""
PDF模板识别模块
识别常见MSDS/SDS模板，应用模板特定解析规则
支持标准GHS格式、ISO 11014格式、自定义企业模板等
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path

from .pdf_import_constants import PDFTemplateType


class PDFTemplateDetector:
    """PDF模板检测器"""
    
    def __init__(self):
        """初始化模板检测器"""
        self.template_features = self._load_template_features()
    
    def _load_template_features(self) -> Dict[str, Dict[str, Any]]:
        """
        加载模板特征定义
        
        :return: 模板特征字典
        """
        return {
            PDFTemplateType.STANDARD_GHS: {
                "name": "标准GHS格式（16章节）",
                "header_patterns": [
                    r"第一部分\s*[：:]\s*化学品及企业标识",
                    r"1\.\s*Identification",
                    r"Section\s*1[：:]\s*Identification",
                ],
                "footer_patterns": [
                    r"第十六部分\s*[：:]\s*其他信息",
                    r"16\.\s*Other",
                    r"Section\s*16[：:]\s*Other",
                ],
                "section_format": "numbered",  # 编号格式
                "table_style": "standard",  # 标准表格样式
                "keywords": ["GHS", "UN GHS", "Globally Harmonized System"],
            },
            PDFTemplateType.ISO_11014: {
                "name": "ISO 11014格式",
                "header_patterns": [
                    r"ISO\s*11014",
                    r"Safety\s*Data\s*Sheet",
                ],
                "footer_patterns": [],
                "section_format": "iso",  # ISO格式
                "table_style": "iso",
                "keywords": ["ISO 11014", "Safety Data Sheet"],
            },
            PDFTemplateType.CUSTOM_ENTERPRISE: {
                "name": "自定义企业模板",
                "header_patterns": [
                    r"安全数据表",
                    r"Material\s*Safety\s*Data\s*Sheet",
                    r"MSDS",
                ],
                "footer_patterns": [],
                "section_format": "custom",
                "table_style": "custom",
                "keywords": ["MSDS", "Material Safety"],
            },
        }
    
    def detect_template(
        self,
        text: str,
        pdf_metadata: Optional[Dict[str, Any]] = None
    ) -> Tuple[str, Dict[str, Any]]:
        """
        检测PDF模板类型
        
        :param text: PDF文本内容
        :param pdf_metadata: PDF元数据（可选）
        :return: (模板类型, 模板特征和匹配信息)
        """
        if not text or len(text.strip()) < 100:
            return PDFTemplateType.UNKNOWN, {}
        
        # 计算每个模板的匹配分数
        scores: Dict[str, float] = {}
        match_details: Dict[str, Dict[str, Any]] = {}
        
        for template_type, features in self.template_features.items():
            score = 0.0
            matches = {
                "header_matches": 0,
                "footer_matches": 0,
                "keyword_matches": 0,
                "section_format_matches": 0,
            }
            
            # 1. 检查页眉模式
            for pattern in features.get("header_patterns", []):
                if re.search(pattern, text, re.IGNORECASE):
                    matches["header_matches"] += 1
                    score += 20.0
            
            # 2. 检查页脚模式
            for pattern in features.get("footer_patterns", []):
                if re.search(pattern, text, re.IGNORECASE):
                    matches["footer_matches"] += 1
                    score += 10.0
            
            # 3. 检查关键词
            for keyword in features.get("keywords", []):
                if keyword.lower() in text.lower():
                    matches["keyword_matches"] += 1
                    score += 15.0
            
            # 4. 检查章节格式
            section_format = features.get("section_format", "")
            if section_format == "numbered":
                # 检查是否有编号的章节（如"第一部分"、"1. Identification"）
                numbered_sections = len(re.findall(
                    r'(?:第[一二三四五六七八九十\d]+部分|第\s*\d+\s*部分|\d+\.\s*(?:Identification|Hazard|Composition))',
                    text,
                    re.IGNORECASE
                ))
                if numbered_sections >= 3:
                    matches["section_format_matches"] = numbered_sections
                    score += min(numbered_sections * 5.0, 30.0)
            
            scores[template_type] = score
            match_details[template_type] = matches
        
        # 选择得分最高的模板
        if scores:
            best_template = max(scores.items(), key=lambda x: x[1])
            if best_template[1] > 30.0:  # 最低阈值
                return best_template[0], {
                    "score": best_template[1],
                    "matches": match_details[best_template[0]],
                    "features": self.template_features[best_template[0]],
                }
        
        return PDFTemplateType.UNKNOWN, {}
    
    def get_parsing_rules(self, template_type: str) -> Dict[str, Any]:
        """
        获取模板特定的解析规则
        
        :param template_type: 模板类型
        :return: 解析规则字典
        """
        if template_type not in self.template_features:
            return {}
        
        features = self.template_features[template_type]
        rules = {
            "section_patterns": self._get_section_patterns(template_type),
            "field_extraction_rules": self._get_field_extraction_rules(template_type),
            "table_parsing_rules": self._get_table_parsing_rules(template_type),
        }
        
        return rules
    
    def _get_section_patterns(self, template_type: str) -> List[str]:
        """
        获取章节识别模式
        
        :param template_type: 模板类型
        :return: 章节模式列表
        """
        if template_type == PDFTemplateType.STANDARD_GHS:
            return [
                r"第一部分\s*[：:]\s*化学品及企业标识",
                r"第二部分\s*[：:]\s*危险性概述",
                r"第三部分\s*[：:]\s*组成/成分信息",
                r"1\.\s*Identification",
                r"2\.\s*Hazard",
                r"3\.\s*Composition",
            ]
        elif template_type == PDFTemplateType.ISO_11014:
            return [
                r"1\.\s*IDENTIFICATION",
                r"2\.\s*HAZARD",
                r"3\.\s*COMPOSITION",
            ]
        else:
            return []
    
    def _get_field_extraction_rules(self, template_type: str) -> Dict[str, List[str]]:
        """
        获取字段提取规则
        
        :param template_type: 模板类型
        :return: 字段提取规则字典
        """
        # 通用规则
        rules = {
            "product_name": [
                r"产品名称[：:]\s*(.+?)(?:\n|$)",
                r"Product\s*Name[：:]\s*(.+?)(?:\n|$)",
            ],
            "cas_number": [
                r"CAS[号\s]*[：:]\s*(\d{2,7}-\d{2}-\d)",
            ],
        }
        
        if template_type == PDFTemplateType.STANDARD_GHS:
            # GHS特定规则
            rules.update({
                "ghs_classification": [
                    r"GHS\s*危险性类别[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
                    r"GHS\s*Classification[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
                ],
                "signal_word": [
                    r"信号词[：:]\s*(危险|警告|Danger|Warning)",
                    r"Signal\s*Word[：:]\s*(危险|警告|Danger|Warning)",
                ],
            })
        
        return rules
    
    def _get_table_parsing_rules(self, template_type: str) -> Dict[str, Any]:
        """
        获取表格解析规则
        
        :param template_type: 模板类型
        :return: 表格解析规则字典
        """
        if template_type == PDFTemplateType.STANDARD_GHS:
            return {
                "ingredient_table": {
                    "header_patterns": [
                        r"成分|Ingredient",
                        r"CAS|CAS号",
                        r"含量|Concentration",
                    ],
                    "row_pattern": r"(.+?)\s+(\d{2,7}-\d{2}-\d)\s+(\d+\.?\d*%?)",
                },
                "exposure_limits_table": {
                    "header_patterns": [
                        r"职业接触限值|Occupational\s*Exposure",
                        r"物质|Substance",
                        r"限值|Limit",
                    ],
                },
            }
        else:
            return {}
    
    def predict_section_positions(
        self,
        text: str,
        template_type: str
    ) -> Dict[int, int]:
        """
        根据模板预测章节位置
        
        :param text: PDF文本内容
        :param template_type: 模板类型
        :return: {section_num: line_index}
        """
        positions: Dict[int, int] = {}
        lines = text.split('\n')
        
        section_patterns = self._get_section_patterns(template_type)
        
        for i, line in enumerate(lines):
            for section_num in range(1, 17):
                if section_num in positions:
                    continue
                
                # 检查是否匹配该章节的模式
                for pattern in section_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        # 尝试从模式中提取章节号
                        section_match = re.search(r'第?(\d+)', pattern)
                        if section_match:
                            found_section = int(section_match.group(1))
                            if found_section == section_num:
                                positions[section_num] = i
                                break
        
        return positions
