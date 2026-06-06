# -*- coding: utf-8 -*-
"""可随内容自动调整高度的 QTextEdit，支持自动换行"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QTextEdit, QSizePolicy, QWidget
from PySide6.QtCore import Qt, QSize


class AutoResizingTextEdit(QTextEdit):
    """根据文档内容自动调整高度的文本框，无需滚动即可显示全部内容"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        size_policy = self.sizePolicy()
        size_policy.setHeightForWidth(True)
        size_policy.setVerticalPolicy(QSizePolicy.Preferred)
        self.setSizePolicy(size_policy)
        self.textChanged.connect(self.updateGeometry)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(50)

    def setPlainText(self, text: str) -> None:
        super().setPlainText(text)
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        margins = self.contentsMargins()
        if width >= margins.left() + margins.right():
            document_width = width - margins.left() - margins.right()
        else:
            document_width = max(0, self.viewport().width())
        doc = self.document().clone()
        doc.setTextWidth(document_width)
        height = int(doc.size().height()) + margins.top() + margins.bottom()
        return max(height, self.minimumHeight())

    def sizeHint(self) -> QSize:
        original_hint = super().sizeHint()
        width = self.width() if self.width() > 0 else original_hint.width()
        return QSize(original_hint.width(), self.heightForWidth(width))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.updateGeometry()
