# -*- coding: utf-8 -*-
"""
基础Section解析器
提供通用的字段提取、验证和清洗功能
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Tuple


class BaseSectionParser(ABC):
    """基础Section解析器抽象类"""
    
    def __init__(self, section_num: int):
        """
        初始化解析器
        
        :param section_num: 章节编号（1-16）
        """
        self.section_num = section_num
    
    @abstractmethod
    def parse(self, content: str) -> Dict[str, Any]:
        """
        解析章节内容
        
        :param content: 章节文本内容
        :return: 解析后的字段字典
        """
        pass
    
    def extract_field_by_pattern(
        self,
        content: str,
        patterns: List[str],
        field_name: str,
        multi_value: bool = False
    ) -> Optional[Any]:
        """
        通过正则模式提取字段
        
        :param content: 文本内容
        :param patterns: 正则模式列表
        :param field_name: 字段名称
        :param multi_value: 是否允许多值
        :return: 提取的值（如果multi_value=True则返回列表）
        """
        values = []
        
        for pattern in patterns:
            matches = re.finditer(pattern, content, re.IGNORECASE | re.MULTILINE)
            for match in matches:
                value = match.group(1) if match.groups() else match.group(0)
                value = self.clean_value(value)
                if value:
                    if multi_value:
                        values.append(value)
                    else:
                        return value
        
        if multi_value:
            return list(set(values)) if values else None
        return None
    
    def clean_value(self, value: str) -> str:
        """
        清洗字段值
        
        :param value: 原始值
        :return: 清洗后的值
        """
        if not value:
            return ""
        
        # 移除首尾空白
        value = value.strip()
        
        # 移除多余的空白字符
        value = re.sub(r'\s+', ' ', value)
        
        # 移除常见的OCR错误字符
        value = value.replace('\x00', '')  # NULL字符
        value = value.replace('\ufeff', '')  # BOM
        
        return value
    
    def validate_cas_number(self, cas: str) -> bool:
        """
        验证CAS号格式
        
        :param cas: CAS号
        :return: 是否有效
        """
        if not cas:
            return False
        # CAS号格式：XXXXXXX-XX-X（2-7位数字-2位数字-1位数字）
        pattern = r'^\d{2,7}-\d{2}-\d$'
        return bool(re.match(pattern, cas))
    
    def validate_numeric_value(
        self,
        value: str,
        min_val: Optional[float] = None,
        max_val: Optional[float] = None
    ) -> Tuple[bool, Optional[float]]:
        """
        验证数值
        
        :param value: 数值字符串
        :param min_val: 最小值（可选）
        :param max_val: 最大值（可选）
        :return: (是否有效, 数值)
        """
        try:
            # 移除单位和其他字符，只保留数字和小数点
            numeric_str = re.sub(r'[^\d.]', '', value)
            if not numeric_str:
                return False, None
            
            num = float(numeric_str)
            
            if min_val is not None and num < min_val:
                return False, None
            if max_val is not None and num > max_val:
                return False, None
            
            return True, num
        except (ValueError, TypeError):
            return False, None
    
    def extract_table_data(
        self,
        content: str,
        header_patterns: Optional[List[str]] = None
    ) -> List[Dict[str, str]]:
        """
        从文本中提取表格数据
        
        :param content: 文本内容
        :param header_patterns: 表头模式（可选）
        :return: 表格行数据列表
        """
        rows = []
        lines = content.split('\n')
        
        # 查找表头
        header_line_idx = -1
        if header_patterns:
            for i, line in enumerate(lines):
                for pattern in header_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        header_line_idx = i
                        break
                if header_line_idx >= 0:
                    break
        
        # 如果找到表头，从表头下一行开始解析
        start_idx = header_line_idx + 1 if header_line_idx >= 0 else 0
        
        # 解析表格行（假设用制表符或多个空格分隔）
        for i in range(start_idx, len(lines)):
            line = lines[i].strip()
            if not line:
                continue
            
            # 尝试分割行（制表符优先，然后是多个空格）
            if '\t' in line:
                cells = [c.strip() for c in line.split('\t')]
            else:
                cells = re.split(r'\s{2,}', line)  # 多个空格分隔
            
            if len(cells) >= 2:  # 至少2列才认为是表格行
                row = {f"col_{j}": cell for j, cell in enumerate(cells)}
                rows.append(row)
        
        return rows
    
    def convert_temperature(
        self,
        value: str,
        from_unit: str = "℃",
        to_unit: str = "℃"
    ) -> Optional[str]:
        """
        转换温度单位
        
        :param value: 温度值字符串
        :param from_unit: 源单位（℃, ℉, K）
        :param to_unit: 目标单位（℃, ℉, K）
        :return: 转换后的温度字符串
        """
        valid, num = self.validate_numeric_value(value)
        if not valid or num is None:
            return None
        
        # 转换为摄氏度
        if from_unit == "℉":
            num = (num - 32) * 5 / 9
        elif from_unit == "K":
            num = num - 273.15
        
        # 从摄氏度转换
        if to_unit == "℉":
            num = num * 9 / 5 + 32
        elif to_unit == "K":
            num = num + 273.15
        
        return f"{num:.2f} {to_unit}"
    
    def convert_concentration(
        self,
        value: str,
        from_unit: str = "%",
        to_unit: str = "%"
    ) -> Optional[str]:
        """
        转换浓度单位
        
        :param value: 浓度值字符串
        :param from_unit: 源单位（%, ppm, ppb等）
        :param to_unit: 目标单位
        :return: 转换后的浓度字符串
        """
        valid, num = self.validate_numeric_value(value)
        if not valid or num is None:
            return None
        
        # 单位转换（这里简化处理，实际可能需要更复杂的转换）
        if from_unit == "ppm" and to_unit == "%":
            num = num / 10000
        elif from_unit == "ppb" and to_unit == "%":
            num = num / 10000000
        elif from_unit == "%" and to_unit == "ppm":
            num = num * 10000
        elif from_unit == "%" and to_unit == "ppb":
            num = num * 10000000
        
        return f"{num:.4f} {to_unit}"
