# -*- coding: utf-8 -*-
"""
GHS 批量生成 - 元素角色统一定义
供元素选择节点、batch_runner、ghs_label_reportlab 共用，避免键名不一致。
"""

from __future__ import annotations

from typing import List, Tuple

# (key, display_label) 与设计器项列表一致（含净重、毛重、生产日期）
GHS_ELEMENT_ROLES: List[Tuple[str, str]] = [
    ("logo", "公司 Logo"),
    ("product_name", "产品名称"),
    ("ingredient_info", "主要成分"),
    ("signal_word", "信号词"),
    ("shelf_life", "保质期"),
    ("pictogram", "象形图"),
    ("h_statement", "危险说明(H)"),
    ("p_statement", "防范说明(P)"),
    ("storage", "储存"),
    ("disposal", "废弃处置"),
    ("net_weight", "净重"),
    ("gross_weight", "毛重"),
    ("production_date", "生产日期"),
    ("production_batch", "生产批号"),
    ("supplier_info", "供应商信息"),
    ("qr", "二维码"),
]

GHS_ELEMENT_KEYS: List[str] = [k for k, _ in GHS_ELEMENT_ROLES]
