# -*- coding: utf-8 -*-
"""GHS 标签数据库弹窗"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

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
    from ..label_designer.editor_window import LabelDesignerWindow


class LabelDbDialog(QDialog):
    """GHS 标签数据库：表格（公司名称、产品名称、产品ID、删除、打开）"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        main_window: Optional["MSDSMainWindow"] = None,
        label_editor: Optional["LabelDesignerWindow"] = None,
    ):
        super().__init__(parent)
        self._main = main_window or parent
        self._editor = label_editor
        self._db = None
        try:
            from src.label_database import LabelDatabase

            self._db = LabelDatabase()
        except ImportError:
            pass
        self.setWindowTitle("标签数据库")
        self.setMinimumSize(700, 400)
        self.resize(900, 500)
        self._build_ui()
        if self._db:
            self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("GHS 标签数据库")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        if self._db is None:
            layout.addWidget(QLabel("标签数据库模块不可用。"))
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
        save_btn = QPushButton("保存所有更改")
        save_btn.setStyleSheet("background: #f59e0b; color: white; border: none; padding: 8px 16px;")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_all)
        toolbar.addWidget(save_btn)
        clear_btn = QPushButton("一键清除")
        clear_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 8px 16px;")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._on_clear_all)
        toolbar.addWidget(clear_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(["公司名称", "产品名称", "产品ID", "删除", "打开"])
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
        try:
            from src.db_product_id_helper import resolve_product_id_for_pair
        except ImportError:
            resolve_product_id_for_pair = None

        pairs = self._db.get_unique_company_products()
        self._table.setRowCount(len(pairs))
        for row_idx, (company, product) in enumerate(pairs):
            self._table.setItem(row_idx, 0, QTableWidgetItem(company))
            self._table.setItem(row_idx, 1, QTableWidgetItem(product))
            pid = ""
            if resolve_product_id_for_pair:
                pid = resolve_product_id_for_pair(self._db, company, product)
            id_item = QTableWidgetItem(pid)
            id_item.setFlags(id_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self._table.setItem(row_idx, 2, id_item)
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setProperty("company", company)
            del_btn.setProperty("product", product)
            del_btn.clicked.connect(self._on_delete_clicked)
            open_btn = QPushButton("打开")
            open_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            open_btn.setProperty("company", company)
            open_btn.setProperty("product", product)
            open_btn.clicked.connect(self._on_open_clicked)
            self._table.setCellWidget(row_idx, 3, del_btn)
            self._table.setCellWidget(row_idx, 4, open_btn)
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
            f"确定要删除「{company} - {product}」的所有标签版本吗？",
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
            QMessageBox.information(self, "提示", "该产品暂无标签版本。")
            return
        try:
            from .label_version_dialog import LabelVersionSelectDialog

            dlg = LabelVersionSelectDialog(
                self,
                company_name=company,
                product_name=product,
                versions=versions,
                label_editor=self._editor,
                main_window=self._main,
                db=self._db,
            )
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _on_save_all(self):
        if self._db:
            self._db.save_all()
            QMessageBox.information(self, "成功", "已保存所有更改。")

    def _on_clear_all(self):
        if not self._db:
            return
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要清除所有标签数据吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._db.clear_all()
            self._refresh_table()
            QMessageBox.information(self, "完成", "已清除。")

    def _on_import(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(self, "导入标签 JSON", "", "JSON (*.json);;All (*.*)")
        if not path:
            return
        try:
            n = self._db.import_from_json(Path(path))
            self._refresh_table()
            QMessageBox.information(self, "成功", f"已导入 {n} 条记录。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导入失败：{e}")
