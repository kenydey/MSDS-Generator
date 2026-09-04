# -*- coding: utf-8 -*-
"""MSDS PySide6 GUI 包：单页垂直滚动 + 右侧快速导航"""

from __future__ import annotations

from typing import Any

__all__ = ["MSDSMainWindow"]


def __getattr__(name: str) -> Any:
    """延迟导入主窗口，避免仅引用 label_designer 子模块时强制加载 Qt/EGL。"""
    if name == "MSDSMainWindow":
        from .main_window import MSDSMainWindow
        return MSDSMainWindow
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
