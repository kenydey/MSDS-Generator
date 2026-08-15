# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 图元系统
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QGraphicsTextItem,
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QInputDialog,
    QDialog,
)
from PySide6.QtCore import Qt, QRectF, QSize, QPointF
from PySide6.QtWidgets import QGraphicsItem
from PySide6.QtGui import (
    QPen,
    QBrush,
    QColor,
    QPixmap,
    QImage,
    QPainter,
    QFont,
    QTextCursor,
    QTextCharFormat,
)


# 项目根目录（用于 pictograms、logo 等）
def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


class GHSGraphicsItem:
    """图元 Mixin：高亮、选中"""

    def _ghs_hover_enter(self, event):
        self._ghs_highlight(True)

    def _ghs_hover_leave(self, event):
        self._ghs_highlight(False)

    def _ghs_highlight(self, on: bool):
        pass  # 子类可覆盖

    def _ghs_item_change(self, change, value):
        return value


def _constrain_item_position_change(item, change, value):
    # clamp_position_to_border 内部会 setPos 测量包围盒，需跳过防止递归
    if getattr(item, "_ghs_clamping", False):
        return value
    if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and isinstance(value, QPointF):
        try:
            from .border_layout import clamp_position_to_border
            return clamp_position_to_border(item, value)
        except ImportError:
            pass
    return value


def apply_text_item_font(item: QGraphicsTextItem, font: QFont) -> None:
    """将字体应用到整篇 HTML/纯文本（setFont 对 setHtml 内容通常无效）。"""
    item.setFont(font)
    doc = item.document()
    if doc is None:
        item.update()
        return
    doc.setDefaultFont(font)
    cursor = QTextCursor(doc)
    cursor.select(QTextCursor.SelectionType.Document)
    fmt = QTextCharFormat()
    fmt.setFontFamily(font.family())
    pt = font.pointSizeF()
    if pt <= 0:
        pt = float(font.pointSize() or 10)
    fmt.setFontPointSize(pt)
    cursor.mergeCharFormat(fmt)
    item.update()


def reapply_user_font_if_set(item: "GHSTextItem") -> None:
    """setHtml 刷新内容后恢复用户自定义字体。"""
    uf = getattr(item, "_user_font", None)
    if uf is not None:
        apply_text_item_font(item, uf)


class GHSTextItem(QGraphicsTextItem, GHSGraphicsItem):
    """文字图元，双击弹出设置"""

    def __init__(self, role: str = "", parent=None):
        super().__init__(parent)
        self._role = role or ""
        self._text_pos_align = "居左(靠左边框5mm)"  # 默认居左
        self._user_font: Optional[QFont] = None
        self._custom_content: Optional[str] = None
        self._show_role_label: bool = True
        try:
            from .border_layout import infer_layout_mode
            self._layout_mode = infer_layout_mode(self._role)
        except ImportError:
            self._layout_mode = "full"
        self.setFlag(QGraphicsTextItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsTextItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsTextItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setDefaultTextColor(QColor(0, 0, 0))
        self.setFont(self.font())

    @property
    def role(self) -> str:
        return self._role

    def set_role(self, role: str) -> None:
        self._role = role or ""

    def text_pos_align(self) -> str:
        return self._text_pos_align

    def set_text_pos_align(self, align: str) -> None:
        self._text_pos_align = align or self._text_pos_align

    @property
    def show_role_label(self) -> bool:
        return self._show_role_label

    def set_show_role_label(self, show: bool) -> None:
        self._show_role_label = bool(show)

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event):
        scene = self.scene()
        if not scene or not hasattr(scene, "label_width_mm"):
            event.accept()
            return
        try:
            from .element_settings_dialog import (
                TextElementSettingsDialog,
                EDITABLE_CONTENT_ROLES,
            )
            from .canvas import MM_TO_PX
            from .ghs_layout import (
                ROLE_LABELS,
                _format_labeled_html,
                extract_body_text_from_item,
                apply_display_content_to_item,
            )
        except ImportError:
            event.accept()
            return
        view = scene.views()[0] if scene.views() else None
        from .border_layout import border_content_rect_mm
        left_mm, _top_mm, width_mm, _height_mm = border_content_rect_mm(scene)
        label_width = getattr(scene, "label_width_mm", 105)
        mm_to_px = getattr(scene, "mm_to_px", MM_TO_PX)
        current_pos = (self.pos().x(), self.pos().y())
        current_text = extract_body_text_from_item(self)
        dlg = TextElementSettingsDialog(
            self.font(),
            current_text,
            self._role,
            label_width,
            mm_to_px,
            current_pos,
            view,
            show_role_label=getattr(self, "_show_role_label", True),
            content_left_mm=left_mm,
            content_width_mm=width_mm,
        )
        if self._text_pos_align in ("居中", "居左(靠左边框5mm)", "居右(靠右边框5mm)"):
            idx = dlg._pos_combo.findText(self._text_pos_align)
            if idx >= 0:
                dlg._pos_combo.setCurrentIndex(idx)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._text_pos_align = dlg.get_position()
            self._show_role_label = dlg.get_show_role_label()
            txt = dlg.get_display_text()
            self._custom_content = txt
            apply_display_content_to_item(self, txt)
            self._user_font = dlg.get_font()
            apply_text_item_font(self, self._user_font)
            from .border_layout import (
                clamp_item_to_border,
                inner_content_rect_scene,
                compute_alignment_x_px,
                _effective_content_width_px,
                is_compact_text_item,
                ALIGN_MARGIN_MM,
            )
            inner = inner_content_rect_scene(scene)
            if is_compact_text_item(self):
                clamp_item_to_border(self)
            else:
                eff_w = _effective_content_width_px(self, inner.right())
                new_x = compute_alignment_x_px(
                    inner.left(),
                    inner.width(),
                    eff_w,
                    self._text_pos_align,
                    ALIGN_MARGIN_MM,
                    mm_to_px,
                )
                self.setPos(new_x, self.pos().y())
                clamp_item_to_border(self)
            self.update()
        event.accept()

    def focusOutEvent(self, event):
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        super().focusOutEvent(event)


class GHSPictogramItem(QGraphicsPixmapItem, GHSGraphicsItem):
    """GHS 象形图，双击调节尺寸"""

    def __init__(self, pictogram_code: str = "GHS02", parent=None):
        super().__init__(parent)
        self._pictogram_code = (pictogram_code or "GHS02").upper()
        self._size_mm = 25.0
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self._load_pixmap()

    def _load_pixmap(self) -> None:
        root = _project_root()
        dir_p = root / "pictograms"
        try:
            from src.ghs_pictogram_paths import get_pictogram_path
            path = get_pictogram_path(dir_p, self._pictogram_code)
        except ImportError:
            p = dir_p / f"{self._pictogram_code}.svg"
            path = p if p.exists() else (dir_p / f"{self._pictogram_code}.png" if (dir_p / f"{self._pictogram_code}.png").exists() else None)
        if path is not None:
            pm = self._pixmap_from_path(path)
            if pm is not None and not pm.isNull():
                self.setPixmap(pm)
                self._apply_size()
                return
        self.setPixmap(QPixmap(40, 40))
        self.pixmap().fill(QColor(0xcc, 0xcc, 0xcc))

    def _pixmap_from_path(self, path) -> Optional[QPixmap]:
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

    def _apply_size(self) -> None:
        pm = self.pixmap()
        if pm.isNull():
            return
        try:
            from .canvas import MM_TO_PX
            target_px = int(self._size_mm * MM_TO_PX)
            scaled = pm.scaled(target_px, target_px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.setPixmap(scaled)
        except Exception:
            pass

    def mouseDoubleClickEvent(self, event):
        parent = self.scene().views()[0] if self.scene() and self.scene().views() else None
        val, ok = QInputDialog.getDouble(parent, "象形图尺寸", "尺寸(mm):", self._size_mm, 5, 50, 1)
        if ok and 5 <= val <= 50:
            self._size_mm = val
            self._load_pixmap()
            self.update()
        event.accept()

    @property
    def pictogram_code(self) -> str:
        return self._pictogram_code

    def set_pictogram_code(self, code: str) -> None:
        self._pictogram_code = (code or "").upper()
        self._load_pixmap()
        self.update()

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)


class GHSQRCodeItem(QGraphicsPixmapItem, GHSGraphicsItem):
    """二维码图元，使用 Segno 生成纯文本二维码"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._qr_content = ""
        self._qr_size_mm = 15.0
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self._regenerate_qr()

    def _regenerate_qr(self) -> None:
        from .canvas import MM_TO_PX
        from .qr_generator import generate_qr_qimage

        img = generate_qr_qimage(self._qr_content, scale=6)
        if img is None or img.isNull():
            pm = QPixmap(60, 60)
            pm.fill(QColor(0xee, 0xee, 0xee))
            self.setPixmap(pm)
            return
        pm = QPixmap.fromImage(img)
        target_px = int(self._qr_size_mm * MM_TO_PX)
        pm = pm.scaled(
            target_px, target_px,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(pm)

    @property
    def qr_content(self) -> str:
        return self._qr_content

    def set_content(self, content: str) -> None:
        self._qr_content = content or ""
        self._regenerate_qr()

    @property
    def qr_size_mm(self) -> float:
        return self._qr_size_mm

    def set_qr_size_mm(self, mm: float) -> None:
        self._qr_size_mm = max(5, min(50, mm))
        self._regenerate_qr()

    def mouseDoubleClickEvent(self, event):
        """双击弹出二维码尺寸设置"""
        scene = self.scene()
        view = scene.views()[0] if scene and scene.views() else None
        val, ok = QInputDialog.getDouble(view, "二维码尺寸", "尺寸(mm):", self._qr_size_mm, 5, 50, 1)
        if ok and 5 <= val <= 50:
            self._qr_size_mm = val
            self._regenerate_qr()
            self.update()
        event.accept()

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)


class GHSLogoItem(QGraphicsPixmapItem, GHSGraphicsItem):
    """公司 Logo，双击调节尺寸"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._logo_path = ""
        self._logo_size_mm = 14.0
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self._load_logo()

    def _load_logo(self) -> None:
        if not self._logo_path or not Path(self._logo_path).exists():
            pm = QPixmap(50, 40)
            pm.fill(QColor(0xf0, 0xf0, 0xf0))
            self.setPixmap(pm)
            return
        pm = QPixmap(self._logo_path)
        if pm.isNull():
            pm = QPixmap(50, 40)
            pm.fill(QColor(0xf0, 0xf0, 0xf0))
        else:
            try:
                from .canvas import MM_TO_PX
                target_px = int(self._logo_size_mm * MM_TO_PX)
                pm = pm.scaled(target_px, target_px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            except Exception:
                pass
        self.setPixmap(pm)

    def mouseDoubleClickEvent(self, event):
        parent = self.scene().views()[0] if self.scene() and self.scene().views() else None
        val, ok = QInputDialog.getDouble(parent, "Logo 尺寸", "高度(mm):", self._logo_size_mm, 5, 50, 1)
        if ok and 5 <= val <= 50:
            self._logo_size_mm = val
            self._load_logo()
            self.update()
        event.accept()

    @property
    def logo_path(self) -> str:
        return self._logo_path

    def set_logo_path(self, path: str) -> None:
        self._logo_path = path or ""
        self._load_logo()
        self.update()

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)


class GHSImageItem(QGraphicsPixmapItem, GHSGraphicsItem):
    """图片图元，双击调节尺寸"""

    def __init__(self, image_path: str = "", parent=None):
        super().__init__(parent)
        self._image_path = image_path or ""
        self._size_mm = 30.0
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsPixmapItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self._load_pixmap()

    def _load_pixmap(self) -> None:
        if not self._image_path or not Path(self._image_path).exists():
            pm = QPixmap(60, 60)
            pm.fill(QColor(0xf0, 0xf0, 0xf0))
            self.setPixmap(pm)
            return
        pm = QPixmap(self._image_path)
        if pm.isNull():
            pm = QPixmap(60, 60)
            pm.fill(QColor(0xf0, 0xf0, 0xf0))
        else:
            try:
                from .canvas import MM_TO_PX
                target_px = int(self._size_mm * MM_TO_PX)
                pm = pm.scaled(target_px, target_px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            except Exception:
                pass
        self.setPixmap(pm)

    def mouseDoubleClickEvent(self, event):
        parent = self.scene().views()[0] if self.scene() and self.scene().views() else None
        val, ok = QInputDialog.getDouble(parent, "图片尺寸", "尺寸(mm):", self._size_mm, 5, 100, 1)
        if ok and 5 <= val <= 100:
            self._size_mm = val
            self._load_pixmap()
            self.update()
        event.accept()

    @property
    def image_path(self) -> str:
        return self._image_path

    def set_image_path(self, path: str) -> None:
        self._image_path = path or ""
        self._load_pixmap()
        self.update()

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)


class GHSDividerItem(QGraphicsRectItem, GHSGraphicsItem):
    """分割线图元，粗细/长度/方向可设置，双击编辑"""

    def __init__(self, thickness_mm: float = 0.5, length_mm: float = 30.0, is_horizontal: bool = True, parent=None):
        super().__init__(QRectF(0, 0, 1, 1), parent)
        self._thickness_mm = max(0.1, min(5, thickness_mm))
        self._length_mm = max(5, min(200, length_mm))
        self._is_horizontal = bool(is_horizontal)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setPen(QPen(QColor(0, 0, 0), 1))
        self.setBrush(QBrush(QColor(0, 0, 0)))
        self._update_rect()

    def _update_rect(self) -> None:
        try:
            from .canvas import MM_TO_PX
            mm = MM_TO_PX
        except ImportError:
            mm = 3.78
        t_px = self._thickness_mm * mm
        l_px = self._length_mm * mm
        if self._is_horizontal:
            self.setRect(0, 0, l_px, t_px)
        else:
            self.setRect(0, 0, t_px, l_px)

    def mouseDoubleClickEvent(self, event):
        try:
            from .element_settings_dialog import DividerSettingsDialog
        except ImportError:
            event.accept()
            return
        view = self.scene().views()[0] if self.scene() and self.scene().views() else None
        dlg = DividerSettingsDialog(
            self._thickness_mm, self._length_mm, self._is_horizontal, view
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            t, l, h = dlg.get_values()
            self._thickness_mm = max(0.1, min(5, t))
            self._length_mm = max(5, min(200, l))
            self._is_horizontal = bool(h)
            self._update_rect()
            self.update()
        event.accept()

    @property
    def thickness_mm(self) -> float:
        return self._thickness_mm

    @property
    def length_mm(self) -> float:
        return self._length_mm

    @property
    def is_horizontal(self) -> bool:
        return self._is_horizontal

    def itemChange(self, change, value):
        value = _constrain_item_position_change(self, change, value)
        return super().itemChange(change, value)


class GHSBorderItem(QGraphicsRectItem, GHSGraphicsItem):
    """边框，颜色/线型/粗细可自定义，双击或右键弹出设置"""

    def __init__(
        self,
        rect: QRectF,
        parent=None,
        content_width_mm: Optional[float] = None,
        content_height_mm: Optional[float] = None,
    ):
        super().__init__(rect, parent)
        self._border_color = QColor(0xe7, 0x4c, 0x3c)
        self._border_width_mm = 1.0
        self._line_style = "solid"
        try:
            from .canvas import MM_TO_PX
            mm = MM_TO_PX
        except ImportError:
            mm = 3.78
        self._content_width_mm = float(content_width_mm if content_width_mm is not None else rect.width() / mm)
        self._content_height_mm = float(content_height_mm if content_height_mm is not None else rect.height() / mm)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable)
        self._apply_pen()

    def _pen_width(self) -> float:
        return max(1, self._border_width_mm * 3.78)

    def _pen_style(self) -> Qt.PenStyle:
        if self._line_style == "dashed":
            return Qt.PenStyle.DashLine
        return Qt.PenStyle.SolidLine

    def _apply_pen(self) -> None:
        pen = QPen(self._border_color, self._pen_width())
        pen.setStyle(self._pen_style())
        self.setPen(pen)
        self.setBrush(Qt.BrushStyle.NoBrush)

    def paint(self, painter: QPainter, option, widget) -> None:
        self._apply_pen()
        super().paint(painter, option, widget)

    def _open_settings_dialog(self) -> None:
        try:
            from .element_settings_dialog import show_border_settings
        except ImportError:
            return
        scene = self.scene()
        view = scene.views()[0] if scene and scene.views() else None
        canvas_w = getattr(scene, "label_width_mm", self._content_width_mm) if scene else self._content_width_mm
        canvas_h = getattr(scene, "label_height_mm", self._content_height_mm) if scene else self._content_height_mm
        result = show_border_settings(
            self._border_color,
            self._border_width_mm,
            self._line_style,
            self.isVisible(),
            canvas_w,
            canvas_h,
            self._content_width_mm,
            self._content_height_mm,
            view,
        )
        if result[0] is None:
            return
        color, width, line_style, visible, content_w, content_h = result
        self.set_border_color(color)
        if width is not None:
            self.set_border_width_mm(width)
        if line_style is not None:
            self.set_border_line_style(line_style)
        if visible is not None:
            self.set_border_visible(visible)
        if content_w is not None and content_h is not None:
            self.set_content_size_mm(content_w, content_h)
        if scene is not None:
            from .border_layout import reflow_scene_after_border_change
            reflow_scene_after_border_change(scene, reflow_text_widths=True)

    def mouseDoubleClickEvent(self, event):
        self._open_settings_dialog()
        event.accept()

    def contextMenuEvent(self, event):
        self._open_settings_dialog()
        event.accept()

    @property
    def border_color(self) -> QColor:
        return self._border_color

    def set_border_color(self, color: QColor) -> None:
        self._border_color = color or QColor(0, 0, 0)
        self.update()

    @property
    def border_width_mm(self) -> float:
        return self._border_width_mm

    def set_border_width_mm(self, mm: float) -> None:
        self._border_width_mm = max(0.25, min(5, mm))
        self.update()

    @property
    def line_style(self) -> str:
        return self._line_style

    def set_border_line_style(self, style: str) -> None:
        self._line_style = "dashed" if style == "dashed" else "solid"
        self.update()

    def set_border_visible(self, visible: bool) -> None:
        self.setVisible(bool(visible))
        self.update()

    @property
    def content_width_mm(self) -> float:
        return self._content_width_mm

    @property
    def content_height_mm(self) -> float:
        return self._content_height_mm

    def set_content_size_mm(self, width_mm: float, height_mm: float) -> None:
        scene = self.scene()
        canvas_w = getattr(scene, "label_width_mm", width_mm) if scene else width_mm
        canvas_h = getattr(scene, "label_height_mm", height_mm) if scene else height_mm
        from .border_layout import clamp_content_size_mm
        self._content_width_mm, self._content_height_mm = clamp_content_size_mm(
            width_mm, height_mm, canvas_w, canvas_h,
        )

    def apply_centered_on_scene(self, scene) -> None:
        from .border_layout import clamp_content_size_mm
        cw = getattr(scene, "label_width_mm", self._content_width_mm)
        ch = getattr(scene, "label_height_mm", self._content_height_mm)
        self._content_width_mm, self._content_height_mm = clamp_content_size_mm(
            self._content_width_mm, self._content_height_mm, cw, ch,
        )
        mm = scene.mm_to_px
        left_mm, top_mm = (
            (cw - self._content_width_mm) / 2.0,
            (ch - self._content_height_mm) / 2.0,
        )
        self.setPos(left_mm * mm, top_mm * mm)
        self.setRect(0, 0, self._content_width_mm * mm, self._content_height_mm * mm)
        self.update()

    def content_rect_scene(self) -> QRectF:
        return self.sceneBoundingRect()
