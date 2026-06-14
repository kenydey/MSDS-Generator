# -*- coding: utf-8 -*-
"""
GHS 批量生成 - 基于模板 Scene 的 PDF 渲染
（薄包装，核心逻辑见 src.ghs_batch_exporter）
"""

from __future__ import annotations

from src.ghs_batch_exporter import render_batch_label_pdf

__all__ = ["render_batch_label_pdf"]
