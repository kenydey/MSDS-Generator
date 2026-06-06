# -*- coding: utf-8 -*-
"""纸张尺寸常量与工具函数"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

# (id, label, width_inch, height_inch)
PAPER_OPTIONS: List[Tuple[str, str, float, float]] = [
    ("A4", "A4 21厘米 x 29.7厘米", 8.27, 11.69),
    ("B5", "B5 17.6厘米 x 25厘米", 6.93, 9.84),
    ("32开", "32开 13厘米 x 18.5厘米", 5.12, 7.28),
    ("16开", "16开 18.5厘米 x 26厘米", 7.28, 10.24),
    ("法律专用纸", "法律专用纸 21.59厘米 x 35.56厘米", 8.5, 14.0),
]


def list_paper_options() -> List[Tuple[str, str]]:
    """返回下拉项列表 [(id, label), ...]"""
    return [(pid, label) for pid, label, _, _ in PAPER_OPTIONS]


def get_paper_by_id(paper_id: str) -> Optional[Tuple[float, float]]:
    """根据 id 返回 (width_inch, height_inch)，未找到返回 None"""
    paper_id = (paper_id or "").strip()
    for pid, _, w, h in PAPER_OPTIONS:
        if pid == paper_id:
            return (w, h)
    return None


def get_paper_by_size(width_inch: float, height_inch: float, tol: float = 0.05) -> Optional[str]:
    """根据宽高英寸值查找最匹配的纸张 id"""
    for pid, _, w, h in PAPER_OPTIONS:
        if abs(w - width_inch) <= tol and abs(h - height_inch) <= tol:
            return pid
    return None
