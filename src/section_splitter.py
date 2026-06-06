# -*- coding: utf-8 -*-
"""
GHS 16章节切分模块
精确切分16个GHS章节，处理章节重叠和缺失
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass

from .pdf_import_constants import SECTION_PATTERNS_ENHANCED, GHS_SECTION_NAMES_ZH


@dataclass
class SectionInfo:
    """章节信息"""
    section_num: int
    start_line: int
    end_line: Optional[int] = None
    title: str = ""
    title_variant: str = ""
    format_type: str = "text"  # text, table, mixed
    page_range: Optional[Tuple[int, int]] = None
    is_complete: bool = True
    raw_content: str = ""


class SectionSplitter:
    """章节切分器：智能切分GHS 16章节"""
    
    def __init__(self):
        """初始化章节切分器"""
        self.section_patterns = SECTION_PATTERNS_ENHANCED
    
    def identify_sections(
        self,
        text: str,
        use_multiple_modes: bool = True
    ) -> Dict[int, SectionInfo]:
        """
        识别各部分在文本中的位置（多模式匹配）
        
        :param text: 文本内容
        :param use_multiple_modes: 是否使用多模式匹配（标题、页码、目录）
        :return: {section_num: SectionInfo}
        """
        lines = text.split('\n')
        sections: Dict[int, SectionInfo] = {}
        
        # 模式1：标题匹配（主要方法）
        title_matches = self._match_section_titles(lines)
        
        # 模式2：页码匹配（如果启用）
        if use_multiple_modes:
            page_matches = self._match_section_by_pages(lines)
            # 合并页码匹配结果
            for section_num, line_idx in page_matches.items():
                if section_num not in title_matches:
                    title_matches[section_num] = line_idx
        
        # 模式3：目录匹配（如果启用）
        if use_multiple_modes:
            toc_matches = self._match_section_by_toc(lines)
            # 合并目录匹配结果
            for section_num, line_idx in toc_matches.items():
                if section_num not in title_matches:
                    title_matches[section_num] = line_idx
        
        # 创建SectionInfo对象
        for section_num, line_idx in sorted(title_matches.items()):
            title_variant = self._extract_title_variant(lines[line_idx], section_num)
            sections[section_num] = SectionInfo(
                section_num=section_num,
                start_line=line_idx,
                title=GHS_SECTION_NAMES_ZH.get(section_num, f"第{section_num}部分"),
                title_variant=title_variant,
            )
        
        # 检测章节边界（处理重叠）
        sections = self._detect_section_boundaries(lines, sections)
        
        # 检测缺失章节
        missing_sections = self._detect_missing_sections(sections)
        for section_num in missing_sections:
            self._log(f"警告：未找到第{section_num}部分")
        
        # 验证章节顺序
        self._validate_section_order(sections)
        
        return sections
    
    def _match_section_titles(self, lines: List[str]) -> Dict[int, int]:
        """
        通过标题匹配识别章节
        
        :param lines: 文本行列表
        :return: {section_num: line_index}
        """
        positions: Dict[int, int] = {}
        
        for i, line in enumerate(lines):
            for section_num, patterns in self.section_patterns.items():
                if section_num in positions:
                    continue
                
                # 检查中文模式
                for pattern_str in patterns.get("zh", []):
                    if re.search(pattern_str, line, re.IGNORECASE):
                        positions[section_num] = i
                        break
                
                # 检查英文模式
                if section_num not in positions:
                    for pattern_str in patterns.get("en", []):
                        if re.search(pattern_str, line, re.IGNORECASE):
                            positions[section_num] = i
                            break
        
        return positions
    
    def _match_section_by_pages(self, lines: List[str]) -> Dict[int, int]:
        """
        通过页码匹配识别章节（如果PDF有目录或页码标记）
        
        :param lines: 文本行列表
        :return: {section_num: line_index}
        """
        positions: Dict[int, int] = {}
        
        # 查找页码模式（如"第1页"、"Page 1"、"1 / 16"等）
        page_patterns = [
            r'第\s*(\d+)\s*页',
            r'Page\s*(\d+)',
            r'(\d+)\s*/\s*\d+',
        ]
        
        # 查找章节编号和页码的组合
        for i, line in enumerate(lines):
            for section_num in range(1, 17):
                if section_num in positions:
                    continue
                
                # 检查是否包含章节编号和页码
                section_pattern = rf'第\s*{section_num}\s*部分|{section_num}\s*\.'
                if re.search(section_pattern, line, re.IGNORECASE):
                    # 检查是否在同一行或附近有页码
                    for j in range(max(0, i-2), min(len(lines), i+3)):
                        for pattern in page_patterns:
                            if re.search(pattern, lines[j], re.IGNORECASE):
                                positions[section_num] = i
                                break
                        if section_num in positions:
                            break
        
        return positions
    
    def _match_section_by_toc(self, lines: List[str]) -> Dict[int, int]:
        """
        通过目录匹配识别章节
        
        :param lines: 文本行列表
        :return: {section_num: line_index}
        """
        positions: Dict[int, int] = {}
        
        # 查找目录区域（通常包含"目录"、"Contents"等关键词）
        toc_start = -1
        toc_end = -1
        
        for i, line in enumerate(lines):
            if re.search(r'目录|Contents|Table\s*of\s*Contents', line, re.IGNORECASE):
                toc_start = i
                # 目录通常在前50行内
                toc_end = min(i + 50, len(lines))
                break
        
        if toc_start < 0:
            return positions
        
        # 在目录区域查找章节引用
        for i in range(toc_start, toc_end):
            line = lines[i]
            for section_num in range(1, 17):
                if section_num in positions:
                    continue
                
                # 检查目录中的章节引用
                section_pattern = rf'第\s*{section_num}\s*部分|{section_num}\s*\.\s*(?:Identification|Hazard|Composition)'
                if re.search(section_pattern, line, re.IGNORECASE):
                    # 查找对应的章节位置（在目录之后）
                    for j in range(toc_end, len(lines)):
                        if self._is_section_start(lines[j], section_num):
                            positions[section_num] = j
                            break
                    break
        
        return positions
    
    def _is_section_start(self, line: str, section_num: int) -> bool:
        """检查是否是章节开始"""
        patterns = self.section_patterns.get(section_num, {})
        for pattern_list in [patterns.get("zh", []), patterns.get("en", [])]:
            for pattern_str in pattern_list:
                if re.search(pattern_str, line, re.IGNORECASE):
                    return True
        return False
    
    def _extract_title_variant(self, line: str, section_num: int) -> str:
        """
        提取章节标题变体
        
        :param line: 包含章节标题的行
        :param section_num: 章节编号
        :return: 标题变体
        """
        # 尝试提取完整的标题文本
        patterns = self.section_patterns.get(section_num, {})
        for pattern_list in [patterns.get("zh", []), patterns.get("en", [])]:
            for pattern_str in pattern_list:
                match = re.search(pattern_str, line, re.IGNORECASE)
                if match:
                    return match.group(0).strip()
        return line.strip()[:50]  # 返回前50个字符
    
    def _detect_section_boundaries(
        self,
        lines: List[str],
        sections: Dict[int, SectionInfo]
    ) -> Dict[int, SectionInfo]:
        """
        检测章节边界（处理章节重叠）
        
        :param lines: 文本行列表
        :param sections: 章节信息字典
        :return: 更新后的章节信息字典
        """
        sorted_sections = sorted(sections.items(), key=lambda x: x[1].start_line)
        
        for i, (section_num, section_info) in enumerate(sorted_sections):
            # 查找下一个章节的开始位置
            if i + 1 < len(sorted_sections):
                next_section_num, next_section_info = sorted_sections[i + 1]
                section_info.end_line = next_section_info.start_line
            else:
                # 最后一个章节，结束于文本末尾
                section_info.end_line = len(lines)
            
            # 提取章节内容
            start = section_info.start_line
            end = section_info.end_line
            if end is not None:
                section_info.raw_content = '\n'.join(lines[start:end])
                
                # 检测章节格式类型
                section_info.format_type = self._detect_section_format(section_info.raw_content)
                
                # 检查章节完整性
                section_info.is_complete = self._check_section_completeness(
                    section_info.raw_content,
                    section_num
                )
        
        return sections
    
    def _detect_section_format(self, content: str) -> str:
        """
        检测章节格式类型（文本、表格、混合）
        
        :param content: 章节内容
        :return: 格式类型
        """
        # 检测表格（通过制表符、多个空格分隔等）
        lines = content.split('\n')
        table_lines = 0
        
        for line in lines[:20]:  # 检查前20行
            # 如果一行包含多个制表符或连续空格，可能是表格
            if '\t' in line or re.search(r'\s{3,}', line):
                table_lines += 1
        
        if table_lines > len(lines) * 0.3:
            return "table"
        elif table_lines > 0:
            return "mixed"
        else:
            return "text"
    
    def _check_section_completeness(self, content: str, section_num: int) -> bool:
        """
        检查章节内容完整性
        
        :param content: 章节内容
        :param section_num: 章节编号
        :return: 是否完整
        """
        if not content or len(content.strip()) < 50:
            return False
        
        # 检查是否包含该章节的关键词
        keywords = self.section_patterns.get(section_num, {}).get("keywords", [])
        if keywords:
            found_keywords = sum(1 for kw in keywords if kw.lower() in content.lower())
            return found_keywords > 0
        
        return True
    
    def _detect_missing_sections(
        self,
        sections: Dict[int, SectionInfo]
    ) -> List[int]:
        """
        检测缺失的章节
        
        :param sections: 章节信息字典
        :return: 缺失的章节编号列表
        """
        found_sections = set(sections.keys())
        expected_sections = set(range(1, 17))
        missing = expected_sections - found_sections
        return sorted(list(missing))
    
    def _validate_section_order(
        self,
        sections: Dict[int, SectionInfo]
    ) -> List[int]:
        """
        验证章节顺序
        
        :param sections: 章节信息字典
        :return: 顺序错误的章节编号列表
        """
        sorted_sections = sorted(sections.items(), key=lambda x: x[1].start_line)
        out_of_order = []
        
        for i, (section_num, _) in enumerate(sorted_sections):
            expected_num = i + 1
            if section_num != expected_num:
                # 允许跳过某些章节，但记录警告
                if section_num > expected_num:
                    out_of_order.append(section_num)
        
        return out_of_order
    
    def split_section_content(
        self,
        text: str,
        section_num: int,
        section_info: SectionInfo
    ) -> str:
        """
        切分指定章节的内容
        
        :param text: 完整文本
        :param section_num: 章节编号
        :param section_info: 章节信息
        :return: 章节内容
        """
        if section_info.raw_content:
            return section_info.raw_content
        
        lines = text.split('\n')
        start = section_info.start_line
        end = section_info.end_line
        
        if end is None:
            end = len(lines)
        
        if start < end:
            return '\n'.join(lines[start:end])
        
        return ""
    
    def _log(self, message: str):
        """记录日志（可以重写为实际日志系统）"""
        pass  # 默认不记录，由调用者处理
