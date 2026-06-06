# -*- coding: utf-8 -*-
"""模糊检索结果选择对话框：显示中文名称、英文名称、CAS号，每行提供导入按钮"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QWidget,
)
from PySide6.QtCore import Qt


def _looks_like_cas(s: str) -> bool:
    """判断是否为 CAS 号格式"""
    return bool(re.match(r"^\d{2,7}-\d{2}-\d$", (s or "").strip()))


class FuzzySearchResultDialog(QDialog):
    """模糊检索结果选择对话框：用户从多条匹配中选择一条导入"""

    def __init__(
        self,
        results: List[Dict[str, Any]],
        on_import: Optional[callable] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._results = results
        self._on_import = on_import
        self._selected: Optional[Dict[str, Any]] = None
        self.setWindowTitle("选择化学品")
        self.setMinimumSize(700, 400)
        self.resize(800, 450)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel(f"选择化学品（共 {len(self._results)} 条匹配）")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        hint = QLabel("根据名称模糊检索可能有多条匹配，请选择正确的一条并点击「导入」")
        hint.setStyleSheet("color: #6b7280; font-size: 9pt;")
        layout.addWidget(hint)

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["中文名称", "英文名称", "CAS 号", "操作"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setRowCount(len(self._results))

        for row, chem in enumerate(self._results):
            chinese = chem.get("chinese_name", "") or ""
            english = chem.get("english_name", "") or ""
            cas = chem.get("cas_number", "") or ""

            table.setItem(row, 0, QTableWidgetItem(chinese))
            table.setItem(row, 1, QTableWidgetItem(english))
            table.setItem(row, 2, QTableWidgetItem(cas))

            import_btn = QPushButton("导入")
            import_btn.setStyleSheet(
                "background: #3b82f6; color: white; border: none; padding: 4px 12px; border-radius: 4px;"
            )
            import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            import_btn.clicked.connect(lambda checked, r=row: self._on_import_row(r))

            cell_widget = QWidget()
            cell_layout = QHBoxLayout(cell_widget)
            cell_layout.setContentsMargins(4, 2, 4, 2)
            cell_layout.addWidget(import_btn)
            table.setCellWidget(row, 3, cell_widget)

        layout.addWidget(table)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 20px;")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def _on_import_row(self, row: int):
        if 0 <= row < len(self._results):
            self._selected = self._results[row]
            if self._on_import:
                self._on_import(self._selected)
            self.accept()

    def get_selected(self) -> Optional[Dict[str, Any]]:
        """返回用户选择的化学品（若点击导入）"""
        return self._selected
