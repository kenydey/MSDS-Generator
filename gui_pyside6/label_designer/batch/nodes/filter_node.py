# -*- coding: utf-8 -*-
"""
筛选节点：按公司、产品、版本号、日期范围筛选记录
"""

from __future__ import annotations

try:
    from NodeGraphQt import BaseNode
except ImportError:
    BaseNode = object  # type: ignore


class FilterNode(BaseNode):
    """按公司名称、产品名称、版本号、日期范围筛选"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "筛选"

    def __init__(self):
        super().__init__()
        self.add_input("records")
        self.add_output("filtered_records")
        self.add_text_input("company", "公司名称", tab="筛选")
        self.add_text_input("product", "产品名称", tab="筛选")
        self.add_text_input("version", "版本号", tab="筛选")
        self.add_text_input("date_from", "日期起", tab="筛选")
        self.add_text_input("date_to", "日期止", tab="筛选")
