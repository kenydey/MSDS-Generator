# -*- coding: utf-8 -*-
"""
通用 MSDS / TDS 记录选择对话框，支持修订日期快捷筛选。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Literal, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.msds_database import MSDSDatabase
from src.tds_database import TDSDatabase

KeyDict = Dict[str, str]
SourceType = Literal["msds", "tds"]


def _normalize_date(s: str) -> str:
    return (s or "").strip().replace("-", "").replace("/", "")


class RecordSelectorDialog(QDialog):
    """MSDS / TDS 记录多选对话框。"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        source: SourceType = "msds",
        title: Optional[str] = None,
    ):
        super().__init__(parent)
        self._source = source
        self.setWindowTitle(title or ("选择 MSDS 记录" if source == "msds" else "选择 TDS 记录"))
        self.resize(920, 620)

        if source == "msds":
            self._db = MSDSDatabase()
        else:
            self._db = TDSDatabase()
        self._rows: List[Dict] = list(self._db.rows or [])
        self._checked: Dict[int, bool] = {}
        self._visible_indices: List[int] = []

        main_layout = QVBoxLayout(self)

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("公司:"))
        self._company_edit = QLineEdit()
        filter_layout.addWidget(self._company_edit)

        filter_layout.addWidget(QLabel("产品:"))
        self._product_edit = QLineEdit()
        filter_layout.addWidget(self._product_edit)

        filter_layout.addWidget(QLabel("日期:"))
        self._date_preset = QComboBox()
        self._date_preset.addItems(["全部", "最近 7 天", "最近 30 天", "自定义"])
        self._date_preset.currentIndexChanged.connect(self._on_date_preset_changed)
        filter_layout.addWidget(self._date_preset)

        filter_layout.addWidget(QLabel("起:"))
        self._date_from_edit = QLineEdit()
        self._date_from_edit.setPlaceholderText("YYYY-MM-DD")
        filter_layout.addWidget(self._date_from_edit)

        filter_layout.addWidget(QLabel("止:"))
        self._date_to_edit = QLineEdit()
        self._date_to_edit.setPlaceholderText("YYYY-MM-DD")
        filter_layout.addWidget(self._date_to_edit)

        apply_btn = QPushButton("应用筛选")
        apply_btn.clicked.connect(self._apply_filter)
        filter_layout.addWidget(apply_btn)
        main_layout.addLayout(filter_layout)

        self._table = QTableWidget()
        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(
            ["选择", "产品ID", "公司名称", "产品名称", "版本号", "修订日期"]
        )
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.itemChanged.connect(self._on_item_changed)
        main_layout.addWidget(self._table)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        select_all_btn = QPushButton("全选当前筛选")
        clear_all_btn = QPushButton("清除选择")
        ok_btn = QPushButton("确定")
        cancel_btn = QPushButton("取消")

        select_all_btn.clicked.connect(self._select_all_visible)
        clear_all_btn.clicked.connect(self._clear_all)
        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(select_all_btn)
        btn_layout.addWidget(clear_all_btn)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        main_layout.addLayout(btn_layout)

        self._apply_filter()

    def _on_date_preset_changed(self, index: int) -> None:
        today = date.today()
        if index == 0:
            self._date_from_edit.clear()
            self._date_to_edit.clear()
            self._date_from_edit.setEnabled(True)
            self._date_to_edit.setEnabled(True)
        elif index == 1:
            start = today - timedelta(days=7)
            self._date_from_edit.setText(start.isoformat())
            self._date_to_edit.setText(today.isoformat())
            self._date_from_edit.setEnabled(False)
            self._date_to_edit.setEnabled(False)
        elif index == 2:
            start = today - timedelta(days=30)
            self._date_from_edit.setText(start.isoformat())
            self._date_to_edit.setText(today.isoformat())
            self._date_from_edit.setEnabled(False)
            self._date_to_edit.setEnabled(False)
        else:
            self._date_from_edit.setEnabled(True)
            self._date_to_edit.setEnabled(True)

    def _apply_filter(self) -> None:
        company_kw = (self._company_edit.text() or "").strip()
        product_kw = (self._product_edit.text() or "").strip()
        date_from = _normalize_date(self._date_from_edit.text())
        date_to = _normalize_date(self._date_to_edit.text())

        self._table.blockSignals(True)
        self._table.setRowCount(0)
        self._visible_indices = []

        for idx, r in enumerate(self._rows):
            c = (r.get("公司名称") or "").strip()
            p = (r.get("产品名称") or "").strip()
            v = (r.get("版本号") or "").strip()
            d_raw = (r.get("修订日期") or "").strip()
            d = _normalize_date(d_raw)

            if company_kw and company_kw not in c:
                continue
            if product_kw and product_kw not in p:
                continue
            if date_from and d and d < date_from:
                continue
            if date_to and d and d > date_to:
                continue

            row = self._table.rowCount()
            self._table.insertRow(row)

            check_item = QTableWidgetItem()
            check_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
            )
            checked = self._checked.get(idx, False)
            check_item.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            check_item.setData(Qt.ItemDataRole.UserRole, idx)
            self._table.setItem(row, 0, check_item)

            self._table.setItem(row, 1, QTableWidgetItem((r.get("产品ID") or "").strip()))
            self._table.setItem(row, 2, QTableWidgetItem(c))
            self._table.setItem(row, 3, QTableWidgetItem(p))
            self._table.setItem(row, 4, QTableWidgetItem(v))
            self._table.setItem(row, 5, QTableWidgetItem(d_raw))

            self._visible_indices.append(idx)

        self._table.blockSignals(False)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None:
            return
        self._checked[int(idx)] = item.checkState() == Qt.CheckState.Checked

    def _select_all_visible(self) -> None:
        for idx in self._visible_indices:
            self._checked[idx] = True
        self._apply_filter()

    def _clear_all(self) -> None:
        self._checked.clear()
        self._apply_filter()

    def selected_keys(self) -> List[KeyDict]:
        keys: List[KeyDict] = []
        for idx, checked in self._checked.items():
            if not checked:
                continue
            if idx < 0 or idx >= len(self._rows):
                continue
            r = self._rows[idx]
            keys.append(
                {
                    "company": (r.get("公司名称") or "").strip(),
                    "product": (r.get("产品名称") or "").strip(),
                    "version": (r.get("版本号") or "").strip(),
                    "revision": (r.get("修订日期") or "").strip(),
                    "product_id": (r.get("产品ID") or "").strip(),
                    "source": self._source,
                }
            )
        return keys


def show_record_selector(
    parent: Optional[QWidget] = None,
    *,
    source: SourceType = "msds",
) -> Optional[List[KeyDict]]:
    dlg = RecordSelectorDialog(parent, source=source)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.selected_keys()
    return None
