# -*- coding: utf-8 -*-
"""审计日志查看器。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QLabel,
)

try:
    from src.audit_log import read_audit_log
except ImportError:
    read_audit_log = None


class AuditViewerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("审计日志")
        self.resize(900, 500)
        layout = QVBoxLayout(self)
        filter_row = QHBoxLayout()
        self._doc_id = QLineEdit()
        self._doc_id.setPlaceholderText("产品 ID / 文档 ID（可选）")
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self._refresh)
        filter_row.addWidget(QLabel("筛选:"))
        filter_row.addWidget(self._doc_id)
        filter_row.addWidget(refresh_btn)
        layout.addLayout(filter_row)
        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["时间", "事件", "类型", "文档ID", "变更数"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self._table)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)
        self._refresh()

    def _refresh(self):
        if not read_audit_log:
            return
        doc_id = self._doc_id.text().strip() or None
        rows = read_audit_log(doc_id=doc_id)
        self._table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self._table.setItem(i, 0, QTableWidgetItem(str(r.get("time") or "")))
            self._table.setItem(i, 1, QTableWidgetItem(str(r.get("event_type") or "")))
            self._table.setItem(i, 2, QTableWidgetItem(str(r.get("doc_type") or "")))
            self._table.setItem(i, 3, QTableWidgetItem(str(r.get("doc_id") or "")))
            self._table.setItem(i, 4, QTableWidgetItem(str(len(r.get("changes") or []))))


def show_audit_viewer_dialog(parent=None) -> None:
    dlg = AuditViewerDialog(parent)
    dlg.exec()
