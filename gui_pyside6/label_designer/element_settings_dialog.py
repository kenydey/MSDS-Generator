# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 元素设置对话框
文字：字体、字号、位置（居中/居左5mm/居右5mm）、显示内容（部分角色）
边框：颜色、粗细
"""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QComboBox,
    QLineEdit,
    QTextEdit,
    QPushButton,
    QColorDialog,
    QInputDialog,
    QDoubleSpinBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor

# 历史兼容：与 ghs_layout.TEXT_CONTENT_ROLES 一致，所有文本项均可编辑显示内容
EDITABLE_CONTENT_ROLES = {
    "product_name", "ingredient_info", "signal_word", "h_statement", "p_statement",
    "storage", "disposal", "net_weight", "gross_weight", "production_date", "production_batch",
    "supplier_info", "free_text",
}

FONT_FAMILIES = ["宋体", "黑体", "微软雅黑", "Arial", "Times New Roman"]
# 下拉预设（至 36pt）；组合框可编辑，可输入任意正数字号
FONT_SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 36]
TEXT_POSITIONS = ["居中", "居左(靠左边框5mm)", "居右(靠右边框5mm)"]


def parse_font_point_size(text: str, default: float = 10.0) -> float:
    """解析字号文本，支持整数或小数；无效时返回 default。"""
    try:
        v = float(str(text or "").strip())
        if v > 0:
            return v
    except (TypeError, ValueError):
        pass
    return default


class TextElementSettingsDialog(QDialog):
    """文本框元素设置：字体、字号、位置、显示内容（可选）"""

    def __init__(
        self,
        current_font: QFont,
        current_text: str,
        role: str,
        label_width_mm: float,
        mm_to_px: float,
        current_pos: tuple,
        parent: Optional[QWidget] = None,
        show_role_label: bool = True,
    ):
        super().__init__(parent)
        self._role = role or ""
        self._label_width_mm = label_width_mm
        self._mm_to_px = mm_to_px
        self._current_pos = current_pos
        self.setWindowTitle("文本框设置")

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self._font_combo = QComboBox()
        self._font_combo.addItems(FONT_FAMILIES)
        fam = current_font.family()
        idx = self._font_combo.findText(fam)
        if idx >= 0:
            self._font_combo.setCurrentIndex(idx)
        else:
            self._font_combo.setEditable(True)
            self._font_combo.setCurrentText(fam)
        form.addRow("字体：", self._font_combo)

        self._size_combo = QComboBox()
        self._size_combo.setEditable(True)
        self._size_combo.addItems([str(s) for s in FONT_SIZES])
        pts = current_font.pointSize()
        if pts and pts > 0:
            self._size_combo.setCurrentText(str(pts))
        else:
            self._size_combo.setCurrentText("10")
        form.addRow("字号(pt)：", self._size_combo)

        self._pos_combo = QComboBox()
        self._pos_combo.addItems(TEXT_POSITIONS)
        form.addRow("位置：", self._pos_combo)

        self._role_label_row: Optional[tuple] = None
        from .ghs_layout import ROLE_LABELS

        has_role_label = bool(role) and role != "free_text" and role in ROLE_LABELS
        if has_role_label:
            self._role_label_combo = QComboBox()
            self._role_label_combo.addItems(["显示", "不显示"])
            self._role_label_combo.setCurrentIndex(0 if show_role_label else 1)
            form.addRow("项名称：", self._role_label_combo)
            self._role_label_row = (self._role_label_combo,)

        self._content_edit = QTextEdit()
        self._content_edit.setPlainText(current_text or "")
        self._content_edit.setMinimumHeight(60)
        self._content_edit.setMaximumHeight(160)
        form.addRow("显示内容：", self._content_edit)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def get_font(self) -> QFont:
        fam = self._font_combo.currentText() or "微软雅黑"
        pts = parse_font_point_size(self._size_combo.currentText(), 10.0)
        f = QFont(fam)
        f.setPointSizeF(pts)
        return f

    def get_display_text(self) -> str:
        if self._content_edit:
            return self._content_edit.toPlainText().strip()
        return ""

    def get_position(self) -> str:
        return self._pos_combo.currentText() or TEXT_POSITIONS[0]

    def get_show_role_label(self) -> bool:
        if not getattr(self, "_role_label_row", None):
            return True
        return self._role_label_combo.currentIndex() == 0

    def compute_pos_x(self, text_width_px: float) -> float:
        """根据位置选项计算 x 坐标（scene 像素）"""
        w_px = self._label_width_mm * self._mm_to_px
        margin_px = 5.0 * self._mm_to_px
        pos_text = self.get_position()
        if "居左" in pos_text:
            return margin_px
        if "居右" in pos_text:
            return w_px - margin_px - text_width_px
        # 居中
        return (w_px - text_width_px) / 2


class DividerSettingsDialog(QDialog):
    """分割线设置：粗细、长度、方向"""

    def __init__(
        self,
        thickness_mm: float = 0.5,
        length_mm: float = 30.0,
        is_horizontal: bool = True,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("分割线设置")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._thickness_spin = QDoubleSpinBox()
        self._thickness_spin.setRange(0.1, 5)
        self._thickness_spin.setValue(thickness_mm)
        self._thickness_spin.setDecimals(2)
        form.addRow("粗细(mm):", self._thickness_spin)
        self._length_spin = QDoubleSpinBox()
        self._length_spin.setRange(5, 200)
        self._length_spin.setValue(length_mm)
        self._length_spin.setDecimals(1)
        form.addRow("长度(mm):", self._length_spin)
        self._dir_combo = QComboBox()
        self._dir_combo.addItems(["水平", "垂直"])
        self._dir_combo.setCurrentIndex(0 if is_horizontal else 1)
        form.addRow("方向:", self._dir_combo)
        layout.addLayout(form)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def get_values(self) -> tuple:
        return (
            self._thickness_spin.value(),
            self._length_spin.value(),
            self._dir_combo.currentIndex() == 0,
        )


def show_border_settings(
    current_color: QColor,
    current_width_mm: float,
    parent: Optional[QWidget] = None,
) -> tuple[Optional[QColor], Optional[float]]:
    """
    弹出边框设置（颜色选择器 + 粗细输入），返回 (color, width_mm) 或 (None, None) 表示取消。
    简化实现：分两次弹窗。
    """
    color = QColorDialog.getColor(current_color, parent, "选择边框颜色")
    if not color.isValid():
        return None, None
    val, ok = QInputDialog.getDouble(
        parent, "边框粗细", "粗细(mm):", current_width_mm, 0.25, 5, 2
    )
    if not ok:
        return None, None
    return color, val
