# -*- coding: utf-8 -*-
"""GHS 标签画布打印（系统打印对话框 / 打印预览）。"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QSizeF, QRectF, QMarginsF
from PySide6.QtGui import QPainter, QPageSize
from PySide6.QtWidgets import QDialog, QWidget

from .canvas import LabelScene


def _configure_printer(printer, scene: LabelScene, dpi: int = 300) -> None:
    printer.setPageSize(
        QPageSize(
            QSizeF(scene.label_width_mm, scene.label_height_mm),
            QPageSize.Unit.Millimeter,
        )
    )
    printer.setResolution(int(dpi))
    layout = printer.pageLayout()
    layout.setMargins(QMarginsF(0, 0, 0, 0))
    printer.setPageLayout(layout)


def render_scene_to_printer(printer, scene: LabelScene, dpi: int = 300) -> None:
    """将 LabelScene 渲染到 QPrinter。"""
    if not isinstance(scene, LabelScene):
        raise TypeError("scene must be LabelScene")

    painter = QPainter(printer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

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


def print_scene(
    scene: LabelScene,
    parent: Optional[QWidget] = None,
    *,
    preview: bool = False,
    dpi: int = 300,
) -> bool:
    """
    打印或预览标签画布。
    preview=True 时使用 QPrintPreviewDialog；否则 QPrintDialog（含系统打印机列表）。
    """
    from PySide6.QtPrintSupport import QPrinter, QPrintDialog, QPrintPreviewDialog

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    _configure_printer(printer, scene, dpi=dpi)

    if preview:
        dlg = QPrintPreviewDialog(printer, parent)
        dlg.setWindowTitle("打印预览")
        dlg.paintRequested.connect(lambda p: render_scene_to_printer(p, scene, dpi=dpi))
        dlg.exec()
        return True

    dlg = QPrintDialog(printer, parent)
    dlg.setWindowTitle("打印标签")
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    render_scene_to_printer(printer, scene, dpi=dpi)
    return True
