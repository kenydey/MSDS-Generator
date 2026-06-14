# -*- coding: utf-8 -*-
"""TDS 单节表单组件：标题 + 动态字段（文本 / 参数表）"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
)
from PySide6.QtCore import Qt, Signal

from .constants import TDS_SECTION_TITLES, TDS_SECTION_PLACEHOLDERS
from .text_field_widget import TDSTextFieldWidget
from .table_field_widget import TDSTableFieldWidget

try:
    from src.tds_table_model import is_table_field, table_field_to_text
    from src.tds_table_parser import try_migrate_text_field_to_table
except ImportError:
    def is_table_field(item: dict) -> bool:
        return item.get("type") == "table"

    def table_field_to_text(field: dict) -> str:
        return str(field.get("value") or "")

    def try_migrate_text_field_to_table(field, **kwargs):
        return None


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
        self._field_entries: List[Dict[str, Any]] = []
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

    def _supports_table_fields(self) -> bool:
        return self._section_index == 4

    def _default_is_table(self) -> bool:
        return self._section_index == 4

    def _placeholder(self) -> str:
        idx = self._section_index - 1
        if 0 <= idx < len(TDS_SECTION_PLACEHOLDERS):
            return TDS_SECTION_PLACEHOLDERS[idx]
        return f"输入{self.section_title}..."

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel(self.section_title)
        title.setObjectName("section-title")
        title.setStyleSheet("font-weight: bold; font-size: 11pt; color: #1e293b;")
        header.addWidget(title)
        header.addStretch()

        if self._supports_table_fields():
            add_table_btn = QPushButton("+")
            add_table_btn.setFixedSize(28, 28)
            add_table_btn.setStyleSheet(
                "background: #10b981; color: white; border: none; border-radius: 14px; font-weight: bold;"
            )
            add_table_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            add_table_btn.setToolTip("添加参数表")
            add_table_btn.clicked.connect(lambda: self._add_table_field())
            header.addWidget(add_table_btn)

            add_text_btn = QPushButton("文本")
            add_text_btn.setFixedHeight(28)
            add_text_btn.setToolTip("添加文本说明")
            add_text_btn.setStyleSheet(
                "background: #6366f1; color: white; border: none; border-radius: 6px; padding: 0 8px;"
            )
            add_text_btn.clicked.connect(lambda: self._add_text_field())
            header.addWidget(add_text_btn)
        else:
            add_btn = QPushButton("+")
            add_btn.setFixedSize(28, 28)
            add_btn.setStyleSheet(
                "background: #10b981; color: white; border: none; border-radius: 14px; font-weight: bold;"
            )
            add_btn.setToolTip("添加字段")
            add_btn.clicked.connect(lambda: self._add_text_field())
            header.addWidget(add_btn)

        remove_btn = QPushButton("-")
        remove_btn.setFixedSize(28, 28)
        remove_btn.setStyleSheet(
            "background: #ef4444; color: white; border: none; border-radius: 14px; font-weight: bold;"
        )
        remove_btn.setToolTip("删除最后一个字段")
        remove_btn.clicked.connect(self._remove_field)
        header.addWidget(remove_btn)
        layout.addLayout(header)

        self._fields_container = QVBoxLayout()
        self._fields_container.setSpacing(8)
        layout.addLayout(self._fields_container)

        if self._default_is_table():
            self._add_table_field()
        else:
            self._add_text_field(self.section_title, "")

    def _add_text_field(
        self,
        label: str = "",
        value: str = "",
        placeholder: str = "",
    ) -> TDSTextFieldWidget:
        widget = TDSTextFieldWidget(
            default_label=label or self.section_title,
            placeholder=placeholder or self._placeholder(),
        )
        if value:
            widget.set_data(label or self.section_title, value)
        widget.content_changed.connect(self._emit_changed)
        self._fields_container.addWidget(widget)
        self._field_entries.append({"kind": "text", "widget": widget})
        return widget

    def _add_table_field(
        self,
        label: str = "",
        table: Optional[Dict[str, Any]] = None,
    ) -> TDSTableFieldWidget:
        widget = TDSTableFieldWidget(default_label=label or self.section_title)
        if table:
            widget.set_data(label or self.section_title, table)
        widget.content_changed.connect(self._emit_changed)
        self._fields_container.addWidget(widget)
        self._field_entries.append({"kind": "table", "widget": widget})
        return widget

    def _remove_field(self):
        if len(self._field_entries) <= 1:
            return
        entry = self._field_entries.pop()
        widget = entry["widget"]
        widget.setParent(None)
        widget.deleteLater()
        self._emit_changed()

    def _emit_changed(self):
        self.content_changed.emit()

    def get_data(self) -> List[Dict[str, Any]]:
        return [entry["widget"].get_data() for entry in self._field_entries]

    def set_data(self, fields: List[Dict[str, Any]]):
        while self._field_entries:
            entry = self._field_entries.pop()
            widget = entry["widget"]
            widget.setParent(None)
            widget.deleteLater()

        if not fields:
            if self._default_is_table():
                self._add_table_field(self.section_title)
            else:
                self._add_text_field(self.section_title, "")
            return

        placeholder = self._placeholder()

        for item in fields:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or self.section_title)

            if is_table_field(item):
                if self._supports_table_fields():
                    self._add_table_field(label, item.get("table"))
                else:
                    text = table_field_to_text(item)
                    self._add_text_field(label, text, placeholder)
                continue

            migrated = None
            if self._section_index == 4:
                migrated = try_migrate_text_field_to_table(item, section_key=self._section_key)
            if migrated:
                self._add_table_field(migrated["label"], migrated["table"])
            else:
                self._add_text_field(label, str(item.get("value") or ""), placeholder)

    def completion_status(self) -> str:
        fields = self.get_data()
        if not fields:
            return "empty"
        filled = 0
        for f in fields:
            if f.get("type") == "table":
                table = f.get("table") or {}
                has_cell = any(
                    (row.get("label") or "").strip() or any((v or "").strip() for v in (row.get("values") or []))
                    for block in (table.get("blocks") or [])
                    for row in (block.get("rows") or [])
                )
                if has_cell or (table.get("footer_text") or "").strip():
                    filled += 1
            elif (f.get("value") or "").strip():
                filled += 1
        if filled == 0:
            return "empty"
        if filled >= len(fields):
            return "complete"
        return "partial"
