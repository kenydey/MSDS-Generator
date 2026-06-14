# -*- coding: utf-8 -*-
"""系统诊断对话框。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QApplication,
    QLabel,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

try:
    from src.health_check import format_report_text, run_health_check
except ImportError:
    run_health_check = None
    format_report_text = None


_STATUS_COLORS = {
    "ok": QColor("#16a34a"),
    "warn": QColor("#ca8a04"),
    "error": QColor("#dc2626"),
}


class HealthCheckDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("系统诊断")
        self.setMinimumSize(720, 480)
        layout = QVBoxLayout(self)
        self._summary = QLabel("")
        layout.addWidget(self._summary)
        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["状态", "检查项", "结果", "修复建议"])
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self._table)
        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("重新检测")
        refresh_btn.clicked.connect(self._run_check)
        copy_btn = QPushButton("复制报告")
        copy_btn.clicked.connect(self._copy_report)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
        self._report_text = ""
        self._run_check()

    def _run_check(self):
        if not run_health_check:
            return
        report = run_health_check()
        self._report_text = format_report_text(report) if format_report_text else ""
        s = report.summary
        self._summary.setText(
            f"合计: 正常 {s.get('ok', 0)}  |  警告 {s.get('warn', 0)}  |  错误 {s.get('error', 0)}"
        )
        self._table.setRowCount(len(report.items))
        for row, item in enumerate(report.items):
            status_item = QTableWidgetItem(item.status.upper())
            color = _STATUS_COLORS.get(item.status, QColor("#333"))
            status_item.setForeground(color)
            self._table.setItem(row, 0, status_item)
            self._table.setItem(row, 1, QTableWidgetItem(item.name))
            self._table.setItem(row, 2, QTableWidgetItem(item.message))
            self._table.setItem(row, 3, QTableWidgetItem(item.fix_hint or ""))

    def _copy_report(self):
        if self._report_text:
            QApplication.clipboard().setText(self._report_text)


def show_health_check_dialog(parent=None) -> None:
    dlg = HealthCheckDialog(parent)
    dlg.exec()
