# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 二维码图像生成（Segno -> QImage）
"""

from __future__ import annotations

import io
from typing import Optional

from PySide6.QtCore import QBuffer, QByteArray, QIODeviceBase
from PySide6.QtGui import QImage, QImageReader


def generate_qr_qimage(text: str, scale: int = 6) -> Optional[QImage]:
    """
    使用 segno 将纯文本生成二维码，返回 QImage。

    Args:
        text: 二维码内容（纯文本，支持中文）
        scale: 每个模块像素数，越大二维码越清晰（默认 6，打印可调至 8）

    Returns:
        QImage 或 None（segno 未安装时）
    """
    try:
        import segno
    except ImportError:
        return None

    content = (text or "").strip() or " "
    qr = segno.make(content, error="m", encoding="utf-8")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale)
    buf.seek(0)

    ba = QByteArray(buf.getvalue())
    buffer = QBuffer(ba)
    buffer.open(QIODeviceBase.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    img = reader.read()
    return img if not img.isNull() else None
