# -*- coding: utf-8 -*-
"""
输出配置节点：配置输出目录、命名规则、模板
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


class OutputConfigNode(BaseNode):
    """配置输出目录、命名规则、模板"""

    __identifier__ = "ghs_batch.nodes"
    NODE_NAME = "输出配置"

    def __init__(self):
        super().__init__()
        self.add_input("records")
        self.add_input("element_config", display_name=False)
        self.add_text_input("output_dir", "输出目录", tab="输出")
        self.add_combo_menu(
            "naming",
            "命名规则",
            items=["产品名称_版本号_GHS标签_日期"],
            tab="输出",
        )
        self.add_combo_menu(
            "template_id",
            "模板",
            items=_template_combo_items(),
            tab="输出",
        )
