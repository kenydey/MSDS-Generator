# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 导出引擎
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import QGraphicsScene
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtCore import Qt, QRectF

from .canvas import LabelScene, MM_TO_PX


class LabelExporter:
    """标签导出：图片、PDF、Word"""

    def _export_pdf_fallback_reportlab_image(
        self,
        scene: QGraphicsScene,
        path: str,
        dpi: int,
    ) -> bool:
        """QPdfWriter 不可用时的 PDF 兜底：渲染为图片并用 reportlab 嵌入 PDF。"""
        import traceback
        self.last_error = ""
        self.last_error_brief = ""
        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import mm
            from reportlab.lib.utils import ImageReader
        except Exception:
            self.last_error_brief = "reportlab 不可用（请先安装 reportlab）"
            return False

        try:
            img = self._render_to_image(scene, dpi)
            # reportlab 直接接受文件路径最稳，避免 QImage->bytes 兼容问题
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            try:
                tmp_path = tmp.name
                tmp.close()
                if not img.save(tmp_path):
                    self.last_error_brief = "渲染标签位图失败"
                    return False

                w = float(scene.label_width_mm) * mm
                h = float(scene.label_height_mm) * mm

                c = canvas.Canvas(path, pagesize=(w, h))
                # 精确铺满页面，保证导出内容与当前画布一致
                c.drawImage(
                    ImageReader(tmp_path),
                    0,
                    0,
                    width=w,
                    height=h,
                    preserveAspectRatio=False,
                    mask="auto",
                )
                c.showPage()
                c.save()
                return True
            finally:
                try:
                    os.unlink(tmp.name)
                except Exception:
                    pass
        except Exception:
            self.last_error = traceback.format_exc()
            self.last_error_brief = str(self.last_error_brief or "reportlab PDF 兜底失败")
            return False

    def _render_to_image(
        self,
        scene: QGraphicsScene,
        dpi: int = 300,
    ) -> QImage:
        if not isinstance(scene, LabelScene):
            raise TypeError("scene must be LabelScene")
        mm_to_px = dpi / 25.4
        w_px = int(scene.label_width_mm * mm_to_px)
        h_px = int(scene.label_height_mm * mm_to_px)
        img = QImage(w_px, h_px, QImage.Format.Format_RGB32)
        img.fill(QColor(0xff, 0xff, 0xff))
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        source = QRectF(0, 0, scene.label_width_mm * scene.mm_to_px, scene.label_height_mm * scene.mm_to_px)
        target = QRectF(0, 0, w_px, h_px)
        scene.render(painter, target, source, Qt.AspectRatioMode.KeepAspectRatio)
        painter.end()
        return img

    def export_image(self, scene: QGraphicsScene, path: str, dpi: int = 300) -> bool:
        try:
            img = self._render_to_image(scene, dpi)
            return img.save(path)
        except Exception:
            return False

    def export_pdf(self, scene: QGraphicsScene, path: str, dpi: int = 300) -> bool:
        import traceback
        self.last_error = ""
        self.last_error_brief = ""
        try:
            try:
                # QPdfWriter 属于 QtGui（不是 QtPrintSupport）
                from PySide6.QtGui import QPdfWriter
            except Exception:
                # QPdfWriter 在某些 PySide6 版本/环境中不可用时，走 reportlab 兜底
                return self._export_pdf_fallback_reportlab_image(scene, path, dpi)

            from PySide6.QtCore import QPageSize, QSizeF, QMarginsF
            writer = QPdfWriter(path)
            writer.setPageSize(
                QPageSize(
                    QSizeF(scene.label_width_mm, scene.label_height_mm),
                    QPageSize.Unit.Millimeter,
                )
            )
            writer.setResolution(int(dpi))

            layout = writer.pageLayout()
            layout.setMargins(QMarginsF(0, 0, 0, 0))
            writer.setPageLayout(layout)

            painter = QPainter(writer)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

            # 直接将 QGraphicsScene 渲染到 PDF 设备（尽量保留矢量/设备渲染能力）
            # source_rect 使用 scene 内部坐标系；target_rect 使用导出 dpi 下的“设备像素”系。
            mm_to_px_export = float(dpi) / 25.4
            target_w = float(scene.label_width_mm) * mm_to_px_export
            target_h = float(scene.label_height_mm) * mm_to_px_export
            source_w = float(scene.label_width_mm) * float(scene.mm_to_px)
            source_h = float(scene.label_height_mm) * float(scene.mm_to_px)
            source_rect = QRectF(0, 0, source_w, source_h)
            target_rect = QRectF(0, 0, target_w, target_h)

            scene.render(
                painter,
                target_rect,
                source_rect,
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            painter.end()
            return True
        except Exception as e:
            # 若 QPdfWriter 分支渲染失败，降级为 reportlab 位图嵌入 PDF
            self.last_error = traceback.format_exc()
            self.last_error_brief = str(e)
            fallback_ok = self._export_pdf_fallback_reportlab_image(scene, path, dpi)
            return bool(fallback_ok)

    def export_word(self, scene: QGraphicsScene, path: str, dpi: int = 300) -> bool:
        try:
            from docx import Document
            from docx.shared import Mm
            img = self._render_to_image(scene, dpi)
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            try:
                img.save(tmp.name)
                doc = Document()
                s = doc.sections[0]
                s.top_margin = Mm(0)
                s.bottom_margin = Mm(0)
                s.left_margin = Mm(0)
                s.right_margin = Mm(0)
                doc.add_picture(tmp.name, width=Mm(scene.label_width_mm))
                doc.save(path)
            finally:
                try:
                    os.unlink(tmp.name)
                except OSError:
                    pass
            return True
        except Exception:
            return False
