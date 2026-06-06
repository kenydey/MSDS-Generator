# -*- coding: utf-8 -*-
"""常见化学品CAS号列表管理弹窗：CAS No.、中文名称、英文名称、MF；Excel/JSON/CSV 导入、添加、保存、清除"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Any, Callable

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
    QFileDialog,
    QHeaderView,
    QProgressBar,
)
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QCloseEvent


class CommonChemicalsLoadWorker(QThread):
    """后台线程：加载 common_chemicals.json，避免主线程假死。"""
    finished = Signal(bool, list, str)  # success, chemicals_list, error_msg

    def __init__(self, db_file: Path):
        super().__init__()
        self._db_file = Path(db_file)

    def run(self):
        try:
            if not self._db_file.exists():
                self.finished.emit(False, [], "文件不存在")
                return
            import json
            with open(self._db_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            chemicals = data.get("chemicals", [])
            self.finished.emit(True, chemicals, "")
        except Exception as e:
            self.finished.emit(False, [], str(e))


class CommonChemicalsImportWorker(QThread):
    """后台线程：执行常见化学品 Excel/JSON/CSV 导入（读文件+解析+写库）"""
    finished = Signal(bool, int, str)  # success, count, error_msg

    def __init__(self, db: Any, path: Path, import_type: str):
        super().__init__()
        self._db = db
        self._path = Path(path)
        self._import_type = import_type.lower()

    def run(self):
        try:
            if self._import_type == "excel":
                n = self._db.import_from_excel(self._path)
            elif self._import_type == "json":
                n = self._db.import_from_json(self._path)
            elif self._import_type == "csv":
                n = self._db.import_from_csv(self._path)
            else:
                self.finished.emit(False, 0, "不支持的导入类型")
                return
            self.finished.emit(True, n, "")
        except Exception as e:
            self.finished.emit(False, 0, str(e))


class CommonChemicalsDbDialog(QDialog):
    COLUMNS = ["CAS No.", "中文名称", "英文名称", "MF"]
    KEY_MAP = {"CAS No.": "cas_number", "中文名称": "chinese_name", "英文名称": "english_name", "MF": "mf"}

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._db = None
        self._progress_dialog: Optional[QDialog] = None
        self._import_worker: Optional[CommonChemicalsImportWorker] = None
        self._load_worker: Optional[CommonChemicalsLoadWorker] = None
        self._toolbar_import_save_buttons: List[QPushButton] = []
        self._batch_cancelled = False
        try:
            from src.common_chemical_database import CommonChemicalDatabase
            self._db = CommonChemicalDatabase(auto_load=False)
        except ImportError:
            pass
        self.setWindowTitle("常见化学品CAS号列表管理")
        self.setMinimumSize(700, 450)
        self.resize(900, 500)
        self._build_ui()
        if self._db:
            self._progress_dialog = self._show_progress_dialog("正在加载常见化学品列表…")
            self._load_worker = CommonChemicalsLoadWorker(self._db.db_file)
            self._load_worker.finished.connect(self._on_load_finished)
            self._load_worker.start()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._batch_cancelled = True
        super().closeEvent(event)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        title = QLabel("常见化学品CAS号列表管理")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)
        if self._db is None:
            layout.addWidget(QLabel("常见化学品数据库模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return
        toolbar = QHBoxLayout()
        for text, style, slot in [
            ("从Excel文件导入", "#10b981", self._on_import_excel),
            ("从JSON文件导入", "#10b981", self._on_import_json),
            ("从CSV文件导入", "#10b981", self._on_import_csv),
            ("添加化学品", "#2563eb", self._on_add_row),
            ("保存所有更改", "#f59e0b", self._on_save_all),
            ("一键清除数据", "#dc2626", self._on_clear_all),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet("background: %s; color: white; border: none; padding: 8px 16px;" % style)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
            if "导入" in text or "保存" in text:
                self._toolbar_import_save_buttons.append(btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        self._table = QTableWidget()
        self._table.setColumnCount(len(self.COLUMNS) + 1)
        self._table.setHorizontalHeaderLabels(self.COLUMNS + ["操作"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setAlternatingRowColors(True)
        layout.addWidget(self._table)
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 28px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _refresh_table(self):
        if not self._db:
            return
        chemicals = self._db.get_all()
        self._table.setRowCount(len(chemicals))
        for row_idx, chem in enumerate(chemicals):
            for col_idx, col in enumerate(self.COLUMNS):
                key = self.KEY_MAP.get(col, col)
                val = chem.get(key, "") or ""
                self._table.setItem(row_idx, col_idx, QTableWidgetItem(str(val)))
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
        self._table.resizeRowsToContents()

    def _refresh_table_batched(
        self,
        chemicals: List[Dict[str, Any]],
        batch_size: int = 80,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        """分批渲染表格，避免大量行时主线程假死。"""
        self._table.setRowCount(0)
        if not chemicals:
            if on_complete:
                on_complete()
            return
        total = len(chemicals)
        op_cols = len(self.COLUMNS)

        def append_batch(start_idx: int) -> None:
            if self._batch_cancelled:
                return
            end_idx = min(start_idx + batch_size, total)
            for row_idx in range(start_idx, end_idx):
                chem = chemicals[row_idx]
                r = self._table.rowCount()
                self._table.insertRow(r)
                for col_idx, col in enumerate(self.COLUMNS):
                    key = self.KEY_MAP.get(col, col)
                    val = chem.get(key, "") or ""
                    self._table.setItem(r, col_idx, QTableWidgetItem(str(val)))
                del_btn = QPushButton("删除")
                del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
                del_btn.setCursor(Qt.PointingHandCursor)
                del_btn.clicked.connect(self._on_delete_row_clicked)
                self._table.setCellWidget(r, op_cols, del_btn)
            if end_idx >= total:
                self._table.resizeRowsToContents()
                if on_complete:
                    on_complete()
            else:
                next_start = end_idx
                QTimer.singleShot(10, lambda ns=next_start: append_batch(ns))

        QTimer.singleShot(0, lambda: append_batch(0))

    def _on_load_finished(self, success: bool, chemicals: List[Dict[str, Any]], error_msg: str) -> None:
        """后台加载完成：写入数据、分批渲染表格、关闭进度。"""
        self._load_worker = None
        if not success:
            if self._progress_dialog:
                self._progress_dialog.close()
                self._progress_dialog = None
            QMessageBox.critical(self, "错误", error_msg or "加载常见化学品列表失败")
            return
        self._db.load_from_list(chemicals)
        if self._progress_dialog and getattr(self._progress_dialog, "_label", None):
            self._progress_dialog._label.setText("正在刷新表格，请稍候…")

        def on_batch_done() -> None:
            if self._progress_dialog:
                self._progress_dialog.close()
                self._progress_dialog = None

        self._refresh_table_batched(chemicals, batch_size=80, on_complete=on_batch_done)

    def _show_progress_dialog(self, message: str = "正在导入数据，请稍候…") -> QDialog:
        """显示进度对话框（模态），返回对话框引用以便后续更新文案或关闭。"""
        dlg = QDialog(self)
        dlg.setWindowTitle("导入")
        dlg.setMinimumWidth(320)
        dlg.setModal(True)
        layout = QVBoxLayout(dlg)
        lbl = QLabel(message)
        lbl.setStyleSheet("color: #92400e; padding: 12px;")
        layout.addWidget(lbl)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setMinimumHeight(8)
        layout.addWidget(bar)
        dlg.show()
        dlg._label = lbl
        return dlg

    def _set_import_buttons_enabled(self, enabled: bool) -> None:
        for btn in self._toolbar_import_save_buttons:
            btn.setEnabled(enabled)

    def _on_delete_row_clicked(self):
        sender = self.sender()
        if not sender:
            return
        for row in range(self._table.rowCount()):
            if self._table.cellWidget(row, len(self.COLUMNS)) is sender:
                self._table.removeRow(row)
                break

    def _on_add_row(self):
        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)
        for col_idx in range(len(self.COLUMNS)):
            self._table.setItem(row_idx, col_idx, QTableWidgetItem(""))
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._on_delete_row_clicked)
        self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
        self._table.resizeRowsToContents()

    def _collect_rows(self) -> List[Dict[str, str]]:
        rows = []
        for r in range(self._table.rowCount()):
            row_dict = {}
            for col_idx, col in enumerate(self.COLUMNS):
                item = self._table.item(r, col_idx)
                key = self.KEY_MAP.get(col, col)
                row_dict[key] = (item.text() or "").strip() if item else ""
            rows.append(row_dict)
        return rows

    def _on_save_all(self):
        if not self._db:
            return
        rows = self._collect_rows()
        try:
            chemicals_list = []
            for i, row in enumerate(rows):
                chemicals_list.append({
                    "index": i + 1,
                    "cas_number": row.get("cas_number", ""),
                    "chinese_name": row.get("chinese_name", ""),
                    "english_name": row.get("english_name", ""),
                    "mf": row.get("mf", ""),
                })
            self._db.save_all(chemicals_list)
            QMessageBox.information(self, "成功", "已保存 %d 条记录" % len(rows))
            self._refresh_table()
        except Exception as e:
            QMessageBox.critical(self, "错误", "保存失败: %s" % e)

    def _on_clear_all(self):
        if not self._db:
            return
        if self._table.rowCount() == 0:
            QMessageBox.information(self, "提示", "表格中已无数据")
            return
        reply = QMessageBox.question(
            self, "确认", "确定要清除所有数据吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._db.clear()
        self._refresh_table()
        QMessageBox.information(self, "成功", "已清除所有数据")

    def _start_import(self, path: str, import_type: str) -> None:
        """显示进度、禁用按钮、启动后台导入。"""
        self._progress_dialog = self._show_progress_dialog("正在导入数据，请稍候…")
        self._set_import_buttons_enabled(False)
        self._import_worker = CommonChemicalsImportWorker(self._db, Path(path), import_type)
        self._import_worker.finished.connect(self._on_import_finished)
        self._import_worker.start()

    def _on_import_finished(self, success: bool, count: int, error_msg: str) -> None:
        self._import_worker = None
        if not success:
            if self._progress_dialog:
                self._progress_dialog.close()
                self._progress_dialog = None
            self._set_import_buttons_enabled(True)
            QMessageBox.critical(self, "错误", error_msg or "导入失败")
            return
        if self._progress_dialog and getattr(self._progress_dialog, "_label", None):
            self._progress_dialog._label.setText("正在刷新表格，请稍候…")

        def on_batch_done() -> None:
            if self._progress_dialog:
                self._progress_dialog.close()
                self._progress_dialog = None
            self._set_import_buttons_enabled(True)
            QMessageBox.information(
                self, "成功",
                "成功导入 %d 条记录。请检查后点击「保存所有更改」保存到数据库。" % count,
            )

        chemicals = self._db.get_all()
        self._refresh_table_batched(chemicals, batch_size=80, on_complete=on_batch_done)

    def _on_import_excel(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择Excel文件", "", "Excel (*.xlsx *.xls);;All (*.*)")
        if not path:
            return
        self._start_import(path, "excel")

    def _on_import_json(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择JSON文件", "", "JSON (*.json);;All (*.*)")
        if not path:
            return
        self._start_import(path, "json")

    def _on_import_csv(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择CSV文件", "", "CSV (*.csv);;All (*.*)")
        if not path:
            return
        self._start_import(path, "csv")
