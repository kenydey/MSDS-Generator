# -*- coding: utf-8 -*-
"""依赖管理弹窗：检查、安装、升级依赖包（PySide6）"""

from __future__ import annotations

import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QHeaderView,
    QTabWidget,
    QCheckBox,
    QTextEdit,
    QAbstractItemView,
)
from PySide6.QtCore import Qt, QThread, Signal

try:
    from src.dependency_manager import (
        REQUIRED_PACKAGES,
        OPTIONAL_PACKAGES,
        check_package_installed,
        install_package,
        clear_package_cache,
        invalidate_package_cache,
    )
except ImportError:
    REQUIRED_PACKAGES = []
    OPTIONAL_PACKAGES = []
    check_package_installed = None
    install_package = None
    clear_package_cache = None
    invalidate_package_cache = None


class CheckWorker(QThread):
    """后台检查所有包安装状态"""
    package_status = Signal(str, bool)  # package, installed
    finished_check = Signal()

    def __init__(self, packages: List[str]):
        super().__init__()
        self.packages = packages

    def run(self):
        if not check_package_installed:
            self.finished_check.emit()
            return
        for package in self.packages:
            installed = check_package_installed(package, use_cache=False)
            self.package_status.emit(package, installed)
        self.finished_check.emit()


class InstallWorker(QThread):
    """后台安装/升级包，通过 log_message 回传日志"""
    log_message = Signal(str)
    package_done = Signal(str, bool)  # package, success
    finished_install = Signal()

    def __init__(self, packages: List[str], upgrade: bool = False):
        super().__init__()
        self.packages = packages
        self.upgrade = upgrade

    def run(self):
        def log_cb(msg: str):
            self.log_message.emit(msg)

        for package in self.packages:
            if self.upgrade:
                base = package.split(">=")[0].strip()
                self.log_message.emit(f"正在升级 {base}...")
                if getattr(sys, "frozen", False):
                    self.log_message.emit("  ✗ 打包安装版不支持运行时 pip 升级")
                    self.package_done.emit(package, False)
                    continue
                try:
                    r = subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--upgrade", base, "--quiet"],
                        capture_output=True,
                        text=True,
                        timeout=300,
                    )
                    ok = r.returncode == 0
                    if ok:
                        self.log_message.emit(f"  ✓ {base} 升级成功")
                    else:
                        self.log_message.emit(f"  ✗ 升级失败: {(r.stderr or r.stdout or '')[:100]}")
                except Exception as e:
                    self.log_message.emit(f"  ✗ 升级失败: {e}")
                    ok = False
                self.package_done.emit(package, ok)
            else:
                if install_package:
                    success, _ = install_package(package, progress_callback=log_cb)
                else:
                    success = False
                    self.log_message.emit(f"无法安装 {package}（模块不可用）")
                self.package_done.emit(package, success)
        self.finished_install.emit()


class DependencyManagerDialog(QDialog):
    """依赖包管理对话框：必需/可选标签页、刷新、安装选中、一键安装/升级、日志"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("依赖包管理")
        self.setMinimumSize(900, 700)
        self.resize(900, 700)

        self._package_status: Dict[str, bool] = {}
        self._required_table: Optional[QTableWidget] = None
        self._optional_table: Optional[QTableWidget] = None
        self._required_packages: List[str] = []
        self._optional_packages: List[str] = []
        self._check_worker: Optional[CheckWorker] = None
        self._install_worker: Optional[InstallWorker] = None
        self._installing = False

        self._build_ui()
        self._start_check()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("MSDS 生成工具 - 依赖包管理")
        title.setStyleSheet("font-size: 12pt; font-weight: bold; color: #2c3e50;")
        layout.addWidget(title)
        subtitle = QLabel("管理程序运行所需的依赖包")
        subtitle.setStyleSheet("color: #7f8c8d; font-size: 10pt;")
        layout.addWidget(subtitle)

        btn_row = QHBoxLayout()
        self._refresh_btn = QPushButton("刷新状态")
        self._refresh_btn.setStyleSheet("background: #3498db; color: white; border: none; padding: 8px 16px;")
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._on_refresh)
        btn_row.addWidget(self._refresh_btn)
        self._install_selected_btn = QPushButton("安装选中")
        self._install_selected_btn.setStyleSheet("background: #27ae60; color: white; border: none; padding: 8px 16px;")
        self._install_selected_btn.setCursor(Qt.PointingHandCursor)
        self._install_selected_btn.clicked.connect(self._on_install_selected)
        btn_row.addWidget(self._install_selected_btn)
        self._install_all_btn = QPushButton("一键安装所有")
        self._install_all_btn.setStyleSheet("background: #e74c3c; color: white; border: none; padding: 8px 16px; font-weight: bold;")
        self._install_all_btn.setCursor(Qt.PointingHandCursor)
        self._install_all_btn.clicked.connect(self._on_install_all)
        btn_row.addWidget(self._install_all_btn)
        self._upgrade_all_btn = QPushButton("一键升级所有")
        self._upgrade_all_btn.setStyleSheet("background: #f39c12; color: white; border: none; padding: 8px 16px;")
        self._upgrade_all_btn.setCursor(Qt.PointingHandCursor)
        self._upgrade_all_btn.clicked.connect(self._on_upgrade_all)
        btn_row.addWidget(self._upgrade_all_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        tabs = QTabWidget()
        self._required_packages = list(REQUIRED_PACKAGES) if REQUIRED_PACKAGES else []
        self._optional_packages = list(OPTIONAL_PACKAGES) if OPTIONAL_PACKAGES else []
        self._required_table = self._make_package_table(self._required_packages)
        self._optional_table = self._make_package_table(self._optional_packages)
        tabs.addTab(self._required_table, f"必需依赖 ({len(self._required_packages)})")
        tabs.addTab(self._optional_table, f"可选依赖 ({len(self._optional_packages)})")
        layout.addWidget(tabs)

        log_label = QLabel("操作日志")
        log_label.setStyleSheet("font-weight: bold; color: #2c3e50;")
        layout.addWidget(log_label)
        self._log_text = QTextEdit()
        self._log_text.setReadOnly(True)
        self._log_text.setMaximumHeight(180)
        self._log_text.setStyleSheet("font-family: Consolas; font-size: 9pt; background: #f8f9fa;")
        layout.addWidget(self._log_text)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #95a5a6; color: white; border: none; padding: 8px 24px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self._on_close)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)

    def _make_package_table(self, packages: List[str]) -> QTableWidget:
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["选择", "包名", "版本要求", "状态"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setRowCount(len(packages))
        for row, package in enumerate(packages):
            parts = package.split(">=")
            base_name = parts[0].strip()
            version = f">={parts[1]}" if len(parts) > 1 else ""
            cb = QCheckBox()
            cb.setProperty("package", package)
            table.setCellWidget(row, 0, cb)
            table.setItem(row, 1, QTableWidgetItem(base_name))
            table.setItem(row, 2, QTableWidgetItem(version))
            table.setItem(row, 3, QTableWidgetItem("待检查"))
        return table

    def _start_check(self):
        if not check_package_installed:
            self._log("错误：无法导入依赖检查模块")
            return
        if clear_package_cache:
            try:
                clear_package_cache()
            except Exception:
                pass
        all_packages = self._required_packages + self._optional_packages
        if not all_packages:
            return
        self._log("正在检查依赖包状态...")
        self._check_worker = CheckWorker(all_packages)
        self._check_worker.package_status.connect(self._on_package_status)
        self._check_worker.finished_check.connect(self._on_check_finished)
        self._check_worker.start()

    def _on_package_status(self, package: str, installed: bool):
        self._package_status[package] = installed
        table, row = self._table_row_for_package(package)
        if table is not None and row is not None:
            status = "[OK] 已安装" if installed else "[缺失] 未安装"
            table.setItem(row, 3, QTableWidgetItem(status))

    def _table_row_for_package(self, package: str) -> Tuple[Optional[QTableWidget], Optional[int]]:
        if package in self._required_packages:
            return self._required_table, self._required_packages.index(package)
        if package in self._optional_packages:
            return self._optional_table, self._optional_packages.index(package)
        return None, None

    def _on_check_finished(self):
        all_packages = self._required_packages + self._optional_packages
        installed_count = sum(1 for p in all_packages if self._package_status.get(p, False))
        self._log(f"检查完成：{installed_count}/{len(all_packages)} 个包已安装")

    def _on_refresh(self):
        if clear_package_cache:
            try:
                clear_package_cache()
            except Exception:
                pass
        self._start_check()

    def _log(self, message: str):
        self._log_text.append(message)
        self._log_text.verticalScrollBar().setValue(self._log_text.verticalScrollBar().maximum())

    def _get_selected_packages(self) -> List[str]:
        selected = []
        for table, pkg_list in [(self._required_table, self._required_packages), (self._optional_table, self._optional_packages)]:
            for row in range(min(table.rowCount(), len(pkg_list))):
                w = table.cellWidget(row, 0)
                if isinstance(w, QCheckBox) and w.isChecked():
                    selected.append(pkg_list[row])
        return selected

    def _on_install_selected(self):
        selected = self._get_selected_packages()
        if not selected:
            QMessageBox.warning(self, "提示", "请先选择要安装的依赖包")
            return
        self._run_install(selected, upgrade=False)

    def _on_install_all(self):
        all_packages = self._required_packages + self._optional_packages
        missing = [p for p in all_packages if not self._package_status.get(p, False)]
        if not missing:
            QMessageBox.information(self, "提示", "所有依赖包已安装")
            return
        if QMessageBox.question(
            self, "确认安装",
            f"将安装 {len(missing)} 个依赖包，这可能需要几分钟时间。\n\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        self._run_install(missing, upgrade=False)

    def _on_upgrade_all(self):
        all_packages = self._required_packages + self._optional_packages
        installed = [p for p in all_packages if self._package_status.get(p, False)]
        if not installed:
            QMessageBox.information(self, "提示", "没有已安装的包需要升级")
            return
        if QMessageBox.question(
            self, "确认升级",
            f"将升级 {len(installed)} 个依赖包到最新版本。\n\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        self._run_install(installed, upgrade=True)

    def _run_install(self, packages: List[str], upgrade: bool = False):
        if self._installing:
            QMessageBox.warning(self, "提示", "正在安装/升级中，请稍候...")
            return
        self._installing = True
        self._refresh_btn.setEnabled(False)
        self._install_selected_btn.setEnabled(False)
        self._install_all_btn.setEnabled(False)
        self._upgrade_all_btn.setEnabled(False)
        self._log("=" * 60)
        self._log(f"开始{'升级' if upgrade else '安装'} {len(packages)} 个包...")
        self._log("=" * 60)

        self._install_worker = InstallWorker(packages, upgrade=upgrade)
        self._install_worker.log_message.connect(self._log)
        self._install_worker.package_done.connect(self._on_package_done)
        self._install_worker.finished_install.connect(self._on_install_finished)
        self._install_worker.start()

    def _on_package_done(self, package: str, success: bool):
        if success and invalidate_package_cache:
            try:
                invalidate_package_cache(package)
            except Exception:
                pass
        self._package_status[package] = success
        table, row = self._table_row_for_package(package)
        if table is not None and row is not None:
            status = "[OK] 已安装" if success else "[缺失] 未安装"
            table.setItem(row, 3, QTableWidgetItem(status))

    def _on_install_finished(self):
        self._installing = False
        self._refresh_btn.setEnabled(True)
        self._install_selected_btn.setEnabled(True)
        self._install_all_btn.setEnabled(True)
        self._upgrade_all_btn.setEnabled(True)
        self._log("=" * 60)
        self._log("操作结束。")
        if clear_package_cache:
            try:
                clear_package_cache()
            except Exception:
                pass
        self._start_check()

    def _on_close(self):
        if self._installing:
            if QMessageBox.question(
                self, "确认关闭",
                "正在安装/升级依赖包，关闭窗口将中断操作。\n\n是否确认关闭？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            ) != QMessageBox.StandardButton.Yes:
                return
        self.accept()
