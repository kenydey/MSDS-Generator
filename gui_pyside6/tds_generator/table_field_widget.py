# -*- coding: utf-8 -*-
"""TDS 参数表字段：多 block QTableWidget 编辑"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLabel,
    QFrame,
)
from PySide6.QtCore import Qt, Signal

from ..widgets import AutoResizingTextEdit
from src.tds_table_model import DEFAULT_COLUMNS, DEFAULT_USAGE_ROWS, empty_table_data, normalize_table_data


class _BlockEditor(QFrame):
    data_changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setStyleSheet(
            "QFrame { border: 1px solid #e5e7eb; border-radius: 6px; padding: 6px; background: #fafafa; }"
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        title_row = QHBoxLayout()
        title_row.addWidget(QLabel("表块标题:"))
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("可选，如：中温 / 常温")
        self._title_edit.textChanged.connect(lambda _text: self._emit_data_changed())
        title_row.addWidget(self._title_edit)
        layout.addLayout(title_row)

        self._table = QTableWidget()
        self._table.setStyleSheet("font-size: 9pt;")
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.verticalHeader().setVisible(False)
        self._table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self._table)

        btn_row = QHBoxLayout()
        for text, slot in [
            ("+行", self._add_row),
            ("-行", self._remove_row),
            ("+列", self._add_column),
            ("-列", self._remove_column),
        ]:
            btn = QPushButton(text)
            btn.setFixedHeight(26)
            btn.clicked.connect(slot)
            btn_row.addWidget(btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _emit_data_changed(self) -> None:
        self.data_changed.emit()

    def _on_item_changed(self, *_args) -> None:
        self._emit_data_changed()

    def _block_data(self) -> Dict[str, Any]:
        columns: List[str] = []
        for c in range(1, self._table.columnCount()):
            header = self._table.horizontalHeaderItem(c)
            columns.append((header.text() if header else "").strip() or f"列{c}")

        rows: List[Dict[str, Any]] = []
        for r in range(self._table.rowCount()):
            label_item = self._table.item(r, 0)
            label = (label_item.text() if label_item else "").strip()
            values = []
            for c in range(1, self._table.columnCount()):
                item = self._table.item(r, c)
                values.append((item.text() if item else "").strip())
            rows.append({"label": label, "values": values})

        return {
            "title": self._title_edit.text().strip(),
            "columns": columns or list(DEFAULT_COLUMNS),
            "rows": rows,
        }

    def set_block(self, block: Dict[str, Any]) -> None:
        self._table.blockSignals(True)
        self._title_edit.setText(str(block.get("title") or ""))
        columns = block.get("columns") or list(DEFAULT_COLUMNS)
        rows = block.get("rows") or []

        self._table.setColumnCount(1 + len(columns))
        self._table.setRowCount(len(rows))
        self._table.setHorizontalHeaderLabels(["参数"] + [str(c) for c in columns])

        for r, row in enumerate(rows):
            self._table.setItem(r, 0, QTableWidgetItem(str(row.get("label") or "")))
            values = row.get("values") or []
            for c, col_val in enumerate(values):
                self._table.setItem(r, c + 1, QTableWidgetItem(str(col_val)))
        self._table.blockSignals(False)

    def get_block(self) -> Dict[str, Any]:
        return self._block_data()

    def _add_row(self) -> None:
        r = self._table.rowCount()
        self._table.insertRow(r)
        self._table.setItem(r, 0, QTableWidgetItem(""))
        for c in range(1, self._table.columnCount()):
            self._table.setItem(r, c, QTableWidgetItem(""))
        self._emit_data_changed()

    def _remove_row(self) -> None:
        if self._table.rowCount() <= 1:
            return
        self._table.removeRow(self._table.rowCount() - 1)
        self._emit_data_changed()

    def _add_column(self) -> None:
        c = self._table.columnCount()
        self._table.insertColumn(c)
        headers = ["参数"]
        for i in range(1, self._table.columnCount()):
            hi = self._table.horizontalHeaderItem(i)
            headers.append(hi.text() if hi else f"列{i}")
        headers[-1] = f"列{c}"
        self._table.setHorizontalHeaderLabels(headers)
        for r in range(self._table.rowCount()):
            if not self._table.item(r, c):
                self._table.setItem(r, c, QTableWidgetItem(""))
        self._emit_data_changed()

    def _remove_column(self) -> None:
        if self._table.columnCount() <= 2:
            return
        self._table.removeColumn(self._table.columnCount() - 1)
        self._emit_data_changed()


class TDSTableFieldWidget(QWidget):
    content_changed = Signal()

    def __init__(
        self,
        default_label: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self._block_editors: List[_BlockEditor] = []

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

        self._blocks_container = QVBoxLayout()
        self._blocks_container.setSpacing(8)
        layout.addLayout(self._blocks_container)

        block_btn_row = QHBoxLayout()
        add_block_btn = QPushButton("+ 表块")
        add_block_btn.clicked.connect(self._add_block)
        remove_block_btn = QPushButton("- 表块")
        remove_block_btn.clicked.connect(self._remove_block)
        block_btn_row.addWidget(add_block_btn)
        block_btn_row.addWidget(remove_block_btn)
        block_btn_row.addStretch()
        layout.addLayout(block_btn_row)

        layout.addWidget(QLabel("补充说明:"))
        self._footer_edit = AutoResizingTextEdit()
        self._footer_edit.setMinimumHeight(50)
        self._footer_edit.setStyleSheet(
            "font-size: 9pt; border: 1px solid #d1d5db; border-radius: 4px; padding: 6px;"
        )
        self._footer_edit.textChanged.connect(lambda: self._emit_content_changed())
        layout.addWidget(self._footer_edit)

        self._add_block(empty_table_data()["blocks"][0])

    @property
    def label_edit(self) -> QLineEdit:
        return self._label_edit

    def _emit_content_changed(self) -> None:
        self.content_changed.emit()

    def _add_block(self, block: Optional[Dict[str, Any]] = None) -> None:
        editor = _BlockEditor()
        editor.set_block(block or {
            "title": "",
            "columns": list(DEFAULT_COLUMNS),
            "rows": [{"label": lbl, "values": ["", ""]} for lbl in DEFAULT_USAGE_ROWS],
        })
        editor.data_changed.connect(self._emit_content_changed)
        self._blocks_container.addWidget(editor)
        self._block_editors.append(editor)
        self._emit_content_changed()

    def _remove_block(self) -> None:
        if len(self._block_editors) <= 1:
            return
        editor = self._block_editors.pop()
        editor.setParent(None)
        editor.deleteLater()
        self._emit_content_changed()

    def get_data(self) -> dict:
        blocks = [e.get_block() for e in self._block_editors]
        table = normalize_table_data({
            "blocks": blocks,
            "footer_text": self._footer_edit.toPlainText().strip(),
        })
        return {
            "label": (self._label_edit.text() or "").strip(),
            "type": "table",
            "table": table,
        }

    def set_data(self, label: str = "", table: Optional[Dict[str, Any]] = None) -> None:
        self._label_edit.setText(label)
        data = normalize_table_data(table or empty_table_data())

        while self._block_editors:
            editor = self._block_editors.pop()
            editor.setParent(None)
            editor.deleteLater()

        for block in data.get("blocks") or [empty_table_data()["blocks"][0]]:
            self._add_block(block)

        self._footer_edit.setPlainText(data.get("footer_text") or "")
