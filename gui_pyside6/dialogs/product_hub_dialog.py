# -*- coding: utf-8 -*-
"""产品工作台：统一查看 MSDS/TDS/配方版本与快捷操作。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class ProductHubDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._main = parent
        self._arch = None
        self._msds_db = None
        self._tds_db = None
        self._formula_db = None
        try:
            from src.product_archive import ProductArchive
            from src.msds_database import MSDSDatabase
            from src.tds_database import TDSDatabase
            from src.formula_database import FormulaDatabase
            self._arch = ProductArchive()
            self._msds_db = MSDSDatabase()
            self._tds_db = TDSDatabase()
            self._formula_db = FormulaDatabase()
        except ImportError:
            pass
        self.setWindowTitle("产品工作台")
        self.resize(1100, 620)
        self._products: List[Dict[str, Any]] = []
        self._build_ui()
        self._refresh_products()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("按产品档案统一查看 MSDS / TDS / 配方版本"))
        search_row = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("搜索产品名称 / ID / MYH 编号…")
        self._search.textChanged.connect(self._refresh_products)
        search_row.addWidget(self._search)
        layout.addLayout(search_row)

        splitter = QSplitter(Qt.Horizontal)
        self._prod_table = QTableWidget(0, 5)
        self._prod_table.setHorizontalHeaderLabels(["公司名称", "产品ID", "标准名称", "类别", "MYH编号"])
        self._prod_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._prod_table.setSelectionBehavior(QTableWidget.SelectRows)
        self._prod_table.itemSelectionChanged.connect(self._on_product_selected)
        splitter.addWidget(self._prod_table)

        right = QWidget()
        rv = QVBoxLayout(right)
        self._align_label = QLabel("")
        self._align_label.setWordWrap(True)
        rv.addWidget(self._align_label)
        self._tabs = QTabWidget()
        for name in ("MSDS", "TDS", "配方"):
            t = QTableWidget(0, 3)
            t.setHorizontalHeaderLabels(["版本", "修订日期", "产品名称"])
            t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self._tabs.addTab(t, name)
        rv.addWidget(self._tabs)
        btn_row = QHBoxLayout()
        self._open_msds_btn = QPushButton("打开 MSDS")
        self._open_msds_btn.clicked.connect(self._open_msds)
        self._open_tds_btn = QPushButton("打开 TDS")
        self._open_tds_btn.clicked.connect(self._open_tds)
        self._batch_btn = QPushButton("批量导出此产品")
        self._batch_btn.clicked.connect(self._batch_export)
        btn_row.addWidget(self._open_msds_btn)
        btn_row.addWidget(self._open_tds_btn)
        btn_row.addWidget(self._batch_btn)
        rv.addLayout(btn_row)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _refresh_products(self):
        if not self._arch:
            return
        self._arch.load()
        q = self._search.text().strip().lower()
        self._products = []
        for p in self._arch.products:
            if not q:
                self._products.append(p)
                continue
            blob = " ".join([
                str(p.get("公司名称") or ""),
                str(p.get("产品ID") or ""),
                str(p.get("标准产品名称") or ""),
                str(p.get("产品英文名称") or ""),
                str(p.get("MYH产品编号") or ""),
                str(p.get("产品型号") or ""),
                str(p.get("产品类别") or ""),
            ]).lower()
            if q in blob:
                self._products.append(p)
        self._prod_table.setRowCount(len(self._products))
        for i, p in enumerate(self._products):
            for col, key in enumerate(
                ["公司名称", "产品ID", "标准产品名称", "产品类别", "MYH产品编号"]
            ):
                self._prod_table.setItem(i, col, QTableWidgetItem(str(p.get(key) or "")))

    def _current_product(self) -> Optional[Dict[str, Any]]:
        row = self._prod_table.currentRow()
        if row < 0 or row >= len(self._products):
            return None
        return self._products[row]

    def _on_product_selected(self):
        p = self._current_product()
        if not p or not self._msds_db:
            return
        pid = (p.get("产品ID") or "").strip()
        company = (p.get("公司名称") or "").strip()
        msds_rows = self._msds_db.get_by_product_id(pid, company=company) if pid else []
        tds_rows = self._tds_db.get_by_product_id(pid, company=company) if self._tds_db and pid else []
        formula_rows = self._formula_db.get_by_product_id(pid, company=company) if self._formula_db and pid else []
        self._fill_version_tab(0, msds_rows)
        self._fill_version_tab(1, tds_rows)
        self._fill_version_tab(2, formula_rows)
        self._align_label.setText("")
        if msds_rows and tds_rows:
            try:
                from src.product_linkage import check_version_alignment
                msds_rec = {"版本号": msds_rows[0].get("版本号"), "修订日期": msds_rows[0].get("修订日期")}
                tds_rec = {"版本号": tds_rows[0].get("版本号"), "修订日期": tds_rows[0].get("修订日期")}
                ok, msg = check_version_alignment(msds_rec, tds_rec)
                if not ok:
                    self._align_label.setText(f"⚠ 版本对齐: {msg}")
                    self._align_label.setStyleSheet("color: #ca8a04;")
                else:
                    self._align_label.setText("✓ MSDS 与 TDS 版本一致")
                    self._align_label.setStyleSheet("color: #16a34a;")
            except ImportError:
                pass

    def _fill_version_tab(self, tab_idx: int, rows: List[Dict[str, Any]]):
        t = self._tabs.widget(tab_idx)
        if not isinstance(t, QTableWidget):
            return
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            t.setItem(i, 0, QTableWidgetItem(str(r.get("版本号") or "")))
            t.setItem(i, 1, QTableWidgetItem(str(r.get("修订日期") or "")))
            t.setItem(i, 2, QTableWidgetItem(str(r.get("产品名称") or r.get("标准产品名称") or "")))

    def _open_msds(self):
        p = self._current_product()
        if not p:
            return
        pid = (p.get("产品ID") or "").strip()
        company = (p.get("公司名称") or "").strip()
        if not pid or not self._msds_db:
            QMessageBox.information(self, "提示", "无 MSDS 记录或未选择产品。")
            return
        rows = self._msds_db.get_by_product_id(pid, company=company)
        if not rows:
            QMessageBox.information(self, "提示", "该产品尚无 MSDS 版本。")
            return
        if self._main and hasattr(self._main, "load_msds_record"):
            self._main.load_msds_record(rows[0])
            self.accept()

    def _open_tds(self):
        try:
            from gui_pyside6.tds_generator.tds_window import TDSGeneratorWindow
            TDSGeneratorWindow.show_window(self._main)
        except ImportError as e:
            QMessageBox.warning(self, "提示", f"TDS 模块不可用: {e}")

    def _batch_export(self):
        try:
            from gui_pyside6.dialogs.batch_export_dialog import show_batch_export_dialog
            show_batch_export_dialog(self._main, mode="delivery", default_source="msds")
        except ImportError as e:
            QMessageBox.warning(self, "提示", str(e))


def show_product_hub_dialog(parent=None) -> None:
    dlg = ProductHubDialog(parent)
    dlg.exec()
