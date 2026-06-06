# -*- coding: utf-8 -*-
"""
条件分支节点：按条件分流入不同下游
"""

from __future__ import annotations

try:
    from NodeGraphQt import BaseNode
except ImportError:
    BaseNode = object  # type: ignore


class BranchNode(BaseNode):
    """按公司、产品类型等条件分流"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "条件分支"

    def __init__(self):
        super().__init__()
        self.add_input("records")
        self.add_output("branch_a")
        self.add_output("branch_b")
        self.add_combo_menu("field", "条件字段", items=["公司名称", "产品名称", "版本号"])
        self.add_text_input("value", "匹配值", tab="条件")
        self.add_combo_menu("op", "操作", items=["等于", "包含", "不等于"])
