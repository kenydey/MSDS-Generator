# -*- coding: utf-8 -*-
"""配方库列表辅助：解析产品 ID / 类别 / MYH 编号"""

from __future__ import annotations

from typing import Any, Dict, List

from src.formula_database import FormulaDatabase


def get_formula_product_summaries(db: FormulaDatabase) -> List[Dict[str, Any]]:
    """每个 (公司, 产品) 取最新版本记录，汇总 ID 相关字段。"""
    pairs = db.get_unique_company_products()
    summaries: List[Dict[str, Any]] = []
    for company, product in pairs:
        versions = db.get_by_company_product(company, product)
        latest = versions[0] if versions else {}
        pid = (latest.get("产品ID") or "").strip()
        category = (latest.get("产品类别") or "").strip()
        myh = (latest.get("MYH产品编号") or "").strip()
        if not pid:
            try:
                from src.product_archive import ProductArchive
                arch = ProductArchive(db.db_folder)
                pid = arch.resolve_id(company, product, myh) or ""
                if pid and not category:
                    rec = arch.get_by_id(pid, company=company)
                    if rec:
                        category = (rec.get("产品类别") or "").strip()
                        myh = myh or (rec.get("MYH产品编号") or "").strip()
            except ImportError:
                pass
        summaries.append({
            "公司名称": company,
            "产品名称": product,
            "产品ID": pid,
            "产品类别": category,
            "MYH产品编号": myh,
            "产品编号前缀": (latest.get("产品编号前缀") or "").strip(),
            "产品型号": (latest.get("产品型号") or "").strip(),
            "版本后缀": (latest.get("版本后缀") or "").strip(),
            "产品英文名称": (latest.get("产品英文名称") or "").strip(),
        })
    return summaries
