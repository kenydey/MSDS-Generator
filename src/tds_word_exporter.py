# -*- coding: utf-8 -*-
"""TDS Word 导出：python-docx 生成 .docx，排版对齐 PDF"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from src.pdf_chinese_fonts import apply_docx_run_font, resolve_docx_font_name
from src.tds_document_layout import (
    TDS_LAYOUT,
    TDS_SECTION_TITLES,
    extract_section_field_list,
    format_version_line,
    is_preformatted_field_value,
    normalize_section_items,
)
from src.tds_table_model import is_table_field

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Cm, Pt
except ImportError:
    Document = None

_VERSION_COLOR_RGB = (102, 102, 102)


def _pt_to_ooxml_sz(pt: float) -> str:
    """OOXML 边框 sz 为 1/8 pt。"""
    return str(int(round(pt * 8)))


def _cm_to_twips(cm: float) -> int:
    """厘米转 OOXML dxa（twips）。"""
    return int(round(cm / 2.54 * 1440))


def _set_table_fixed_columns(tbl, col_widths_cm: List[float]) -> None:
    """写入 OOXML 固定列宽，使 Word 与 PDF 列比一致。"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    col_twips = [_cm_to_twips(w) for w in col_widths_cm]
    total_twips = sum(col_twips)

    tbl.autofit = False
    try:
        tbl.width = Cm(sum(col_widths_cm))
    except Exception:
        pass

    tbl_el = tbl._tbl
    tbl_pr = tbl_el.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl_el.insert(0, tbl_pr)

    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.insert(0, tbl_w)
    tbl_w.set(qn("w:w"), str(total_twips))
    tbl_w.set(qn("w:type"), "dxa")

    tbl_layout = tbl_pr.find(qn("w:tblLayout"))
    if tbl_layout is None:
        tbl_layout = OxmlElement("w:tblLayout")
        tbl_pr.append(tbl_layout)
    tbl_layout.set(qn("w:type"), "fixed")

    tbl_grid = tbl_el.find(qn("w:tblGrid"))
    if tbl_grid is not None:
        for i, grid_col in enumerate(tbl_grid.findall(qn("w:gridCol"))):
            if i < len(col_twips):
                grid_col.set(qn("w:w"), str(col_twips[i]))

    for tr in tbl_el.findall(qn("w:tr")):
        col_idx = 0
        for tc in tr.findall(qn("w:tc")):
            tc_pr = tc.get_or_add_tcPr()
            span = 1
            grid_span = tc_pr.find(qn("w:gridSpan"))
            if grid_span is not None:
                span = int(grid_span.get(qn("w:val")) or 1)
            width = sum(col_twips[col_idx : col_idx + span])
            col_idx += span

            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")


def _cell_shading(cell, fill_hex: str) -> None:
    try:
        tcpr = cell._tc.get_or_add_tcPr()
        shd = parse_xml(
            f'<w:shd {nsdecls("w")} w:fill="{fill_hex}" w:val="clear"/>'
        )
        tcpr.append(shd)
    except Exception:
        pass


def _set_cell_border(cell, sz_pt: float = 2) -> None:
    sz = _pt_to_ooxml_sz(sz_pt)
    try:
        tc = cell._tc
        tcpr = tc.get_or_add_tcPr()
        borders = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="000000"/>'
            f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="000000"/>'
            f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="000000"/>'
            f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="000000"/>'
            "</w:tcBorders>"
        )
        tcpr.append(borders)
    except Exception:
        pass


def _set_table_borders(tbl, outer_pt: float, inner_pt: float) -> None:
    """设置表格外框与内网格边框。"""
    outer_sz = _pt_to_ooxml_sz(outer_pt)
    inner_sz = _pt_to_ooxml_sz(inner_pt)
    try:
        tbl_el = tbl._tbl
        tbl_pr = tbl_el.tblPr
        if tbl_pr is None:
            tbl_pr = parse_xml(f"<w:tblPr {nsdecls('w')}/>")
            tbl_el.insert(0, tbl_pr)
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="{outer_sz}" w:space="0" w:color="000000"/>'
            f'<w:left w:val="single" w:sz="{outer_sz}" w:space="0" w:color="000000"/>'
            f'<w:bottom w:val="single" w:sz="{outer_sz}" w:space="0" w:color="000000"/>'
            f'<w:right w:val="single" w:sz="{outer_sz}" w:space="0" w:color="000000"/>'
            f'<w:insideH w:val="single" w:sz="{inner_sz}" w:space="0" w:color="000000"/>'
            f'<w:insideV w:val="single" w:sz="{inner_sz}" w:space="0" w:color="000000"/>'
            "</w:tblBorders>"
        )
        tbl_pr.append(borders)
    except Exception:
        pass


def _clear_cell_text(cell) -> None:
    cell.text = ""


def _write_cell_paragraph(cell, text: str, font_name: str, size_pt: float, *, align, color_rgb=None) -> None:
    _clear_cell_text(cell)
    p = cell.paragraphs[0]
    p.alignment = align
    run = p.add_run(text)
    apply_docx_run_font(run, font_name, size_pt, color_rgb=color_rgb, bold=False)


def _set_run_preserve_spaces(run) -> None:
    """OOXML xml:space=preserve，保留连续空格。"""
    from docx.oxml.ns import qn

    t_elem = run._element.find(qn("w:t"))
    if t_elem is not None:
        t_elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _write_preformatted_cell_paragraph(
    cell,
    text: str,
    font_name: str,
    size_pt: float,
    *,
    align,
) -> None:
    """预格式化文本：保留空格与换行。"""
    _clear_cell_text(cell)
    p = cell.paragraphs[0]
    p.alignment = align
    lines = text.split("\n")
    for i, line in enumerate(lines):
        run = p.add_run(line)
        apply_docx_run_font(run, font_name, size_pt, bold=False)
        _set_run_preserve_spaces(run)
        if i < len(lines) - 1:
            br_run = p.add_run()
            br_run.add_break()


def _write_nested_block_table(
    cell,
    block: Dict[str, Any],
    font_name: str,
    size_pt: float,
) -> None:
    columns = block.get("columns") or []
    n_cols = max(len(columns), 1)
    data_rows = block.get("rows") or []
    n_rows = 1 + len(data_rows)

    content_cm = TDS_LAYOUT["col_content_cm"]
    param_cm = min(3.5, content_cm * 0.28)
    value_cm = (content_cm - param_cm) / n_cols
    col_widths = [param_cm] + [value_cm] * n_cols

    nested = cell.add_table(rows=n_rows, cols=1 + n_cols)
    nested.alignment = WD_TABLE_ALIGNMENT.LEFT
    nested.autofit = False

    header = nested.rows[0]
    _write_cell_paragraph(
        header.cells[0], "参数", font_name, size_pt, align=WD_ALIGN_PARAGRAPH.LEFT
    )
    for i, col_name in enumerate(columns):
        _write_cell_paragraph(
            header.cells[i + 1], str(col_name), font_name, size_pt, align=WD_ALIGN_PARAGRAPH.CENTER
        )
    _cell_shading(header.cells[0], TDS_LAYOUT["color_section_header_bg"].lstrip("#"))
    for i in range(len(columns)):
        _cell_shading(header.cells[i + 1], TDS_LAYOUT["color_section_header_bg"].lstrip("#"))

    for r_idx, row in enumerate(data_rows, start=1):
        tr = nested.rows[r_idx]
        _write_cell_paragraph(
            tr.cells[0], str(row.get("label") or ""), font_name, size_pt, align=WD_ALIGN_PARAGRAPH.LEFT
        )
        values = row.get("values") or []
        for c_idx in range(n_cols):
            val = str(values[c_idx]) if c_idx < len(values) else ""
            _write_cell_paragraph(
                tr.cells[c_idx + 1], val, font_name, size_pt, align=WD_ALIGN_PARAGRAPH.LEFT
            )

    _set_table_borders(nested, TDS_LAYOUT["border_inner_pt"], TDS_LAYOUT["border_inner_pt"])
    _set_table_fixed_columns(nested, col_widths)


def _write_nested_table_cell(
    cell,
    table_data: Dict[str, Any],
    font_name: str,
    size_pt: float,
) -> None:
    _clear_cell_text(cell)
    blocks = table_data.get("blocks") or []
    footer = (table_data.get("footer_text") or "").strip()

    for i, block in enumerate(blocks):
        title = (block.get("title") or "").strip()
        if title:
            p = cell.add_paragraph()
            run = p.add_run(title)
            apply_docx_run_font(run, font_name, size_pt, bold=True)
        _write_nested_block_table(cell, block, font_name, size_pt)
        if i < len(blocks) - 1:
            cell.add_paragraph()

    if footer:
        p = cell.add_paragraph()
        run = p.add_run(footer)
        apply_docx_run_font(run, font_name, size_pt, bold=False)


def _write_item_value_cell(
    val_cell,
    item: Dict[str, Any],
    font_name: str,
    size_pt: float,
) -> None:
    if is_table_field(item):
        _write_nested_table_cell(val_cell, item.get("table") or {}, font_name, size_pt)
        return
    val = (item.get("value") or "").strip() or "无资料"
    if is_preformatted_field_value(val):
        _write_preformatted_cell_paragraph(
            val_cell, val, font_name, size_pt, align=WD_ALIGN_PARAGRAPH.LEFT
        )
    else:
        _write_cell_paragraph(
            val_cell, val, font_name, size_pt, align=WD_ALIGN_PARAGRAPH.LEFT
        )


def _build_section_table(
    doc: "Document",
    section_title: str,
    fields: List[Dict[str, Any]],
    font_name: str,
) -> None:
    normalized = normalize_section_items(fields)

    tbl = doc.add_table(rows=1 + len(normalized), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(TDS_LAYOUT["col_label_cm"])
    tbl.columns[1].width = Cm(TDS_LAYOUT["col_content_cm"])

    header_cells = tbl.rows[0].cells
    merged = header_cells[0].merge(header_cells[1])
    _write_cell_paragraph(
        merged,
        section_title,
        font_name,
        TDS_LAYOUT["font_section_header_pt"],
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    _cell_shading(merged, TDS_LAYOUT["color_section_header_bg"].lstrip("#"))

    for idx, item in enumerate(normalized, start=1):
        lbl = (item.get("label") or "").replace("：", "").replace(":", "") or "内容"
        row = tbl.rows[idx]
        lbl_cell, val_cell = row.cells[0], row.cells[1]
        _write_cell_paragraph(
            lbl_cell, lbl, font_name, TDS_LAYOUT["font_body_pt"], align=WD_ALIGN_PARAGRAPH.LEFT
        )
        _write_item_value_cell(val_cell, item, font_name, TDS_LAYOUT["font_body_pt"])
        _cell_shading(lbl_cell, TDS_LAYOUT["color_field_label_bg"].lstrip("#"))
        lbl_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
        val_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP

    _set_table_borders(tbl, TDS_LAYOUT["border_outer_pt"], TDS_LAYOUT["border_inner_pt"])
    _set_table_fixed_columns(
        tbl,
        [TDS_LAYOUT["col_label_cm"], TDS_LAYOUT["col_content_cm"]],
    )


def _build_page_header(
    doc: "Document",
    version: str,
    revision_date: str,
    logo: Optional[str | Path],
    font_name: str,
) -> None:
    logo_w = TDS_LAYOUT["logo_size_cm"]
    content_w = TDS_LAYOUT["content_width_cm"]
    right_w = content_w - logo_w

    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl.autofit = False
    tbl.columns[0].width = Cm(logo_w)
    tbl.columns[1].width = Cm(right_w)

    left_cell, right_cell = tbl.rows[0].cells[0], tbl.rows[0].cells[1]
    left_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    right_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP

    _clear_cell_text(left_cell)
    if logo and Path(str(logo)).exists():
        try:
            p = left_cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run()
            run.add_picture(str(logo), width=Cm(logo_w), height=Cm(logo_w))
        except Exception:
            pass

    version_text = format_version_line(version, revision_date)
    _write_cell_paragraph(
        right_cell,
        version_text,
        font_name,
        TDS_LAYOUT["font_version_pt"],
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        color_rgb=_VERSION_COLOR_RGB,
    )
    _set_table_fixed_columns(tbl, [logo_w, right_w])

    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Pt(6)


def _build_document_title_block(doc: "Document", font_name: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(TDS_LAYOUT["content_width_cm"])

    cell = tbl.rows[0].cells[0]
    _write_cell_paragraph(
        cell,
        "产品使用说明书 (TDS)",
        font_name,
        TDS_LAYOUT["font_doc_title_pt"],
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    _cell_shading(cell, TDS_LAYOUT["color_doc_title_bg"].lstrip("#"))
    _set_cell_border(cell, TDS_LAYOUT["border_outer_pt"])
    _set_table_fixed_columns(tbl, [TDS_LAYOUT["content_width_cm"]])

    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Pt(4)


def _build_product_title_block(doc: "Document", product_name: str, font_name: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(TDS_LAYOUT["content_width_cm"])

    cell = tbl.rows[0].cells[0]
    _write_cell_paragraph(
        cell,
        product_name,
        font_name,
        TDS_LAYOUT["font_product_title_pt"],
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    _set_cell_border(cell, 1)
    _set_table_fixed_columns(tbl, [TDS_LAYOUT["content_width_cm"]])

    gap = doc.add_paragraph()
    gap.paragraph_format.space_after = Cm(TDS_LAYOUT["section_gap_cm"])


def _build_all_sections_continuous(
    doc: "Document",
    sections: Dict[str, Any],
    font_name: str,
) -> None:
    for i, title in enumerate(TDS_SECTION_TITLES, start=1):
        key = f"section{i}"
        field_list = extract_section_field_list(sections, key)
        _build_section_table(doc, title, field_list, font_name)
        if i < len(TDS_SECTION_TITLES):
            gap = doc.add_paragraph()
            gap.paragraph_format.space_after = Cm(TDS_LAYOUT["section_gap_cm"])


def export_tds_to_word(
    data: Dict[str, Any],
    output_path: str | Path,
    logo_path: Optional[str | Path] = None,
    template: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    导出 TDS 为 Word (.docx)。

    :param data: collect_tds_form_data 格式
    :param output_path: 输出路径
    :param logo_path: 公司 Logo 路径
    :param template: 文件模板（可选：页边距、中文字体、logo_path）
    """
    if Document is None:
        raise RuntimeError("请先安装: pip install python-docx")

    from src.tds_template_utils import (
        margins_cm_from_template,
        resolve_font_candidates_from_template,
    )

    output_path = Path(output_path)
    product_name = (data.get("productName") or "产品名称").strip()
    version = (data.get("version") or "1.0").strip()
    revision_date = (data.get("revisionDate") or "").strip()
    sections = data.get("sections") or {}
    logo = logo_path or data.get("logo_path")
    if not logo and template:
        tp = (template.get("logo_path") or "").strip()
        if tp and Path(tp).exists():
            logo = tp

    font_candidates = resolve_font_candidates_from_template(template)
    font_name = resolve_docx_font_name(extra_candidates=font_candidates)

    doc = Document()
    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    margins = margins_cm_from_template(template)
    section.top_margin = Cm(margins["top"])
    section.bottom_margin = Cm(margins["bottom"])
    section.left_margin = Cm(margins["left"])
    section.right_margin = Cm(margins["right"])

    _build_page_header(doc, version, revision_date, logo, font_name)
    _build_document_title_block(doc, font_name)
    _build_product_title_block(doc, product_name, font_name)
    _build_all_sections_continuous(doc, sections, font_name)

    doc.save(str(output_path))
    return True
