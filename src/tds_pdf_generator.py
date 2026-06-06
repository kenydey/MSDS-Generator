# -*- coding: utf-8 -*-
"""TDS PDF 导出：ReportLab 纯 Python 构建，对齐参考 PDF 排版"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from src.pdf_chinese_fonts import register_reportlab_chinese_fonts
from src.tds_document_layout import (
    TDS_LAYOUT,
    TDS_SECTION_TITLES,
    extract_section_field_list,
    format_version_line,
    is_preformatted_field_value,
    normalize_section_fields,
)


def _escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _make_paragraph_styles(font_name: str) -> Dict[str, Any]:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle

    return {
        "version": ParagraphStyle(
            "TDSVer",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_version_pt"],
            textColor=colors.HexColor(TDS_LAYOUT["color_version"]),
            alignment=TA_RIGHT,
            leading=11,
        ),
        "doc_title": ParagraphStyle(
            "TDSDocTitle",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_doc_title_pt"],
            alignment=TA_CENTER,
            leading=22,
        ),
        "product_title": ParagraphStyle(
            "TDSProductTitle",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_product_title_pt"],
            alignment=TA_CENTER,
            leading=18,
        ),
        "section_header": ParagraphStyle(
            "TDSSectionHeader",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_section_header_pt"],
            alignment=TA_CENTER,
            leading=14,
        ),
        "field_label": ParagraphStyle(
            "TDSFieldLabel",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_body_pt"],
            alignment=TA_LEFT,
            leading=13,
        ),
        "field_value": ParagraphStyle(
            "TDSFieldValue",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_body_pt"],
            alignment=TA_LEFT,
            leading=13,
        ),
        "field_value_pre": ParagraphStyle(
            "TDSFieldValuePre",
            fontName=font_name,
            fontSize=TDS_LAYOUT["font_body_pt"],
            alignment=TA_LEFT,
            leading=13,
            leftIndent=0,
            firstLineIndent=0,
        ),
    }


def _build_page_header(
    version: str,
    revision_date: str,
    logo: Optional[str | Path],
    styles: Dict[str, Any],
) -> list:
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, Spacer, Table, TableStyle

    flowables: list = []
    content_w = TDS_LAYOUT["content_width_cm"] * cm
    logo_w = TDS_LAYOUT["logo_size_cm"] * cm
    right_w = content_w - logo_w

    version_text = _escape(format_version_line(version, revision_date))

    logo_cell: Any = ""
    if logo and Path(str(logo)).exists():
        try:
            logo_cell = Image(str(logo), width=logo_w, height=logo_w)
            logo_cell.hAlign = "LEFT"
        except Exception:
            logo_cell = ""

    header_tbl = Table(
        [[logo_cell, Paragraph(version_text, styles["version"])]],
        colWidths=[logo_w, right_w],
    )
    header_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (0, 0), (0, 0), "LEFT"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    flowables.append(header_tbl)
    flowables.append(Spacer(1, 0.25 * cm))
    return flowables


def _build_document_title_block(styles: Dict[str, Any]) -> list:
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    content_w = TDS_LAYOUT["content_width_cm"] * cm
    title_tbl = Table(
        [[Paragraph("产品使用说明书 (TDS)", styles["doc_title"])]],
        colWidths=[content_w],
    )
    title_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), TDS_LAYOUT["border_outer_pt"], colors.black),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(TDS_LAYOUT["color_doc_title_bg"])),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return [title_tbl, Spacer(1, 0.15 * cm)]


def _build_product_title_block(product_name: str, styles: Dict[str, Any]) -> list:
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

    content_w = TDS_LAYOUT["content_width_cm"] * cm
    prod_tbl = Table(
        [[Paragraph(_escape(product_name), styles["product_title"])]],
        colWidths=[content_w],
    )
    prod_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return [prod_tbl, Spacer(1, TDS_LAYOUT["section_gap_cm"] * cm)]


def _build_field_value_flowable(val: str, styles: Dict[str, Any]) -> Any:
    """普通段落或预格式化 flowable，保留空格对齐列。"""
    from reportlab.platypus import Paragraph, Preformatted

    if is_preformatted_field_value(val):
        return Preformatted(val, styles["field_value_pre"])
    return Paragraph(_escape(val), styles["field_value"])


def _build_section_table(
    section_title: str,
    fields: List[Dict[str, str]],
    styles: Dict[str, Any],
) -> list:
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Table, TableStyle

    normalized = normalize_section_fields(fields)
    rows = [[Paragraph(_escape(section_title), styles["section_header"])]]
    for item in normalized:
        lbl = (item.get("label") or "").replace("：", "").replace(":", "") or "内容"
        val = (item.get("value") or "").strip() or "无资料"
        rows.append([
            Paragraph(_escape(lbl), styles["field_label"]),
            _build_field_value_flowable(val, styles),
        ])

    col_widths = [TDS_LAYOUT["col_label_cm"] * cm, TDS_LAYOUT["col_content_cm"] * cm]
    tbl = Table(rows, colWidths=col_widths, repeatRows=0)
    style_cmds = [
        ("BOX", (0, 0), (-1, -1), TDS_LAYOUT["border_outer_pt"], colors.black),
        ("INNERGRID", (0, 0), (-1, -1), TDS_LAYOUT["border_inner_pt"], colors.black),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TDS_LAYOUT["color_section_header_bg"])),
        ("SPAN", (0, 0), (-1, 0)),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if len(rows) > 1:
        style_cmds.append(
            ("BACKGROUND", (0, 1), (0, -1), colors.HexColor(TDS_LAYOUT["color_field_label_bg"]))
        )
    tbl.setStyle(TableStyle(style_cmds))
    return [tbl]


def _build_all_sections_continuous(sections: Dict[str, Any], styles: Dict[str, Any]) -> list:
    from reportlab.lib.units import cm
    from reportlab.platypus import Spacer

    story: list = []
    for i, title in enumerate(TDS_SECTION_TITLES, start=1):
        key = f"section{i}"
        field_list = extract_section_field_list(sections, key)
        story.extend(_build_section_table(title, field_list, styles))
        if i < len(TDS_SECTION_TITLES):
            story.append(Spacer(1, TDS_LAYOUT["section_gap_cm"] * cm))
    return story


def generate_tds_pdf(
    data: Dict[str, Any],
    output_path: str | Path,
    logo_path: Optional[str | Path] = None,
) -> bool:
    """
    导出 TDS 为 PDF。

    :param data: collect_tds_form_data 格式
    :param output_path: 输出路径
    :param logo_path: 公司 Logo 路径
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate
    except ImportError:
        raise RuntimeError("请先安装: pip install reportlab")

    output_path = Path(output_path)
    product_name = (data.get("productName") or "产品名称").strip()
    version = (data.get("version") or "1.0").strip()
    revision_date = (data.get("revisionDate") or "").strip()
    sections = data.get("sections") or {}
    logo = logo_path or data.get("logo_path")

    font_name, _ = register_reportlab_chinese_fonts()
    styles = _make_paragraph_styles(font_name)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=TDS_LAYOUT["margin_lr_cm"] * cm,
        rightMargin=TDS_LAYOUT["margin_lr_cm"] * cm,
        topMargin=TDS_LAYOUT["margin_top_cm"] * cm,
        bottomMargin=TDS_LAYOUT["margin_bottom_cm"] * cm,
    )

    story: list = []
    story.extend(_build_page_header(version, revision_date, logo, styles))
    story.extend(_build_document_title_block(styles))
    story.extend(_build_product_title_block(product_name, styles))
    story.extend(_build_all_sections_continuous(sections, styles))

    doc.build(story)
    return True
