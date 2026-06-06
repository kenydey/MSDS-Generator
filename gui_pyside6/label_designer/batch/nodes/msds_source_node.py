# -*- coding: utf-8 -*-
"""
MSDS 数据源节点：从 MSDS 数据库加载记录
"""

from __future__ import annotations

try:
    from NodeGraphQt import BaseNode
except ImportError:
    BaseNode = object  # type: ignore


class MSDSSourceNode(BaseNode):
    """从 MSDS 数据库加载记录，可配置公司/产品过滤，并支持手动选择"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "MSDS 数据源"

    def __init__(self):
        super().__init__()
        self.add_output("records")
        self.add_combo_menu("filter_mode", "过滤模式", items=["全部", "指定公司", "指定产品"])
        self.add_text_input("company_filter", "公司名称", tab="筛选")
        self.add_text_input("product_filter", "产品名称", tab="筛选")
        # 由批量窗口中的“选择 MSDS”按钮写入，仅用于显示和配置
        self.add_text_input("selected_count", "已选数量", tab="选择")
        self.add_text_input("selected_keys", "选中键(JSON)", tab="选择")
