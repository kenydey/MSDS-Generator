# -*- coding: utf-8 -*-
"""
元素选择节点：勾选需显示的 GHS 元素
"""

from __future__ import annotations

try:
    from NodeGraphQt import BaseNode
except ImportError:
    BaseNode = object  # type: ignore

from ..ghs_element_roles import GHS_ELEMENT_ROLES


class ElementSelectorNode(BaseNode):
    """勾选需显示的 GHS 元素（与 ghs_element_roles 一致）"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "元素选择"

    def __init__(self):
        super().__init__()
        self.add_input("records")
        self.add_output("element_config")
        for key, label in GHS_ELEMENT_ROLES:
            self.add_checkbox(key, "", label, True)
