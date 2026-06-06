# -*- coding: utf-8 -*-
"""TDS 单节表单组件：标题 + 动态字段"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFrame,
    QTextEdit,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

from ..widgets import AutoResizingTextEdit
from .constants import TDS_SECTION_TITLES, TDS_SECTION_PLACEHOLDERS

try:
    from src.tds_document_layout import is_preformatted_field_value
except ImportError:
    def is_preformatted_field_value(text: str) -> bool:
        return "\t" in text or "  " in text


class TDSSectionWidget(QFrame):
    """单个 TDS 内容节，支持动态增删字段"""

    content_changed = Signal()

    def __init__(
        self,
        section_index: int,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._section_index = section_index
        self._section_key = f"section{section_index}"
        self._field_widgets: List[tuple] = []
        self.setObjectName(f"section-{section_index}")
        self.setStyleSheet(
            "TDSSectionWidget { background: white; border: 1px solid #e5e7eb; "
            "border-radius: 8px; margin-bottom: 12px; padding: 12px; }"
        )
        self._build_ui()

    @property
    def section_index(self) -> int:
        return self._section_index

    @property
    def section_title(self) -> str:
        idx = self._section_index - 1
        if 0 <= idx < len(TDS_SECTION_TITLES):
            return TDS_SECTION_TITLES[idx]
        return f"第 {self._section_index} 节"

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel(self.section_title)
        title.setObjectName("section-title")
        title.setStyleSheet("font-weight: bold; font-size: 11pt; color: #1e293b;")
        header.addWidget(title)
        header.addStretch()

        add_btn = QPushButton("+")
        add_btn.setFixedSize(28, 28)
        add_btn.setStyleSheet(
            "background: #10b981; color: white; border: none; border-radius: 14px; font-weight: bold;"
        )
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.setToolTip("添加字段")
        add_btn.clicked.connect(lambda: self._add_field())
        header.addWidget(add_btn)

        remove_btn = QPushButton("-")
        remove_btn.setFixedSize(28, 28)
        remove_btn.setStyleSheet(
            "background: #ef4444; color: white; border: none; border-radius: 14px; font-weight: bold;"
        )
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.setToolTip("删除最后一个字段")
        remove_btn.clicked.connect(self._remove_field)
        header.addWidget(remove_btn)
        layout.addLayout(header)

        self._fields_container = QVBoxLayout()
        self._fields_container.setSpacing(8)
        layout.addLayout(self._fields_container)

        placeholder = ""
        idx = self._section_index - 1
        if 0 <= idx < len(TDS_SECTION_PLACEHOLDERS):
            placeholder = TDS_SECTION_PLACEHOLDERS[idx]
        self._add_field(self.section_title, "", placeholder)

    def _add_field(
        self,
        label: str = "",
        value: str = "",
        placeholder: str = "",
    ):
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(4)

        label_edit = QLineEdit(label or self.section_title)
        label_edit.setStyleSheet(
            "font-weight: bold; font-size: 9pt; border: 1px solid #d1d5db; "
            "border-radius: 4px; padding: 4px 8px;"
        )
        label_edit.textChanged.connect(self._emit_changed)
        row_layout.addWidget(label_edit)

        text_edit = AutoResizingTextEdit()
        text_edit.setPlaceholderText(placeholder or f"输入{self.section_title}...")
        text_edit.setMinimumHeight(80)
        text_edit.setStyleSheet(
            "font-size: 9pt; border: 1px solid #d1d5db; border-radius: 4px; padding: 6px;"
        )
        if value:
            text_edit.setPlainText(value)
        text_edit.textChanged.connect(self._emit_changed)
        text_edit.textChanged.connect(lambda te=text_edit: self._apply_preformatted_style(te))
        row_layout.addWidget(text_edit)
        text_edit.updateGeometry()
        self._apply_preformatted_style(text_edit)

        self._fields_container.addWidget(row)
        self._field_widgets.append((label_edit, text_edit))

    def _remove_field(self):
        if len(self._field_widgets) <= 1:
            return
        label_edit, text_edit = self._field_widgets.pop()
        row = label_edit.parentWidget()
        if row:
            row.setParent(None)
            row.deleteLater()
        self._emit_changed()

    def _emit_changed(self):
        self.content_changed.emit()

    def _apply_preformatted_style(self, text_edit: AutoResizingTextEdit) -> None:
        """空格对齐内容使用等宽字体、不换行，与 PDF Preformatted 预览一致。"""
        text = text_edit.toPlainText()
        if is_preformatted_field_value(text):
            font = QFont()
            font.setFamilies(["Consolas", "Courier New", "SimSun", "宋体"])
            font.setPointSize(9)
            text_edit.setFont(font)
            text_edit.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        else:
            text_edit.setFont(QFont())
            text_edit.setFontPointSize(9)
            text_edit.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        text_edit.updateGeometry()

    def get_data(self) -> List[Dict[str, str]]:
        result = []
        for label_edit, text_edit in self._field_widgets:
            result.append({
                "label": (label_edit.text() or "").strip(),
                "value": (text_edit.toPlainText() or "").strip(),
            })
        return result

    def set_data(self, fields: List[Dict[str, Any]]):
        while self._field_widgets:
            label_edit, text_edit = self._field_widgets.pop()
            row = label_edit.parentWidget()
            if row:
                row.setParent(None)
                row.deleteLater()

        if not fields:
            self._add_field(self.section_title, "")
            return

        idx = self._section_index - 1
        placeholder = ""
        if 0 <= idx < len(TDS_SECTION_PLACEHOLDERS):
            placeholder = TDS_SECTION_PLACEHOLDERS[idx]

        for item in fields:
            label = str(item.get("label") or self.section_title)
            value = str(item.get("value") or "")
            self._add_field(label, value, placeholder)

        for _, text_edit in self._field_widgets:
            self._apply_preformatted_style(text_edit)
            text_edit.updateGeometry()

    def completion_status(self) -> str:
        """返回 empty / partial / complete"""
        fields = self.get_data()
        if not fields:
            return "empty"
        filled = sum(1 for f in fields if (f.get("value") or "").strip())
        if filled == 0:
            return "empty"
        if filled >= len(fields):
            return "complete"
        return "partial"
