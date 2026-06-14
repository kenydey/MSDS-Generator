# -*- coding: utf-8 -*-
"""Word 导出：生成带页眉页脚的 MSDS 文档（增强版）"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple
import os

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn, nsdecls
    from docx.shared import Inches, Pt, RGBColor
except ImportError:
    Document = None
    WD_ALIGN_PARAGRAPH = None
    OxmlElement = parse_xml = None
    qn = nsdecls = None
    Inches = Pt = RGBColor = None

# 表格样式颜色（与 HTML 一致）
COLOR_SECTION_HEADER = "EEEEEE"
COLOR_FIELD_LABEL = "F5F5F5"
COLOR_VALUE = "FFFFFF"


def _cell_shading(cell, fill_hex: str) -> None:
    """为单元格设置底色。fill_hex 如 'EEEEEE'，不含 #。"""
    try:
        tcpr = cell._tc.get_or_add_tcPr()
        shd = parse_xml(
            '<w:shd ' + nsdecls("w") + ' w:fill="' + fill_hex + '" w:val="clear"/>'
        )
        tcpr.append(shd)
    except Exception:
        pass


def export_to_word(
    content: str | dict[str, Any] | list[str],
    output_path: str | Path,
    *,
    file_name: str = "",
    logo_path: str | Path | None = None,
    title: str = "",
    version: str = "",
    revision_date: str = "",
) -> bool:
    """
    导出内容到 Word 文档，页眉含 logo/版本号/更新时间，页脚为 第X页/总共 XX 页。

    :param content: 内容（str/dict/list）
    :param output_path: 输出路径
    :param file_name: 页眉用文件名（默认输出文件名）
    :param logo_path: 页眉左侧公司 logo 路径
    :param title: 文档标题
    :param version: 版本号
    :param revision_date: 更新时间（如 2025-01-24）
    :return: 是否成功
    """
    if Document is None:
        raise RuntimeError("请先安装: pip install python-docx")

    output_path = Path(output_path)
    if not file_name:
        file_name = output_path.stem

    doc = Document()
    _setup_header_footer(
        doc,
        file_name=file_name,
        logo_path=logo_path,
        version=version or "1.0",
        revision_date=revision_date or datetime.now().strftime("%Y-%m-%d"),
    )

    # 添加标题（如果有）
    if title:
        title_para = doc.add_heading(title, level=1)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 添加内容
    if isinstance(content, str):
        _add_text_content(doc, content)
    elif isinstance(content, dict):
        _add_dict_content(doc, content)
    elif isinstance(content, list):
        for para in content:
            doc.add_paragraph(str(para))
    else:
        doc.add_paragraph(str(content))

    try:
        doc.save(str(output_path))
        return True
    except Exception:
        return False


def _setup_header_footer(
    doc: "Document",
    *,
    file_name: str = "",
    logo_path: str | Path | None = None,
    version: str = "",
    revision_date: str = "",
    sds_number: str = "",
    footer_text: str = "",
    product_name: str = "",
    logo_position: str = "居右",
    product_version_position: str = "居左",
) -> None:
    """页眉：Logo 与产品名称/版本号按 logo_position、product_version_position 放置；页脚：自定义文字 + 第X页/总共 XX 页。"""
    section = doc.sections[0]
    header = section.header
    for para in header.paragraphs:
        para.clear()
    # 清空默认表格
    for t in list(header.tables):
        try:
            t._t.getparent().remove(t._t)
        except Exception:
            pass

    pv_text = (
        f"品名：{product_name or '产品名称'}\n"
        f"SDS编号：{sds_number or '—'}\n"
        f"修订日期：{revision_date or '—'}"
    )
    pos_map = {"居左": WD_ALIGN_PARAGRAPH.LEFT, "居中": WD_ALIGN_PARAGRAPH.CENTER, "居右": WD_ALIGN_PARAGRAPH.RIGHT}
    logo_align = pos_map.get(logo_position, WD_ALIGN_PARAGRAPH.RIGHT)
    pv_align = pos_map.get(product_version_position, WD_ALIGN_PARAGRAPH.LEFT)

    try:
        tbl = header.add_table(rows=1, cols=3, width=Inches(7.4))
    except TypeError:
        tbl = header.add_table(rows=1, cols=3)
    tbl.columns[0].width = Inches(2.2)
    tbl.columns[1].width = Inches(3.0)
    tbl.columns[2].width = Inches(2.2)
    tbl.allow_autofit = False
    cells = tbl.rows[0].cells
    idx_map = {"居左": 0, "居中": 1, "居右": 2}
    logo_idx = idx_map.get(logo_position, 2)
    pv_idx = idx_map.get(product_version_position, 0)

    def set_cell_para(cell, text: str, align, add_picture_path: str | None = None):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = align
        if add_picture_path and Path(add_picture_path).exists():
            try:
                r = p.add_run()
                r.add_picture(add_picture_path, width=Inches(1.2))
            except Exception:
                r = p.add_run(text)
                r.font.size = Pt(9)
                r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        else:
            r = p.add_run(text)
            r.font.size = Pt(9)
            r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    logo_path_str = str(logo_path) if logo_path else ""
    for i in range(3):
        if i == logo_idx and logo_path_str:
            set_cell_para(cells[i], "", logo_align, logo_path_str)
        elif i == pv_idx:
            set_cell_para(cells[i], pv_text, pv_align)
        else:
            set_cell_para(cells[i], "", WD_ALIGN_PARAGRAPH.LEFT)

    footer = section.footer
    footer_para = footer.paragraphs[0]
    footer_para.clear()
    footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if footer_text and footer_text.strip():
        run_footer = footer_para.add_run(footer_text.strip())
        run_footer.font.size = Pt(9)
        run_footer.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
        footer_para.add_run("  |  ")
    _add_page_number_field(footer_para)


def _add_page_number_field(paragraph) -> None:
    """页脚：第X页/总共 XX 页"""
    def r(t: str):
        run = paragraph.add_run(t)
        run.font.size = Pt(10)
        return run

    r("第 ")

    run2 = paragraph.add_run()
    for tag, attr, val in [
        ("w:fldChar", "w:fldCharType", "begin"),
        ("w:instrText", "xml:space", "preserve"),
        ("w:fldChar", "w:fldCharType", "end"),
    ]:
        el = OxmlElement(tag)
        el.set(qn(attr), val)
        if tag == "w:instrText":
            el.text = "PAGE"
        run2._r.append(el)
    run2.font.size = Pt(10)

    r(" 页 / 总共 ")

    run4 = paragraph.add_run()
    for tag, attr, val in [
        ("w:fldChar", "w:fldCharType", "begin"),
        ("w:instrText", "xml:space", "preserve"),
        ("w:fldChar", "w:fldCharType", "end"),
    ]:
        el = OxmlElement(tag)
        el.set(qn(attr), val)
        if tag == "w:instrText":
            el.text = "NUMPAGES"
        run4._r.append(el)
    run4.font.size = Pt(10)

    r(" 页")


def _add_text_content(doc: "Document", text: str) -> None:
    """添加文本内容，按换行符分割为段落"""
    for line in text.split("\n"):
        line = line.strip()
        if line:
            doc.add_paragraph(line)


def _add_dict_content(doc: "Document", data: dict[str, Any]) -> None:
    """添加字典内容为表格，表头加粗+底色"""
    if not data:
        return

    try:
        table = doc.add_table(rows=1, cols=2, width=Inches(6))
    except TypeError:
        table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    header_cells = table.rows[0].cells
    header_cells[0].text = "字段"
    header_cells[1].text = "值"
    for c in header_cells:
        c.paragraphs[0].runs[0].font.bold = True
        _cell_shading(c, COLOR_FIELD_LABEL)
    for key, value in data.items():
        row_cells = table.add_row().cells
        row_cells[0].text = str(key)
        row_cells[1].text = str(value) if value is not None else ""
        _cell_shading(row_cells[0], COLOR_FIELD_LABEL)
        _cell_shading(row_cells[1], COLOR_VALUE)


SECTION_TITLES = [
    "第一部分 化学品及企业标识",
    "第二部分 危险性概述",
    "第三部分 组成/成分信息",
    "第四部分 急救措施",
    "第五部分 消防措施",
    "第六部分 泄漏应急措施",
    "第七部分 操作处置与储存",
    "第八部分 接触控制和个体防护",
    "第九部分 理化性质",
    "第十部分 稳定性和反应性",
    "第十一部分 毒理学信息",
    "第十二部分 生态学信息",
    "第十三部分 废弃处置",
    "第十四部分 运输信息",
    "第十五部分 法规信息",
    "第十六部分 其他信息",
]


def _get_chinese_font_name(template: dict[str, Any] | None) -> str | None:
    """从模板解析中文字体名（用于 docx run.font.name）。优先 template.font_cn，否则默认 simsun -> 宋体。"""
    try:
        from src.template_manager import FONT_FILE_TO_NAME, resolve_font_path
        font_cn = ((template or {}).get("font_cn") or "").strip()
        if not font_cn:
            font_cn = "simsun.ttc"
        if resolve_font_path(font_cn) is None and not font_cn.lower().endswith((".ttf", ".ttc")):
            font_name = font_cn  # 已是字体名
        else:
            font_name = FONT_FILE_TO_NAME.get(font_cn.lower(), font_cn) if font_cn.lower().endswith((".ttf", ".ttc")) else font_cn
        return font_name or None
    except Exception:
        return None


def _apply_template_to_document(doc: "Document", template: dict[str, Any]) -> None:
    """根据模板设置页面尺寸、页边距；可选设置默认字体（Normal 样式）。"""
    if not template or Inches is None:
        return
    try:
        section = doc.sections[0]
        for key, attr in [
            ("page_margin_top", "top_margin"),
            ("page_margin_bottom", "bottom_margin"),
            ("page_margin_left", "left_margin"),
            ("page_margin_right", "right_margin"),
        ]:
            val = (template.get(key) or "").strip() or "1.0"
            try:
                setattr(section, attr, Inches(float(val)))
            except (TypeError, ValueError):
                pass
        w = (template.get("page_width") or "").strip() or "8.27"
        h = (template.get("page_height") or "").strip() or "11.69"
        try:
            section.page_width = Inches(float(w))
            section.page_height = Inches(float(h))
        except (TypeError, ValueError):
            pass
        # 设置正文默认字体：font_cn 可能是文件名(simsun.ttc)或字体名(宋体)
        font_name = _get_chinese_font_name(template)
        if font_name:
            try:
                doc.styles["Normal"].font.name = font_name
            except Exception:
                pass
    except Exception:
        pass


def export_msds_to_word(
    msds_data: dict[str, Any],
    output_path: str | Path,
    *,
    logo_path: str | Path | None = None,
    template: dict[str, Any] | None = None,
) -> bool:
    """
    导出 MSDS 表单数据为 Word。页眉：公司 logo（左）、版本号、更新时间（右）；
    页脚：可选自定义文字 + 第X页/总共 XX 页。若传入 template，则应用页面尺寸、页边距、Logo、页脚文字、字体。
    """
    if Document is None:
        raise RuntimeError("请先安装: pip install python-docx")

    output_path = Path(output_path)
    product_name = msds_data.get("productName") or "产品名称"
    version = str(msds_data.get("version") or "1.0").strip()
    revision_date = (msds_data.get("revisionDate") or "").strip()
    if not revision_date:
        revision_date = datetime.now().strftime("%Y-%m-%d")
    sds_number = ""
    try:
        from src.pdf_import_constants import resolve_section_field
        s1 = (msds_data.get("sections") or {}).get("section1") or []
        sds_number = resolve_section_field(s1, "SDS编号")
    except ImportError:
        pass

    # Logo：模板优先，其次参数，其次 msds_data
    logo = None
    if template and (template.get("logo_path") or "").strip():
        logo = Path((template.get("logo_path") or "").strip())
    if not logo or not logo.exists():
        logo = logo_path or msds_data.get("logo_path")
    logo = Path(logo) if logo else None
    if logo and not logo.exists():
        logo = None

    footer_text = (template.get("footer_text") or "").strip() if template else ""
    logo_position = (template.get("logo_position") or "居右").strip() if template else "居右"
    product_version_position = (template.get("product_version_position") or "居左").strip() if template else "居左"

    doc = Document()
    if template:
        _apply_template_to_document(doc, template)
    _setup_header_footer(
        doc,
        logo_path=logo,
        version=version,
        revision_date=revision_date,
        sds_number=sds_number,
        footer_text=footer_text,
        product_name=product_name,
        logo_position=logo_position,
        product_version_position=product_version_position,
    )

    font_name_cn = _get_chinese_font_name(template)

    # 文档标题
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("安全技术说明书")
    r.bold = True
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    if font_name_cn:
        r.font.name = font_name_cn

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = p2.add_run(product_name)
    r2.bold = True
    r2.font.size = Pt(16)
    r2.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    if font_name_cn:
        r2.font.name = font_name_cn


    def _set_run_font(run, size_pt=10.5):
        if font_name_cn:
            run.font.name = font_name_cn
        run.font.size = Pt(size_pt)
        run.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    sections = msds_data.get("sections") or {}
    for i, st in enumerate(SECTION_TITLES):
        sid = f"section{i + 1}"
        rows = sections.get(sid) or []

        if i > 0:
            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(12)
            sp.paragraph_format.space_after = Pt(6)

        # 第三部分：危险成分表（基本信息 + 3 列成分表）
        if sid == "section3":
            type_val = ""
            hazards: List[Tuple[str, str, str]] = []
            for item in rows:
                label = (item.get("label") or "").strip()
                raw_val = item.get("value")
                value = (str(raw_val or "")).strip()
                if label == "成分行":
                    parts = value.split("\t")
                    ch = (parts[0] if len(parts) > 0 else "").strip()
                    en = (parts[1] if len(parts) > 1 else "").strip()
                    cas = (parts[2] if len(parts) > 2 else "").strip()
                    conc = (parts[3] if len(parts) > 3 else "").strip()
                    if ch or en or cas or conc:
                        name = ch
                        if en:
                            name = f"{name} {en}" if name else en
                        hazards.append((name, cas, conc))
                elif label == "物质/混合物":
                    type_val = value or type_val or "混合物"

            # 部分标题行（合并单元格）
            try:
                title_table = doc.add_table(rows=1, cols=2, width=Inches(6.5))
            except TypeError:
                title_table = doc.add_table(rows=1, cols=2)
            title_table.style = "Table Grid"
            title_table.columns[0].width = Inches(1.6)
            title_table.columns[1].width = Inches(4.9)
            title_row = title_table.rows[0]
            title_row.cells[0].merge(title_row.cells[1])
            tc = title_row.cells[0]
            tc.text = ""
            para = tc.paragraphs[0]
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = para.add_run(st)
            run.bold = True
            _set_run_font(run, 12)
            _cell_shading(tc, COLOR_SECTION_HEADER)

            # 基本信息表：化学品类型 + 化学品名或通用名
            info_items: List[Tuple[str, str]] = []
            if type_val:
                info_items.append(("化学品类型", type_val))
            if product_name:
                info_items.append(("化学品名或通用名", product_name))
            if info_items:
                try:
                    info_table = doc.add_table(rows=len(info_items), cols=2, width=Inches(6.5))
                except TypeError:
                    info_table = doc.add_table(rows=len(info_items), cols=2)
                info_table.style = "Table Grid"
                info_table.columns[0].width = Inches(1.6)
                info_table.columns[1].width = Inches(4.9)
                for idx, (lbl, val) in enumerate(info_items):
                    row = info_table.rows[idx]
                    lc, vc = row.cells[0], row.cells[1]
                    lc.text = ""
                    vc.text = ""
                    lr = lc.paragraphs[0].add_run(lbl)
                    lr.bold = True
                    _set_run_font(lr)
                    vr = vc.paragraphs[0].add_run(val)
                    _set_run_font(vr)
                    _cell_shading(lc, COLOR_FIELD_LABEL)
                    _cell_shading(vc, COLOR_VALUE)

            # 危险成分 3 列表
            num_hazard_rows = max(1, len(hazards))
            try:
                haz_table = doc.add_table(rows=1 + num_hazard_rows, cols=3, width=Inches(6.5))
            except TypeError:
                haz_table = doc.add_table(rows=1 + num_hazard_rows, cols=3)
            haz_table.style = "Table Grid"
            haz_table.columns[0].width = Inches(3.0)
            haz_table.columns[1].width = Inches(1.6)
            haz_table.columns[2].width = Inches(1.9)

            header_row = haz_table.rows[0]
            headers = ["危险组分", "CAS登记号", "浓度（%）或浓度范围"]
            for ci, h in enumerate(headers):
                c = header_row.cells[ci]
                c.text = ""
                hr = c.paragraphs[0].add_run(h)
                hr.bold = True
                _set_run_font(hr)
                _cell_shading(c, COLOR_SECTION_HEADER)

            if hazards:
                for ri, (name, cas, conc) in enumerate(hazards):
                    r = haz_table.rows[1 + ri]
                    vals = [name or "", cas or "", conc or ""]
                    for ci, v in enumerate(vals):
                        cell = r.cells[ci]
                        cell.text = ""
                        vr = cell.paragraphs[0].add_run(v.replace("\r\n", "\n"))
                        _set_run_font(vr)
                        _cell_shading(cell, COLOR_VALUE)
            else:
                r = haz_table.rows[1]
                r.cells[0].text = "无资料"
                _cell_shading(r.cells[0], COLOR_VALUE)
                for ci in (1, 2):
                    r.cells[ci].text = ""
                    _cell_shading(r.cells[ci], COLOR_VALUE)

            doc.add_paragraph()
            continue

        # 第八部分：职业接触限值 5 列表格 + 其余 2 列
        if sid == "section8":
            oel_value = None
            other_rows = []
            for item in rows:
                label = (item.get("label") or "").strip()
                value = item.get("value")
                value = (str(value).strip() if value is not None else "") or ""
                if label == "职业接触限值":
                    oel_value = value
                elif label and value:
                    other_rows.append((label, value))
            # 部分标题行（合并单元格）
            try:
                table = doc.add_table(rows=1, cols=2, width=Inches(6.5))
            except TypeError:
                table = doc.add_table(rows=1, cols=2)
            table.style = "Table Grid"
            table.columns[0].width = Inches(1.6)
            table.columns[1].width = Inches(4.9)
            title_row = table.rows[0]
            title_row.cells[0].merge(title_row.cells[1])
            tc = title_row.cells[0]
            tc.text = ""
            para = tc.paragraphs[0]
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = para.add_run(st)
            run.bold = True
            _set_run_font(run, 12)
            _cell_shading(tc, COLOR_SECTION_HEADER)
            doc.add_paragraph()
            # 职业接触限值 5 列表格
            if oel_value:
                lines = [ln.strip() for ln in oel_value.splitlines() if ln.strip()]
                oel_rows = []
                for ln in lines:
                    parts = [p.strip() for p in ln.split("\t")] + ["", "", "", ""]
                    oel_rows.append(parts[:5])
                if oel_rows:
                    try:
                        oel_table = doc.add_table(rows=1 + len(oel_rows), cols=5, width=Inches(6.5))
                    except TypeError:
                        oel_table = doc.add_table(rows=1 + len(oel_rows), cols=5)
                    oel_table.style = "Table Grid"
                    header_row = oel_table.rows[0]
                    for ci, h in enumerate(["组分名称", "CAS-No.", "限值", "类型", "备注"]):
                        header_row.cells[ci].text = ""
                        hr = header_row.cells[ci].paragraphs[0].add_run(h)
                        hr.bold = True
                        _set_run_font(hr)
                        _cell_shading(header_row.cells[ci], COLOR_SECTION_HEADER)
                    for ri, row_parts in enumerate(oel_rows):
                        r = oel_table.rows[1 + ri]
                        for ci, cell_text in enumerate(row_parts):
                            if ci >= 5:
                                break
                            r.cells[ci].text = ""
                            cr = r.cells[ci].paragraphs[0].add_run((cell_text or "").replace("\r\n", "\n"))
                            _set_run_font(cr)
                            _cell_shading(r.cells[ci], COLOR_VALUE)
                    doc.add_paragraph()
            # 其余字段 2 列表格
            if other_rows:
                try:
                    t2 = doc.add_table(rows=len(other_rows), cols=2, width=Inches(6.5))
                except TypeError:
                    t2 = doc.add_table(rows=len(other_rows), cols=2)
                t2.style = "Table Grid"
                t2.columns[0].width = Inches(1.6)
                t2.columns[1].width = Inches(4.9)
                for idx, (label, value) in enumerate(other_rows):
                    if idx >= len(t2.rows):
                        break
                    r = t2.rows[idx]
                    r.cells[0].text = ""
                    r.cells[1].text = ""
                    lr = r.cells[0].paragraphs[0].add_run(label)
                    lr.bold = True
                    _set_run_font(lr)
                    vr = r.cells[1].paragraphs[0].add_run(value.replace("\r\n", "\n"))
                    _set_run_font(vr)
                    _cell_shading(r.cells[0], COLOR_FIELD_LABEL)
                    _cell_shading(r.cells[1], COLOR_VALUE)
            elif not oel_value:
                try:
                    t2 = doc.add_table(rows=1, cols=2, width=Inches(6.5))
                except TypeError:
                    t2 = doc.add_table(rows=1, cols=2)
                t2.style = "Table Grid"
                t2.rows[0].cells[0].text = ""
                t2.rows[0].cells[1].text = "无资料"
                _cell_shading(t2.rows[0].cells[0], COLOR_FIELD_LABEL)
                _cell_shading(t2.rows[0].cells[1], COLOR_VALUE)
            doc.add_paragraph()
            continue

        # 其余部分：统一 2 列表格
        num_data_rows = max(1, len(rows))
        try:
            table = doc.add_table(rows=1 + num_data_rows, cols=2, width=Inches(6.5))
        except TypeError:
            table = doc.add_table(rows=1 + num_data_rows, cols=2)
        table.style = "Table Grid"
        table.columns[0].width = Inches(1.2)
        table.columns[1].width = Inches(5.3)

        title_row = table.rows[0]
        title_row.cells[0].merge(title_row.cells[1])
        tc = title_row.cells[0]
        tc.text = ""
        para = tc.paragraphs[0]
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = para.add_run(st)
        run.bold = True
        _set_run_font(run, 12)
        _cell_shading(tc, COLOR_SECTION_HEADER)

        for idx, item in enumerate(rows):
            if idx >= num_data_rows:
                break
            label = (item.get("label") or "").strip()
            value = item.get("value")
            value = (str(value).strip() if value is not None else "") or "无资料"

            r = table.rows[1 + idx]
            lc, vc = r.cells[0], r.cells[1]
            lc.text = ""
            vc.text = ""
            lr = lc.paragraphs[0].add_run(label)
            lr.bold = True
            _set_run_font(lr)

            # 第二部分 GHS象形图：将路径渲染为图片（仅使用 PNG，避免 SVG 报错），避免显示绝对路径文本
            if sid == "section2" and label.replace("：", "").replace(":", "").strip() == "GHS象形图":
                pic_para = vc.paragraphs[0]
                img_paths = []
                labels = []
                for ln in str(value or "").splitlines():
                    p = (ln or "").strip()
                    if not p:
                        continue
                    labels.append(os.path.basename(p))
                    base, ext = os.path.splitext(p)
                    # 若为 svg，仅在存在同名 PNG 时使用；否则忽略该路径
                    png_candidate = base + ".png"
                    if os.path.exists(png_candidate):
                        img_paths.append(png_candidate)
                    elif ext.lower() == ".png" and os.path.exists(p):
                        img_paths.append(p)

                added_image = False
                for p_use in img_paths[:8]:
                    try:
                        if os.path.exists(p_use):
                            run_img = pic_para.add_run("")
                            run_img.add_picture(p_use, width=Inches(0.4))
                            added_image = True
                    except Exception:
                        continue
                if not added_image:
                    # 回退为文件名列表（不显示绝对路径）
                    fallback_text = "、".join(labels) if labels else str(value)
                    vr = vc.paragraphs[0].add_run(str(fallback_text).replace("\r\n", "\n"))
                    _set_run_font(vr)
                _cell_shading(lc, COLOR_FIELD_LABEL)
                _cell_shading(vc, COLOR_VALUE)
            else:
                vr = vc.paragraphs[0].add_run(str(value).replace("\r\n", "\n"))
                _set_run_font(vr)
                _cell_shading(lc, COLOR_FIELD_LABEL)
                _cell_shading(vc, COLOR_VALUE)

        if not rows:
            r = table.rows[1]
            r.cells[0].text = ""
            r.cells[1].text = "无资料"
            _cell_shading(r.cells[0], COLOR_FIELD_LABEL)
            _cell_shading(r.cells[1], COLOR_VALUE)

        doc.add_paragraph()

    try:
        doc.save(str(output_path))
        return True
    except Exception:
        return False


def export_ingredient_table_to_word(
    company_name: str,
    product_name: str,
    version: str,
    revision_date: str,
    ingredients: List[Dict[str, Any]],
    physical_props: List[Tuple[str, str]],
    output_path: str | Path,
    *,
    logo_path: str | Path | None = None,
    template: dict[str, Any] | None = None,
    process_text: str | None = None,
) -> bool:
    """
    导出产品成分表为 Word 文档。应用文件模板格式（页眉、页脚、字体、Logo、页边距）。

    :param company_name: 公司名称
    :param product_name: 产品名称
    :param version: 版本号
    :param revision_date: 修订日期
    :param ingredients: 成分列表 [{"chinese_name","english_name","cas_number","concentration"}, ...]
    :param physical_props: 理化性质 [(label, value), ...]
    :param output_path: 输出路径
    :param logo_path: 公司 Logo 路径（可选）
    :param template: 文件模板字典（可选）
    :return: 是否成功
    """
    if Document is None:
        raise RuntimeError("请先安装: pip install python-docx")

    output_path = Path(output_path)
    version = (version or "1.0").strip()
    revision_date = (revision_date or "").strip()
    if not revision_date:
        revision_date = datetime.now().strftime("%Y-%m-%d")

    # Logo：模板优先，其次参数，其次根据公司名查公司配置
    logo = None
    if template and (template.get("logo_path") or "").strip():
        logo = Path((template.get("logo_path") or "").strip())
    if not logo or not logo.exists():
        logo = logo_path
    if (not logo or not Path(logo).exists()) and company_name:
        try:
            from src.company_config_database import CompanyConfigDatabase
            db = CompanyConfigDatabase()
            rec = db.get_by_company_name(company_name.strip())
            if rec and (rec.get("公司Logo") or "").strip():
                lp = Path((rec.get("公司Logo") or "").strip())
                if lp.exists():
                    logo = lp
        except Exception:
            pass
    logo = Path(logo) if logo and Path(logo).exists() else None

    footer_text = (template.get("footer_text") or "").strip() if template else ""
    logo_position = (template.get("logo_position") or "居右").strip() if template else "居右"
    product_version_position = (template.get("product_version_position") or "居左").strip() if template else "居左"

    doc = Document()
    if template:
        _apply_template_to_document(doc, template)
    _setup_header_footer(
        doc,
        logo_path=logo,
        version=version,
        revision_date=revision_date,
        footer_text=footer_text,
        product_name=product_name or "产品名称",
        logo_position=logo_position,
        product_version_position=product_version_position,
    )

    # 标题
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("产品成分表")
    r.bold = True
    r.font.size = Pt(22)

    # 基本信息
    doc.add_paragraph(f"公司名称：{company_name or '-'}")
    doc.add_paragraph(f"产品名称：{product_name or '-'}")
    doc.add_paragraph(f"版本号：{version}")
    doc.add_paragraph(f"修订日期：{revision_date}")
    doc.add_paragraph()

    # 成分列表
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(12)
    run_title = sp.add_run("成分列表")
    run_title.bold = True
    run_title.font.size = Pt(12)
    run_title.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    num_rows = max(1, len(ingredients))
    try:
        ing_table = doc.add_table(rows=1 + num_rows, cols=4, width=Inches(6.5))
    except TypeError:
        ing_table = doc.add_table(rows=1 + num_rows, cols=4)
    ing_table.style = "Table Grid"
    ing_table.columns[0].width = Inches(2.0)
    ing_table.columns[1].width = Inches(2.0)
    ing_table.columns[2].width = Inches(1.5)
    ing_table.columns[3].width = Inches(1.5)
    headers = ["中文名称", "英文名称", "CAS号", "含量比例"]
    for col, h in enumerate(headers):
        c = ing_table.rows[0].cells[col]
        c.text = ""
        hr = c.paragraphs[0].add_run(h)
        hr.bold = True
        hr.font.size = Pt(10.5)
        hr.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        _cell_shading(c, COLOR_SECTION_HEADER)
    for idx, ing in enumerate(ingredients):
        if idx >= num_rows:
            break
        row = ing_table.rows[1 + idx]
        vals = [
            (ing.get("chinese_name") or "").strip(),
            (ing.get("english_name") or "").strip(),
            (ing.get("cas_number") or "").strip(),
            (ing.get("concentration") or "").strip(),
        ]
        for col, v in enumerate(vals):
            c = row.cells[col]
            c.text = v or "-"
            _cell_shading(c, COLOR_VALUE)
    if not ingredients:
        r = ing_table.rows[1]
        for col in range(4):
            r.cells[col].text = "-"
            _cell_shading(r.cells[col], COLOR_VALUE)

    doc.add_paragraph()

    # 理化性质
    if physical_props:
        sp2 = doc.add_paragraph()
        sp2.paragraph_format.space_before = Pt(12)
        run_title2 = sp2.add_run("理化性质")
        run_title2.bold = True
        run_title2.font.size = Pt(12)
        run_title2.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        num_phys = len(physical_props)
        try:
            phys_table = doc.add_table(rows=1 + num_phys, cols=2, width=Inches(6.5))
        except TypeError:
            phys_table = doc.add_table(rows=1 + num_phys, cols=2)
        phys_table.style = "Table Grid"
        phys_table.columns[0].width = Inches(1.6)
        phys_table.columns[1].width = Inches(4.9)
        h0, h1 = phys_table.rows[0].cells[0], phys_table.rows[0].cells[1]
        h0.text = ""
        h1.text = ""
        hr0 = h0.paragraphs[0].add_run("字段")
        hr1 = h1.paragraphs[0].add_run("值")
        hr0.bold = hr1.bold = True
        hr0.font.size = hr1.font.size = Pt(10.5)
        hr0.font.color.rgb = hr1.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        _cell_shading(h0, COLOR_FIELD_LABEL)
        _cell_shading(h1, COLOR_FIELD_LABEL)
        for idx, (label, value) in enumerate(physical_props):
            if idx >= num_phys:
                break
            row = phys_table.rows[1 + idx]
            lc, vc = row.cells[0], row.cells[1]
            lc.text = (label or "").strip() or "-"
            vc.text = (value or "").strip() or "-"
            _cell_shading(lc, COLOR_FIELD_LABEL)
            _cell_shading(vc, COLOR_VALUE)

    # 生产工艺
    if process_text:
        sp3 = doc.add_paragraph()
        sp3.paragraph_format.space_before = Pt(12)
        run_title3 = sp3.add_run("生产工艺")
        run_title3.bold = True
        run_title3.font.size = Pt(12)
        run_title3.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
        for line in str(process_text).splitlines():
            text = line.rstrip()
            if not text:
                continue
            para = doc.add_paragraph()
            pr = para.add_run(text)
            pr.font.size = Pt(10.5)
            pr.font.color.rgb = RGBColor(0x22, 0x22, 0x22)

    try:
        doc.save(str(output_path))
        return True
    except Exception:
        return False
