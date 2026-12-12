# -*- coding: utf-8 -*-
"""产品档案管理弹窗"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ProductArchiveDialog(QDialog):
    """产品档案：列表查看、编辑别名与备注（禁止修改产品 ID）"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._arch = None
        try:
            from src.product_archive import ProductArchive
            self._arch = ProductArchive()
        except ImportError:
            pass
        self.setWindowTitle("产品档案")
        self.resize(1000, 560)
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        title = QLabel("产品档案")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)

        if self._arch is None:
            layout.addWidget(QLabel("产品档案模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return

        self._table = QTableWidget()
        self._table.setColumnCount(10)
        self._table.setHorizontalHeaderLabels(
            ["产品ID", "产品类别", "产品编号", "公司名称", "标准产品名称", "产品英文名称", "产品型号", "MSDS", "TDS", "配方"]
        )
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self._table)

        edit_row = QHBoxLayout()
        edit_row.addWidget(QLabel("别名（逗号分隔）："))
        self._alias_edit = QLineEdit()
        edit_row.addWidget(self._alias_edit, 1)
        edit_row.addWidget(QLabel("备注："))
        self._remark_edit = QLineEdit()
        edit_row.addWidget(self._remark_edit, 1)
        save_btn = QPushButton("保存别名/备注")
        save_btn.clicked.connect(self._on_save_meta)
        edit_row.addWidget(save_btn)
        layout.addLayout(edit_row)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignCenter)

        self._table.itemSelectionChanged.connect(self._on_selection_changed)

    def _refresh(self):
        if not self._arch:
            return
        self._arch.load()
        products = self._arch.products
        self._table.setRowCount(len(products))
        for i, p in enumerate(products):
            pid = (p.get("产品ID") or "").strip()
            company = (p.get("公司名称") or "").strip()
            counts = self._arch.count_versions_by_id(pid, company=company)
            vals = [
                pid,
                p.get("产品类别") or "",
                p.get("MYH产品编号") or "",
                company,
                p.get("标准产品名称") or "",
                p.get("产品英文名称") or "",
                p.get("产品型号") or "",
                str(counts.get("msds", 0)),
                str(counts.get("tds", 0)),
                str(counts.get("formula", 0)),
            ]
            for col, text in enumerate(vals):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setData(Qt.ItemDataRole.UserRole, pid)
                self._table.setItem(i, col, item)
            aliases = p.get("别名") or []
            if isinstance(aliases, list):
                self._table.item(i, 0).setData(Qt.ItemDataRole.UserRole + 1, aliases)
            self._table.item(i, 0).setData(Qt.ItemDataRole.UserRole + 2, p.get("备注") or "")
            self._table.item(i, 0).setData(Qt.ItemDataRole.UserRole + 3, company)

    def _on_selection_changed(self):
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        item = self._table.item(row, 0)
        if not item:
            return
        aliases = item.data(Qt.ItemDataRole.UserRole + 1) or []
        remark = item.data(Qt.ItemDataRole.UserRole + 2) or ""
        if isinstance(aliases, list):
            self._alias_edit.setText(", ".join(str(a) for a in aliases))
        self._remark_edit.setText(str(remark))

    def _on_save_meta(self):
        rows = self._table.selectionModel().selectedRows()
        if not rows or not self._arch:
            QMessageBox.information(self, "提示", "请先选择一行产品。")
            return
        row = rows[0].row()
        item = self._table.item(row, 0)
        if not item:
            return
        pid = item.data(Qt.ItemDataRole.UserRole) or ""
        company = item.data(Qt.ItemDataRole.UserRole + 3) or ""
        aliases = [a.strip() for a in (self._alias_edit.text() or "").split(",") if a.strip()]
        remark = (self._remark_edit.text() or "").strip()
        for p in self._arch.data["products"]:
            if (p.get("产品ID") or "").strip() != pid:
                continue
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            p["别名"] = aliases
            p["备注"] = remark
            break
        self._arch.save()
        self._refresh()
        QMessageBox.information(self, "完成", "已保存。")
