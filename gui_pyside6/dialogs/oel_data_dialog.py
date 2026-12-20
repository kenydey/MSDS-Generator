# -*- coding: utf-8 -*-
"""OEL 相关功能与数据版本检查的统一弹窗。"""

from __future__ import annotations

from typing import Any, Optional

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
    QWidget,
)


class OelDataInfoDialog(QDialog):
    """页签集中展示 OEL 多来源差异、OSHA/NIOSH 更新和数据版本检查。"""

    def __init__(self, main_window: Any = None, parent: Optional[QWidget] = None):
        owner = parent if isinstance(parent, QWidget) else (
            main_window if isinstance(main_window, QWidget) else None
        )
        super().__init__(owner)
        self._main = main_window
        self.setWindowTitle("OEL与数据版本")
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
        header = QLabel("OEL与数据版本")
        header.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(header)
        hint = QLabel("集中查看 OEL 多来源差异、更新 OSHA/NIOSH OEL 数据，并检查数据版本。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b;")
        layout.addWidget(hint)

        self._tabs = QTabWidget()

        self._oel_text = QTextEdit()
        self._oel_text.setReadOnly(True)
        self._oel_text.setLineWrapMode(QTextEdit.WidgetWidth)
        self._tabs.addTab(self._oel_text, "OEL多来源差异")

        osha_page = QWidget()
        osha_layout = QVBoxLayout(osha_page)
        self._osha_text = QTextEdit()
        self._osha_text.setReadOnly(True)
        self._osha_text.setPlainText(
            "更新 OSHA/NIOSH OEL 数据\n\n"
            "该操作会从数据源同步 OSHA Annotated PELs（Z-1、Z-2、Z-3）及 NIOSH 等 OEL 记录到本地 SQLite。\n"
            "更新过程中需要网络连接；完成后请重新执行自动检索，新的限值才会进入当前产品评估。"
        )
        osha_layout.addWidget(self._osha_text, 1)
        self._osha_update_btn = QPushButton("更新 OSHA/NIOSH OEL 数据…")
        self._osha_update_btn.clicked.connect(self._on_update_osha)
        osha_layout.addWidget(self._osha_update_btn)
        self._tabs.addTab(osha_page, "更新 OSHA/NIOSH OEL")

        self._version_text = QTextEdit()
        self._version_text.setReadOnly(True)
        self._version_text.setLineWrapMode(QTextEdit.WidgetWidth)
        self._tabs.addTab(self._version_text, "数据版本检查")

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
        """刷新当前可动态变化的两页内容；单页失败不影响其他页。"""
        # 1) 当前评估的 OEL 多来源差异
        try:
            assessment = getattr(self._main, "_last_assessment", None)
            rows = list(getattr(assessment, "oel_rows", []) or []) if assessment is not None else []
            if not rows:
                oel_text = "当前没有 OEL 评估行，请先执行自动检索/分类。"
            else:
                from src.oel_conflicts import summary_text as oel_summary_text
                oel_text = oel_summary_text(rows)
        except Exception as exc:
            oel_text = f"读取 OEL 多来源差异失败：{type(exc).__name__}: {exc}"
        self._oel_text.setPlainText(str(oel_text or "无数据"))
        self._oel_text.verticalScrollBar().setValue(0)

        # 2) 数据版本检查
        try:
            from src.dataset_registry import summary_text as dataset_summary_text
            version_text = dataset_summary_text()
        except Exception as exc:
            version_text = f"读取数据版本检查失败：{type(exc).__name__}: {exc}"
        self._version_text.setPlainText(str(version_text or "无数据"))
        self._version_text.verticalScrollBar().setValue(0)

    def _on_update_osha(self) -> None:
        updater = getattr(self._main, "_update_osha_oel", None)
        if callable(updater):
            try:
                updater()
            except Exception as exc:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.critical(self, "错误", f"更新 OSHA/NIOSH OEL 失败：{exc}")
            self.reload_contents()

    def _copy_current(self) -> None:
        index = self._tabs.currentIndex()
        if index == 0:
            text = self._oel_text.toPlainText()
        elif index == 1:
            text = self._osha_text.toPlainText()
        else:
            text = self._version_text.toPlainText()
        QApplication.clipboard().setText(text)


__all__ = ["OelDataInfoDialog"]
