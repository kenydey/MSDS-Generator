# -*- coding: utf-8 -*-
"""面向用户的错误包装与格式化。"""

from __future__ import annotations

import logging
from typing import Optional

_log = logging.getLogger(__name__)


class UserFacingError(Exception):
    """已知业务错误，含用户可读说明。"""

    def __init__(
        self,
        message: str,
        *,
        title: str = "操作失败",
        detail: str = "",
        fix_hint: str = "打开 工具 → 系统诊断 查看环境状态",
    ):
        super().__init__(message)
        self.title = title
        self.message = message
        self.detail = detail
        self.fix_hint = fix_hint


def format_exception_for_user(exc: BaseException) -> tuple[str, str, str]:
    """返回 (title, message, detail) 供 QMessageBox 使用。"""
    if isinstance(exc, UserFacingError):
        detail = exc.detail or exc.fix_hint
        return exc.title, exc.message, detail
    _log.exception("未预期的错误")
    return (
        "操作失败",
        "操作失败，详见日志。",
        "打开 工具 → 系统诊断 检查依赖与数据文件；若问题持续请联系管理员。",
    )


def show_error_dialog(parent, exc: BaseException) -> None:
    """在 Qt 对话框中展示错误（GUI 边界调用）。"""
    try:
        from PySide6.QtWidgets import QMessageBox
    except ImportError:
        return
    title, message, detail = format_exception_for_user(exc)
    text = message
    if detail:
        text = f"{message}\n\n{detail}"
    QMessageBox.critical(parent, title, text)
