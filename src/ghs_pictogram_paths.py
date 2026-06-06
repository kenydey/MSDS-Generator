# -*- coding: utf-8 -*-
"""GHS 象形图路径解析。

默认函数 `get_pictogram_path` 仍然优先 .svg、再回退 .png（供标签设计器等使用），
MSDS / 自动检索等需要避免 SVG 的场景，请使用 `get_pictogram_png_path` 只返回 PNG 路径。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def get_pictogram_path(pictogram_dir: Path, code: str) -> Optional[Path]:
    """返回象形图文件路径，优先 .svg 再 .png；不存在则返回 None。"""
    code = (code or "").strip().upper()
    if not code:
        return None
    pictogram_dir = Path(pictogram_dir)
    p = pictogram_dir / f"{code}.svg"
    if p.exists():
        return p
    p = pictogram_dir / f"{code}.png"
    return p if p.exists() else None


def get_pictogram_png_path(pictogram_dir: Path, code: str) -> Optional[Path]:
    """返回象形图 PNG 路径，仅查找 .png；不存在则返回 None。"""
    code = (code or "").strip().upper()
    if not code:
        return None
    pictogram_dir = Path(pictogram_dir)
    p = pictogram_dir / f"{code}.png"
    return p if p.exists() else None
