# -*- coding: utf-8 -*-
"""TDS 导入预览对话框"""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QTextEdit,
    QMessageBox,
    QSplitter,
)
from PySide6.QtCore import Qt

try:
    from src.tds_importer import TdsImportResult
    from src.tds_section_aliases import TDS_SECTION_TITLES, get_canonical_title
except ImportError:
    TdsImportResult = None
    TDS_SECTION_TITLES = []


class TdsImportPreviewDialog(QDialog):
    """导入预览：选择要导入的节并确认"""

    def __init__(
        self,
        parent=None,
        result: Optional["TdsImportResult"] = None,
    ):
        super().__init__(parent)
        self._result = result
        self._selected_keys: List[str] = []
        self._overwrite = False
        self.setWindowTitle("TDS 导入预览")
        self.setMinimumSize(640, 420)
        self.resize(760, 480)
        self._build_ui()
        if result:
            self._populate(result)

    @property
    def selected_section_keys(self) -> List[str]:
        return list(self._selected_keys)

    @property
    def overwrite(self) -> bool:
        return self._overwrite

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        self._info_label = QLabel("")
        self._info_label.setStyleSheet("font-weight: bold; font-size: 10pt; color: #334155;")
        layout.addWidget(self._info_label)

        self._engine_label = QLabel("")
        self._engine_label.setStyleSheet("color: #64748b; font-size: 8pt;")
        layout.addWidget(self._engine_label)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self._list = QListWidget()
        self._list.setMinimumWidth(220)
        self._list.currentItemChanged.connect(self._on_selection_changed)
        splitter.addWidget(self._list)

        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setStyleSheet("font-size: 9pt;")
        splitter.addWidget(self._preview)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        btn_row = QHBoxLayout()
        self._import_btn = QPushButton("导入")
        self._import_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 8px 24px;")
        self._import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._import_btn.clicked.connect(self._on_import)
        cancel_btn = QPushButton("取消")
        cancel_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 24px;")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(self._import_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _populate(self, result: "TdsImportResult"):
        matched = result.matched_sections or []
        n = len(matched)
        self._info_label.setText(f"成功识别 {n}/9 节 — {result.message}")
        self._engine_label.setText(f"解析引擎: {result.engine or '未知'}")
        if n < 3:
            QMessageBox.warning(
                self,
                "提示",
                "识别到的章节较少，请仔细核对预览内容后再导入。",
            )

        self._list.clear()
        for i in range(1, 10):
            key = f"section{i}"
            title = get_canonical_title(key) if get_canonical_title else TDS_SECTION_TITLES[i - 1]
            fields = (result.sections or {}).get(key) or []
            has_content = bool(fields) and any((f.get("value") or "").strip() for f in fields)
            label = title
            if has_content:
                label = f"✓ {title}"
            else:
                label = f"○ {title}（未识别）"

            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if has_content else Qt.CheckState.Unchecked
            )
            if not has_content:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self._list.addItem(item)

        for row in range(self._list.count()):
            if self._list.item(row).checkState() == Qt.CheckState.Checked:
                self._list.setCurrentRow(row)
                break

    def _on_selection_changed(self, current: Optional[QListWidgetItem], _prev):
        if not current or not self._result:
            self._preview.clear()
            return
        key = current.data(Qt.ItemDataRole.UserRole)
        fields = (self._result.sections or {}).get(key) or []
        parts = []
        for f in fields:
            label = (f.get("label") or "").strip()
            value = (f.get("value") or "").strip()
            if label and label != get_canonical_title(key):
                parts.append(f"【{label}】\n{value}")
            else:
                parts.append(value)
        self._preview.setPlainText("\n\n".join(parts) if parts else "（无内容）")

    def _on_import(self):
        keys = []
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                keys.append(item.data(Qt.ItemDataRole.UserRole))
        if not keys:
            QMessageBox.warning(self, "提示", "请至少选择一个要导入的章节。")
            return
        self._selected_keys = keys
        self.accept()
