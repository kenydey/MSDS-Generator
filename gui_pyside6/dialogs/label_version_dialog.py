# -*- coding: utf-8 -*-
"""GHS 标签版本选择对话框"""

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
    from ..label_designer.editor_window import LabelDesignerWindow
    from ..main_window import MSDSMainWindow
    from src.label_database import LabelDatabase


class LabelVersionSelectDialog(QDialog):
    """选择标签版本并加载到 GHS 标签设计器画布"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        company_name: str = "",
        product_name: str = "",
        versions: Optional[List[Dict[str, Any]]] = None,
        label_editor: Optional["LabelDesignerWindow"] = None,
        main_window: Optional["MSDSMainWindow"] = None,
        db: Optional["LabelDatabase"] = None,
    ):
        super().__init__(parent)
        self._editor = label_editor
        self._main = main_window
        self._db = db
        self._company = (company_name or "").strip()
        self._product = (product_name or "").strip()
        self._versions = versions or []
        self._selected_record: Optional[Dict[str, Any]] = None
        self.setWindowTitle(f"选择标签版本 - {self._product or '产品'}")
        self.setMinimumSize(420, 320)
        self.resize(520, 420)
        self._build_ui()

    def selected_record(self) -> Optional[Dict[str, Any]]:
        return self._selected_record

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel(f"产品：{self._product}\n请选择要打开的标签版本：")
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
        name = rec.get("label_name") or ""
        saved = rec.get("saved_at") or ""
        label = f"版本号：{ver}  修订日期：{date}"
        if name:
            label += f"  [{name}]"
        if saved:
            label += f"\n保存于：{saved}"

        item = QListWidgetItem()
        item.setData(Qt.UserRole, rec)

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(8, 6, 8, 6)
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
            f"确定要删除该标签版本吗？\n\n产品：{self._product}\n版本号：{ver}\n修订日期：{date}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok = bool(self._db.remove_one_record(self._company, self._product, rec))
        if not ok:
            QMessageBox.warning(self, "提示", "未找到要删除的版本记录。")
            return
        versions = self._db.get_by_company_product(self._company, self._product)
        self._refresh_list(versions)
        if self._list.count() == 0:
            QMessageBox.information(self, "提示", "该产品已无标签版本记录。")

    def _on_open(self):
        item = self._list.currentItem()
        if not item:
            QMessageBox.warning(self, "提示", "请选择一条版本记录。")
            return
        rec = item.data(Qt.UserRole)
        if not rec:
            return
        self._selected_record = rec
        try:
            from ..label_designer.label_db_loader import open_label_record_in_editor

            editor = open_label_record_in_editor(self._main, self._editor, rec)
            if editor:
                QMessageBox.information(self, "成功", "已加载标签到 GHS 标签设计器。")
            else:
                QMessageBox.warning(self, "提示", "无法打开标签设计器。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载标签失败：{e}")
            return
        self.accept()
