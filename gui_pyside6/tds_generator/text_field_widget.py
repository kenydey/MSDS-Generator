# -*- coding: utf-8 -*-
"""TDS 纯文本字段：标签 + 自适应文本框"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit, QTextEdit
from PySide6.QtCore import Signal
from PySide6.QtGui import QFont

from ..widgets import AutoResizingTextEdit

try:
    from src.tds_document_layout import is_preformatted_field_value
except ImportError:
    def is_preformatted_field_value(text: str) -> bool:
        return "\t" in text or "  " in text


class TDSTextFieldWidget(QWidget):
    content_changed = Signal()

    def __init__(
        self,
        default_label: str = "",
        placeholder: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._label_edit = QLineEdit(default_label)
        self._label_edit.setStyleSheet(
            "font-weight: bold; font-size: 9pt; border: 1px solid #d1d5db; "
            "border-radius: 4px; padding: 4px 8px;"
        )
        self._label_edit.textChanged.connect(lambda _text: self._emit_content_changed())
        layout.addWidget(self._label_edit)

        self._text_edit = AutoResizingTextEdit()
        self._text_edit.setPlaceholderText(placeholder)
        self._text_edit.setMinimumHeight(80)
        self._text_edit.setStyleSheet(
            "font-size: 9pt; border: 1px solid #d1d5db; border-radius: 4px; padding: 6px;"
        )
        self._text_edit.textChanged.connect(self._emit_content_changed)
        self._text_edit.textChanged.connect(self._apply_preformatted_style)
        layout.addWidget(self._text_edit)
        self._apply_preformatted_style()

    @property
    def label_edit(self) -> QLineEdit:
        return self._label_edit

    def _emit_content_changed(self) -> None:
        self.content_changed.emit()

    def _apply_preformatted_style(self) -> None:
        text = self._text_edit.toPlainText()
        if is_preformatted_field_value(text):
            font = QFont()
            font.setFamilies(["Consolas", "Courier New", "SimSun", "宋体"])
            font.setPointSize(9)
            self._text_edit.setFont(font)
            self._text_edit.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        else:
            self._text_edit.setFont(QFont())
            self._text_edit.setFontPointSize(9)
            self._text_edit.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self._text_edit.updateGeometry()

    def get_data(self) -> dict:
        return {
            "label": (self._label_edit.text() or "").strip(),
            "value": (self._text_edit.toPlainText() or "").strip(),
            "type": "text",
        }

    def set_data(self, label: str = "", value: str = "") -> None:
        self._label_edit.setText(label)
        self._text_edit.setPlainText(value)
        self._apply_preformatted_style()
