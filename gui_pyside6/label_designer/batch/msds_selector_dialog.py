# -*- coding: utf-8 -*-
"""
MSDS 选择对话框（GHS 批量生成兼容包装）。
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtWidgets import QDialog, QWidget

from gui_pyside6.dialogs.record_selector_dialog import RecordSelectorDialog, show_record_selector

KeyDict = Dict[str, str]


class MSDSSelectorDialog(RecordSelectorDialog):
    """MSDS 记录选择对话框（兼容旧接口）。"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent, source="msds", title="选择 MSDS 记录")

    def selected_keys(self) -> List[KeyDict]:
        keys = super().selected_keys()
        return [{k: v for k, v in key.items() if k != "source"} for key in keys]


def show_msds_selector(parent: Optional[QWidget] = None) -> Optional[List[KeyDict]]:
    """打开 MSDS 选择对话框，返回选中的记录键列表（不含 source 字段）。"""
    keys = show_record_selector(parent, source="msds")
    if keys is None:
        return None
    return [{k: v for k, v in key.items() if k != "source"} for key in keys]
