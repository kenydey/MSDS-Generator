# -*- coding: utf-8 -*-
"""
第八部分解析器：接触控制和个体防护
重点：职业接触限值表格
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
import re
from .base_section_parser import BaseSectionParser


class Section8Parser(BaseSectionParser):
    """第八部分解析器：接触控制和个体防护"""
    
    def __init__(self):
        super().__init__(section_num=8)
    
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析第八部分内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        fields: Dict[str, Any] = {}
        
        # 工程控制
        engineering_patterns = [
            r"工程控制[^：:]*[：:]\s*(.+?)(?=\n\n|职业接触限值|个体防护|呼吸系统|$)",
            r"Engineering\s*Control[^：:]*[：:]\s*(.+?)(?=\n\n|Occupational|Personal|Respiratory|$)",
        ]
        engineering = self.extract_field_by_pattern(content, engineering_patterns, "工程控制")
        if engineering:
            fields["工程控制"] = engineering[:2000]  # 限制长度
        
        # 职业接触限值（整段或表格）
        exposure_limits = self._extract_exposure_limits(content)
        if exposure_limits:
            fields["职业接触限值"] = exposure_limits
        
        # 呼吸系统防护
        respiratory_patterns = [
            r"呼吸系统防护[^：:]*[：:]\s*(.+?)(?=\n\n|眼睛|手防护|皮肤|$)",
            r"Respiratory[^：:]*[：:]\s*(.+?)(?=\n\n|Eye|Hand|Skin|$)",
        ]
        respiratory = self.extract_field_by_pattern(content, respiratory_patterns, "呼吸系统防护")
        if respiratory:
            fields["呼吸系统防护"] = respiratory[:1500]
        
        # 眼睛防护
        eye_patterns = [
            r"眼睛防护[^：:]*[：:]\s*(.+?)(?=\n\n|手防护|皮肤|呼吸|$)",
            r"Eye\s*Protection[^：:]*[：:]\s*(.+?)(?=\n\n|Hand|Skin|Respiratory|$)",
        ]
        eye = self.extract_field_by_pattern(content, eye_patterns, "眼睛防护")
        if eye:
            fields["眼睛防护"] = eye[:1500]
        
        # 手防护
        hand_patterns = [
            r"手防护[^：:]*[：:]\s*(.+?)(?=\n\n|皮肤|呼吸|眼睛|$)",
            r"Hand\s*Protection[^：:]*[：:]\s*(.+?)(?=\n\n|Skin|Respiratory|Eye|$)",
        ]
        hand = self.extract_field_by_pattern(content, hand_patterns, "手防护")
        if hand:
            fields["手防护"] = hand[:1500]
        
        # 皮肤和身体防护
        skin_patterns = [
            r"皮肤和身体防护[^：:]*[：:]\s*(.+?)(?=\n\n|呼吸|眼睛|手|特殊|$)",
            r"Skin\s*and\s*Body[^：:]*[：:]\s*(.+?)(?=\n\n|Respiratory|Eye|Hand|Special|$)",
        ]
        skin = self.extract_field_by_pattern(content, skin_patterns, "皮肤和身体防护")
        if skin:
            fields["皮肤和身体防护"] = skin[:1500]
        
        # 特殊条件下的特殊防护措施
        special_patterns = [
            r"特殊条件下的特殊防护措施[^：:]*[：:]\s*(.+?)$",
            r"Special\s*protection[^：:]*[：:]\s*(.+?)$",
        ]
        special = self.extract_field_by_pattern(content, special_patterns, "特殊条件下的特殊防护措施")
        if special:
            fields["特殊条件下的特殊防护措施"] = special[:1500]
        
        return fields
    
    def _extract_exposure_limits(self, content: str) -> Optional[str]:
        """
        提取职业接触限值（支持表格和文本格式）
        
        :param content: 章节内容
        :return: 职业接触限值文本
        """
        # 首先尝试提取表格格式
        header_patterns = [
            r"职业接触限值|Occupational\s*Exposure",
            r"物质|Substance",
            r"限值|Limit",
            r"TLV|PEL|OEL",
        ]
        
        table_rows = self.extract_table_data(content, header_patterns)
        if table_rows:
            # 将表格转换为文本格式
            lines = []
            for row in table_rows:
                row_text = " | ".join([f"{k}: {v}" for k, v in row.items() if v])
                if row_text:
                    lines.append(row_text)
            if lines:
                return "\n".join(lines)
        
        # 如果表格提取失败，尝试文本模式
        patterns = [
            r"职业接触限值[^：:]*[：:]\s*(.+?)(?=\n\n[^\s]|工程控制|个体防护|呼吸系统|$)",
            r"Occupational\s*Exposure[^：:]*[：:]\s*(.+?)(?=\n\n[^\s]|Engineering|Personal|Respiratory|$)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if match:
                text = self.clean_value(match.group(1))
                if text:
                    return text[:3000]  # 限制长度
        
        return None
