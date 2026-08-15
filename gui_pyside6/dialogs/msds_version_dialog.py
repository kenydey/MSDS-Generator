# -*- coding: utf-8 -*-
"""MSDS 版本选择对话框：显示产品各版本（版本号、修订日期），选择后加载到主表单"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TYPE_CHECKING

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QHBoxLayout,
)
from PySide6.QtCore import Qt

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow
    from src.msds_database import MSDSDatabase


def _record_to_form_data(rec: Dict[str, Any]) -> Dict[str, Any]:
    """将数据库记录转换为 load_form_data 所需格式"""
    try:
        from src.msds_database import record_to_form_data
        return record_to_form_data(rec)
    except ImportError:
        return {
            "version": rec.get("版本号") or "1.0",
            "revisionDate": rec.get("修订日期") or "",
            "productName": rec.get("产品名称") or "",
            "sections": rec.get("sections") or {},
            "logo_path": rec.get("logo_path") or None,
            "ingredients": rec.get("ingredients") or [],
        }


class MsdsVersionSelectDialog(QDialog):
    """选择版本 - 显示版本号、修订日期列表，选择后加载到主表单"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        company_name: str = "",
        product_name: str = "",
        versions: Optional[List[Dict[str, Any]]] = None,
        main_window: Optional["MSDSMainWindow"] = None,
        db: Optional["MSDSDatabase"] = None,
    ):
        super().__init__(parent)
        self._main = main_window
        self._db = db
        self._company = (company_name or "").strip()
        self._product = (product_name or "").strip()
        self._versions = versions or []
        self._selected_record: Optional[Dict[str, Any]] = None
        self.setWindowTitle(f"选择 MSDS 版本 - {self._product or '产品'}")
        self.setMinimumSize(400, 300)
        self.resize(500, 400)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(f"产品：{self._product}\n请选择要打开的版本：")
        title.setStyleSheet("font-weight: bold; font-size: 9pt; color: #333;")
        layout.addWidget(title)

        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        self._list.doubleClicked.connect(self._on_open)
        layout.addWidget(self._list)

        btn_layout = QHBoxLayout()
        self._open_btn = QPushButton("打开")
        self._open_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 8px 24px;")
        self._open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_btn.clicked.connect(self._on_open)
        cancel_btn = QPushButton("取消")
        cancel_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 24px;")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self._open_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self._refresh_list(self._versions)

    def _refresh_list(self, versions: List[Dict[str, Any]]) -> None:
        self._versions = versions or []
        self._list.clear()
        for rec in self._versions:
            self._add_version_row(rec)
        if self._list.count() > 0:
            self._list.setCurrentRow(0)
            if getattr(self, "_open_btn", None):
                self._open_btn.setEnabled(True)
        else:
            if getattr(self, "_open_btn", None):
                self._open_btn.setEnabled(False)

    def _add_version_row(self, rec: Dict[str, Any]) -> None:
        ver = rec.get("版本号") or ""
        date = rec.get("修订日期") or ""
        label = f"版本号：{ver}  修订日期：{date}"

        item = QListWidgetItem()
        item.setData(Qt.UserRole, rec)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(8, 6, 8, 6)
        row_layout.setSpacing(10)

        lbl = QLabel(label)
        lbl.setWordWrap(True)
        row_layout.addWidget(lbl, 1)

        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda _=False, r=rec: self._on_delete_version(r))
        del_btn.setEnabled(bool(self._db))
        row_layout.addWidget(del_btn, 0)

        self._list.addItem(item)
        item.setSizeHint(row.sizeHint())
        self._list.setItemWidget(item, row)

    def _on_delete_version(self, rec: Dict[str, Any]) -> None:
        if not self._db:
            QMessageBox.warning(self, "提示", "数据库未初始化，无法删除。")
            return
        ver = rec.get("版本号") or ""
        date = rec.get("修订日期") or ""
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除该版本吗？\n\n产品：{self._product}\n版本号：{ver}\n修订日期：{date}\n\n此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok = False
        try:
            ok = bool(self._db.remove_one_record(self._company, self._product, rec))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"删除失败：{e}")
            return
        if not ok:
            QMessageBox.warning(self, "提示", "未找到要删除的版本记录（可能已被删除）。")
        try:
            versions = self._db.get_by_company_product(self._company, self._product)
        except Exception:
            versions = []
        self._refresh_list(versions)
        if self._list.count() == 0:
            QMessageBox.information(self, "提示", "该产品已无版本记录。")

    def _on_open(self):
        item = self._list.currentItem()
        if not item:
            QMessageBox.warning(self, "提示", "请选择一条版本记录。")
            return
        rec = item.data(Qt.UserRole)
        if not rec:
            return
        if self._main and hasattr(self._main, "load_form_data"):
            form_data = _record_to_form_data(rec)
            self._main.load_form_data(form_data)
            QMessageBox.information(self, "成功", "已加载选中 MSDS 到主表单。")
        else:
            self._selected_record = rec
        self.accept()
