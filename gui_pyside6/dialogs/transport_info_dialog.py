# -*- coding: utf-8 -*-
"""运输规则与数据查询窗口：合并原工具菜单中的运输类单一功能。"""

from __future__ import annotations

import importlib
from typing import List, Optional, Tuple, TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
)

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget


# (页签标题, 提供 summary_text() 的模块路径)
_TABS: List[Tuple[str, str]] = [
    ("运输数据缺口", "src.transport_gap_report"),
    ("ADR 2025 运输规则", "src.transport_classification.rule_engine"),
    ("ADR 2025 类别阈值", "src.adr_criteria"),
    ("ADR 2025 Part 2", "src.adr_part2"),
    ("JT/T 617 规则表", "src.jtt617_rules"),
]


class TransportInfoDialog(QDialog):
    """运输规则、类别阈值、Part 2、JT/T 617 与数据缺口报告的统一弹窗。"""

    def __init__(self, parent: Optional["QWidget"] = None):
        super().__init__(parent)
        self.setWindowTitle("运输规则与数据")
        self.setModal(False)
        self.setWindowModality(Qt.NonModal)
        self.setSizeGripEnabled(True)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None and avail.width() > 0 and avail.height() > 0:
            target_w = min(1180, max(640, avail.width() - 80))
            target_h = min(820, max(480, avail.height() - 80))
        else:
            target_w, target_h = 1100, 760
        self.resize(target_w, target_h)
        self.setMinimumSize(min(760, target_w), min(520, target_h))

        layout = QVBoxLayout(self)
        header = QLabel("运输规则与数据")
        header.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(header)
        hint = QLabel("以下内容按页签集中展示：运输数据缺口、ADR 2025 规则/阈值/Part 2 与 JT/T 617 规则表。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b;")
        layout.addWidget(hint)

        self._tabs = QTabWidget()
        self._editors: List[QTextEdit] = []
        for title, _module in _TABS:
            editor = QTextEdit()
            editor.setReadOnly(True)
            editor.setLineWrapMode(QTextEdit.WidgetWidth)
            self._tabs.addTab(editor, title)
            self._editors.append(editor)
        layout.addWidget(self._tabs, 1)

        buttons = QHBoxLayout()
        self._refresh_btn = QPushButton("刷新")
        self._refresh_btn.clicked.connect(self.reload_contents)
        buttons.addWidget(self._refresh_btn)
        self._copy_btn = QPushButton("复制当前页")
        self._copy_btn.clicked.connect(self._copy_current)
        buttons.addWidget(self._copy_btn)
        buttons.addStretch()
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self.reload_contents()

    def reload_contents(self) -> None:
        """重新读取各模块 summary_text()，单模块失败不影响其他页签。"""
        for (title, module_name), editor in zip(_TABS, self._editors):
            try:
                module = importlib.import_module(module_name)
                text = getattr(module, "summary_text")()
            except Exception as exc:  # 展示错误，不能白屏
                text = f"读取 {title} 失败：{type(exc).__name__}: {exc}"
            editor.setPlainText(str(text or "无数据"))
            editor.verticalScrollBar().setValue(0)

    def _copy_current(self) -> None:
        index = self._tabs.currentIndex()
        if 0 <= index < len(self._editors):
            QApplication.clipboard().setText(self._editors[index].toPlainText())


__all__ = ["TransportInfoDialog"]
