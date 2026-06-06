# -*- coding: utf-8 -*-
"""
MSDS 文件自动命名模块。
命名规则：MSDS_产品名称_修订日期_版本号
"""

from __future__ import annotations

import re
from typing import Tuple, Optional


# Windows/通用文件名非法字符
_INVALID_CHARS = r'[\\/:*?"<>|]'


def _sanitize(s: str) -> str:
    """将字符串中的非法字符替换为下划线"""
    return re.sub(_INVALID_CHARS, "_", (s or "").strip())


def get_msds_filename(
    product_name: str,
    revision_date: str,
    version: str,
    extension: str = ".json",
) -> Tuple[Optional[str], Optional[str]]:
    """
    生成 MSDS 默认文件名。

    返回 (默认文件名, None) 成功；或 (None, 错误提示文案) 失败。

    Args:
        product_name: 产品名称
        revision_date: 修订日期
        version: 版本号
        extension: 扩展名，需带点，如 ".json", ".docx", ".pdf"

    Returns:
        (filename, None) 或 (None, error_message)
    """
    p = (product_name or "").strip()
    r = (revision_date or "").strip()
    v = (version or "").strip()

    if not p or not r or not v:
        return (
            None,
            "请先在成分表管理中填写产品名称、修订日期、版本号。",
        )

    ext = (extension or ".json").strip()
    if not ext.startswith("."):
        ext = "." + ext

    p_safe = _sanitize(p)
    r_safe = _sanitize(r)
    v_safe = _sanitize(v)

    if not p_safe or not r_safe or not v_safe:
        return (
            None,
            "请先在成分表管理中填写产品名称、修订日期、版本号。",
        )

    filename = f"MSDS_{p_safe}_{r_safe}_{v_safe}{ext}"
    return (filename, None)


def get_ingredient_table_filename(
    product_name: str,
    revision_date: str,
    version: str,
    extension: str = ".docx",
) -> Tuple[Optional[str], Optional[str]]:
    """
    生成产品成分表默认文件名。
    命名规则：产品成分表_产品名称_修订日期_版本号

    返回 (默认文件名, None) 成功；或 (None, 错误提示文案) 失败。

    Args:
        product_name: 产品名称
        revision_date: 修订日期
        version: 版本号
        extension: 扩展名，需带点，如 ".docx"

    Returns:
        (filename, None) 或 (None, error_message)
    """
    p = (product_name or "").strip()
    r = (revision_date or "").strip()
    v = (version or "").strip()

    if not p or not r or not v:
        return (
            None,
            "请先在成分表管理中填写产品名称、修订日期、版本号。",
        )

    ext = (extension or ".docx").strip()
    if not ext.startswith("."):
        ext = "." + ext

    p_safe = _sanitize(p)
    r_safe = _sanitize(r)
    v_safe = _sanitize(v)

    if not p_safe or not r_safe or not v_safe:
        return (
            None,
            "请先在成分表管理中填写产品名称、修订日期、版本号。",
        )

    filename = f"产品成分表_{p_safe}_{r_safe}_{v_safe}{ext}"
    return (filename, None)


def get_tds_filename(
    product_name: str,
    version: str,
    revision_date: str,
    extension: str = ".docx",
) -> Tuple[Optional[str], Optional[str]]:
    """
    生成 TDS 默认文件名。
    命名规则：TDS_产品名称_v版本号_修订日期
    """
    p = (product_name or "").strip()
    r = (revision_date or "").strip()
    v = (version or "").strip()

    if not p or not r or not v:
        return (
            None,
            "请先填写产品名称、版本号、修订日期。",
        )

    ext = (extension or ".docx").strip()
    if not ext.startswith("."):
        ext = "." + ext

    p_safe = _sanitize(p)
    r_safe = _sanitize(r)
    v_safe = _sanitize(v)

    if not p_safe or not r_safe or not v_safe:
        return (
            None,
            "请先填写产品名称、版本号、修订日期。",
        )

    filename = f"TDS_{p_safe}_v{v_safe}_{r_safe}{ext}"
    return (filename, None)
