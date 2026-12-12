# -*- coding: utf-8 -*-
"""应用图标定位与设置，兼容源码运行和 PyInstaller 打包。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def get_app_icon_path() -> Optional[Path]:
    bases = [Path(getattr(sys, "_MEIPASS", "")), Path(__file__).resolve().parent.parent]
    for base in bases:
        if not str(base):
            continue
        path = base / "assets" / "icons" / "msds.ico"
        if path.is_file():
            return path
    return None


def apply_app_icon(app) -> None:
    """给 QApplication 设置窗口/任务栏图标；失败时静默降级。"""
    try:
        from PySide6.QtGui import QIcon

        path = get_app_icon_path()
        if path is not None:
            app.setWindowIcon(QIcon(str(path)))
    except Exception:
        pass
