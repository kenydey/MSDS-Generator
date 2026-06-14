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
    QDialogButtonBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor

# 历史兼容：与 ghs_layout.TEXT_CONTENT_ROLES 一致，所有文本项均可编辑显示内容
EDITABLE_CONTENT_ROLES = {
    "product_name", "ingredient_info", "signal_word", "shelf_life", "h_statement", "p_statement",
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
        content_left_mm: Optional[float] = None,
        content_width_mm: Optional[float] = None,
    ):
        super().__init__(parent)
        self._role = role or ""
        self._label_width_mm = label_width_mm
        self._content_left_mm = float(content_left_mm if content_left_mm is not None else 0.0)
        self._content_width_mm = float(content_width_mm if content_width_mm is not None else label_width_mm)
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
        """根据位置选项计算 x 坐标（相对边框内区域）。"""
        left_px = self._content_left_mm * self._mm_to_px
        inner_w_px = self._content_width_mm * self._mm_to_px
        margin_px = 5.0 * self._mm_to_px
        pos_text = self.get_position()
        if "居左" in pos_text:
            return left_px + margin_px
        if "居右" in pos_text:
            return left_px + inner_w_px - margin_px - text_width_px
        return left_px + (inner_w_px - text_width_px) / 2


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


BORDER_LINE_STYLE_LABELS = {"solid": "实线", "dashed": "虚线"}
BORDER_VISIBILITY_LABELS = {True: "显示边框", False: "隐藏边框"}


class BorderSettingsDialog(QDialog):
    """标签边框设置：区域尺寸、颜色、线宽、线型、显示/隐藏。"""

    def __init__(
        self,
        current_color: QColor,
        current_line_width_mm: float,
        current_line_style: str = "solid",
        current_visible: bool = True,
        canvas_width_mm: float = 100.0,
        canvas_height_mm: float = 150.0,
        content_width_mm: float = 100.0,
        content_height_mm: float = 150.0,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("边框设置")
        self._color = QColor(current_color)
        self._canvas_w = max(10.0, float(canvas_width_mm))
        self._canvas_h = max(10.0, float(canvas_height_mm))

        layout = QVBoxLayout(self)
        form = QFormLayout()

        hint = QLabel("边框区域小于画布时在画布内居中，四周留白。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b; font-size: 9pt;")
        layout.addWidget(hint)

        self._area_w_spin = QDoubleSpinBox()
        self._area_w_spin.setRange(20.0, self._canvas_w)
        self._area_w_spin.setDecimals(1)
        self._area_w_spin.setSingleStep(1.0)
        self._area_w_spin.setValue(min(float(content_width_mm), self._canvas_w))
        form.addRow("边框区域宽度 (mm)：", self._area_w_spin)

        self._area_h_spin = QDoubleSpinBox()
        self._area_h_spin.setRange(20.0, self._canvas_h)
        self._area_h_spin.setDecimals(1)
        self._area_h_spin.setSingleStep(1.0)
        self._area_h_spin.setValue(min(float(content_height_mm), self._canvas_h))
        form.addRow("边框区域高度 (mm)：", self._area_h_spin)

        color_row = QHBoxLayout()
        self._color_preview = QLabel()
        self._color_preview.setFixedSize(48, 24)
        self._update_color_preview()
        color_btn = QPushButton("选择颜色…")
        color_btn.clicked.connect(self._pick_color)
        color_row.addWidget(self._color_preview)
        color_row.addWidget(color_btn, 1)
        form.addRow("边框颜色：", color_row)

        self._width_spin = QDoubleSpinBox()
        self._width_spin.setRange(0.25, 5.0)
        self._width_spin.setDecimals(2)
        self._width_spin.setSingleStep(0.25)
        self._width_spin.setValue(float(current_line_width_mm))
        self._width_spin.setMinimumWidth(120)
        form.addRow("线宽 (mm)：", self._width_spin)

        self._line_style_combo = QComboBox()
        for key, label in BORDER_LINE_STYLE_LABELS.items():
            self._line_style_combo.addItem(label, key)
        style_idx = self._line_style_combo.findData(current_line_style or "solid")
        self._line_style_combo.setCurrentIndex(max(0, style_idx))
        form.addRow("线型：", self._line_style_combo)

        self._visibility_combo = QComboBox()
        for visible, label in BORDER_VISIBILITY_LABELS.items():
            self._visibility_combo.addItem(label, visible)
        vis_idx = self._visibility_combo.findData(bool(current_visible))
        self._visibility_combo.setCurrentIndex(max(0, vis_idx))
        form.addRow("边框：", self._visibility_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_color_preview(self) -> None:
        self._color_preview.setStyleSheet(
            f"background-color: {self._color.name()}; border: 1px solid #888;"
        )

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(self._color, self, "选择边框颜色")
        if color.isValid():
            self._color = color
            self._update_color_preview()

    def get_values(self) -> tuple[QColor, float, str, bool, float, float]:
        return (
            self._color,
            float(self._width_spin.value()),
            str(self._line_style_combo.currentData() or "solid"),
            bool(self._visibility_combo.currentData()),
            float(self._area_w_spin.value()),
            float(self._area_h_spin.value()),
        )


def show_border_settings(
    current_color: QColor,
    current_line_width_mm: float,
    current_line_style: str = "solid",
    current_visible: bool = True,
    canvas_width_mm: float = 100.0,
    canvas_height_mm: float = 150.0,
    content_width_mm: float = 100.0,
    content_height_mm: float = 150.0,
    parent: Optional[QWidget] = None,
) -> tuple[
    Optional[QColor],
    Optional[float],
    Optional[str],
    Optional[bool],
    Optional[float],
    Optional[float],
]:
    """弹出边框设置对话框；取消时各字段返回 None。"""
    dlg = BorderSettingsDialog(
        current_color,
        current_line_width_mm,
        current_line_style,
        current_visible,
        canvas_width_mm,
        canvas_height_mm,
        content_width_mm,
        content_height_mm,
        parent,
    )
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None, None, None, None, None, None
    return dlg.get_values()
