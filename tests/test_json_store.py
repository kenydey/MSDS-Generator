# -*- coding: utf-8 -*-
"""json_store 单元测试"""

import json
from pathlib import Path

from src.json_store import atomic_save_json, load_json_with_recovery


def test_atomic_save_and_load(tmp_path):
    p = tmp_path / "test.json"
    data = {"hello": "world", "n": 1}
    atomic_save_json(p, data)
    assert p.exists()
    with open(p, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    assert loaded == data


def test_load_with_recovery_from_backup(tmp_path):
    p = tmp_path / "data.json"
    atomic_save_json(p, {"v": 1})
    atomic_save_json(p, {"v": 2})
    p.write_text("{ broken json", encoding="utf-8")
    recovered = load_json_with_recovery(p, default={"v": 0})
    assert recovered.get("v") in (1, 2)


def test_backup_files_created(tmp_path):
    p = tmp_path / "data.json"
    for i in range(3):
        atomic_save_json(p, {"i": i}, backup_count=3)
    assert Path(f"{p}.bak.1").exists()
