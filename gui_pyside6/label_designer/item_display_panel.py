# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 项显示区域
点击 ToolBox 项时显示对应内容
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QFrame,
    QStackedWidget,
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QPixmap, QImage, QPainter

from .ghs_layout import (
    ROLE_LABELS,
    _get_section_value,
    _get_ingredients_from_section3,
    _parse_ghs_pictograms,
    _parse_h_codes,
    _parse_p_codes,
    _limit_h_p_codes,
    _format_ingredient_summary,
    get_display_value_for_role,
)
from .hp_text_resolver import resolve_h_code, resolve_p_code


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _pixmap_from_pictogram_path(path: Path) -> Optional[QPixmap]:
    """从象形图路径（.svg 或 .png）加载为 QPixmap。"""
    path = Path(path)
    if not path.exists():
        return None
    if path.suffix.lower() == ".svg":
        try:
            from PySide6.QtSvg import QSvgRenderer
            r = QSvgRenderer(str(path))
            if not r.isValid():
                return None
            size = r.defaultSize()
            if not size.isValid():
                size = QSize(200, 200)
            img = QImage(size.width(), size.height(), QImage.Format.Format_ARGB32)
            img.fill(0)
            painter = QPainter(img)
            r.render(painter)
            painter.end()
            return QPixmap.fromImage(img)
        except Exception:
            return None
    return QPixmap(str(path))


MANUAL_INPUT_ROLES = {"net_weight", "gross_weight", "production_date", "production_batch", "shelf_life"}


class ItemDisplayPanel(QWidget):
    """项显示区域：根据 ToolBox 选中项显示对应内容"""

    manual_value_changed = Signal(str, str)

    def __init__(self, form_data: Dict[str, Any], parent=None, on_manual_value_changed: Optional[Callable[[str, str], None]] = None):
        super().__init__(parent)
        self.setFixedWidth(200)
        self._form_data = form_data or {}
        self._on_manual_value_changed = on_manual_value_changed
        self._current_input_role: Optional[str] = None
        self._content = QLabel()
        self._content.setWordWrap(True)
        self._content.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._content.setStyleSheet("padding: 8px; font-size: 11px;")
        scroll = QScrollArea()
        scroll.setWidget(self._content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # 手动输入页（净重、毛重、生产日期）
        self._input_page = QWidget()
        input_layout = QVBoxLayout(self._input_page)
        input_layout.setContentsMargins(8, 8, 8, 8)
        self._input_label = QLabel()
        self._input_label.setStyleSheet("font-size: 11px;")
        input_layout.addWidget(self._input_label)
        self._input_edit = QLineEdit()
        self._input_edit.setPlaceholderText("请输入")
        self._input_edit.textChanged.connect(self._on_input_changed)
        input_layout.addWidget(self._input_edit)
        self._stacked = QStackedWidget()
        self._stacked.addWidget(scroll)
        self._stacked.addWidget(self._input_page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(QLabel("项显示"))
        layout.addWidget(self._stacked, 1)

    def _on_input_changed(self, text: str):
        if self._current_input_role:
            val = text.strip()
            self._form_data[self._current_input_role] = val
            if self._on_manual_value_changed:
                self._on_manual_value_changed(self._current_input_role, val)
            self.manual_value_changed.emit(self._current_input_role, val)

    def set_form_data(self, data: Dict[str, Any]) -> None:
        self._form_data = data or {}

    def show_item(self, tool_data: Dict[str, Any]) -> None:
        """根据 tool_data 显示对应内容"""
        typ = tool_data.get("type") or ""
        role = tool_data.get("role") or ""
        sections = self._form_data.get("sections") or {}
        if typ != "text" or role not in MANUAL_INPUT_ROLES:
            self._stacked.setCurrentIndex(0)

        if typ == "logo":
            path = self._form_data.get("logo_path") or ""
            if path and Path(path).exists():
                pm = QPixmap(path)
                if not pm.isNull():
                    scaled = pm.scaled(120, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    self._content.setPixmap(scaled)
                else:
                    self._content.clear()
                    self._content.setText("Logo 路径无效")
            else:
                self._content.clear()
                self._content.setText("未设置公司 Logo\n请在配置管理中设置")

        elif typ == "text" and role == "product_name":
            name = self._form_data.get("productName") or _get_section_value(sections, "section1", ["产品名称"]) or "产品名称"
            ingredients = _get_ingredients_from_section3(sections)
            if not ingredients:
                ingredients = self._form_data.get("ingredients") or []
            ing_summary = _format_ingredient_summary(ingredients)
            lines = [f"产品名称：\n{name}"]
            if ing_summary:
                lines.append(f"\n主要成分：\n{ing_summary}")
            self._content.clear()
            self._content.setText("\n".join(lines))

        elif typ == "text" and role == "signal_word":
            word = _get_section_value(sections, "section2", ["信号词"]) or "无"
            if word not in ("危险", "警告"):
                word = "无"
            self._content.clear()
            self._content.setText(f"信号词：\n{word}")

        elif typ == "pictogram":
            ghs_text = _get_section_value(sections, "section2", ["GHS象形图"])
            codes = _parse_ghs_pictograms(ghs_text)
            root = _project_root()
            pictograms_dir = root / "pictograms"
            first_pm = None
            try:
                from src.ghs_pictogram_paths import get_pictogram_path
                for code in codes[:5]:
                    p = get_pictogram_path(pictograms_dir, code)
                    if p is not None:
                        first_pm = _pixmap_from_pictogram_path(p)
                        if first_pm is not None and not first_pm.isNull():
                            break
            except ImportError:
                for code in codes[:5]:
                    for ext in (".svg", ".png"):
                        p = pictograms_dir / f"{code}{ext}"
                        if p.exists():
                            first_pm = _pixmap_from_pictogram_path(p)
                            break
                    if first_pm is not None and not first_pm.isNull():
                        break
            self._content.clear()
            if first_pm and not first_pm.isNull():
                scaled = first_pm.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self._content.setPixmap(scaled)
            else:
                self._content.setText(("象形图：\n" + ", ".join(codes[:5])) if codes else "象形图：\n(无)")

        elif typ == "text" and role == "h_statement":
            h_text = _get_section_value(sections, "section2", ["危险性说明"])
            codes = _parse_h_codes(h_text)
            h_top5, _ = _limit_h_p_codes(codes, [], 5)
            lines = [resolve_h_code(c) for c in (h_top5 or ["H302"])]
            self._content.clear()
            self._content.setText("危险说明：\n\n" + "\n\n".join(lines))

        elif typ == "text" and role == "p_statement":
            p_text = _get_section_value(sections, "section2", ["防范说明"])
            codes = _parse_p_codes(p_text)
            _, p_top5 = _limit_h_p_codes([], codes, 5)
            # 使用 format_p_statements 按类别分组显示
            try:
                from src.auto_fill import format_p_statements
                formatted = format_p_statements(p_top5 or ["P264"])
                self._content.clear()
                self._content.setText("防范说明：\n\n" + formatted)
            except Exception:
                # 回退到原来的方式
                lines = [resolve_p_code(c) for c in (p_top5 or ["P264"])]
                self._content.clear()
                self._content.setText("防范说明：\n\n" + "\n\n".join(lines))

        elif typ == "text" and role == "supplier_info":
            parts = []
            for kw in [["公司", "公司名称"], ["地址"], ["电话", "紧急联络信息"], ["Email", "邮箱"]]:
                v = _get_section_value(sections, "section1", kw)
                if v:
                    parts.append(v)
            self._content.clear()
            self._content.setText("供应商信息：\n\n" + "\n".join(parts) if parts else "供应商信息：\n(无)")

        elif typ == "qr":
            self._content.clear()
            self._content.setText("二维码：\n\n扫码可查看 MSDS 摘要\n点击「生成二维码」生成")

        elif typ == "text" and role == "storage":
            val = _get_section_value(sections, "section7", ["储存", "储存条件", "储存注意事项"])
            self._content.clear()
            self._content.setText("储存：\n\n" + (val or "（自动获取 MSDS 第七部分）"))

        elif typ == "text" and role == "disposal":
            val = _get_section_value(sections, "section13", ["废弃处置前应参阅法规"])
            self._content.clear()
            self._content.setText("废弃处置前应参阅法规：\n\n" + (val or "（自动获取 MSDS 第十三部分）"))

        elif typ == "text" and role in MANUAL_INPUT_ROLES:
            self._current_input_role = role
            self._input_label.setText(ROLE_LABELS.get(role, role) + "\n（手动输入，勾选后在 Canvas 显示）")
            self._input_edit.blockSignals(True)
            self._input_edit.setText(get_display_value_for_role(self._form_data, role))
            self._input_edit.blockSignals(False)
            self._stacked.setCurrentWidget(self._input_page)

        else:
            self._content.clear()
            self._content.setText("点击左侧项查看内容")
