# -*- coding: utf-8 -*-
"""GHS 分类 -> H/P 代码映射单元测试"""
from __future__ import annotations

import sys
from pathlib import Path

# 项目根目录加入 path
_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from src.ghs_hp_mapper import map_ghs_to_h_p


def test_acute_tox_1():
    h, p = map_ghs_to_h_p(["Acute Tox. 1"])
    assert h, "Acute Tox. 1 应产生 H 代码"
    assert p, "Acute Tox. 1 应产生 P 代码"
    assert "H300" in h or "H310" in h or "H330" in h, "急性毒性 1 应含 H300/H310/H330 之一"


def test_acute_tox_2():
    h, p = map_ghs_to_h_p(["Acute Tox. 2"])
    assert h
    assert p


def test_skin_corr_1():
    h, p = map_ghs_to_h_p(["Skin Corr. 1"])
    assert h
    assert "H314" in h
    assert p


def test_carc_1():
    h, p = map_ghs_to_h_p(["Carc. 1"])
    assert h
    assert any(c in h for c in ["H350", "H350i"])
    assert p


def test_aquatic_chronic_1():
    h, p = map_ghs_to_h_p(["Aquatic Chronic 1"])
    assert h
    assert any(c in h for c in ["H410", "H411", "H412"])
    assert p


def test_muta_1():
    h, p = map_ghs_to_h_p(["Muta. 1"])
    assert h
    assert any(c in h for c in ["H340", "H341"])
    assert p


def test_repr_1():
    h, p = map_ghs_to_h_p(["Repr. 1"])
    assert h
    assert any(c in h for c in ["H360", "H361"])
    assert p


def test_empty():
    h, p = map_ghs_to_h_p([])
    assert h == []
    assert p == []


if __name__ == "__main__":
    test_acute_tox_1()
    test_acute_tox_2()
    test_skin_corr_1()
    test_carc_1()
    test_aquatic_chronic_1()
    test_muta_1()
    test_repr_1()
    test_empty()
    print("All tests passed.")
