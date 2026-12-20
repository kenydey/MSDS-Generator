# -*- coding: utf-8 -*-
"""版本号/修订日期排序工具：避免字符串排序把 10.0 排在 2.0 后面。"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, Tuple


def version_sort_key(value: Any) -> Tuple[Tuple[int, Any], ...]:
    parts = re.findall(r"\d+|[A-Za-z]+", str(value or "").strip())
    out = []
    for part in parts:
        if part.isdigit():
            out.append((0, int(part)))
        else:
            out.append((1, part.lower()))
    return tuple(out)


def date_sort_key(value: Any) -> str:
    s = str(value or "").strip().replace("/", "-").replace(".", "-")
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            pass
    return s


def record_recency_key(record: Dict[str, Any]) -> Tuple[Any, ...]:
    return (
        date_sort_key(record.get("修订日期")),
        version_sort_key(record.get("版本号")),
        str(record.get("产品英文名称") or ""),
        str(record.get("产品ID") or ""),
    )
