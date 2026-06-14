# -*- coding: utf-8 -*-
"""TDS 导出准备层：主界面与批量/交付包共用。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.company_logo_helper import resolve_company_logo_path
from src.msds_export_helper import resolve_file_template_for_company


def _extract_tds_company_name(form_data: Dict[str, Any]) -> str:
    return (
        (form_data.get("companyName") or form_data.get("公司名称") or "").strip()
    )


def resolve_tds_export_template(form_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """从 TDS form_data 取公司名，加载文件模板。"""
    return resolve_file_template_for_company(_extract_tds_company_name(form_data))


def resolve_logo_for_tds_form_data(
    form_data: Dict[str, Any],
    *,
    logo_path: Optional[str] = None,
    template: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """优先 explicit logo → form logo → 公司配置 → template logo_path。"""
    for candidate in (
        logo_path,
        form_data.get("logo_path"),
    ):
        p = (candidate or "").strip()
        if p and Path(p).exists():
            return p

    company = _extract_tds_company_name(form_data)
    resolved = resolve_company_logo_path(company, preferred_path=logo_path)
    if resolved:
        return resolved

    if template:
        tp = (template.get("logo_path") or "").strip()
        if tp and Path(tp).exists():
            return tp
    return None


def prepare_tds_export(
    form_data: Dict[str, Any],
    *,
    logo_path: Optional[str] = None,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[str]]:
    """返回 (form_data, template, resolved_logo_path)。"""
    template = resolve_tds_export_template(form_data)
    resolved_logo = resolve_logo_for_tds_form_data(
        form_data, logo_path=logo_path, template=template
    )
    return form_data, template, resolved_logo


def export_tds_pdf_from_form_data(
    form_data: Dict[str, Any],
    output_path: str | Path,
    *,
    logo_path: Optional[str] = None,
) -> bool:
    """主界面 / 交付包共用的 TDS PDF 导出 API。"""
    from src.tds_pdf_generator import generate_tds_pdf

    _, template, resolved_logo = prepare_tds_export(form_data, logo_path=logo_path)
    return generate_tds_pdf(
        form_data,
        output_path,
        logo_path=resolved_logo,
        template=template,
    )


def export_tds_word_from_form_data(
    form_data: Dict[str, Any],
    output_path: str | Path,
    *,
    logo_path: Optional[str] = None,
) -> bool:
    """主界面 / 交付包共用的 TDS Word 导出 API。"""
    from src.tds_word_exporter import export_tds_to_word

    _, template, resolved_logo = prepare_tds_export(form_data, logo_path=logo_path)
    return export_tds_to_word(
        form_data,
        output_path,
        logo_path=resolved_logo,
        template=template,
    )
