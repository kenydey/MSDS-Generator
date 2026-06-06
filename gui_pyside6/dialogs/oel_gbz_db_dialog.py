# -*- coding: utf-8 -*-
"""职业接触限值 GBZ2.1-2019 数据库弹窗：Excel 导入、添加行、保存、清除"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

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
)
from PySide6.QtCore import Qt


class OelGbzDbDialog(QDialog):
    """职业接触限值 - GBZ2.1-2019：从Excel导入、添加行、保存所有更改、一键清除"""

    COLUMNS = ["中文名称", "英文名称", "CAS No.", "MAC mg/m³", "PC-TWA mg/m³", "PC-STEL mg/m³", "临界不良健康效应", "备注"]
    KEY_MAP = {
        "中文名称": "name_cn", "英文名称": "name_en", "CAS No.": "cas_number",
        "MAC mg/m³": "mac_mg_m3", "PC-TWA mg/m³": "pc_twa_mg_m3", "PC-STEL mg/m³": "pc_stel_mg_m3",
        "临界不良健康效应": "critical_effect", "备注": "remark",
    }

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._db = None
        try:
            from src.oel_gbz_database import OelGbzDatabase
            self._db = OelGbzDatabase()
        except ImportError:
            pass
        self.setWindowTitle("职业接触限值 - GBZ2.1-2019数据库管理窗口")
        self.setMinimumSize(1100, 450)
        self.resize(1200, 500)
        self._build_ui()
        if self._db:
            self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        title = QLabel("职业接触限值 - GBZ2.1-2019数据库管理窗口")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #333;")
        layout.addWidget(title)
        if self._db is None:
            layout.addWidget(QLabel("职业接触限值 GBZ2.1-2019 数据库模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return
        toolbar = QHBoxLayout()
        for text, style, slot in [
            ("从Excel导入", "#10b981", self._on_import_excel),
            ("添加行", "#2563eb", self._on_add_row),
            ("保存所有更改", "#f59e0b", self._on_save_all),
            ("一键清除数据", "#dc2626", self._on_clear_all),
        ]:
            btn = QPushButton(text)
            btn.setStyleSheet(f"background: {style}; color: white; border: none; padding: 8px 16px;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(slot)
            toolbar.addWidget(btn)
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
        records = self._db.get_all()
        self._table.setRowCount(len(records))
        for row_idx, rec in enumerate(records):
            for col_idx, col in enumerate(self.COLUMNS):
                key = self.KEY_MAP.get(col, col)
                val = rec.get(key, "") or ""
                self._table.setItem(row_idx, col_idx, QTableWidgetItem(str(val)))
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
        self._table.resizeRowsToContents()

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
            self._db.clear_all()
            for row in rows:
                self._db.add_record(
                    name_cn=row.get("name_cn", ""),
                    name_en=row.get("name_en", ""),
                    cas_number=row.get("cas_number", ""),
                    mac_mg_m3=row.get("mac_mg_m3", ""),
                    pc_twa_mg_m3=row.get("pc_twa_mg_m3", ""),
                    pc_stel_mg_m3=row.get("pc_stel_mg_m3", ""),
                    critical_effect=row.get("critical_effect", ""),
                    remark=row.get("remark", ""),
                )
            QMessageBox.information(self, "成功", f"已保存 {len(rows)} 条 GBZ2.1-2019 记录")
            self._refresh_table()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败: {e}")

    def _on_clear_all(self):
        if not self._db:
            return
        if self._table.rowCount() == 0:
            QMessageBox.information(self, "提示", "表格中已无数据")
            return
        reply = QMessageBox.question(
            self, "确认", "确定一键清除所有 GBZ2.1-2019 数据？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._db.clear_all()
        self._refresh_table()
        QMessageBox.information(self, "成功", "已清除所有 GBZ2.1-2019 数据")

    def _on_import_excel(self):
        if not self._db:
            return
        path, _ = QFileDialog.getOpenFileName(self, "选择Excel文件", "", "Excel (*.xlsx *.xls);;All (*.*)")
        if not path:
            return
        path = Path(path)
        try:
            import pandas as pd
            df = pd.read_excel(path)
            m = {
                "name_cn": ["中文名称", "name_cn"],
                "name_en": ["英文名称", "name_en"],
                "cas_number": ["CAS No.", "cas_number", "CAS"],
                "mac_mg_m3": ["MAC mg/m³", "mac_mg_m3"],
                "pc_twa_mg_m3": ["PC-TWA mg/m³", "pc_twa_mg_m3"],
                "pc_stel_mg_m3": ["PC-STEL mg/m³", "pc_stel_mg_m3"],
                "critical_effect": ["临界不良健康效应", "critical_effect"],
                "remark": ["备注", "remark"],
            }
            found = {}
            for key, names in m.items():
                for n in names:
                    if str(n) in df.columns:
                        found[key] = n
                        break
            imported = 0
            for _, row in df.iterrows():
                def _v(k):
                    return (str(row[found[k]]).strip() if found.get(k) and pd.notna(row.get(found[k], "")) else "") or ""
                cn, en, cas = _v("name_cn"), _v("name_en"), _v("cas_number")
                mac, twa, stel = _v("mac_mg_m3"), _v("pc_twa_mg_m3"), _v("pc_stel_mg_m3")
                eff, rmk = _v("critical_effect"), _v("remark")
                if cn or en or cas or mac or twa or stel or eff or rmk:
                    row_idx = self._table.rowCount()
                    self._table.insertRow(row_idx)
                    vals = [cn, en, cas, mac, twa, stel, eff, rmk]
                    for col_idx in range(len(self.COLUMNS)):
                        self._table.setItem(row_idx, col_idx, QTableWidgetItem(vals[col_idx]))
                    del_btn = QPushButton("删除")
                    del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
                    del_btn.setCursor(Qt.PointingHandCursor)
                    del_btn.clicked.connect(self._on_delete_row_clicked)
                    self._table.setCellWidget(row_idx, len(self.COLUMNS), del_btn)
                    imported += 1
            self._table.resizeRowsToContents()
            if imported > 0:
                QMessageBox.information(self, "成功", f"已导入 {imported} 条，请检查后点击「保存所有更改」写入数据库")
            else:
                QMessageBox.warning(self, "警告", "未匹配到有效数据，请检查 Excel 列名")
        except ImportError:
            QMessageBox.critical(self, "错误", "需要安装 pandas 和 openpyxl")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导入失败: {e}")
