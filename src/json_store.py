# -*- coding: utf-8 -*-
"""JSON 文件原子写入、备份轮转与损坏恢复。"""

from __future__ import annotations

import json
import os
import shutil
import threading
from pathlib import Path
from typing import Any, Dict, Optional

_path_locks: Dict[str, threading.Lock] = {}
_global_lock = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    key = str(path.resolve())
    with _global_lock:
        if key not in _path_locks:
            _path_locks[key] = threading.Lock()
        return _path_locks[key]


def _rotate_backups(path: Path, backup_count: int) -> None:
    if backup_count <= 0 or not path.exists():
        return
    for i in range(backup_count, 1, -1):
        older = Path(f"{path}.bak.{i - 1}")
        newer = Path(f"{path}.bak.{i}")
        if older.exists():
            if newer.exists():
                newer.unlink()
            shutil.copy2(older, newer)
    bak1 = Path(f"{path}.bak.1")
    if bak1.exists():
        bak1.unlink()
    shutil.copy2(path, bak1)


def atomic_save_json(
    path: Path,
    data: Any,
    *,
    backup_count: int = 5,
    indent: int = 2,
    ensure_ascii: bool = False,
) -> None:
    """原子写入 JSON：备份 → 写 tmp → 校验 → replace。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    lock = _lock_for(path)
    with lock:
        _rotate_backups(path, backup_count)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=ensure_ascii, indent=indent)
        with open(tmp, "r", encoding="utf-8") as f:
            json.load(f)
        os.replace(str(tmp), str(path))


def load_json_with_recovery(path: Path, default: Any = None) -> Any:
    """加载 JSON；主文件损坏时尝试 .bak.1 .. .bak.N。"""
    path = Path(path)
    if default is None:
        default = {}
    lock = _lock_for(path)
    with lock:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        # 恢复顺序必须覆盖所有实际存在的 .bak.N，而不是硬编码前 5 份；
        # 这样 backup_count>5 的调用方也能恢复。
        backups = []
        prefix = path.name + ".bak."
        try:
            for candidate in path.parent.glob(path.name + ".bak.*"):
                suffix = candidate.name[len(prefix):]
                if suffix.isdigit():
                    backups.append((int(suffix), candidate))
        except OSError:
            backups = []
        for _n, bak in sorted(backups):
            try:
                with open(bak, "r", encoding="utf-8") as f:
                    data = json.load(f)
                shutil.copy2(bak, path)
                return data
            except (json.JSONDecodeError, OSError):
                continue
    return default
