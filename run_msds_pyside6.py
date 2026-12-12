# -*- coding: utf-8 -*-
"""MSDS GUI 启动脚本 - PySide6 版（唯一官方桌面 UI 入口）"""

import os
import sys
import traceback
from pathlib import Path

project_root = Path(__file__).resolve().parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

ghostscript_bin = project_root / "ghostscript" / "bin"
if ghostscript_bin.exists():
    path_var = os.environ.get("PATH", "")
    gs_path = str(ghostscript_bin)
    if gs_path not in path_var:
        os.environ["PATH"] = gs_path + os.pathsep + path_var


def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    error_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    print("=" * 70)
    print("未捕获的异常:")
    print("=" * 70)
    print(error_msg)
    print("=" * 70)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance()
        if app:
            QMessageBox.critical(
                None,
                "程序错误",
                f"程序运行时发生错误：\n\n{exc_type.__name__}: {exc_value}\n\n详细错误请查看控制台。",
            )
    except Exception:
        pass


sys.excepthook = handle_exception


def main(check_dependencies: bool = False) -> int:
    """启动 PySide6 主窗口。check_dependencies 保留参数以兼容旧调用。"""
    _ = check_dependencies
    print("=" * 70)
    print("MSDS 表单生成工具 - 启动中 (PySide6)...")
    print("=" * 70)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        from gui_pyside6 import MSDSMainWindow

        app = QApplication(sys.argv)
        app.setApplicationName("MSDS 表单生成工具")
        try:
            from src.app_icon import apply_app_icon

            apply_app_icon(app)
        except Exception:
            pass

        # 单实例保护：防止重复双击、安装器重复拉起或依赖检查子进程
        # 反复启动主窗口。
        single_instance_lock = None
        try:
            from PySide6.QtCore import QDir, QLockFile

            lock = QLockFile(str(Path(QDir.tempPath()) / "MSDSGenerator.lock"))
            lock.setStaleLockTime(30000)
            if not lock.tryLock(100):
                QMessageBox.information(
                    None,
                    "MSDS Generator",
                    "程序已经在运行，请切换到已打开的窗口。",
                )
                return 0
            single_instance_lock = lock
        except Exception:
            single_instance_lock = None

        win = MSDSMainWindow()
        win.show()
        return app.exec()
    except ImportError as e:
        print(f"PySide6 不可用: {e}")
        print("请安装依赖: pip install PySide6")
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        traceback.print_exc()
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(
                None,
                "启动错误",
                f"PySide6 启动失败：{e}\n\n详细错误请查看控制台。",
            )
        except Exception:
            pass
        sys.exit(1)
    finally:
        print("程序已退出。")


if __name__ == "__main__":
    main()
