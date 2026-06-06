# -*- coding: utf-8 -*-
"""最近文件路径持久化：保存/导出时默认打开上次使用的目录"""

from __future__ import annotations

import json
from pathlib import Path


def _get_config_path() -> Path:
    """配置文件路径：config/last_file_path.json"""
    base = Path(__file__).resolve().parent.parent
    return base / "config" / "last_file_path.json"


def get_last_file_dir() -> str:
    """
    读取并返回最近使用的目录。
    若目录不存在或配置无效，返回空字符串。
    """
    try:
        cfg = _get_config_path()
        if not cfg.exists():
            return ""
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        dir_path = (data.get("dir") or "").strip()
        if not dir_path:
            return ""
        p = Path(dir_path)
        if p.is_dir():
            return str(p.resolve())
    except Exception:
        pass
    return ""


def set_last_file_dir(path: str) -> None:
    """
    将 path 的父目录持久化。
    path 可以是文件路径或目录路径。
    """
    if not path or not str(path).strip():
        return
    try:
        p = Path(path).resolve()
        if p.is_file():
            dir_path = str(p.parent)
        elif p.is_dir():
            dir_path = str(p)
        else:
            dir_path = str(p.parent)
        cfg = _get_config_path()
        cfg.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"dir": dir_path}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
