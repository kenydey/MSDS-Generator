# -*- coding: utf-8 -*-
"""
产品跨库联动：按 product_id 检索、版本对齐、严格模式校验。
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from src.product_archive import ProductArchive


def get_latest_msds(
    product_id: str, company: str = ""
) -> Optional[Dict[str, Any]]:
    from src.msds_database import MSDSDatabase
    db = MSDSDatabase()
    return db.get_latest_by_product_id(product_id, company=company)


def get_latest_tds(
    product_id: str, company: str = ""
) -> Optional[Dict[str, Any]]:
    from src.tds_database import TDSDatabase
    db = TDSDatabase()
    return db.get_latest_by_product_id(product_id, company=company)


def get_latest_formula(
    product_id: str, company: str = ""
) -> Optional[Dict[str, Any]]:
    from src.formula_database import FormulaDatabase
    db = FormulaDatabase()
    return db.get_latest_by_product_id(product_id, company=company)


def check_version_alignment(
    msds_rec: Optional[Dict[str, Any]],
    tds_rec: Optional[Dict[str, Any]],
) -> Tuple[bool, str]:
    """比较 MSDS 与 TDS 文档版本号+修订日期是否一致。"""
    if not msds_rec or not tds_rec:
        return True, ""
    mv = (msds_rec.get("版本号") or "").strip()
    md = (msds_rec.get("修订日期") or "").strip()
    tv = (tds_rec.get("版本号") or "").strip()
    td = (tds_rec.get("修订日期") or "").strip()
    if mv == tv and md == td:
        return True, ""
    return False, (
        f"MSDS 版本 {mv or '(空)'} / {md or '(空)'} 与 "
        f"TDS 版本 {tv or '(空)'} / {td or '(空)'} 不一致，请核对后更新。"
    )


def ensure_product_id_on_save(
    company: str,
    product_name: str,
    myh_code: str = "",
    existing_id: str = "",
) -> Tuple[bool, str, str]:
    """
    严格模式：保存 MSDS/TDS 前须有产品 ID。
    返回 (ok, product_id, error_message)
    """
    eid = (existing_id or "").strip()
    if eid:
        return True, eid, ""

    arch = ProductArchive()
    pid = arch.resolve_id(company, product_name, myh_code)
    if pid:
        return True, pid, ""
    return False, "", "请先在配方库建档并分配产品 ID（成分表 → 保存产品成分表）。"


def resolve_product_id_for_record(rec: Dict[str, Any]) -> str:
    """从记录或档案解析 product_id。"""
    pid = (rec.get("产品ID") or "").strip()
    if pid:
        return pid
    arch = ProductArchive()
    return arch.resolve_id(
        rec.get("公司名称") or "",
        rec.get("产品名称") or "",
        rec.get("MYH产品编号") or "",
    ) or ""
