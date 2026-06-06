# -*- coding: utf-8 -*-
"""
MSDS 选择对话框
在安全技术说明书数据库中勾选需要批量生成 GHS 标签的记录。
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from src.msds_database import MSDSDatabase


KeyDict = Dict[str, str]


class MSDSSelectorDialog(QDialog):
    """MSDS 记录选择对话框。"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("选择 MSDS 记录")
        self.resize(900, 600)

        self._db = MSDSDatabase()
        # 原始 rows 列表，每个元素为 dict
        self._rows: List[Dict] = list(self._db.rows or [])
        # 以原始 rows 索引为 key，是否勾选为 value
        self._checked: Dict[int, bool] = {}
        # 当前过滤后显示的 rows 索引列表
        self._visible_indices: List[int] = []

        main_layout = QVBoxLayout(self)

        # 顶部筛选区域
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("公司:"))
        self._company_edit = QLineEdit()
        filter_layout.addWidget(self._company_edit)

        filter_layout.addWidget(QLabel("产品:"))
        self._product_edit = QLineEdit()
        filter_layout.addWidget(self._product_edit)

        filter_layout.addWidget(QLabel("日期起:"))
        self._date_from_edit = QLineEdit()
        self._date_from_edit.setPlaceholderText("YYYYMMDD")
        filter_layout.addWidget(self._date_from_edit)

        filter_layout.addWidget(QLabel("日期止:"))
        self._date_to_edit = QLineEdit()
        self._date_to_edit.setPlaceholderText("YYYYMMDD")
        filter_layout.addWidget(self._date_to_edit)

        apply_btn = QPushButton("应用筛选")
        apply_btn.clicked.connect(self._apply_filter)
        filter_layout.addWidget(apply_btn)
        main_layout.addLayout(filter_layout)

        # 表格
        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(
            ["选择", "公司名称", "产品名称", "版本号", "修订日期"]
        )
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.itemChanged.connect(self._on_item_changed)
        main_layout.addWidget(self._table)

        # 底部按钮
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

    # ---- 内部辅助 ----

    def _apply_filter(self) -> None:
        """根据顶部条件过滤 rows 并刷新表格。"""
        company_kw = (self._company_edit.text() or "").strip()
        product_kw = (self._product_edit.text() or "").strip()
        date_from = (self._date_from_edit.text() or "").strip()
        date_to = (self._date_to_edit.text() or "").strip()

        self._table.blockSignals(True)
        self._table.setRowCount(0)
        self._visible_indices = []

        for idx, r in enumerate(self._rows):
            c = (r.get("公司名称") or "").strip()
            p = (r.get("产品名称") or "").strip()
            v = (r.get("版本号") or "").strip()
            d = (r.get("修订日期") or "").strip()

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

            # 选择列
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
            # 将原始索引存到 UserRole，后续根据它更新 _checked
            check_item.setData(Qt.ItemDataRole.UserRole, idx)
            self._table.setItem(row, 0, check_item)

            self._table.setItem(row, 1, QTableWidgetItem(c))
            self._table.setItem(row, 2, QTableWidgetItem(p))
            self._table.setItem(row, 3, QTableWidgetItem(v))
            self._table.setItem(row, 4, QTableWidgetItem(d))

            self._visible_indices.append(idx)

        self._table.blockSignals(False)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        """勾选状态变化时更新 _checked。"""
        if item.column() != 0:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None:
            return
        self._checked[int(idx)] = item.checkState() == Qt.CheckState.Checked

    def _select_all_visible(self) -> None:
        """将当前筛选结果全部勾选。"""
        for idx in self._visible_indices:
            self._checked[idx] = True
        self._apply_filter()

    def _clear_all(self) -> None:
        """清除所有勾选。"""
        self._checked.clear()
        self._apply_filter()

    # ---- 对外接口 ----

    def selected_keys(self) -> List[KeyDict]:
        """返回选中的记录键列表。"""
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
                }
            )
        return keys


def show_msds_selector(parent: Optional[QWidget] = None) -> Optional[List[KeyDict]]:
    """打开 MSDS 选择对话框，返回选中的记录键列表。"""
    dlg = MSDSSelectorDialog(parent)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.selected_keys()
    return None

