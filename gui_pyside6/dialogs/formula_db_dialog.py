# -*- coding: utf-8 -*-
"""配方管理数据库弹窗：表格（公司名称、产品名称、删除、打开）、导入/添加/保存/清除"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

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

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow


class FormulaDbDialog(QDialog):
    """配方管理数据库：导入(Excel/JSON/CSV)、添加行、保存所有更改、一键清除；每行可删除或打开版本选择"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        main_window: Optional["MSDSMainWindow"] = None,
    ):
        super().__init__(parent)
        self._main = main_window
        self._db = None
        try:
            from src.formula_database import FormulaDatabase
            self._db = FormulaDatabase()
        except ImportError:
            pass
        self.setWindowTitle("配方管理数据库")
        self.setMinimumSize(700, 400)
        self.resize(900, 500)
        self._build_ui()
        if self._db:
            self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("配方管理数据库")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        if self._db is None:
            layout.addWidget(QLabel("配方管理数据库模块不可用。"))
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
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["公司名称", "产品名称", "删除", "打开"])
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
        pairs = self._db.get_unique_company_products()
        self._table.setRowCount(len(pairs))
        for row_idx, (company, product) in enumerate(pairs):
            self._table.setItem(row_idx, 0, QTableWidgetItem(company))
            self._table.setItem(row_idx, 1, QTableWidgetItem(product))
            btn_row = QHBoxLayout()
            btn_row.setSpacing(4)
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setProperty("company", company)
            del_btn.setProperty("product", product)
            del_btn.clicked.connect(self._on_delete_clicked)
            open_btn = QPushButton("打开")
            open_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            open_btn.setCursor(Qt.PointingHandCursor)
            open_btn.setProperty("company", company)
            open_btn.setProperty("product", product)
            open_btn.clicked.connect(self._on_open_clicked)
            btn_row.addWidget(del_btn)
            btn_row.addWidget(open_btn)
            btn_widget = QWidget()
            btn_widget.setLayout(btn_row)
            self._table.setCellWidget(row_idx, 2, del_btn)
            self._table.setCellWidget(row_idx, 3, open_btn)
        self._table.resizeRowsToContents()

    def _on_delete_clicked(self):
        sender = self.sender()
        if not sender or not self._db:
            return
        company = sender.property("company") or ""
        product = sender.property("product") or ""
        reply = QMessageBox.question(
            self,
            "确认",
            f"确定要删除「{company} - {product}」的所有版本记录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._db.remove_by_company_product(company, product)
            self._refresh_table()
            QMessageBox.information(self, "完成", "已删除。")

    def _on_open_clicked(self):
        sender = self.sender()
        if not sender or not self._db:
            return
        company = sender.property("company") or ""
        product = sender.property("product") or ""
        versions = self._db.get_by_company_product(company, product)
        if not versions:
            QMessageBox.information(self, "提示", "该产品暂无版本记录。")
            return
        try:
            from .formula_version_dialog import FormulaVersionSelectDialog
            dlg = FormulaVersionSelectDialog(
                self,
                company_name=company,
                product_name=product,
                versions=versions,
                main_window=self._main,
                db=self._db,
            )
            dlg.exec()
            # 若用户选择了版本，则关闭配方库弹窗并打开成分表加载该版本
            if self._main and getattr(self._main, "_pending_formula_load", None):
                self.accept()
                self._main._show_ingredient_dialog_with_formula()
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _on_add_row(self):
        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)
        self._table.setItem(row_idx, 0, QTableWidgetItem(""))
        self._table.setItem(row_idx, 1, QTableWidgetItem(""))
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setProperty("company", "")
        del_btn.setProperty("product", "")
        del_btn.clicked.connect(self._on_delete_added_row)
        open_btn = QPushButton("打开")
        open_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.setProperty("company", "")
        open_btn.setProperty("product", "")
        open_btn.setEnabled(False)
        self._table.setCellWidget(row_idx, 2, del_btn)
        self._table.setCellWidget(row_idx, 3, open_btn)
        self._table.resizeRowsToContents()

    def _on_delete_added_row(self):
        sender = self.sender()
        if not sender:
            return
        for row in range(self._table.rowCount()):
            if self._table.cellWidget(row, 2) is sender:
                self._table.removeRow(row)
                break

    def _on_save_all(self):
        if not self._db:
            return
        added = 0
        for r in range(self._table.rowCount()):
            company = (self._table.item(r, 0).text() or "").strip() if self._table.item(r, 0) else ""
            product = (self._table.item(r, 1).text() or "").strip() if self._table.item(r, 1) else ""
            if not company and not product:
                continue
            existing = self._db.get_by_company_product(company, product)
            if not existing:
                self._db.add_record({
                    "公司名称": company,
                    "产品名称": product,
                    "版本号": "1.0",
                    "修订日期": "",
                    "成分列表": [],
                    "理化性质": [],
                })
                added += 1
        if added > 0:
            self._refresh_table()
            QMessageBox.information(self, "成功", f"已为 {added} 个新产品添加默认记录。")
        else:
            QMessageBox.information(self, "提示", "无新增产品需要保存。")

    def _on_clear_all(self):
        if not self._db:
            return
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要清除所有配方数据吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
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
            QMessageBox.information(self, "成功", f"成功导入 {n} 条记录。")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))
