# -*- coding: utf-8 -*-
"""公司产品类别配置对话框：维护类别、中英文名称、编号前缀、识别码、型号位数。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.company_product_category import (
    VALID_WIDTHS,
    CompanyProductCategoryDatabase,
    _normalize_row,
    config_key,
)


class ProductCategoryConfigDialog(QDialog):
    """维护某家公司的产品类别配置。"""

    COLUMNS = [
        "产品类别",
        "中文名称",
        "英文名称",
        "产品编号",
        "识别码",
        "型号位数",
        "起始序号",
        "排序",
        "备注",
    ]

    def __init__(self, company: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._company = (company or "").strip()
        self._db = CompanyProductCategoryDatabase()
        self.setWindowTitle(f"产品类别设置 - {self._company}")
        self.setMinimumSize(1000, 520)
        self.resize(1180, 620)
        self._build_ui()
        self._refresh_table()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel(f"公司：{self._company}")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        hint = QLabel(
            "产品编号为型号前缀（如 MAK，可含大小写、数字、-、_、中文，最多 16 字符，不能含空格和 /）；"
            "识别码为型号首位数字；型号位数支持 3/4/5 位。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7280; font-size: 9pt;")
        layout.addWidget(hint)

        toolbar = QHBoxLayout()
        add_btn = QPushButton("添加行")
        add_btn.setStyleSheet(
            "background: #2563eb; color: white; border: none; padding: 8px 16px;"
        )
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_row)
        toolbar.addWidget(add_btn)

        import_btn = QPushButton("从现有产品档案导入")
        import_btn.setStyleSheet(
            "background: #0891b2; color: white; border: none; padding: 8px 16px;"
        )
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self._on_import_from_archive)
        toolbar.addWidget(import_btn)

        save_btn = QPushButton("保存所有更改")
        save_btn.setStyleSheet(
            "background: #f59e0b; color: white; border: none; padding: 8px 16px;"
        )
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_all)
        toolbar.addWidget(save_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)

        self._table = QTableWidget()
        self._table.setColumnCount(len(self.COLUMNS) + 1)
        self._table.setHorizontalHeaderLabels(self.COLUMNS + ["操作"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setAlternatingRowColors(True)
        layout.addWidget(self._table)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet(
            "background: #6b7280; color: white; border: none; padding: 10px 28px;"
        )
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _make_width_combo(self, width: int) -> QComboBox:
        combo = QComboBox()
        for w in VALID_WIDTHS:
            combo.addItem(f"{w} 位", w)
        idx = combo.findData(width)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        return combo

    def _delete_button(self, row: int) -> QPushButton:
        btn = QPushButton("删除")
        btn.setStyleSheet(
            "background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;"
        )
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._on_delete_row_clicked)
        return btn

    def _refresh_table(self) -> None:
        rows = self._db.get_for_company(self._company)
        self._table.setRowCount(len(rows))
        for row_idx, rec in enumerate(rows):
            for col_idx, col in enumerate(self.COLUMNS):
                if col == "型号位数":
                    combo = self._make_width_combo(int(rec.get("型号位数") or 3))
                    self._table.setCellWidget(row_idx, col_idx, combo)
                else:
                    self._table.setItem(
                        row_idx, col_idx, QTableWidgetItem(str(rec.get(col) or ""))
                    )
            self._table.setCellWidget(
                row_idx, len(self.COLUMNS), self._delete_button(row_idx)
            )
        self._table.resizeRowsToContents()

    def _on_add_row(self) -> None:
        row_idx = self._table.rowCount()
        self._table.insertRow(row_idx)
        for col_idx, col in enumerate(self.COLUMNS):
            if col == "型号位数":
                self._table.setCellWidget(row_idx, col_idx, self._make_width_combo(3))
            else:
                default = "1" if col == "起始序号" else ("1" if col == "排序" else "")
                self._table.setItem(row_idx, col_idx, QTableWidgetItem(default))
        self._table.setCellWidget(
            row_idx, len(self.COLUMNS), self._delete_button(row_idx)
        )
        self._table.resizeRowsToContents()

    def _on_delete_row_clicked(self) -> None:
        sender = self.sender()
        if not sender:
            return
        for row in range(self._table.rowCount()):
            if self._table.cellWidget(row, len(self.COLUMNS)) is sender:
                self._table.removeRow(row)
                break

    def _collect_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for r in range(self._table.rowCount()):
            rec: Dict[str, Any] = {"公司名称": self._company}
            for col_idx, col in enumerate(self.COLUMNS):
                if col == "型号位数":
                    combo = self._table.cellWidget(r, col_idx)
                    value = combo.currentData() if isinstance(combo, QComboBox) else 3
                    rec[col] = value
                else:
                    item = self._table.item(r, col_idx)
                    rec[col] = (item.text() or "").strip() if item else ""
            rows.append(_normalize_row(rec))
        return rows

    def _on_save_all(self) -> None:
        rows = [r for r in self._collect_rows() if (r.get("产品类别") or "").strip()]
        ok, errors = self._db.replace_company_rows(self._company, rows)
        if not ok:
            QMessageBox.warning(
                self, "校验未通过", "请修正以下问题：\n\n" + "\n".join(errors[:20])
            )
            return
        try:
            self._refresh_table()
            QMessageBox.information(self, "成功", f"已保存 {len(rows)} 条产品类别配置。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _on_import_from_archive(self) -> None:
        try:
            from src.product_archive import ProductArchive

            archive = ProductArchive()
            seeded, report = self._db.seed_from_archive(archive, self._company)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取产品档案失败：{e}")
            return
        if not seeded:
            QMessageBox.information(self, "提示", "该公司的产品档案中没有可导入的编号。")
            return
        current = self._collect_rows()
        current_keys = {config_key(r) for r in current if r.get("产品类别")}
        merged = list(current)
        added = 0
        for row in seeded:
            if config_key(row) in current_keys:
                continue
            merged.append(row)
            current_keys.add(config_key(row))
            added += 1
        self._table.setRowCount(0)
        self._table.setRowCount(len(merged))
        for row_idx, rec in enumerate(merged):
            for col_idx, col in enumerate(self.COLUMNS):
                if col == "型号位数":
                    self._table.setCellWidget(
                        row_idx, col_idx, self._make_width_combo(int(rec.get("型号位数") or 3))
                    )
                else:
                    self._table.setItem(
                        row_idx, col_idx, QTableWidgetItem(str(rec.get(col) or ""))
                    )
            self._table.setCellWidget(
                row_idx, len(self.COLUMNS), self._delete_button(row_idx)
            )
        self._table.resizeRowsToContents()
        msg = f"已从产品档案补充 {added} 条配置，请核对后点击「保存所有更改」。"
        if report:
            msg += "\n\n需要注意：\n" + "\n".join(report[:10])
        QMessageBox.information(self, "导入完成", msg)


def show_product_category_config(
    company: str, parent: Optional[QWidget] = None
) -> None:
    if not (company or "").strip():
        QMessageBox.warning(parent, "提示", "请先选择公司。")
        return
    dlg = ProductCategoryConfigDialog(company, parent)
    dlg.exec()
