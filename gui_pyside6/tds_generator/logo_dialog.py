# -*- coding: utf-8 -*-
"""TDS Logo 管理对话框"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QMessageBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap


class TDSLogoDialog(QDialog):
    """Logo 预览与管理：从公司配置加载 / 手动上传 / 清除"""

    def __init__(
        self,
        parent=None,
        *,
        logo_path: Optional[str] = None,
        company_name: str = "",
        on_load_from_config: Optional[Callable[[], Optional[str]]] = None,
    ):
        super().__init__(parent)
        self._logo_path = logo_path
        self._company_name = (company_name or "").strip()
        self._on_load_from_config = on_load_from_config
        self._manual_override = False
        self._loaded_from_config = False
        self._cleared = False
        self.setWindowTitle("Logo 管理")
        self.setMinimumSize(360, 320)
        self.resize(400, 360)
        self._build_ui()
        self._refresh_preview()

    @property
    def logo_path(self) -> Optional[str]:
        return self._logo_path

    @property
    def manual_override(self) -> bool:
        return self._manual_override

    @property
    def loaded_from_config(self) -> bool:
        return self._loaded_from_config

    @property
    def cleared(self) -> bool:
        return self._cleared

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Logo 管理")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)

        if self._company_name:
            info = QLabel(f"当前公司：{self._company_name}")
            info.setStyleSheet("color: #64748b; font-size: 9pt;")
            info.setWordWrap(True)
            layout.addWidget(info)

        self._preview = QLabel()
        self._preview.setFixedSize(120, 120)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setStyleSheet(
            "border: 1px dashed #cbd5e1; background: #f8fafc; border-radius: 4px;"
        )
        layout.addWidget(self._preview, 0, Qt.AlignmentFlag.AlignCenter)

        self._path_label = QLabel("")
        self._path_label.setStyleSheet("color: #94a3b8; font-size: 8pt;")
        self._path_label.setWordWrap(True)
        self._path_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._path_label)

        btn_row1 = QHBoxLayout()
        load_btn = QPushButton("从公司配置加载")
        load_btn.setStyleSheet("background: #0ea5e9; color: white; border: none; padding: 8px 16px;")
        load_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        load_btn.clicked.connect(self._on_load_from_config)
        btn_row1.addWidget(load_btn)

        upload_btn = QPushButton("手动上传")
        upload_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 16px;")
        upload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        upload_btn.clicked.connect(self._on_upload)
        btn_row1.addWidget(upload_btn)
        layout.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        clear_btn = QPushButton("清除 Logo")
        clear_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 8px 16px;")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._on_clear)
        btn_row2.addWidget(clear_btn)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 16px;")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_row2.addWidget(close_btn)
        layout.addLayout(btn_row2)

    def _refresh_preview(self):
        if self._logo_path and Path(self._logo_path).exists():
            pix = QPixmap(self._logo_path)
            if not pix.isNull():
                self._preview.setPixmap(
                    pix.scaled(
                        120, 120,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                self._path_label.setText(self._logo_path)
                return
        self._preview.clear()
        self._preview.setText("暂无 Logo")
        self._path_label.setText("")

    def _on_load_from_config(self):
        if not self._on_load_from_config:
            QMessageBox.warning(self, "提示", "无法加载公司配置。")
            return
        path = self._on_load_from_config()
        if path:
            self._logo_path = path
            self._loaded_from_config = True
            self._manual_override = False
            self._cleared = False
            self._refresh_preview()
            QMessageBox.information(self, "成功", "已从公司配置加载 Logo。")
        else:
            QMessageBox.warning(
                self,
                "提示",
                "未找到该公司 Logo。\n请在「数据库 → 公司配置数据库」中维护公司 Logo，或手动上传。",
            )

    def _on_upload(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Logo 图片",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif);;All (*.*)",
        )
        if not path:
            return
        self._logo_path = path
        self._manual_override = True
        self._loaded_from_config = False
        self._cleared = False
        self._refresh_preview()

    def _on_clear(self):
        self._logo_path = None
        self._manual_override = False
        self._loaded_from_config = False
        self._cleared = True
        self._refresh_preview()
