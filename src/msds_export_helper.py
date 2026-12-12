# -*- coding: utf-8 -*-
"""MSDS PDF 导出准备层：主界面与批量/交付包共用。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from src.company_logo_helper import resolve_logo_for_msds_form_data


def _sds_number_from_form(form_data: Dict[str, Any]) -> str:
    try:
        from src.pdf_import_constants import resolve_section_field
        s1 = (form_data.get("sections") or {}).get("section1") or []
        return resolve_section_field(s1, "SDS编号").strip()
    except ImportError:
        return ""


def form_data_to_pdf_msds_data(form_data: Dict[str, Any]) -> Dict[str, Any]:
    """load_form_data / record_to_form_data → MSDSPDFExporter 所需结构。"""
    msds_data: Dict[str, Any] = {
        "product_name": form_data.get("productName") or "产品名称",
        "product_name_en": form_data.get("productNameEn") or "",
        "version": form_data.get("version") or "1.0",
        "revision_date": form_data.get("revisionDate") or datetime.now().strftime("%Y-%m-%d"),
        "sds_number": _sds_number_from_form(form_data),
    }
    for section_id, section_items in (form_data.get("sections") or {}).items():
        section_dict: Dict[str, str] = {}
        for item in section_items or []:
            label = item.get("label", "")
            value = item.get("value", "")
            if label and value:
                section_dict[label] = value
        if section_dict:
            msds_data[section_id] = section_dict
    msds_data["sections_list"] = form_data.get("sections") or {}
    return msds_data


def resolve_file_template_for_company(company_name: str) -> Optional[Dict[str, Any]]:
    """按公司名称加载文件模板（公司配置 → 默认模板）。"""
    try:
        from src.template_manager import load_template, get_default_template_id
        from src.company_config_database import CompanyConfigDatabase
    except ImportError:
        return None
    template_id = None
    name = (company_name or "").strip()
    if name:
        db = CompanyConfigDatabase()
        rec = db.get_by_company_name(name)
        if rec:
            template_id = (rec.get("文件模板") or "").strip()
    if not template_id:
        template_id = get_default_template_id()
    if template_id:
        return load_template(template_id)
    return None


def resolve_msds_export_template(form_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """从 section1「公司」取公司名，再查公司配置的「文件模板」并加载。"""
    company_name = ""
    for item in (form_data.get("sections") or {}).get("section1") or []:
        if (item.get("label") or "").strip() == "公司" and item.get("value"):
            company_name = (item.get("value") or "").strip()
            break
    return resolve_file_template_for_company(company_name)


def prepare_msds_pdf_export(
    form_data: Dict[str, Any],
    *,
    logo_path: Optional[str] = None,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[str]]:
    """返回 (msds_data, template, resolved_logo_path)。"""
    msds_data = form_data_to_pdf_msds_data(form_data)
    template = resolve_msds_export_template(form_data)
    if logo_path:
        fd = dict(form_data)
        fd["logo_path"] = logo_path
        resolved_logo = resolve_logo_for_msds_form_data(fd)
    else:
        resolved_logo = resolve_logo_for_msds_form_data(form_data)
    return msds_data, template, resolved_logo


def export_msds_pdf_from_form_data(
    form_data: Dict[str, Any],
    output_path: str | Path,
    *,
    logo_path: Optional[str] = None,
) -> bool:
    """主界面 / 交付包共用的 MSDS PDF 导出 API。"""
    from src.pdf_generator import generate_msds_pdf

    msds_data, template, resolved_logo = prepare_msds_pdf_export(
        form_data, logo_path=logo_path
    )
    return generate_msds_pdf(
        msds_data=msds_data,
        output_path=output_path,
        company_logo_path=resolved_logo,
        template=template,
    )
