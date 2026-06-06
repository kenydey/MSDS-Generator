# -*- coding: utf-8 -*-
"""MSDS PDF 生成：使用三层降级策略 (ReportLab → pdfkit → FPDF)"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

# 尝试导入新的PDF导出器
try:
    from .msds_pdf_exporter import MSDSPDFExporter
    NEW_PDF_EXPORTER_AVAILABLE = True
except ImportError:
    NEW_PDF_EXPORTER_AVAILABLE = False
    MSDSPDFExporter = None

from .chemical_data import fetch_chemical_data
from .ghs_classifier import classify_hazard
from .auto_fill import format_h_statements, format_p_statements


def _resolve_font_path_from_template(template: Dict[str, Any] | None) -> str | None:
    """从 template 的 font_cn、font_path、font_cn_path 解析中文字体路径。"""
    if not template:
        return None
    # 优先使用 font_path / font_cn_path
    for key in ("font_path", "font_cn_path"):
        val = (template.get(key) or "").strip()
        if val and Path(val).exists():
            return val
    # 再用 font_cn 通过 template_manager 解析
    font_cn = (template.get("font_cn") or "").strip()
    if font_cn:
        try:
            from .template_manager import resolve_font_path
            fp = resolve_font_path(font_cn)
            if fp:
                return str(fp)
        except Exception:
            pass
    return None


def generate_msds_pdf(
    ingredients: List[Dict[str, Any]] = None,
    product_name: str = "产品名称",
    version: str = "1.0",
    revision_date: str | None = None,
    output_path: str | Path = "Safety_Data_Sheet.pdf",
    msds_data: Dict[str, Any] = None,
    company_logo_path: str | None = None,
    template: Dict[str, Any] | None = None,
) -> bool:
    """
    从成分表或MSDS数据生成符合 GHS 标准的 MSDS PDF 文档。
    
    支持两种调用方式：
    1. 旧方式：通过ingredients参数（向后兼容）
    2. 新方式：通过msds_data参数（推荐，支持完整16部分数据）

    :param ingredients: 成分列表（旧方式，向后兼容）
    :param product_name: 产品名称
    :param version: 版本号
    :param revision_date: 修订日期（默认今天）
    :param output_path: 输出 PDF 路径
    :param msds_data: MSDS数据字典（新方式，推荐）
    :param company_logo_path: 公司LOGO路径（可选）
    :param template: 文件模板字典（可选，含 logo_path、footer_text、页面尺寸等）
    :return: 是否成功
    """
    # 模板优先：若模板中有 logo_path 则覆盖 company_logo_path
    if template and (template.get("logo_path") or "").strip():
        logo_path = (template.get("logo_path") or "").strip()
        if Path(logo_path).exists():
            company_logo_path = logo_path
    # 从 template 解析中文字体路径
    font_path = _resolve_font_path_from_template(template)
    # 优先使用新的PDF导出器
    if NEW_PDF_EXPORTER_AVAILABLE and MSDSPDFExporter:
        try:
            # 如果提供了msds_data，直接使用
            if msds_data:
                exporter = MSDSPDFExporter(
                    msds_data=msds_data,
                    output_path=output_path,
                    company_logo_path=company_logo_path,
                    font_path=font_path,
                    template=template,
                )
            else:
                # 否则从ingredients构建msds_data（向后兼容）
                if not ingredients:
                    ingredients = []
                
                if not revision_date:
                    revision_date = datetime.now().strftime("%Y-%m-%d")
                
                # 构建MSDS数据字典
                msds_data_dict = {
                    "product_name": product_name,
                    "version": version,
                    "revision_date": revision_date,
                    "section1": {
                        "产品名称": product_name,
                        "版本号": version,
                        "修订日期": revision_date,
                    },
                    "section2": {},
                    "section3": {},
                    "section9": {},
                }
                
                # 收集所有成分的物化性质
                all_h_statements: List[str] = []
                all_p_statements: List[str] = []
                all_hazard_categories: List[str] = []
                signal_words: List[str] = []
                physical_properties: Dict[str, Any] = {}
                
                # 处理每个成分
                ingredient_list = []
                for ing in ingredients:
                    cas = ing.get("cas_number", "").strip()
                    chinese_name = ing.get("chinese_name", "").strip()
                    english_name = ing.get("english_name", "").strip()
                    concentration = ing.get("concentration", "").strip()
                    
                    ingredient_list.append({
                        "中文名称": chinese_name or "-",
                        "英文名称": english_name or "-",
                        "CAS号": cas or "-",
                        "含量比例": concentration or "-",
                    })
                    
                    if not cas:
                        continue
                    
                    # 获取化学数据
                    try:
                        chem_data = fetch_chemical_data(cas)
                    except Exception:
                        chem_data = {}
                    
                    # 危险性分类
                    try:
                        hazard = classify_hazard(chem_data)
                        all_h_statements.extend(hazard.get("h_statements", []))
                        all_p_statements.extend(hazard.get("p_statements", []))
                        all_hazard_categories.extend(hazard.get("hazard_categories", []))
                        signal_words.append(hazard.get("signal_word", "警告"))
                    except Exception:
                        pass
                    
                    # 收集理化性质（取第一个有效成分的数据）
                    if not physical_properties:
                        physical_properties = {
                            "外观": None,
                            "沸点": f"{chem_data.get('boiling_point')} ℃" if chem_data.get("boiling_point") else None,
                            "熔点": f"{chem_data.get('melting_point')} ℃" if chem_data.get("melting_point") else None,
                            "闪点": f"{chem_data.get('flash_point')} ℃" if chem_data.get("flash_point") else None,
                            "密度": f"{chem_data.get('density')} g/cm³" if chem_data.get("density") else None,
                            "分子量": str(chem_data.get("molecular_weight")) if chem_data.get("molecular_weight") else None,
                        }
                
                # 去重 H/P 声明
                all_h_statements = list(dict.fromkeys(all_h_statements))
                all_p_statements = list(dict.fromkeys(all_p_statements))
                all_hazard_categories = list(dict.fromkeys(all_hazard_categories))
                
                # 确定信号词（优先"危险"）
                signal_word = "危险" if "危险" in signal_words else ("警告" if signal_words else "警告")
                
                # 填充section2（危险性概述）：统一使用 format_h_statements / format_p_statements
                msds_data_dict["section2"] = {
                    "GHS危险性类别": "；".join(all_hazard_categories) if all_hazard_categories else "资料缺失",
                    "信号词": signal_word,
                    "危险性说明": format_h_statements(all_h_statements) if all_h_statements else "资料缺失",
                    "防范说明": format_p_statements(all_p_statements) if all_p_statements else "资料缺失",
                }
                
                # 填充section3（成分信息）
                if ingredient_list:
                    msds_data_dict["section3"] = {
                        "成分列表": "\n".join([
                            f"{i+1}. {ing['中文名称']} / {ing['英文名称']} / CAS: {ing['CAS号']} / 含量: {ing['含量比例']}"
                            for i, ing in enumerate(ingredient_list)
                        ])
                    }
                
                # 填充section9（理化性质）
                msds_data_dict["section9"] = {
                    k: v for k, v in physical_properties.items() if v
                }
                
                exporter = MSDSPDFExporter(
                    msds_data=msds_data_dict,
                    output_path=output_path,
                    company_logo_path=company_logo_path,
                    font_path=font_path,
                    template=template,
                )
            
            # 执行导出
            result = exporter.export()

            # 记录实际使用的 PDF 引擎及是否发生降级，便于问题诊断
            try:
                engine = result.get("engine", "unknown")
                fallback_used = result.get("fallback_used", False)
                print(f"[MSDS] PDF 导出引擎: {engine} (fallback_used={fallback_used})")
            except Exception:
                pass
            
            if result["success"]:
                return True
            else:
                raise RuntimeError(result.get("message", "PDF导出失败"))
                
        except Exception as e:
            raise RuntimeError(
                f"PDF导出失败: {str(e)}\n\n"
                "请安装以下任一PDF库：\n"
                "1. pip install reportlab (推荐)\n"
                "2. pip install pdfkit 并安装 wkhtmltopdf\n"
                "3. pip install fpdf2"
            )
    else:
        # 新导出器不可用
        raise RuntimeError(
            "没有可用的PDF引擎！\n\n"
            "请安装以下任一PDF库：\n"
            "1. pip install reportlab (推荐)\n"
            "2. pip install pdfkit 并安装 wkhtmltopdf\n"
            "3. pip install fpdf2"
        )
