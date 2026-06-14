# -*- coding: utf-8 -*-
"""三库列表展示时解析产品 ID"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple


def resolve_product_id_for_pair(
    db: Any,
    company: str,
    product: str,
) -> str:
    """从最新版本记录或产品档案解析产品 ID。"""
    versions = db.get_by_company_product(company, product)
    latest = versions[0] if versions else {}
    pid = (latest.get("产品ID") or "").strip()
    if pid:
        return pid
    try:
        from src.product_archive import ProductArchive
        arch = ProductArchive(db.db_folder)
        return arch.resolve_id(company, product) or ""
    except ImportError:
        return ""
