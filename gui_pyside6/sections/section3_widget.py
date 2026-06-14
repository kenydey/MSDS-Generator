# -*- coding: utf-8 -*-
"""第3部分（组成/成分信息）Widget：物质/混合物 + 危险组分行表（中文名、英文名、CAS、浓度）"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QFrame,
    QScrollArea,
)
from PySide6.QtCore import Qt

from .section_widget import get_default_fields


class Section3Widget(QFrame):
    """第3部分：化学品类型 + 危险组分行表（中文名称、英文名称、CAS号、浓度）"""

    def __init__(self, section_num: int, title: str, product_name: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.section_num = section_num
        self.title = title
        self.product_name = product_name
        self._rows: List[Dict[str, Any]] = []  # 每项: {chinese, english, cas, concentration, row}
        self.setObjectName("section_3")
        self._build_ui()

    def _build_ui(self):
        self.setStyleSheet("Section3Widget { background: white; border: 1px solid #e5e7eb; border-radius: 4px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)

        main_title = QLabel("安全技术说明书")
        main_title.setStyleSheet("font-weight: bold; font-size: 14pt; color: #333;")
        layout.addWidget(main_title)

        self._product_label = QLabel(self.product_name or "产品名称")
        self._product_label.setStyleSheet("font-size: 11pt; color: #333;")
        self._product_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._product_label)

        self._section_title = QLabel(self.title)
        self._section_title.setStyleSheet("font-weight: bold; font-size: 9pt; color: #333; margin-top: 10px;")
        layout.addWidget(self._section_title)

        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("化学品类型："))
        self._type_combo = QComboBox()
        self._type_combo.addItems(["物质", "混合物"])
        self._type_combo.setCurrentIndex(0)
        type_row.addWidget(self._type_combo)
        layout.addLayout(type_row)

        # 表头
        header = QFrame()
        header.setStyleSheet("background: #e5e7eb; font-weight: bold; font-size: 9pt;")
        header_layout = QHBoxLayout(header)
        for col in ["组分", "CAS No.", "浓度或浓度范围(质量分数,%)", ""]:
            lab = QLabel(col)
            lab.setStyleSheet("padding: 6px;")
            header_layout.addWidget(lab, 1 if col else 0)
        layout.addWidget(header)

        # 成分行可滚动区域
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea { border: none; background: white; }")
        self._rows_container = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_container)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self._rows_container)
        layout.addWidget(scroll, 1)

        add_btn = QPushButton("添加行")
        add_btn.setStyleSheet("background: #5D5CDE; color: white; border: none; padding: 8px 20px; font-size: 9pt;")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_row)
        layout.addWidget(add_btn)

        # 默认 3 行空行（与 Tkinter 一致）
        for _ in range(3):
            self.add_danger_row("", "", "", "")

    def set_product_name(self, name: str):
        self._product_label.setText(name or "产品名称")

    def set_theme_color(self, color_hex: str) -> None:
        """由主窗口颜色管理调用，更新部分标题颜色"""
        if hasattr(self, "_section_title") and self._section_title:
            self._section_title.setStyleSheet(
                "font-weight: bold; font-size: 9pt; color: %s; margin-top: 10px;" % (color_hex or "#333")
            )

    def _on_add_row(self):
        self.add_danger_row("", "", "", "")

    def add_danger_row(self, chinese: str = "", english: str = "", cas: str = "", concentration: str = ""):
        """添加危险组分行（中文名称、英文名称、CAS号、浓度）。供主窗口一键导入等调用。"""
        row = QFrame()
        row.setStyleSheet("background: white; border-bottom: 1px solid #e5e7eb;")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(4, 4, 4, 4)

        chinese_edit = QLineEdit()
        chinese_edit.setPlaceholderText("中文名称")
        chinese_edit.setText(chinese or "")
        chinese_edit.setStyleSheet("font-size: 9pt; padding: 4px;")
        row_layout.addWidget(chinese_edit, 1)

        english_edit = QLineEdit()
        english_edit.setPlaceholderText("英文名称")
        english_edit.setText(english or "")
        english_edit.setStyleSheet("font-size: 9pt; padding: 4px;")
        row_layout.addWidget(english_edit, 1)

        cas_edit = QLineEdit()
        cas_edit.setPlaceholderText("CAS号")
        cas_edit.setText(cas or "")
        cas_edit.setStyleSheet("font-size: 9pt; padding: 4px;")
        row_layout.addWidget(cas_edit, 1)

        concentration_edit = QLineEdit()
        concentration_edit.setPlaceholderText("浓度")
        concentration_edit.setText(concentration or "")
        concentration_edit.setStyleSheet("font-size: 9pt; padding: 4px;")
        row_layout.addWidget(concentration_edit, 1)

        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)

        def on_remove():
            for i, r in enumerate(self._rows):
                if r["row"] == row:
                    self._rows.pop(i)
                    break
            self._rows_layout.removeWidget(row)
            row.deleteLater()

        del_btn.clicked.connect(on_remove)
        row_layout.addWidget(del_btn, 0)

        self._rows_layout.addWidget(row)
        row_data = {
            "chinese": chinese_edit,
            "english": english_edit,
            "cas": cas_edit,
            "concentration": concentration_edit,
            "row": row,
        }
        self._rows.append(row_data)

    def get_rows(self) -> List[Dict[str, Any]]:
        """返回所有行数据（与 Tkinter section3_rows 一致：chinese/english/cas/concentration 为 QLineEdit）。"""
        return list(self._rows)

    def is_empty_row(self, row_data: Dict[str, Any]) -> bool:
        """判断一行是否为空（四个输入均为空）。"""
        c = (row_data.get("chinese") or row_data.get("english") or row_data.get("cas") or row_data.get("concentration"))
        if c is None:
            return True
        if hasattr(c, "text"):
            return not (
                (row_data.get("chinese") and row_data["chinese"].text().strip())
                or (row_data.get("english") and row_data["english"].text().strip())
                or (row_data.get("cas") and row_data["cas"].text().strip())
                or (row_data.get("concentration") and row_data["concentration"].text().strip())
            )
        return True

    def _remove_row(self, row: QFrame):
        for i, r in enumerate(self._rows):
            if r["row"] == row:
                self._rows.pop(i)
                break
        self._rows_layout.removeWidget(row)
        row.deleteLater()

    def collect_section_data(self) -> List[Dict[str, str]]:
        out = []
        type_val = self._type_combo.currentText()
        if type_val:
            out.append({"label": "物质/混合物", "value": type_val})
        for r in self._rows:
            ch = r["chinese"].text().strip()
            en = r["english"].text().strip()
            cas = r["cas"].text().strip()
            conc = r["concentration"].text().strip()
            if ch or en or cas or conc:
                out.append({
                    "label": "成分行",
                    "value": "\t".join([ch, en, cas, conc]),
                })
        return out

    def load_section_data(self, section_data: List[Dict[str, str]]):
        while self._rows:
            r = self._rows.pop(0)
            self._rows_layout.removeWidget(r["row"])
            r["row"].deleteLater()
        type_val = "混合物"
        for item in section_data:
            label = item.get("label", "")
            value = item.get("value", "")
            if label == "物质/混合物":
                type_val = (value or "").strip() or "混合物"
            elif label == "成分行":
                parts = (value or "").split("\t")
                self.add_danger_row(
                    parts[0] if len(parts) > 0 else "",
                    parts[1] if len(parts) > 1 else "",
                    parts[2] if len(parts) > 2 else "",
                    parts[3] if len(parts) > 3 else "",
                )
        idx = self._type_combo.findText(type_val)
        if idx >= 0:
            self._type_combo.setCurrentIndex(idx)
        if not self._rows:
            for _ in range(3):
                self.add_danger_row("", "", "", "")
