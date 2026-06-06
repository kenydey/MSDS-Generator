# -*- coding: utf-8 -*-
"""
Section解析器模块
为每个GHS章节提供专门的字段级解析器
"""

from .base_section_parser import BaseSectionParser
from .section1_parser import Section1Parser
from .section2_parser import Section2Parser
from .section3_parser import Section3Parser
from .section8_parser import Section8Parser
from .section9_parser import Section9Parser
from .section11_parser import Section11Parser

__all__ = [
    "BaseSectionParser",
    "Section1Parser",
    "Section2Parser",
    "Section3Parser",
    "Section8Parser",
    "Section9Parser",
    "Section11Parser",
]
