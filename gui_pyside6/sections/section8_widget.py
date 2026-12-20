# -*- coding: utf-8 -*-
"""第8部分（接触控制/个体防护）Widget：OEL 表格 + 文本字段"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFrame,
)
from PySide6.QtCore import Qt

from ..widgets import AutoResizingTextEdit
from .section_widget import get_default_fields


class Section8Widget(QFrame):
    """第8部分：职业接触限值表格 + 工程控制/呼吸/眼睛等文本"""

    def __init__(self, section_num: int, title: str, product_name: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.section_num = section_num
        self.title = title
        self.product_name = product_name
        self._oel_rows: List[Dict[str, Any]] = []
        self._text_fields: Dict[str, AutoResizingTextEdit] = {}
        self.setObjectName("section_8")
        self._build_ui()

    def _build_ui(self):
        self.setStyleSheet("Section8Widget { background: white; border: 1px solid #e5e7eb; border-radius: 4px; }")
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

        # 职业接触限值
        oel_label = QLabel("职业接触限值")
        oel_label.setStyleSheet("font-weight: bold; font-size: 10pt; margin-top: 8px;")
        layout.addWidget(oel_label)

        # 职业接触限值表头（5 列，与数据行对齐）
        oel_header = QFrame()
        oel_header.setStyleSheet("background: #e5e7eb; font-weight: bold; font-size: 9pt;")
        header_layout = QHBoxLayout(oel_header)
        header_layout.setContentsMargins(4, 4, 4, 4)
        for col in ["组分名称", "CAS-No.", "限值", "类型", "备注"]:
            lab = QLabel(col)
            lab.setStyleSheet("padding: 6px;")
            header_layout.addWidget(lab, 1)
        layout.addWidget(oel_header)

        self._oel_layout = QVBoxLayout()
        layout.addLayout(self._oel_layout)
        self._add_oel_row("", "", "", "", "")

        add_oel_btn = QPushButton("添加 OEL 行")
        add_oel_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 6px 14px; font-size: 9pt;")
        add_oel_btn.setCursor(Qt.PointingHandCursor)
        add_oel_btn.clicked.connect(lambda: self._add_oel_row("", "", "", "", ""))
        layout.addWidget(add_oel_btn)

        # 文本字段：工程控制、呼吸系统防护等（每行：标签 + 文本框 + 删除按钮）
        for key in [
            "工程控制", "生物限值", "监测方法", "呼吸系统防护", "眼睛防护",
            "手防护", "皮肤和身体防护", "特殊条件下的特殊防护措施",
        ]:
            row = QFrame()
            row.setStyleSheet("background: white;")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 4, 0, 4)
            label = QLabel(key + "：")
            label.setStyleSheet("font-weight: bold; font-size: 9pt; color: #374151; min-width: 120px;")
            label.setWordWrap(True)
            row_layout.addWidget(label)
            te = AutoResizingTextEdit()
            te.setPlaceholderText("请输入")
            te.setStyleSheet("font-size: 9pt; padding: 4px;")
            row_layout.addWidget(te, 1)
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(lambda checked=False, k=key: self._text_fields[k].clear())
            row_layout.addWidget(del_btn)
            layout.addWidget(row)
            self._text_fields[key] = te

        self._ensure_section8_data()

    def _clear_oel_rows(self):
        """清空所有 OEL 行。"""
        while self._oel_rows:
            r = self._oel_rows.pop(0)
            self._oel_layout.removeWidget(r["row"])
            r["row"].deleteLater()

    def set_product_name(self, name: str):
        self._product_label.setText(name or "产品名称")

    def set_theme_color(self, color_hex: str) -> None:
        """由主窗口颜色管理调用，更新部分标题颜色"""
        if hasattr(self, "_section_title") and self._section_title:
            self._section_title.setStyleSheet(
                "font-weight: bold; font-size: 9pt; color: %s; margin-top: 10px;" % (color_hex or "#333")
            )

    def _ensure_section8_data(self):
        if not hasattr(self, "section8_data") or self.section8_data is None:
            self.section8_data = {
                "add_oel_row": self._add_oel_row,
                "clear_oel_rows": self._clear_oel_rows,
                **self._text_fields,
            }

    def _add_oel_row(self, comp: str, cas: str, limit: str, typ: str, remark: str):
        row = QFrame()
        row_layout = QHBoxLayout(row)
        for val, placeholder in [(comp, "组分名称"), (cas, "CAS No."), (limit, "限值"), (typ, "类型"), (remark, "备注")]:
            le = QLineEdit()
            le.setPlaceholderText(placeholder)
            le.setText(val)
            row_layout.addWidget(le, 1)
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 8px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self._remove_oel_row(row))
        row_layout.addWidget(del_btn)
        self._oel_layout.insertWidget(self._oel_layout.count() - 1, row)
        self._oel_rows.append({"row": row, "layout": row_layout, "row_layout": row_layout})

    def _remove_oel_row(self, row: QFrame):
        for i, r in enumerate(self._oel_rows):
            if r["row"] == row:
                self._oel_rows.pop(i)
                break
        self._oel_layout.removeWidget(row)
        row.deleteLater()

    def collect_section_data(self) -> List[Dict[str, str]]:
        out = []
        oel_parts = []
        for r in self._oel_rows:
            row_w = r["row"]
            line_edits = row_w.findChildren(QLineEdit)
            if len(line_edits) >= 5:
                oel_parts.append("\t".join([c.text().strip() for c in line_edits[:5]]))
        if oel_parts:
            out.append({"label": "职业接触限值", "value": "\n".join(oel_parts)})
        for key, te in self._text_fields.items():
            v = te.toPlainText().strip()
            if v:
                out.append({"label": key, "value": v})
        return out

    def load_section_data(self, section_data: List[Dict[str, str]]):
        # 清空 OEL 行
        while self._oel_rows:
            r = self._oel_rows.pop(0)
            self._oel_layout.removeWidget(r["row"])
            r["row"].deleteLater()
        for key in self._text_fields:
            self._text_fields[key].clear()
        try:
            from src.oel_notes import clean_oel_remark
        except Exception:
            clean_oel_remark = lambda x, _row=None: x
        for item in section_data:
            label = item.get("label", "")
            value = item.get("value", "")
            if label == "职业接触限值":
                for line in value.splitlines():
                    parts = [p.strip() for p in line.split("\t")] + ["", "", "", "", ""]
                    self._add_oel_row(parts[0], parts[1], parts[2], parts[3], clean_oel_remark(parts[4]))
            elif label in self._text_fields:
                self._text_fields[label].setPlainText(value)
        if not any(item.get("label") == "职业接触限值" for item in section_data):
            self._add_oel_row("", "", "", "", "")
