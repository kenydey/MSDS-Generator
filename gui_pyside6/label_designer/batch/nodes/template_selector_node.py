# -*- coding: utf-8 -*-
"""
模板选择节点：在元素选择之后，指定批量生成使用的 GHS 模板
"""

from __future__ import annotations

try:
    from NodeGraphQt import BaseNode
except ImportError:
    BaseNode = object  # type: ignore


def _template_combo_items() -> list:
    """模板下拉项：无 + 名称 (id)。"""
    try:
        from gui_pyside6.label_designer.template_manager import list_templates
        templates = list_templates()
        return ["无"] + [f"{t.get('name', '') or t.get('id', '')} ({t.get('id', '')})" for t in templates]
    except Exception:
        return ["无"]


class TemplateSelectorNode(BaseNode):
    """选择 GHS 标签模板，用于批量生成（位于元素选择之后）"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "模板选择"

    def __init__(self):
        super().__init__()
        self.add_input("element_config", display_name=False)
        self.add_output("element_config", display_name=False)
        self.add_combo_menu(
            "template_id",
            "模板",
            items=_template_combo_items(),
            tab="模板",
        )
