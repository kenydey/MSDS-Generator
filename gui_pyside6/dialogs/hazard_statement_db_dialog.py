# -*- coding: utf-8 -*-
"""危险性说明数据库弹窗：代码、危险性说明、危险种类、危险类别；Excel 导入、添加行、保存、清除"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QFileDialog,
    QHeaderView,
)
from PySide6.QtCore import Qt


class HazardStatementDbDialog(QDialog):
    """危险化学品分类信息 - 危险性说明：从Excel导入、添加行、保存所有更改、一键清除"""

    COLUMNS = ["代码", "危险性说明", "危险种类", "危险类别"]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._db = None
        try:
            from src.hazard_statement_database import HazardStatementDatabase
            self._db = HazardStatementDatabase()
        except ImportError:
            pass
        self.setWindowTitle("危险化学品分类信息 - 危险性说明")
        self.setMinimumSize(800, 450)
        self.resize(900, 500)
        self._build_ui()
        if self._db:
            self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("危险化学品分类信息 - 危险性说明")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        if self._db is None:
            layout.addWidget(QLabel("危险性说明数据库模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return

        toolbar = QHBoxLayout()
        for text, style, slot in [
            ("从Excel导入", "#10b981", self._on_import_excel),
            ("添加行", "#2563eb", self._on_add_row),
            ("保存所有更改", "#f59e0b", self._on_save_all),
            ("一键清除数据", "#dc2626", self._on_clear_all),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet(f"background: {style}; color: white; border: none; padding: 8px 16px;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self._table = QTableWidget()
        self._table.setColumnCount(len(self.COLUMNS) + 1)
        self._table.setHorizontalHeaderLabels(self.COLUMNS + ["操作"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setAlternatingRowColors(True)
        layout.addWidget(self._table)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 28px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _refresh_table(self):
        if not self._db:
            return
        statements = self._db.get_all()
        self._table.setRowCount(len(statements))
        for row_idx, stmt in enumerate(statements):
            for col_idx, col in enumerate(self.COLUMNS):
                key = {"代码": "code", "危险性说明": "statement", "危险种类": "hazard_type", "危险类别": "hazard_category"}.get(col, col)
                val = stmt.get(key, "") or ""
                self._table.setItem(row_idx, col_idx, QTableWidgetItem(str(val)))
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
        self._table.resizeRowsToContents()

    def _on_delete_row_clicked(self):
        sender = self.sender()
        if not sender:
            return
        for row in range(self._table.rowCount()):
            if self._table.cellWidget(row, len(self.COLUMNS)) is sender:
                self._table.removeRow(row)
                break

    def _on_add_row(self):
        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)
        for col_idx in range(len(self.COLUMNS)):
            self._table.setItem(row_idx, col_idx, QTableWidgetItem(""))
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._on_delete_row_clicked)
        self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
        self._table.resizeRowsToContents()

    def _collect_rows(self) -> List[Dict[str, str]]:
        rows = []
        for r in range(self._table.rowCount()):
            row_dict = {}
            key_map = {"代码": "code", "危险性说明": "statement", "危险种类": "hazard_type", "危险类别": "hazard_category"}
            for col_idx, col in enumerate(self.COLUMNS):
                item = self._table.item(r, col_idx)
                k = key_map.get(col, col)
                row_dict[k] = (item.text() or "").strip() if item else ""
            rows.append(row_dict)
        return rows

    def _on_save_all(self):
        if not self._db:
            return
        rows = self._collect_rows()
        try:
            self._db.clear()
            for row in rows:
                self._db.add_statement(
                    code=row.get("code", ""),
                    statement=row.get("statement", ""),
                    hazard_type=row.get("hazard_type", ""),
                    hazard_category=row.get("hazard_category", ""),
                )
            QMessageBox.information(self, "成功", f"已保存 {len(rows)} 条危险性说明记录")
            self._refresh_table()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败: {e}")

    def _on_clear_all(self):
        if not self._db:
            return
        if self._table.rowCount() == 0:
            QMessageBox.information(self, "提示", "表格中已经没有数据")
            return
        reply = QMessageBox.question(
            self,
            "确认",
            f"确定要清除所有 {self._table.rowCount()} 条数据吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._table.setRowCount(0)
        QMessageBox.information(self, "成功", "已清除所有数据（未写入数据库，请点击「保存所有更改」以写入）。")
        # 若需同时清空数据库，可调用 self._db.clear() 并刷新
        self._db.clear()
        self._refresh_table()

    def _on_import_excel(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择Excel文件",
            "",
            "Excel (*.xlsx *.xls);;All (*.*)",
        )
        if not path:
            return
        path = Path(path)
        try:
            import pandas as pd
            df = pd.read_excel(path)
            column_mapping = {
                "code": ["代码", "code", "Code", "H代码", "h_code"],
                "statement": ["危险性说明", "statement", "Statement", "说明", "描述"],
                "hazard_type": ["危险种类", "hazard_type", "Hazard Type", "种类", "类型"],
                "hazard_category": ["危险类别", "hazard_category", "Hazard Category", "类别", "分类"],
            }
            found_columns = {}
            for key, possible_names in column_mapping.items():
                for col_name in df.columns:
                    if str(col_name).strip() in possible_names:
                        found_columns[key] = col_name
                        break
            imported = 0
            for _, row in df.iterrows():
                code = statement = hazard_type = hazard_category = ""
                if "code" in found_columns and pd.notna(row.get(found_columns["code"])):
                    code = str(row[found_columns["code"]]).strip()
                if "statement" in found_columns and pd.notna(row.get(found_columns["statement"])):
                    statement = str(row[found_columns["statement"]]).strip()
                if "hazard_type" in found_columns and pd.notna(row.get(found_columns["hazard_type"])):
                    hazard_type = str(row[found_columns["hazard_type"]]).strip()
                if "hazard_category" in found_columns and pd.notna(row.get(found_columns["hazard_category"])):
                    hazard_category = str(row[found_columns["hazard_category"]]).strip()
                if code or statement:
                    row_idx = self._table.rowCount()
                    self._table.insertRow(row_idx)
                    self._table.setItem(row_idx, 0, QTableWidgetItem(code))
                    self._table.setItem(row_idx, 1, QTableWidgetItem(statement))
                    self._table.setItem(row_idx, 2, QTableWidgetItem(hazard_type))
                    self._table.setItem(row_idx, 3, QTableWidgetItem(hazard_category))
                    del_btn = QPushButton("删除")
                    del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
                    del_btn.setCursor(Qt.PointingHandCursor)
                    del_btn.clicked.connect(self._on_delete_row_clicked)
                    self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
                    imported += 1
            self._table.resizeRowsToContents()
            if imported > 0:
                QMessageBox.information(
                    self,
                    "成功",
                    f"成功导入 {imported} 条记录。请检查后点击「保存所有更改」保存到数据库。",
                )
            else:
                QMessageBox.warning(self, "警告", "未能导入任何数据，请检查Excel文件格式和列名。")
        except ImportError:
            QMessageBox.critical(self, "错误", "需要安装 pandas 和 openpyxl。请运行: pip install pandas openpyxl")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导入失败: {e}")
