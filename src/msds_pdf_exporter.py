# -*- coding: utf-8 -*-
"""MSDS PDF导出器：三层降级策略 (ReportLab → pdfkit → FPDF)"""

from __future__ import annotations

import base64
import os
import platform
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as _xml_escape

# MSDS标准16部分定义（GB/T 16483-2008）
from src.pdf_import_constants import get_export_sections

MSDS_SECTIONS = get_export_sections()

# 项目根目录（用于字体路径解析）
_PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 字体配置（使用项目实际存在的字体）
FONT_CONFIG = {
    'reportlab': {
        'primary': str(_PROJECT_ROOT / "fonts" / "simsun.ttc"),
        'bold': str(_PROJECT_ROOT / "fonts" / "simsunb.ttf"),
        'fallback': 'Helvetica'
    },
    'pdfkit': {
        'css_font_family': "'SimSun', 'Microsoft YaHei', sans-serif"
    },
    'fpdf': {
        'font': 'Arial',
        'chinese_support': True
    }
}


class MSDSPDFExporter:
    """MSDS PDF导出器，支持三层降级策略"""
    
    def __init__(
        self,
        msds_data: dict,
        output_path: str,
        company_logo_path: Optional[str] = None,
        font_path: Optional[str] = None,
        template: Optional[Dict[str, Any]] = None,
    ):
        """
        初始化PDF导出器
        
        :param msds_data: MSDS数据字典
        :param output_path: 输出PDF路径
        :param company_logo_path: 公司LOGO路径（可选）
        :param font_path: 中文字体路径（可选）
        :param template: 文件模板字典（可选，含 logo_path、footer_text、页面尺寸、font_cn 等）
        """
        self.msds_data = msds_data
        self.output_path = Path(output_path)
        self.company_logo_path = company_logo_path
        self.template = template or {}
        self.font_path = font_path or FONT_CONFIG['reportlab']['primary']
        if self.font_path and not Path(self.font_path).is_absolute():
            self.font_path = str(_PROJECT_ROOT / self.font_path.lstrip("./"))
        
        # 检测可用引擎
        self.available_engines = self._detect_available_engines()
        self.selected_engine = self._select_best_engine()
        self.fallback_used = False
        
    def _detect_available_engines(self) -> Dict[str, bool]:
        """检测并返回可用引擎及其状态"""
        engines = {}
        
        # 检测ReportLab
        engines['reportlab'] = self._check_reportlab()
        
        # 检测pdfkit
        engines['pdfkit'] = self._check_pdfkit()
        
        # 检测FPDF
        engines['fpdf'] = self._check_fpdf()
        
        return engines
    
    def _check_reportlab(self) -> bool:
        """检查ReportLab是否可用"""
        try:
            import reportlab
            # ReportLab 3.6.0+ 支持，但即使旧版本也可以使用
            # 只要能够导入就认为可用
            return True
        except ImportError:
            return False
    
    def _check_pdfkit(self) -> bool:
        """检查pdfkit和wkhtmltopdf是否可用"""
        try:
            import pdfkit
            # 检查wkhtmltopdf是否可用
            try:
                result = subprocess.run(
                    ['wkhtmltopdf', '--version'],
                    capture_output=True,
                    timeout=2
                )
                return result.returncode == 0
            except (FileNotFoundError, subprocess.TimeoutExpired):
                # 尝试查找wkhtmltopdf路径
                if hasattr(pdfkit.configuration, 'wkhtmltopdf'):
                    return os.path.exists(pdfkit.configuration.wkhtmltopdf)
        except ImportError:
            pass
        return False
    
    def _check_fpdf(self) -> bool:
        """检查FPDF是否可用"""
        try:
            # fpdf2是新版本库名，fpdf是旧版本
            try:
                from fpdf2 import FPDF
                return True
            except ImportError:
                # 尝试旧版本库名
                from fpdf import FPDF
                return True
        except ImportError:
            return False
    
    def _resolve_chinese_font_path(self) -> Optional[Tuple[Path, bool]]:
        """
        按优先级解析中文字体路径。
        返回 (Path, is_ttc) 或 None。is_ttc 表示是否为 TTC 字体集合（需 subfontIndex=0）。
        """
        base = _PROJECT_ROOT

        # 1. 传入的 font_path 或 template 中的 font_path / font_cn_path / font_cn
        candidates: List[Path] = []
        if self.font_path:
            p = Path(self.font_path)
            if not p.is_absolute():
                p = base / p.as_posix().lstrip("./")
            if p.exists():
                candidates.append(p)
        for key in ("font_path", "font_cn_path"):
            v = (self.template.get(key) or "").strip()
            if v:
                p = Path(v)
                if not p.is_absolute():
                    p = base / p.as_posix().lstrip("./")
                if p.exists():
                    candidates.append(p)
        font_cn = (self.template.get("font_cn") or "").strip()
        if font_cn:
            try:
                from src.template_manager import resolve_font_path
                fp = resolve_font_path(font_cn)
                if fp and fp.exists():
                    candidates.append(fp)
            except ImportError:
                pass
        for p in candidates:
            return (p, p.suffix.lower() == ".ttc")

        # 2. 项目根目录 fonts/（优先 simsun.ttc）
        for name in ("simsun.ttc", "SimSun.ttf", "simsun.ttf", "msyh.ttc", "simsunb.ttf"):
            fp = base / "fonts" / name
            if fp.exists():
                return (fp, fp.suffix.lower() == ".ttc")

        # 3. Windows 系统字体
        if platform.system() == "Windows":
            for rel in ("simsun.ttc", "msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
                wp = Path("C:/Windows/Fonts") / rel
                if wp.exists():
                    return (wp, rel.endswith(".ttc"))

        return None

    def _select_best_engine(self) -> str:
        """根据优先级选择最佳可用引擎"""
        if self.available_engines.get('reportlab'):
            return 'reportlab'
        elif self.available_engines.get('pdfkit'):
            return 'pdfkit'
        elif self.available_engines.get('fpdf'):
            return 'fpdf'
        else:
            raise RuntimeError(
                "没有可用的PDF引擎！\n"
                "请安装以下任一库：\n"
                "1. pip install reportlab (推荐)\n"
                "2. pip install pdfkit 并安装 wkhtmltopdf\n"
                "3. pip install fpdf2"
            )
    
    def export(self) -> Dict[str, Any]:
        """
        统一导出接口，返回导出结果和使用的引擎
        
        返回格式：
        {
            "success": True/False,
            "engine": "reportlab"/"pdfkit"/"fpdf",
            "output_path": "/path/to/file.pdf",
            "message": "导出成功描述或错误信息",
            "fallback_used": True/False
        }
        """
        try:
            if self.selected_engine == 'reportlab':
                return self._export_with_reportlab()
            elif self.selected_engine == 'pdfkit':
                return self._export_with_pdfkit()
            else:
                return self._export_with_fpdf()
        except Exception as primary_error:
            # 主引擎失败，自动尝试降级
            return self._try_fallback_engines(primary_error)
    
    def _try_fallback_engines(self, primary_error: Exception) -> Dict[str, Any]:
        """主引擎失败后，按优先级尝试其他可用引擎"""
        fallback_log = [f"{self.selected_engine}失败: {str(primary_error)}"]
        
        # 尝试pdfkit（如果可用且不是当前已尝试的）
        if self.selected_engine != 'pdfkit' and self.available_engines.get('pdfkit'):
            try:
                fallback_log.append("降级到pdfkit")
                self.selected_engine = 'pdfkit'
                self.fallback_used = True
                return self._export_with_pdfkit()
            except Exception as e:
                fallback_log.append(f"pdfkit也失败: {str(e)}")
        
        # 尝试FPDF（如果可用）
        if self.available_engines.get('fpdf'):
            try:
                fallback_log.append("降级到FPDF托底方案")
                self.selected_engine = 'fpdf'
                self.fallback_used = True
                return self._export_with_fpdf()
            except Exception as e:
                fallback_log.append(f"FPDF也失败: {str(e)}")
        
        # 所有引擎都失败
        return {
            "success": False,
            "engine": "none",
            "output_path": None,
            "message": "所有PDF引擎均失败:\n" + "\n".join(fallback_log),
            "fallback_used": True
        }
    
    def _export_with_reportlab(self) -> Dict[str, Any]:
        """使用ReportLab导出PDF"""
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import cm, inch
            from reportlab.platypus import (
                SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                PageBreak, KeepTogether, Image
            )
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

            # 解析并注册中文字体（不再静默回退 Helvetica，避免中文显示为黑色小方块）
            resolved = self._resolve_chinese_font_path()
            if not resolved:
                raise RuntimeError(
                    "未找到可用的中文字体。请将 SimSun.ttf 放入项目 fonts 目录，"
                    "或确认系统已安装中文字体（如宋体、微软雅黑）。"
                )
            font_path_obj, is_ttc = resolved
            font_path_str = str(font_path_obj)
            bold_path = _PROJECT_ROOT / "fonts" / "simsunb.ttf"
            try:
                def _register_font(name: str, path: str, ttc: bool) -> None:
                    if ttc:
                        try:
                            pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
                        except TypeError:
                            pdfmetrics.registerFont(TTFont(name, path))
                    else:
                        pdfmetrics.registerFont(TTFont(name, path))

                _register_font("ChineseFont", font_path_str, is_ttc)
                if bold_path.exists():
                    try:
                        _register_font("ChineseFont-Bold", str(bold_path), False)
                    except Exception:
                        _register_font("ChineseFont-Bold", font_path_str, is_ttc)
                else:
                    _register_font("ChineseFont-Bold", font_path_str, is_ttc)
                chinese_font = "ChineseFont"
                chinese_font_bold = "ChineseFont-Bold"
            except Exception as e:
                raise RuntimeError(
                    f"注册中文字体失败: {e}\n"
                    f"字体路径: {font_path_str}\n"
                    "请确认字体文件有效且可读。"
                )
            
            # 页面尺寸与边距（从 template 读取）
            try:
                w_in = float((self.template.get("page_width") or "8.27").strip() or "8.27")
                h_in = float((self.template.get("page_height") or "11.69").strip() or "11.69")
                pagesize = (w_in * inch, h_in * inch)
            except (TypeError, ValueError):
                pagesize = A4
            try:
                mt = float((self.template.get("page_margin_top") or "1.0").strip() or "1.0") * inch
                mb = float((self.template.get("page_margin_bottom") or "1.0").strip() or "1.0") * inch
                ml = float((self.template.get("page_margin_left") or "1.0").strip() or "1.0") * inch
                mr = float((self.template.get("page_margin_right") or "1.0").strip() or "1.0") * inch
            except (TypeError, ValueError):
                mt = mb = ml = mr = 1.0 * inch

            # 为页眉预留独立高度，避免正文内容与页眉区域重叠
            header_height = 2.5 * cm
            content_top_margin = mt + header_height

            doc = SimpleDocTemplate(
                str(self.output_path),
                pagesize=pagesize,
                rightMargin=mr,
                leftMargin=ml,
                topMargin=content_top_margin,
                bottomMargin=mb,
            )
            
            # 准备内容
            story = []
            styles = getSampleStyleSheet()
            
            # 自定义样式（统一使用中文字体，避免标题乱码）
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontName=chinese_font,  # 使用已注册的中文字体
                fontSize=18,
                textColor=colors.HexColor('#000000'),
                spaceAfter=12,
                alignment=TA_CENTER,
            )
            
            section_style = ParagraphStyle(
                'SectionTitle',
                parent=styles['Heading2'],
                fontName=chinese_font,  # 使用中文正文字体，确保所有章节标题可显示中文
                fontSize=12,
                textColor=colors.HexColor('#000000'),
                backColor=colors.HexColor('#E0E0E0'),
                spaceAfter=6,
                spaceBefore=12,
            )
            
            normal_style = ParagraphStyle(
                'Normal',
                parent=styles['Normal'],
                fontName=chinese_font,
                fontSize=10,
                textColor=colors.HexColor('#000000'),
                leading=14,
            )
            
            # 存储总页数（用于页脚显示）
            total_pages = [0]  # 使用列表以便在闭包中修改
            
            page_w = pagesize[0]
            page_h = pagesize[1]
            logo_pos = (self.template.get("logo_position") or "居右").strip()
            pv_pos = (self.template.get("product_version_position") or "居左").strip()

            def _x_for_pos(pos: str, item_w: float) -> float:
                if pos == "居左":
                    return ml + 0.2 * cm
                if pos == "居中":
                    return (page_w - item_w) / 2.0
                return page_w - mr - item_w - 0.2 * cm

            def _two_col_table_style(tbl):
                tbl.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F8F9FA')),
                    ('BACKGROUND', (1, 0), (1, -1), colors.white),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E0E0E0')),
                    ('ROWBACKGROUNDS', (0, 0), (-1, -1), [
                        colors.white, colors.HexColor('#F8F9FA')
                    ]),
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('PADDING', (0, 0), (-1, -1), 8),
                    ('FONTNAME', (0, 0), (0, -1), chinese_font_bold),
                    ('FONTNAME', (1, 0), (1, -1), chinese_font),
                    ('FONTSIZE', (0, 0), (-1, -1), 10),
                ]))

            two_col_val_w = 12 * cm
            two_col_lbl_w = 4 * cm
            frame_body_h = float(page_h) - float(content_top_margin) - float(mb)
            max_para_h_single_cell = max(160.0, frame_body_h * 0.82)

            def _rl_paragraph_height(p, wrap_w):
                try:
                    _a, h = p.wrap(float(wrap_w), 999999.0)
                    return float(h)
                except Exception:
                    return 0.0

            field_heading_style = ParagraphStyle(
                'FieldHeading',
                parent=normal_style,
                fontName=chinese_font_bold,
                spaceAfter=4,
                spaceBefore=2,
            )

            def _flush_two_col_short_rows(rows: List[List[Any]]):
                if not rows:
                    return
                tbl = Table(rows, colWidths=[two_col_lbl_w, two_col_val_w], repeatRows=0)
                _two_col_table_style(tbl)
                story.append(tbl)
                story.append(Spacer(1, 0.3 * cm))

            # 页眉页脚函数
            def header_footer(canvas, doc_platypus):
                """自定义页眉页脚：页眉始终绘制在预留的 header_height 区域内"""
                canvas.saveState()

                product_name = self.msds_data.get('product_name', '产品名称')
                revision_date = self.msds_data.get('revision_date', '')
                sds_number = self.msds_data.get('sds_number', '') or ''
                canvas.setFont(chinese_font, 9)

                # 页眉区域：顶部为 page_h - mt，底部为顶部减去 header_height
                header_top = page_h - mt
                header_bottom = header_top - header_height

                # GB/T 16483-2008 4.7：品名、SDS 编号、修订日期
                name_y = header_top - 0.7 * cm
                meta_y = header_top - 1.2 * cm
                if name_y < header_bottom + 0.4 * cm:
                    name_y = header_bottom + 0.9 * cm
                    meta_y = name_y - 0.5 * cm

                line1 = f"品名：{product_name}"
                if sds_number:
                    line1 += f"    SDS编号：{sds_number}"
                line2 = f"修订日期：{revision_date or '—'}"

                pv_w = 120
                logo_w = 2 * cm
                pv_x = _x_for_pos(pv_pos, pv_w)

                if pv_pos == "居中":
                    canvas.drawCentredString(page_w / 2.0, name_y, line1)
                    canvas.drawCentredString(page_w / 2.0, meta_y, line2)
                else:
                    canvas.drawString(pv_x, name_y, line1)
                    canvas.drawString(pv_x, meta_y, line2)

                # Logo 始终绘制在页眉区域中部，避免与正文重叠
                if self.company_logo_path and os.path.exists(self.company_logo_path):
                    try:
                        img = Image(self.company_logo_path, width=2 * cm, height=2 * cm)
                        lx = _x_for_pos(logo_pos, logo_w)
                        # 使 logo 在 header 区域内垂直居中，必要时向上/向下微调
                        logo_y = header_bottom + max((header_height - 2 * cm) / 2.0, 0)
                        img.drawOn(canvas, lx, logo_y)
                    except Exception:
                        pass

                page_num = canvas.getPageNumber()
                canvas.setFont(chinese_font, 9)
                canvas.drawCentredString(page_w / 2.0, mb - 0.5 * cm, f"第 {page_num} 页")
                canvas.restoreState()
            
            # 添加标题
            story.append(Paragraph("安全技术说明书", title_style))
            story.append(Spacer(1, 0.5*cm))
            
            sections_list = self.msds_data.get("sections_list", {})

            # 生成16个部分
            for section_num, section_title in MSDS_SECTIONS:
                section_key = f"section{section_num}"
                section_data = self.msds_data.get(section_key, {})
                section_items = sections_list.get(section_key, [])

                # 部分标题
                story.append(Paragraph(
                    f"第{section_num}部分 {section_title}",
                    section_style
                ))

                # 第二部分：GHS 象形图行显示图片而非路径（仅使用 PNG，避免 SVG 报错）
                if section_key == "section2" and section_data:
                    short_rows: List[List[Any]] = []
                    for field_name, field_value in section_data.items():
                        if not field_value:
                            continue
                        label_clean = (field_name or "").replace("：", "").replace(":", "").strip()
                        if label_clean == "GHS象形图":
                            raw = str(field_value or "")
                            orig_paths: List[str] = [
                                (ln or "").strip()
                                for ln in raw.splitlines()
                                if (ln or "").strip()
                            ]
                            img_paths: List[str] = []
                            labels: List[str] = []
                            for p in orig_paths:
                                labels.append(os.path.basename(p))
                                base, ext = os.path.splitext(p)
                                png_candidate = base + ".png"
                                if os.path.exists(png_candidate):
                                    img_paths.append(png_candidate)
                                elif ext.lower() == ".png" and os.path.exists(p):
                                    img_paths.append(p)

                            images: List[Any] = []
                            for p_img in img_paths[:6]:
                                try:
                                    images.append(Image(p_img, width=1.5 * cm, height=1.5 * cm))
                                except Exception:
                                    continue

                            if images:
                                pics_row = [img for img in images]
                                pic_table = Table([pics_row], colWidths=[1.5 * cm] * len(pics_row))
                                pic_table.setStyle(TableStyle([
                                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                                    ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                    ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                                    ('TOPPADDING', (0, 0), (-1, -1), 2),
                                    ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                                ]))
                                short_rows.append([
                                    Paragraph(field_name, normal_style),
                                    pic_table,
                                ])
                            else:
                                text_label = "、".join(labels) if labels else raw
                                val_html = str(text_label).replace('\n', '<br/>')
                                val_p = Paragraph(val_html, normal_style)
                                if _rl_paragraph_height(val_p, two_col_val_w) > max_para_h_single_cell:
                                    _flush_two_col_short_rows(short_rows)
                                    short_rows = []
                                    story.append(Paragraph(_xml_escape(str(field_name)), field_heading_style))
                                    story.append(val_p)
                                    story.append(Spacer(1, 0.2 * cm))
                                else:
                                    short_rows.append([
                                        Paragraph(field_name, normal_style),
                                        val_p,
                                    ])
                        else:
                            value_str = str(field_value).replace('\n', '<br/>')
                            lbl_p = Paragraph(field_name, normal_style)
                            val_p = Paragraph(value_str, normal_style)
                            if _rl_paragraph_height(val_p, two_col_val_w) > max_para_h_single_cell:
                                _flush_two_col_short_rows(short_rows)
                                short_rows = []
                                story.append(Paragraph(_xml_escape(str(field_name)), field_heading_style))
                                story.append(val_p)
                                story.append(Spacer(1, 0.2 * cm))
                            else:
                                short_rows.append([lbl_p, val_p])

                    _flush_two_col_short_rows(short_rows)

                # 第三部分：危险成分表（基本信息 + 3 列成分表）
                elif section_key == "section3" and section_items:
                    type_val = ""
                    hazards: List[Tuple[str, str, str]] = []
                    other_rows: List[Tuple[str, str]] = []
                    for item in section_items:
                        label = (item.get("label") or "").strip()
                        raw_val = (item.get("value") or "")
                        value = str(raw_val).strip()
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
                        else:
                            if not value:
                                continue
                            if label == "物质/混合物":
                                type_val = value or type_val or "混合物"
                                display_label = "化学品类型"
                            else:
                                display_label = label
                            other_rows.append((display_label, value.replace('\n', '<br/>')))

                    # 在基础信息中补充化学品类型
                    if type_val and not any(lbl == "化学品类型" for lbl, _ in other_rows):
                        other_rows.insert(0, ("化学品类型", type_val))

                    # 基本信息 2 列表
                    if other_rows:
                        pending_base: List[List[Any]] = []
                        for lbl, val in other_rows:
                            lbl_p = Paragraph(lbl, normal_style)
                            val_p = Paragraph(val, normal_style)
                            if _rl_paragraph_height(val_p, two_col_val_w) > max_para_h_single_cell:
                                _flush_two_col_short_rows(pending_base)
                                pending_base = []
                                story.append(Paragraph(_xml_escape(str(lbl)), field_heading_style))
                                story.append(val_p)
                                story.append(Spacer(1, 0.15 * cm))
                            else:
                                pending_base.append([lbl_p, val_p])
                        _flush_two_col_short_rows(pending_base)
                        story.append(Spacer(1, 0.2 * cm))

                    # 危险成分 3 列表
                    hazard_table_data: List[List[Any]] = [[
                        Paragraph("危险组分", normal_style),
                        Paragraph("CAS登记号", normal_style),
                        Paragraph("浓度（%）或浓度范围", normal_style),
                    ]]
                    if hazards:
                        for name, cas, conc in hazards:
                            hazard_table_data.append([
                                Paragraph(name or "", normal_style),
                                Paragraph(cas or "", normal_style),
                                Paragraph(conc or "", normal_style),
                            ])
                    else:
                        hazard_table_data.append([
                            Paragraph("无资料", normal_style),
                            Paragraph("", normal_style),
                            Paragraph("", normal_style),
                        ])

                    hazard_col_w = (7 * cm, 4 * cm, 5 * cm)
                    overflow_hazard = False
                    for row in hazard_table_data[1:]:
                        hs = [_rl_paragraph_height(row[i], hazard_col_w[i]) for i in range(3)]
                        if max(hs) > max_para_h_single_cell:
                            overflow_hazard = True
                            break
                    if overflow_hazard and hazards:
                        story.append(Paragraph("危险组分", field_heading_style))
                        for name, cas, conc in hazards:
                            line = (
                                f"<b>危险组分：</b>{_xml_escape(name or '')}<br/>"
                                f"<b>CAS登记号：</b>{_xml_escape(cas or '')}<br/>"
                                f"<b>浓度（%）或浓度范围：</b>{_xml_escape(conc or '')}"
                            )
                            story.append(Paragraph(line, normal_style))
                            story.append(Spacer(1, 0.12 * cm))
                        story.append(Spacer(1, 0.2 * cm))
                    else:
                        hazard_table = Table(
                            hazard_table_data,
                            colWidths=[7 * cm, 4 * cm, 5 * cm],
                            repeatRows=1,
                        )
                        hazard_table.setStyle(TableStyle([
                            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E0E0E0')),
                            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E0E0E0')),
                            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                            ('PADDING', (0, 0), (-1, -1), 8),
                            ('FONTNAME', (0, 0), (-1, -1), chinese_font),
                            ('FONTSIZE', (0, 0), (-1, -1), 10),
                        ]))
                        story.append(hazard_table)
                        story.append(Spacer(1, 0.3 * cm))
                # 第八部分：职业接触限值 5 列表格 + 其余 2 列
                elif section_key == "section8" and section_items:
                    oel_value = None
                    other_rows = []
                    for item in section_items:
                        label = (item.get("label") or "").strip()
                        value = (str(item.get("value") or "").strip()).replace('\n', '<br/>')
                        if label == "职业接触限值":
                            oel_value = value
                        elif label and value:
                            other_rows.append((label, value))
                    if oel_value:
                        lines = [ln.strip() for ln in oel_value.replace('<br/>', '\n').splitlines() if ln.strip()]
                        oel_rows = []
                        for ln in lines:
                            parts = [p.strip() for p in ln.split("\t")] + ["", "", "", ""]
                            oel_rows.append(parts[:5])
                        if oel_rows:
                            oel_col_w = [2.5 * cm, 2.5 * cm, 2 * cm, 2 * cm, 3 * cm]
                            oel_table_data = [[Paragraph(h, normal_style) for h in ["组分名称", "CAS-No.", "限值", "类型", "备注"]]]
                            for row_parts in oel_rows:
                                oel_table_data.append([Paragraph(p or "", normal_style) for p in row_parts])
                            overflow_oel = False
                            for row in oel_table_data[1:]:
                                hs = [_rl_paragraph_height(row[i], oel_col_w[i]) for i in range(5)]
                                if max(hs) > max_para_h_single_cell:
                                    overflow_oel = True
                                    break
                            if overflow_oel:
                                story.append(Paragraph("职业接触限值", field_heading_style))
                                for row_parts in oel_rows:
                                    line = "<br/>".join(
                                        f"<b>{h}：</b>{_xml_escape((row_parts[i] if i < len(row_parts) else '') or '')}"
                                        for i, h in enumerate(["组分名称", "CAS-No.", "限值", "类型", "备注"])
                                    )
                                    story.append(Paragraph(line, normal_style))
                                    story.append(Spacer(1, 0.1 * cm))
                                story.append(Spacer(1, 0.2 * cm))
                            else:
                                oel_table = Table(oel_table_data, colWidths=oel_col_w, repeatRows=1)
                                oel_table.setStyle(TableStyle([
                                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E0E0E0')),
                                    ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E0E0E0')),
                                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                    ('PADDING', (0, 0), (-1, -1), 8),
                                    ('FONTNAME', (0, 0), (-1, -1), chinese_font),
                                    ('FONTSIZE', (0, 0), (-1, -1), 10),
                                ]))
                                story.append(oel_table)
                                story.append(Spacer(1, 0.3 * cm))
                    if other_rows:
                        pending_s8: List[List[Any]] = []
                        for fn, fv in other_rows:
                            fn_p = Paragraph(fn, normal_style)
                            fv_p = Paragraph(fv, normal_style)
                            if _rl_paragraph_height(fv_p, two_col_val_w) > max_para_h_single_cell:
                                _flush_two_col_short_rows(pending_s8)
                                pending_s8 = []
                                story.append(Paragraph(_xml_escape(str(fn)), field_heading_style))
                                story.append(fv_p)
                                story.append(Spacer(1, 0.15 * cm))
                            else:
                                pending_s8.append([fn_p, fv_p])
                        _flush_two_col_short_rows(pending_s8)
                        story.append(Spacer(1, 0.3 * cm))
                    if not oel_value and not other_rows:
                        story.append(Paragraph(
                            "无数据可用",
                            ParagraphStyle('NoData', parent=normal_style, textColor=colors.HexColor('#666666')),
                        ))
                        story.append(Spacer(1, 0.3*cm))
                # 其余部分：2 列表格（原有逻辑）；超长单元格改为流式段落，避免 Table 无法跨页拆分单格
                elif section_data:
                    pending_sec: List[List[Any]] = []
                    has_any_value = False
                    for field_name, field_value in section_data.items():
                        if field_value:
                            has_any_value = True
                            value_str = str(field_value).replace('\n', '<br/>')
                            lbl_p = Paragraph(field_name, normal_style)
                            val_p = Paragraph(value_str, normal_style)
                            if _rl_paragraph_height(val_p, two_col_val_w) > max_para_h_single_cell:
                                _flush_two_col_short_rows(pending_sec)
                                pending_sec = []
                                story.append(Paragraph(_xml_escape(str(field_name)), field_heading_style))
                                story.append(val_p)
                                story.append(Spacer(1, 0.15 * cm))
                            else:
                                pending_sec.append([lbl_p, val_p])

                    _flush_two_col_short_rows(pending_sec)
                    if not has_any_value:
                        story.append(Paragraph(
                            "无数据可用",
                            ParagraphStyle('NoData', parent=normal_style, textColor=colors.HexColor('#666666')),
                        ))
                        story.append(Spacer(1, 0.3*cm))
                else:
                    story.append(Paragraph(
                        "无数据可用",
                        ParagraphStyle('NoData', parent=normal_style, textColor=colors.HexColor('#666666')),
                    ))
                    story.append(Spacer(1, 0.3*cm))

                # 部分之间添加间距
                if section_num != "16":
                    story.append(Spacer(1, 0.2*cm))
            
            # 构建PDF
            doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)
            
            # 更新总页数（如果需要，可以重新构建以显示总页数）
            # 注意：ReportLab在构建时无法预知总页数，所以页脚只显示当前页
            
            return {
                "success": True,
                "engine": "reportlab",
                "output_path": str(self.output_path),
                "message": "PDF导出成功（使用ReportLab）",
                "fallback_used": self.fallback_used
            }
            
        except Exception as e:
            raise Exception(f"ReportLab导出失败: {str(e)}")
    
    def _export_with_pdfkit(self) -> Dict[str, Any]:
        """使用pdfkit + wkhtmltopdf导出PDF"""
        try:
            import pdfkit
            from jinja2 import Template
            
            # HTML模板（主体内容）
            html_template = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        @page {
            size: A4;
            margin: 2.5cm 1.5cm;
        }
        body {
            font-family: {{ font_family }};
            font-size: 10pt;
            line-height: 1.5;
            color: #000;
        }
        /* 首页文档标题区域（不承担真正页眉的职责） */
        .doc-title {
            text-align: center;
            margin-bottom: 20px;
            border: 2px solid #000;
            padding: 10px;
            background-color: #f0f0f0;
        }
        .section {
            margin-bottom: 20px;
            page-break-inside: avoid;
        }
        .section-title {
            background-color: #e0e0e0;
            border: 1px solid #000;
            padding: 8px;
            font-weight: bold;
            font-size: 11pt;
            margin-bottom: 5px;
        }
        .msds-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 10px;
        }
        .msds-table th {
            background-color: #f8f9fa;
            font-weight: bold;
            padding: 8px;
            border: 1px solid #000;
            text-align: left;
            width: 25%;
        }
        .msds-table td {
            padding: 8px;
            border: 1px solid #000;
            width: 75%;
        }
        .no-data {
            color: #666;
            font-style: italic;
        }
        .msds-table-5col { width: 100%; border-collapse: collapse; margin-bottom: 10px; }
        .msds-table-5col th, .msds-table-5col td { padding: 8px; border: 1px solid #000; }
        .msds-table-5col th { background-color: #e0e0e0; font-weight: bold; }
    </style>
</head>
<body>
    <div class="doc-title">
        <h1>安全技术说明书</h1>
        <h2>{{ product_name }}</h2>
        <p>版本号：{{ version }} | 修订日期：{{ revision_date }}</p>
    </div>
    
    {% for section_num, section_title in sections %}
    <div class="section">
        <div class="section-title">第{{ section_num }}部分 {{ section_title }}</div>
        {% if section_num == '3' and section3_table %}
        <table class="msds-table">
            <tr><th>物质/混合物</th><td>{{ section3_table.type_val }}</td></tr>
            {% for val in section3_table.ingredient_rows %}<tr><th>成分行</th><td>{{ val|replace('\\n', '<br>')|safe }}</td></tr>{% endfor %}
            {% if not section3_table.ingredient_rows %}<tr><th>成分行</th><td>无资料</td></tr>{% endif %}
        </table>
        {% elif section_num == '8' and section8_tables %}
        {% if section8_tables.oel_rows %}
        <table class="msds-table-5col">
            <tr><th>组分名称</th><th>CAS-No.</th><th>限值</th><th>类型</th><th>备注</th></tr>
            {% for row in section8_tables.oel_rows %}
            <tr><td>{{ row[0] }}</td><td>{{ row[1] }}</td><td>{{ row[2] }}</td><td>{{ row[3] }}</td><td>{{ row[4] }}</td></tr>
            {% endfor %}
        </table>
        {% endif %}
        {% if section8_tables.other_rows %}
        <table class="msds-table">
            {% for row in section8_tables.other_rows %}<tr><th>{{ row.label }}</th><td>{{ row.value|replace('\\n', '<br>')|safe }}</td></tr>{% endfor %}
        </table>
        {% endif %}
        {% if not section8_tables.oel_rows and not section8_tables.other_rows %}<p class="no-data">无数据可用</p>{% endif %}
        {% elif section_data.get(section_num) %}
        <table class="msds-table">
                {% for field_name, field_value in section_data[section_num].items() %}
                {% if field_value %}
                <tr>
                    <th>{{ field_name }}</th>
                    <td>{{ field_value|replace('\\n', '<br>')|safe }}</td>
                </tr>
                {% endif %}
                {% endfor %}
        </table>
        {% else %}
        <table class="msds-table">
                <tr>
                    <td colspan="2" class="no-data">无数据可用</td>
                </tr>
        </table>
        {% endif %}
    </div>
    {% endfor %}
</body>
</html>
"""

            # 页眉 HTML 模板：供 wkhtmltopdf 在每一页顶部重复使用
            header_html_template = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {
            font-family: {{ font_family }};
            font-size: 9pt;
            margin: 0;
            padding: 0;
        }
        .header-bar {
            width: 100%;
            text-align: center;
            border-bottom: 1px solid #000;
            padding: 4px 0;
        }
    </style>
</head>
<body>
    <div class="header-bar">
        品名：{{ product_name }}{% if sds_number %} — SDS编号：{{ sds_number }}{% endif %} — 修订日期：{{ revision_date }}
    </div>
</body>
</html>
"""
            
            # 准备数据
            product_name = self.msds_data.get('product_name', '产品名称')
            version = self.msds_data.get('version', '1.0')
            revision_date = self.msds_data.get('revision_date', datetime.now().strftime("%Y-%m-%d"))
            sds_number = self.msds_data.get('sds_number', '') or ''
            
            # 组织部分数据
            section_data = {}
            for section_num, _ in MSDS_SECTIONS:
                section_key = f"section{section_num}"
                section_data[section_num] = self.msds_data.get(section_key, {})
            
            sections_list = self.msds_data.get("sections_list", {})
            section3_table = None
            section8_tables = None
            s3_items = sections_list.get("section3", [])
            if s3_items:
                type_val = "混合物"
                ingredient_rows = []
                for item in s3_items:
                    label = (item.get("label") or "").strip()
                    value = (str(item.get("value") or "")).strip()
                    if label == "物质/混合物":
                        type_val = value or type_val
                    elif label == "成分行" and value:
                        ingredient_rows.append(value)
                section3_table = {"type_val": type_val, "ingredient_rows": ingredient_rows}
            s8_items = sections_list.get("section8", [])
            if s8_items:
                oel_value = None
                other_rows = []
                for item in s8_items:
                    label = (item.get("label") or "").strip()
                    value = str(item.get("value") or "").strip()
                    if label == "职业接触限值":
                        oel_value = value
                    elif label and value:
                        other_rows.append({"label": label, "value": value})
                oel_rows = []
                if oel_value:
                    for ln in oel_value.splitlines():
                        ln = ln.strip()
                        if ln:
                            parts = [p.strip() for p in ln.split("\t")] + ["", "", "", ""]
                            oel_rows.append(parts[:5])
                section8_tables = {"oel_rows": oel_rows, "other_rows": other_rows}
            
            # 渲染主体 HTML
            template = Template(html_template)
            html_content = template.render(
                product_name=product_name,
                version=version,
                revision_date=revision_date,
                sections=MSDS_SECTIONS,
                section_data=section_data,
                section3_table=section3_table,
                section8_tables=section8_tables,
                font_family=FONT_CONFIG['pdfkit']['css_font_family']
            )

            # 渲染页眉 HTML，并写入临时文件，供 wkhtmltopdf 在每页顶部重复使用
            header_template = Template(header_html_template)
            header_html = header_template.render(
                product_name=product_name,
                version=version,
                revision_date=revision_date,
                sds_number=sds_number,
                font_family=FONT_CONFIG['pdfkit']['css_font_family'],
            )
            header_file_path: Optional[Path] = None
            try:
                tmp_dir = Path(tempfile.gettempdir())
                header_file_path = tmp_dir / f"msds_pdf_header_{os.getpid()}.html"
                header_file_path.write_text(header_html, encoding="utf-8")
            except Exception:
                header_file_path = None
            
            # PDF选项
            options = {
                'page-size': 'A4',
                'encoding': "UTF-8",
                'no-outline': None,
                'enable-local-file-access': True,
                'quiet': '',
            }

            # 启用 wkhtmltopdf 的多页页眉，并为页眉预留顶部空间
            if header_file_path is not None:
                options.update({
                    'header-html': str(header_file_path),
                    'header-spacing': '5',
                    'margin-top': '30mm',
                })
            
            # 生成PDF
            pdfkit.from_string(html_content, str(self.output_path), options=options)
            
            return {
                "success": True,
                "engine": "pdfkit",
                "output_path": str(self.output_path),
                "message": "PDF导出成功（使用pdfkit）",
                "fallback_used": self.fallback_used
            }
            
        except Exception as e:
            raise Exception(f"pdfkit导出失败: {str(e)}")
    
    def _export_with_fpdf(self) -> Dict[str, Any]:
        """使用FPDF导出PDF（托底方案，支持中文字体）"""
        try:
            try:
                from fpdf2 import FPDF
            except ImportError:
                from fpdf import FPDF

            resolved = self._resolve_chinese_font_path()
            chinese_font_name = "ChineseFont"
            use_chinese = False
            font_path_str = ""
            bold_path = _PROJECT_ROOT / "fonts" / "simsunb.ttf"
            if resolved:
                font_path_obj, _ = resolved
                font_path_str = str(font_path_obj)
                try:
                    pdf_temp = FPDF()
                    pdf_temp.add_font(chinese_font_name, '', font_path_str, uni=True)
                    if bold_path.exists():
                        pdf_temp.add_font(chinese_font_name, 'B', str(bold_path), uni=True)
                    else:
                        pdf_temp.add_font(chinese_font_name, 'B', font_path_str, uni=True)
                    use_chinese = True
                except Exception:
                    pass

            font_name = chinese_font_name if use_chinese else 'Arial'
            font_style = 'B' if use_chinese else ''

            class MSDSPDF(FPDF):
                def header(self):
                    pn = self.msds_data.get('product_name', '产品名称')
                    rd = self.msds_data.get('revision_date', '')
                    sn = self.msds_data.get('sds_number', '') or ''
                    line = f"品名：{pn}"
                    if sn:
                        line += f" | SDS编号：{sn}"
                    line += f" | 修订日期：{rd or '—'}"
                    self.set_font(self._fn, '', 9)
                    self.cell(0, 5, line, 0, 1)
                    self.ln(5)

                def footer(self):
                    self.set_y(-15)
                    self.set_font(self._fn, '', 9)
                    self.cell(0, 10, f'第 {self.page_no()} 页', 0, 0, 'C')

            pdf = MSDSPDF()
            pdf._fn = font_name
            pdf.msds_data = self.msds_data
            pdf.set_auto_page_break(auto=True, margin=15)
            # 必须在首次 add_page 之前注册字体：add_page 会立即调用 header() 中的 set_font
            if use_chinese:
                pdf.add_font(chinese_font_name, '', font_path_str, uni=True)
                if bold_path.exists():
                    pdf.add_font(chinese_font_name, 'B', str(bold_path), uni=True)
                else:
                    pdf.add_font(chinese_font_name, 'B', font_path_str, uni=True)
            pdf.add_page()

            pdf.set_font(font_name, font_style, 16)
            pdf.cell(0, 10, '安全技术说明书', 0, 1, 'C')
            pdf.ln(5)

            sections_list = self.msds_data.get("sections_list", {})

            for section_num, section_title in MSDS_SECTIONS:
                pdf.set_font(font_name, font_style, 12)
                pdf.cell(0, 8, f"第{section_num}部分 {section_title}", 0, 1)
                pdf.set_font(font_name, '', 10)

                section_key = f"section{section_num}"
                section_data = self.msds_data.get(section_key, {})
                section_items = sections_list.get(section_key, [])

                # 第三部分：成分表 2 列
                if section_key == "section3" and section_items:
                    type_val = "混合物"
                    ingredient_rows = []
                    for item in section_items:
                        label = (item.get("label") or "").strip()
                        value = str(item.get("value") or "").strip()
                        if label == "物质/混合物":
                            type_val = value or type_val
                        elif label == "成分行" and value:
                            ingredient_rows.append(value)
                    col_w0, col_w1 = pdf.w * 0.25, pdf.w * 0.75
                    pdf.set_fill_color(224, 224, 224)
                    pdf.cell(col_w0, 8, "物质/混合物", border=1, fill=True)
                    pdf.cell(col_w1, 8, type_val, border=1, fill=True)
                    pdf.ln()
                    for val in ingredient_rows:
                        pdf.set_fill_color(240, 240, 240)
                        pdf.cell(col_w0, 8, "成分行", border=1, fill=True)
                        pdf.set_fill_color(255, 255, 255)
                        pdf.multi_cell(col_w1, 8, val.replace('\n', ' '), border=1, fill=True)
                    if not ingredient_rows:
                        pdf.set_fill_color(240, 240, 240)
                        pdf.cell(col_w0, 8, "成分行", border=1, fill=True)
                        pdf.set_fill_color(255, 255, 255)
                        pdf.cell(col_w1, 8, "无资料", border=1, fill=True)
                        pdf.ln()
                # 第八部分：职业接触限值 5 列 + 其余 2 列
                elif section_key == "section8" and section_items:
                    oel_value = None
                    other_rows = []
                    for item in section_items:
                        label = (item.get("label") or "").strip()
                        value = str(item.get("value") or "").strip()
                        if label == "职业接触限值":
                            oel_value = value
                        elif label and value:
                            other_rows.append((label, value))
                    if oel_value:
                        lines = [ln.strip() for ln in oel_value.splitlines() if ln.strip()]
                        if lines:
                            w5 = pdf.w / 5
                            pdf.set_fill_color(224, 224, 224)
                            for h in ["组分名称", "CAS-No.", "限值", "类型", "备注"]:
                                pdf.cell(w5, 8, h, border=1, fill=True)
                            pdf.ln()
                            pdf.set_fill_color(255, 255, 255)
                            for ln in lines:
                                parts = [p.strip() for p in ln.split("\t")] + ["", "", "", ""]
                                for i, p in enumerate(parts[:5]):
                                    pdf.cell(w5, 8, (p or "").replace('\n', ' '), border=1, fill=True)
                                pdf.ln()
                    col_w0, col_w1 = pdf.w * 0.25, pdf.w * 0.75
                    for label, value in other_rows:
                        pdf.set_fill_color(240, 240, 240)
                        pdf.cell(col_w0, 8, label, border=1, fill=True)
                        pdf.set_fill_color(255, 255, 255)
                        pdf.multi_cell(col_w1, 8, value.replace('\n', ' '), border=1, fill=True)
                    if not oel_value and not other_rows:
                        pdf.set_text_color(102, 102, 102)
                        pdf.cell(0, 8, "无数据可用", 0, 1)
                        pdf.set_text_color(0, 0, 0)
                elif section_data:
                    col_width = [pdf.w * 0.3, pdf.w * 0.7]
                    for field_name, field_value in section_data.items():
                        if field_value:
                            pdf.set_fill_color(240, 240, 240)
                            pdf.cell(col_width[0], 8, str(field_name), border=1, fill=True)
                            pdf.set_fill_color(255, 255, 255)
                            value_str = str(field_value).replace('\n', ' ')
                            pdf.multi_cell(col_width[1], 8, value_str, border=1, fill=True)
                            pdf.ln()
                else:
                    pdf.set_text_color(102, 102, 102)
                    pdf.cell(0, 8, "无数据可用", 0, 1)
                    pdf.set_text_color(0, 0, 0)

                pdf.ln(3)
            
            # 保存PDF
            pdf.output(str(self.output_path))
            
            return {
                "success": True,
                "engine": "fpdf",
                "output_path": str(self.output_path),
                "message": "PDF导出成功（使用FPDF）",
                "fallback_used": self.fallback_used
            }
            
        except Exception as e:
            raise Exception(f"FPDF导出失败: {str(e)}")
