# -*- coding: utf-8 -*-
"""
数值清洗工具：
- 支持 "50%", "<5%", ">98%", "100-200", "500 mg/kg", "0.5 mg/L" 等
- 转换失败返回 None（避免用 0.0 误代表“未知”）
"""

from __future__ import annotations

from typing import Any, Optional
import re


_RANGE_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)")
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def clean_number(v: Any) -> Optional[float]:
    """
    将可能包含单位/百分号/比较符/范围的输入清洗为 float。
    - "<5%" -> 5.0
    - "100-200" -> 150.0
    - ">98%" -> 98.0
    - "500 mg/kg" -> 500.0
    """
    if v is None:
        return None
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        try:
            return float(v)
        except Exception:
            return None

    s = str(v).strip()
    if not s:
        return None

    # 统一小写，去掉逗号与多余空格
    s_norm = s.lower().replace(",", " ")
    s_norm = re.sub(r"\s+", " ", s_norm).strip()

    # 范围：取平均值
    m = _RANGE_RE.search(s_norm)
    if m:
        try:
            a = float(m.group(1))
            b = float(m.group(2))
            return (a + b) / 2.0
        except Exception:
            return None

    # 比较符/百分号/单位：直接抓取第一个数字
    m2 = _NUM_RE.search(s_norm)
    if not m2:
        return None
    try:
        return float(m2.group(0))
    except Exception:
        return None

