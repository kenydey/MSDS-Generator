# -*- coding: utf-8 -*-
"""API 管理弹窗：CAS Common Chemistry 与 EPA CTX Key 的配置与保存"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QMessageBox,
)
from PySide6.QtCore import Qt


class ApiManagementDialog(QDialog):
    """API 密钥配置对话框：CAS Common Chemistry、EPA CTX Key，保存到 .env"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("API 管理")
        self.setMinimumSize(520, 280)
        self.resize(520, 320)
        try:
            from src.api_keys import get_cas_api_key, get_ctx_api_key, get_env_path
            self._get_cas = get_cas_api_key
            self._get_ctx = get_ctx_api_key
            self._get_env_path = get_env_path
        except ImportError:
            self._get_cas = lambda: None
            self._get_ctx = lambda: None
            self._get_env_path = lambda: Path(__file__).resolve().parent.parent.parent / ".env"
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("API 密钥配置")
        title.setStyleSheet("font-size: 11pt; font-weight: bold; color: #333;")
        layout.addWidget(title)

        hint = QLabel("密钥仅保存在本机 .env 文件中，不会提交到版本库。")
        hint.setStyleSheet("color: #666; font-size: 9pt;")
        layout.addWidget(hint)

        # CAS Common Chemistry
        cas_row = QHBoxLayout()
        cas_row.addWidget(QLabel("CAS Common Chemistry API Key："))
        self._cas_edit = QLineEdit()
        self._cas_edit.setPlaceholderText("留空则保留原值")
        self._cas_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._cas_edit.setMinimumWidth(280)
        current_cas = self._get_cas() or ""
        self._cas_edit.setText(current_cas)
        cas_row.addWidget(self._cas_edit)
        self._cas_status = QLabel("已配置" if current_cas else "未配置")
        self._cas_status.setStyleSheet("color: #666; font-size: 9pt;")
        cas_row.addWidget(self._cas_status)
        layout.addLayout(cas_row)

        # EPA CTX
        ctx_row = QHBoxLayout()
        ctx_row.addWidget(QLabel("CTX API（EPA）Key："))
        self._ctx_edit = QLineEdit()
        self._ctx_edit.setPlaceholderText("留空则保留原值")
        self._ctx_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._ctx_edit.setMinimumWidth(280)
        current_ctx = self._get_ctx() or ""
        self._ctx_edit.setText(current_ctx)
        ctx_row.addWidget(self._ctx_edit)
        self._ctx_status = QLabel("已配置" if current_ctx else "未配置")
        self._ctx_status.setStyleSheet("color: #666; font-size: 9pt;")
        ctx_row.addWidget(self._ctx_status)
        layout.addLayout(ctx_row)

        save_hint = QLabel("保存时：留空则保留原值；填写则覆盖。")
        save_hint.setStyleSheet("color: #888; font-size: 9pt;")
        layout.addWidget(save_hint)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 20px;")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        btn_layout.addWidget(save_btn)
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 8px 20px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _on_save(self):
        cas_val = self._cas_edit.text().strip()
        ctx_val = self._ctx_edit.text().strip()
        target = self._get_env_path()
        if not getattr(target, "exists", None):
            target = Path(target) if isinstance(target, str) else target
        if not hasattr(target, "exists"):
            target = Path(__file__).resolve().parent.parent.parent / ".env"
        existing_cas = ""
        existing_ctx = ""
        lines = []
        if target.exists():
            try:
                with open(target, "r", encoding="utf-8") as f:
                    for line in f:
                        line_stripped = line.strip()
                        if line_stripped.startswith("CAS_COMMON_CHEMISTRY_API_KEY="):
                            existing_cas = line_stripped.split("=", 1)[-1].strip().strip('"\'')
                            continue
                        if line_stripped.startswith("EPA_CTX_API_KEY=") or line_stripped.startswith("CTX_API_KEY="):
                            existing_ctx = line_stripped.split("=", 1)[-1].strip().strip('"\'')
                            continue
                        lines.append(line.rstrip("\r\n"))
            except Exception as e:
                QMessageBox.critical(self, "错误", f"读取 .env 失败：{e}")
                return
        cas_final = cas_val if cas_val else existing_cas
        ctx_final = ctx_val if ctx_val else existing_ctx
        if cas_final:
            lines.append(f"CAS_COMMON_CHEMISTRY_API_KEY={cas_final}")
        if ctx_final:
            lines.append(f"EPA_CTX_API_KEY={ctx_final}")
        try:
            with open(target, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + ("\n" if lines else ""))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存 .env 失败：{e}")
            return
        try:
            from dotenv import load_dotenv
            load_dotenv(target, override=True)
        except ImportError:
            import os
            if target.exists():
                try:
                    with open(target, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line or line.startswith("#"):
                                continue
                            if "=" in line:
                                k, _, v = line.partition("=")
                                k, v = k.strip(), v.strip().strip('"').strip("'")
                                if k:
                                    os.environ[k] = v
                except Exception:
                    pass
        QMessageBox.information(self, "成功", "API 密钥已保存。本进程后续调用将使用新配置。")
        self._cas_status.setText("已配置" if cas_final else "未配置")
        self._ctx_status.setText("已配置" if ctx_final else "未配置")
        self.accept()
