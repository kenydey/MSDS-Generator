# -*- coding: utf-8 -*-
"""公司配置数据库弹窗：表格（公司名称、地址、电话、Email、紧急联络信息、颜色配置、公司Logo、文件模板）、导入/添加/保存/清除"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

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


class CompanyConfigDbDialog(QDialog):
    """公司配置数据库：导入(Excel/JSON/CSV)、添加行、保存所有更改、一键清除"""

    COLUMNS = ["公司名称", "地址", "电话", "Email", "紧急联络信息", "颜色配置", "公司Logo", "文件模板"]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._db = None
        try:
            from src.company_config_database import CompanyConfigDatabase
            self._db = CompanyConfigDatabase()
        except ImportError:
            pass
        self.setWindowTitle("公司配置数据库")
        self.setMinimumSize(700, 400)
        self.resize(900, 500)
        self._build_ui()
        if self._db:
            self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("公司配置数据库")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        if self._db is None:
            layout.addWidget(QLabel("公司配置数据库模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return

        toolbar = QHBoxLayout()
        import_btn = QPushButton("导入")
        import_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 16px;")
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self._on_import)
        toolbar.addWidget(import_btn)
        add_btn = QPushButton("添加行")
        add_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 16px;")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_row)
        toolbar.addWidget(add_btn)
        category_btn = QPushButton("产品类别设置")
        category_btn.setStyleSheet("background: #0891b2; color: white; border: none; padding: 8px 16px;")
        category_btn.setCursor(Qt.PointingHandCursor)
        category_btn.clicked.connect(self._on_product_categories)
        toolbar.addWidget(category_btn)
        save_btn = QPushButton("保存所有更改")
        save_btn.setStyleSheet("background: #f59e0b; color: white; border: none; padding: 8px 16px;")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_all)
        toolbar.addWidget(save_btn)
        clear_btn = QPushButton("一键清除数据")
        clear_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 8px 16px;")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._on_clear_all)
        toolbar.addWidget(clear_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self._table = QTableWidget()
        self._table.setColumnCount(len(self.COLUMNS) + 1)
        self._table.setHorizontalHeaderLabels(self.COLUMNS + ["操作"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setAlternatingRowColors(True)
        self._table.doubleClicked.connect(self._on_product_categories)
        layout.addWidget(self._table)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 28px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _refresh_table(self):
        if not self._db:
            return
        rows = self._db.load_all()
        self._table.setRowCount(len(rows))
        for row_idx, rec in enumerate(rows):
            for col_idx, col in enumerate(self.COLUMNS):
                item = QTableWidgetItem(rec.get(col, "") or "")
                self._table.setItem(row_idx, col_idx, item)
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

    def _selected_company(self) -> str:
        row = self._table.currentRow()
        if row < 0:
            return ""
        item = self._table.item(row, 0)
        return (item.text() or "").strip() if item else ""

    def _on_product_categories(self, *_args) -> None:
        company = self._selected_company()
        if not company:
            QMessageBox.information(self, "提示", "请先选中一家公司。")
            return
        try:
            from .product_category_config_dialog import show_product_category_config
            show_product_category_config(company, self)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开产品类别设置失败：{e}")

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
            for col_idx, col in enumerate(self.COLUMNS):
                item = self._table.item(r, col_idx)
                row_dict[col] = (item.text() or "").strip() if item else ""
            rows.append(row_dict)
        return rows

    def _on_save_all(self):
        if not self._db:
            return
        rows = self._collect_rows()
        try:
            self._db.save_all(rows)
            QMessageBox.information(self, "成功", "已保存所有更改到数据库。")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _on_clear_all(self):
        if not self._db:
            return
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要清除所有数据吗？此操作将清空表格并保存到数据库。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._db.clear_all()
            self._refresh_table()
            QMessageBox.information(self, "完成", "已清除所有数据。")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _on_import(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择导入文件",
            "",
            "Excel/JSON/CSV (*.xlsx *.xls *.json *.csv);;Excel (*.xlsx *.xls);;JSON (*.json);;CSV (*.csv);;All (*.*)",
        )
        if not path:
            return
        path = Path(path)
        try:
            suffix = path.suffix.lower()
            if suffix == ".json":
                n = self._db.import_from_json(path)
            elif suffix == ".csv":
                n = self._db.import_from_csv(path)
            else:
                n = self._db.import_from_excel(path)
            self._refresh_table()
            QMessageBox.information(
                self,
                "成功",
                f"成功导入 {n} 条记录。请检查后点击「保存所有更改」保存到数据库。",
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))
