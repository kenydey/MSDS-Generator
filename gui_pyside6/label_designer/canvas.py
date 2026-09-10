# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 画布核心
LabelScene: 逻辑单位 mm，背景、网格
LabelView: 缩放、平移、拖放
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, TYPE_CHECKING

from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QMenu
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QAction
from PySide6.QtGui import QPainter, QColor, QPen, QBrush

if TYPE_CHECKING:
    from .items import GHSBorderItem


# 96 DPI 时 1mm ≈ 3.78px
DPI = 96.0
MM_TO_PX = DPI / 25.4


class LabelScene(QGraphicsScene):
    """标签场景，逻辑单位 mm"""

    def __init__(
        self,
        label_width_mm: float = 100.0,
        label_height_mm: float = 150.0,
        show_grid: bool = False,
        snap_to_grid: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.label_width_mm = label_width_mm
        self.label_height_mm = label_height_mm
        self.show_grid = show_grid
        self.show_guides = False
        self.show_field_names = True
        self.snap_to_grid = snap_to_grid
        self._mm_to_px = MM_TO_PX
        self._form_data: Dict[str, Any] = {}
        # 场景范围：标签 + 外围阴影
        margin_px = 20
        w = label_width_mm * self._mm_to_px + margin_px * 2
        h = label_height_mm * self._mm_to_px + margin_px * 2
        self.setSceneRect(-margin_px, -margin_px, w, h)

    @property
    def mm_to_px(self) -> float:
        return self._mm_to_px

    def set_form_data(self, data: Dict[str, Any]) -> None:
        self._form_data = data or {}

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor(0xff, 0xff, 0xff))
        # 标签白色矩形
        x = 0
        y = 0
        w = self.label_width_mm * self._mm_to_px
        h = self.label_height_mm * self._mm_to_px
        painter.fillRect(x, y, w, h, QColor(0xff, 0xff, 0xff))
        # 简单阴影
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 30))
        painter.drawRect(x + 4, y + 4, w, h)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        w = self.label_width_mm * self._mm_to_px
        h = self.label_height_mm * self._mm_to_px
        if self.show_guides:
            painter.setPen(QPen(QColor(0x88, 0xcc, 0xff), 1, Qt.PenStyle.DashLine))
            step_mm = 5
            step_px = step_mm * self._mm_to_px
            x = 0
            while x <= w:
                painter.drawLine(int(x), 0, int(x), int(h))
                x += step_px
            y = 0
            while y <= h:
                painter.drawLine(0, int(y), int(w), int(y))
                y += step_px
        elif self.show_grid:
            painter.setPen(QPen(QColor(0xd0, 0xd0, 0xd0), 1))
            step_mm = 5
            step_px = step_mm * self._mm_to_px
            x = 0
            while x <= w:
                painter.drawLine(int(x), 0, int(x), int(h))
                x += step_px
            y = 0
            while y <= h:
                painter.drawLine(0, int(y), int(w), int(y))
                y += step_px


class LabelView(QGraphicsView):
    """标签视图：缩放、平移、拖放"""

    def __init__(self, scene: LabelScene, parent=None):
        super().__init__(scene, parent)
        self._scene = scene
        self._pan_start: Optional[QPointF] = None
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setAcceptDrops(True)
        self.setBackgroundBrush(QColor(0xff, 0xff, 0xff))

    def _create_item_from_tool(self, data: Dict[str, Any], scene_pos: QPointF):
        """从工具箱拖放数据创建对应 Item"""
        from .items import (
            GHSTextItem,
            GHSPictogramItem,
            GHSQRCodeItem,
            GHSLogoItem,
        )
        from .ghs_layout import refresh_labeled_item_html
        typ = data.get("type") or ""
        role = data.get("role") or ""
        if typ == "text":
            item = GHSTextItem(role=role)
            if role == "product_name":
                v = self._scene._form_data.get("productName") or "产品名称"
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "signal_word":
                sections = self._scene._form_data.get("sections") or {}
                from .ghs_layout import _get_section_value
                v = _get_section_value(sections, "section2", ["信号词"]) or "警告"
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "supplier_info":
                parts = []
                for k, label in [("公司", "company"), ("地址", "address"), ("电话", "phone"), ("Email", "email")]:
                    v = self._get_section1_value(label) or self._get_section1_value(k)
                    if v:
                        parts.append(str(v))
                v = "\n".join(parts) if parts else ""
                refresh_labeled_item_html(item, v, self._scene)
                from .border_layout import border_inner_width_px, clamp_item_to_border
                text_width = border_inner_width_px(self._scene)
                if text_width > 0:
                    item.setTextWidth(text_width)
                clamp_item_to_border(item)
            elif role == "ingredient_info":
                from .ghs_layout import _get_ingredients_from_section3, _format_ingredient_summary
                sections = self._scene._form_data.get("sections") or {}
                ingredients = _get_ingredients_from_section3(sections)
                if not ingredients:
                    ingredients = self._scene._form_data.get("ingredients") or []
                v = _format_ingredient_summary(ingredients) or ""
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "h_statement":
                from .hp_text_resolver import resolve_h_code
                from .ghs_layout import _get_section_value, _parse_h_codes, _limit_h_p_codes
                sections = self._scene._form_data.get("sections") or {}
                h_text = _get_section_value(sections, "section2", ["危险性说明"])
                h_codes = _parse_h_codes(h_text)
                h_top5, _ = _limit_h_p_codes(h_codes, [], 5)
                h_lines = h_top5 if h_top5 else ["H302"]
                v = "\n".join(resolve_h_code(h) for h in h_lines)
                refresh_labeled_item_html(item, v, self._scene)
                from .border_layout import border_inner_width_px, clamp_item_to_border
                tw = border_inner_width_px(self._scene)
                if tw > 0:
                    item.setTextWidth(tw)
                clamp_item_to_border(item)
            elif role == "p_statement":
                from .ghs_layout import _get_section_value, _parse_p_codes, _limit_h_p_codes
                sections = self._scene._form_data.get("sections") or {}
                p_text = _get_section_value(sections, "section2", ["防范说明"])
                p_codes = _parse_p_codes(p_text)
                _, p_top5 = _limit_h_p_codes([], p_codes, 5)
                p_lines = p_top5 if p_top5 else ["P264"]
                # 使用 format_p_statements 按类别分组显示
                try:
                    from src.auto_fill import format_p_statements
                    v = format_p_statements(p_lines)
                except Exception:
                    # 回退到原来的方式
                    from .hp_text_resolver import resolve_p_code
                    v = "\n".join(resolve_p_code(p) for p in p_lines)
                refresh_labeled_item_html(item, v, self._scene)
                from .border_layout import border_inner_width_px, clamp_item_to_border
                tw = border_inner_width_px(self._scene)
                if tw > 0:
                    item.setTextWidth(tw)
                clamp_item_to_border(item)
            elif role == "storage":
                from .ghs_layout import _get_section_value
                sections = self._scene._form_data.get("sections") or {}
                val = _get_section_value(sections, "section7", ["储存", "储存条件", "储存注意事项"])
                refresh_labeled_item_html(item, val or "", self._scene)
                from .border_layout import border_inner_width_px, clamp_item_to_border
                tw = border_inner_width_px(self._scene)
                if tw > 0:
                    item.setTextWidth(tw)
                clamp_item_to_border(item)
            elif role == "disposal":
                from .ghs_layout import _get_section_value
                sections = self._scene._form_data.get("sections") or {}
                val = _get_section_value(sections, "section13", ["废弃处置前应参阅法规"])
                refresh_labeled_item_html(item, val or "", self._scene)
                from .border_layout import border_inner_width_px, clamp_item_to_border
                tw = border_inner_width_px(self._scene)
                if tw > 0:
                    item.setTextWidth(tw)
                clamp_item_to_border(item)
            elif role == "net_weight":
                v = self._scene._form_data.get("net_weight") or ""
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "gross_weight":
                v = self._scene._form_data.get("gross_weight") or ""
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "production_date":
                v = self._scene._form_data.get("production_date") or ""
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "production_batch":
                v = self._scene._form_data.get("production_batch") or ""
                refresh_labeled_item_html(item, v, self._scene)
            elif role == "shelf_life":
                from .ghs_layout import get_display_value_for_role
                v = get_display_value_for_role(self._scene._form_data, "shelf_life")
                refresh_labeled_item_html(item, v, self._scene)
            item.setPos(scene_pos)
            return item
        if typ == "pictogram":
            code = (data.get("code") or "GHS02").upper()
            item = GHSPictogramItem(code)
            item.setPos(scene_pos)
            return item
        if typ == "qr":
            item = GHSQRCodeItem()
            item.setPos(scene_pos)
            return item
        if typ == "logo":
            item = GHSLogoItem()
            path = self._scene._form_data.get("logo_path") or ""
            if path and Path(path).exists():
                item.set_logo_path(path)
            item.setPos(scene_pos)
            return item
        return None

    def _get_section1_value(self, key: str) -> Optional[str]:
        sections = self._scene._form_data.get("sections") or {}
        sec1 = sections.get("section1") or []
        key_lower = key.lower()
        for item in sec1:
            label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
            if key_lower in label.lower() or label.lower() in key_lower:
                return (item.get("value") or "").strip()
        return None

    def _find_border_item(self) -> Optional["GHSBorderItem"]:
        from .items import GHSBorderItem

        for item in self._scene.items():
            if isinstance(item, GHSBorderItem):
                return item
        return None

    def _edge_tolerance_scene(self) -> float:
        scale = abs(self.transform().m11()) or 1.0
        return max(4.0, 10.0 / scale)

    def _border_at_edge(self, view_pos) -> Optional["GHSBorderItem"]:
        from .items import GHSBorderItem

        border = self._find_border_item()
        if border is None:
            return None
        item = self.itemAt(view_pos)
        if isinstance(item, GHSBorderItem):
            return border
        scene_pos = self.mapToScene(view_pos)
        r = border.sceneBoundingRect()
        tol = self._edge_tolerance_scene()
        x, y = scene_pos.x(), scene_pos.y()
        if not (r.left() - tol <= x <= r.right() + tol and r.top() - tol <= y <= r.bottom() + tol):
            return None
        near_left = abs(x - r.left()) <= tol and r.top() <= y <= r.bottom()
        near_right = abs(x - r.right()) <= tol and r.top() <= y <= r.bottom()
        near_top = abs(y - r.top()) <= tol and r.left() <= x <= r.right()
        near_bottom = abs(y - r.bottom()) <= tol and r.left() <= x <= r.right()
        if near_left or near_right or near_top or near_bottom:
            return border
        return None

    def contextMenuEvent(self, event):
        """右键点击元素时显示删除菜单；边框区域弹出边框设置。"""
        from .items import GHSBorderItem

        pos = event.pos()
        if hasattr(pos, "toPoint"):
            pos = pos.toPoint()
        border = self._border_at_edge(pos)
        if border is not None:
            self._scene.clearSelection()
            border.setSelected(True)
            border._open_settings_dialog()
            event.accept()
            return
        item = self.itemAt(pos)
        if item is None:
            super().contextMenuEvent(event)
            return
        if isinstance(item, GHSBorderItem):
            item._open_settings_dialog()
            event.accept()
            return
        menu = QMenu(self)
        delete_action = QAction("删除", self)
        delete_action.triggered.connect(lambda: self._delete_item(item))
        menu.addAction(delete_action)
        menu.exec(event.globalPos())
        event.accept()

    def _delete_item(self, item):
        """从场景中移除元素"""
        if item and item.scene() == self._scene:
            self._scene.removeItem(item)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self._pan_start = event.position()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.pos()
            if hasattr(pos, "toPoint"):
                pos = pos.toPoint()
            border = self._border_at_edge(pos)
            if border is not None:
                self._scene.clearSelection()
                border.setSelected(True)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._pan_start is not None:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y())
            )
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self._pan_start = None
            event.accept()
        else:
            super().mouseReleaseEvent(event)
            if event.button() == Qt.MouseButton.LeftButton and self._pan_start is None:
                try:
                    from .border_layout import clamp_selected_items_to_border
                    clamp_selected_items_to_border(self._scene)
                except ImportError:
                    pass

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-ghs-tool"):
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        if not mime.hasFormat("application/x-ghs-tool"):
            return
        try:
            raw = bytes(mime.data("application/x-ghs-tool")).decode()
            data = json.loads(raw)
        except Exception:
            return
        scene_pos = self.mapToScene(event.position().toPoint())
        item = self._create_item_from_tool(data, scene_pos)
        if item:
            self._scene.addItem(item)
            item.setPos(scene_pos)
            from .border_layout import clamp_item_to_border
            clamp_item_to_border(item)
        event.acceptProposedAction()
