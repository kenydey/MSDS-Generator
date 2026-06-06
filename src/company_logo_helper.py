# -*- coding: utf-8 -*-
"""公司名称与 Logo 路径解析（MSDS / TDS / GHS 共用）"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional


def _valid_logo_path(path: Optional[str]) -> Optional[str]:
    p = (path or "").strip()
    if p and Path(p).exists():
        return p
    return None


def extract_company_name_from_msds_sections(sections: Optional[Dict[str, Any]]) -> str:
    """从 MSDS section1 字段列表提取公司名称"""
    for item in (sections or {}).get("section1") or []:
        if not isinstance(item, dict):
            continue
        label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
        if label in ("公司", "公司名称") and item.get("value"):
            return (item.get("value") or "").strip()
    return ""


def resolve_company_logo_path(
    company_name: str,
    *,
    preferred_path: Optional[str] = None,
) -> Optional[str]:
    """
    按优先级解析公司 Logo 路径。

    1. preferred_path 有效则直接返回
    2. 否则从 CompanyConfigDatabase 按公司名称查 公司Logo
    """
    valid = _valid_logo_path(preferred_path)
    if valid:
        return valid

    name = (company_name or "").strip()
    if not name:
        return None

    try:
        from src.company_config_database import CompanyConfigDatabase
        db = CompanyConfigDatabase()
        rec = db.get_by_company_name(name)
        if rec and rec.get("公司Logo"):
            return _valid_logo_path(rec.get("公司Logo"))
    except Exception:
        pass
    return None


def resolve_logo_for_msds_form_data(form_data: Dict[str, Any]) -> Optional[str]:
    """为 MSDS 表单快照解析 Logo（优先已有 logo_path，再查公司配置）"""
    preferred = form_data.get("logo_path")
    if _valid_logo_path(preferred):
        return preferred
    company = extract_company_name_from_msds_sections(form_data.get("sections"))
    return resolve_company_logo_path(company, preferred_path=preferred)
