# -*- coding: utf-8 -*-
"""第 5、6、7、11、12、13 部分（消防、泄漏应急、操作储存、毒理学、生态学、废弃处置）等生成器模块。"""

from .section5 import generate_section5_text
from .section6 import generate_section6_text
from .section7 import generate_section7_text
from .section11 import generate_section11_text
from .section12 import generate_section12_text
from .section13 import generate_section13_text

__all__ = [
    "generate_section5_text",
    "generate_section6_text",
    "generate_section7_text",
    "generate_section11_text",
    "generate_section12_text",
    "generate_section13_text",
]
