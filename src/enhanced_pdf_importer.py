# -*- coding: utf-8 -*-
"""
法规级 MSDS / SDS PDF 导入与结构化解析引擎
支持文本型PDF和扫描版PDF（OCR），智能识别16个GHS标准章节
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Callable
import threading

# 导入配置和常量
from .pdf_import_config import PDFImportConfig, DEFAULT_CONFIG
from .pdf_import_constants import (
    ErrorCode, ERROR_MESSAGES, get_error_message,
    get_standard_field_name, get_section_name, PDFTemplateType, GHS_SECTION_NAMES_ZH,
    SECTION_PATTERNS_ENHANCED,
)

# ============================================
# 多引擎PDF解析库导入（按优先级）
# ============================================

# 1. sds_parser（主解析引擎）
_SDS_PARSER_AVAILABLE = False
try:
    import sds_parser
    _SDS_PARSER_AVAILABLE = True
except ImportError:
    pass

# 2. tungsten_sds（备用解析器）
_TUNGSTEN_SDS_AVAILABLE = False
try:
    import tungsten_sds
    _TUNGSTEN_SDS_AVAILABLE = True
except ImportError:
    pass

# 3. pdfplumber（文本提取）
_PDFPLUMBER_AVAILABLE = False
try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    pass

# 4. pdfminer.six（PDF底层解析）
_PDFMINER_AVAILABLE = False
try:
    from pdfminer.high_level import extract_text as pdfminer_extract_text
    _PDFMINER_AVAILABLE = True
except ImportError:
    pdfminer_extract_text = None

# 5. PyMuPDF（PDF解析和OCR辅助）
_PYMUPDF_AVAILABLE = False
try:
    import fitz  # PyMuPDF
    _PYMUPDF_AVAILABLE = True
except ImportError:
    fitz = None

# 6. pytesseract（OCR引擎）
_PYTESSERACT_AVAILABLE = False
try:
    import pytesseract
    _PYTESSERACT_AVAILABLE = True
except ImportError:
    pass

# 7. Pillow（OCR图像处理）
_PIL_AVAILABLE = False
try:
    from PIL import Image
    _PIL_AVAILABLE = True
except ImportError:
    Image = None

# 8. pandas（结构化数据处理）
_PANDAS_AVAILABLE = False
try:
    import pandas as pd
    _PANDAS_AVAILABLE = True
except ImportError:
    pass


class PDFImportError(Exception):
    """PDF导入异常类"""
    
    def __init__(self, error_code: int, message: str = "", details: Optional[str] = None):
        """
        初始化PDF导入异常
        
        :param error_code: 错误码（ErrorCode常量）
        :param message: 错误消息（如果为空，则使用错误码对应的默认消息）
        :param details: 详细信息（可选）
        """
        self.error_code = error_code
        self.message = message or get_error_message(error_code)
        self.details = details
        super().__init__(self.message)
    
    def __str__(self) -> str:
        if self.details:
            return f"[错误码 {self.error_code}] {self.message}\n详细信息: {self.details}"
        return f"[错误码 {self.error_code}] {self.message}"


@dataclass
class EnhancedPDFParseResult:
    """增强PDF解析结果"""
    # 16个部分的结构化数据
    sections: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    
    # 关键信息
    product_name: Optional[str] = None
    cas_numbers: List[str] = field(default_factory=list)
    ingredients: List[Dict[str, Any]] = field(default_factory=list)
    
    # 解析元数据
    success: bool = False
    message: str = ""
    raw_text: str = ""
    page_count: int = 0
    engine_used: str = ""
    used_ocr: bool = False
    
    # 解析统计
    sections_found: int = 0
    fields_extracted: int = 0
    
    # 原始数据（用于人工校验）
    raw_sections: Dict[int, str] = field(default_factory=dict)
    
    # 错误信息（如果解析失败）
    error_code: Optional[int] = None
    error_details: Optional[str] = None


class EnhancedPDFImporter:
    """
    增强PDF导入器：多引擎解析 + OCR + 智能映射
    """
    
    def __init__(
        self,
        progress_callback: Optional[Callable[[str], None]] = None,
        config: Optional[PDFImportConfig] = None
    ):
        """
        初始化PDF导入器
        
        :param progress_callback: 进度回调函数，接收进度消息字符串
        :param config: PDF导入配置对象，如果为None则使用默认配置
        """
        self.progress_callback = progress_callback or (lambda msg: None)
        self.config = config or DEFAULT_CONFIG
        self._log("初始化增强PDF导入器...")
        
    def _log(self, message: str):
        """记录日志"""
        self.progress_callback(message)
    
    def import_pdf(
        self,
        pdf_path: str | Path,
        use_ocr: bool = True,
        use_sds_parser: bool = True,
        use_tungsten: bool = True,
    ) -> EnhancedPDFParseResult:
        """
        导入并解析PDF文件
        
        :param pdf_path: PDF文件路径
        :param use_ocr: 是否使用OCR（扫描版PDF）
        :param use_sds_parser: 是否使用sds_parser引擎
        :param use_tungsten: 是否使用tungsten_sds引擎
        :return: EnhancedPDFParseResult
        """
        pdf_path = Path(pdf_path)
        result = EnhancedPDFParseResult()
        
        # 使用配置验证文件
        if not pdf_path.exists():
            result.success = False
            result.error_code = ErrorCode.FILE_NOT_FOUND
            result.message = get_error_message(ErrorCode.FILE_NOT_FOUND)
            result.error_details = str(pdf_path)
            return result
        
        # 验证文件大小
        is_valid, error_msg = self.config.validate_file_size(pdf_path)
        if not is_valid:
            result.success = False
            result.error_code = ErrorCode.FILE_TOO_LARGE
            result.message = get_error_message(ErrorCode.FILE_TOO_LARGE)
            result.error_details = error_msg
            return result
        
        if pdf_path.suffix.lower() != ".pdf":
            result.success = False
            result.error_code = ErrorCode.FILE_NOT_PDF
            result.message = get_error_message(ErrorCode.FILE_NOT_PDF)
            return result
        
        self._log(f"开始解析PDF: {pdf_path.name}")
        
        # 步骤1：判断PDF类型（文本型 vs 扫描版）
        self._log("步骤1: 检测PDF类型...")
        text, page_count, engine, is_text_pdf, pdf_metadata = self._detect_pdf_type(pdf_path)
        result.page_count = page_count
        result.engine_used = engine
        
        # 检查加密PDF
        if pdf_metadata.get("is_encrypted", False):
            result.success = False
            result.error_code = ErrorCode.FILE_ENCRYPTED
            result.message = get_error_message(ErrorCode.FILE_ENCRYPTED)
            result.error_details = "PDF文件已加密，需要密码才能解析"
            return result
        
        # 记录PDF类型信息
        pdf_type = pdf_metadata.get("pdf_type", "unknown")
        self._log(f"PDF类型: {pdf_type}")
        if pdf_metadata.get("text_density"):
            self._log(f"文本密度: {pdf_metadata['text_density']:.1f} 字符/页")
        if pdf_metadata.get("image_ratio"):
            self._log(f"图像比例: {pdf_metadata['image_ratio']:.1%}")
        
        min_text_length = self.config.min_text_length
        pdf_type = pdf_metadata.get("pdf_type", "unknown")
        
        # 根据PDF类型决定处理策略
        if not text or len(text.strip()) < min_text_length:
            # 扫描版PDF或混合PDF需要OCR
            if use_ocr and (pdf_type == "scanned" or (pdf_type == "mixed" and pdf_metadata.get("image_ratio", 0) > 0.5)):
                self._log("检测到扫描版/混合PDF，尝试OCR...")
                ocr_text = self._ocr_pdf(pdf_path, pdf_metadata)
                if ocr_text and len(ocr_text.strip()) > min_text_length:
                    # 合并原有文本和OCR文本
                    if text:
                        text = text + "\n" + ocr_text
                    else:
                        text = ocr_text
                    result.used_ocr = True
                    result.engine_used = f"{result.engine_used} + pytesseract"
                    self._log(f"OCR成功提取 {len(ocr_text)} 字符")
                else:
                    if not text:  # 完全没有文本
                        result.success = False
                        result.error_code = ErrorCode.OCR_LOW_QUALITY
                        result.message = get_error_message(ErrorCode.OCR_LOW_QUALITY)
                        result.error_details = "可能是加密PDF或图像质量过低"
                        return result
                    # 有部分文本但OCR失败，继续使用已有文本
                    self._log("OCR提取失败，使用已有文本继续解析")
            elif not text:  # 完全没有文本且不使用OCR
                result.success = False
                result.error_code = ErrorCode.NO_TEXT_EXTRACTED
                result.message = get_error_message(ErrorCode.NO_TEXT_EXTRACTED)
                return result
        
        result.raw_text = text
        self._log(f"文本提取成功: {len(text)} 字符，{page_count} 页")
        
        # 步骤2：PDF模板识别（如果启用）
        template_type = PDFTemplateType.UNKNOWN
        template_info = {}
        if self.config.enable_template_detection:
            self._log("步骤2: 检测PDF模板...")
            from .pdf_template_detector import PDFTemplateDetector
            detector = PDFTemplateDetector()
            template_type, template_info = detector.detect_template(text, pdf_metadata)
            if template_type != PDFTemplateType.UNKNOWN:
                self._log(f"检测到模板: {template_info.get('features', {}).get('name', template_type)}")
            else:
                self._log("未识别到已知模板，使用通用解析规则")
        
        # 步骤3：使用专业解析引擎（优先级：sds_parser → tungsten_sds → 自定义解析）
        self._log("步骤3: 使用专业解析引擎...")
        structured_data = None
        
        # 使用配置检查依赖，但保持与原有全局变量的兼容
        sds_available = _SDS_PARSER_AVAILABLE or self.config.check_dependency("sds_parser")
        tungsten_available = _TUNGSTEN_SDS_AVAILABLE or self.config.check_dependency("tungsten_sds")
        
        if use_sds_parser and self.config.enable_sds_parser and sds_available:
            try:
                self._log("尝试使用 sds_parser...")
                structured_data = self._parse_with_sds_parser(pdf_path, text)
                if structured_data:
                    result.engine_used = f"{result.engine_used} + sds_parser"
                    self._log("sds_parser 解析成功")
            except Exception as e:
                self._log(f"sds_parser 失败: {str(e)}")
        
        if not structured_data and use_tungsten and self.config.enable_tungsten and tungsten_available:
            try:
                self._log("尝试使用 tungsten_sds...")
                structured_data = self._parse_with_tungsten(pdf_path, text)
                if structured_data:
                    result.engine_used = f"{result.engine_used} + tungsten_sds"
                    self._log("tungsten_sds 解析成功")
            except Exception as e:
                self._log(f"tungsten_sds 失败: {str(e)}")
        
        # 步骤4：自定义规则解析（fallback，使用模板特定规则）
        if not structured_data and self.config.enable_custom_rules:
            self._log("使用自定义规则解析...")
            structured_data = self._parse_with_custom_rules(text, template_type)
            result.engine_used = f"{result.engine_used} + custom"
        
        # 步骤5：智能数据映射
        self._log("步骤4: 智能数据映射...")
        result = self._map_to_msds_structure(structured_data, text, result)
        
        # 步骤6：提取关键信息
        self._log("步骤5: 提取关键信息...")
        result = self._extract_key_information(text, result)
        
        # 统计
        result.sections_found = len(result.sections)
        result.fields_extracted = sum(len(s.get("fields", {})) for s in result.sections.values())
        
        if result.sections or result.product_name or result.cas_numbers:
            result.success = True
            result.message = (
                f"解析成功：识别到 {result.sections_found} 个部分，"
                f"{result.fields_extracted} 个字段，"
                f"{len(result.ingredients)} 个成分"
            )
        else:
            result.success = False
            result.message = "未能识别到MSDS结构化内容"

        # 输出每个部分、每个字段的解析过程
        if result.sections:
            def _truncate_val(v, max_len=50):
                s = str(v).strip() if v is not None else ""
                return s[:max_len] + "..." if len(s) > max_len else s
            for sec_num in sorted(result.sections.keys()):
                sec_data = result.sections[sec_num]
                if not isinstance(sec_data, dict):
                    continue
                fields = sec_data.get("fields") if isinstance(sec_data.get("fields"), dict) else sec_data
                if not isinstance(fields, dict):
                    continue
                name = GHS_SECTION_NAMES_ZH.get(sec_num, f"第{sec_num}部分")
                self._log(f"正在解析第 {sec_num} 部分 {name}...")
                for field_name, value in fields.items():
                    if field_name == "ingredients":
                        if isinstance(value, list):
                            self._log(f"  解析 成分信息: 提取 -> {len(value)} 个成分")
                        continue
                    if value is not None and str(value).strip():
                        self._log(f"  解析 {field_name}: 提取 -> {_truncate_val(value)}")

        self._log(result.message)
        return result
    
    def _detect_pdf_type(
        self, pdf_path: Path
    ) -> Tuple[str, int, str, Optional[bool], Dict[str, Any]]:
        """
        检测PDF类型：文本型 vs 扫描版 vs 混合型 vs 加密
        
        :return: (text, page_count, engine, is_text_pdf, metadata)
        metadata包含：pdf_type, is_encrypted, creator, text_density, image_ratio等
        """
        text = ""
        page_count = 0
        engine = ""
        is_text_pdf = None
        metadata: Dict[str, Any] = {
            "pdf_type": "unknown",
            "is_encrypted": False,
            "creator": None,
            "text_density": 0.0,  # 文本密度（每页平均字符数）
            "image_ratio": 0.0,  # 图像比例（图像页数/总页数）
            "encoding": "utf-8",
        }
        
        # 首先尝试使用PyMuPDF检测加密状态和元数据
        if _PYMUPDF_AVAILABLE:
            try:
                doc = fitz.open(pdf_path)
                page_count = len(doc)
                metadata["is_encrypted"] = doc.is_encrypted
                metadata["creator"] = doc.metadata.get("creator", None)
                
                # 如果加密，尝试解密（通常需要密码）
                if doc.is_encrypted:
                    try:
                        # 尝试空密码解密
                        doc.authenticate("")
                        metadata["is_encrypted"] = False
                    except:
                        # 解密失败，返回错误
                        doc.close()
                        return "", page_count, "PyMuPDF", False, metadata
                
                # 分析PDF类型：计算文本密度和图像比例
                total_chars = 0
                image_pages = 0
                text_parts = []
                
                for i in range(page_count):
                    page = doc.load_page(i)
                    page_text = page.get_text()
                    
                    if page_text and len(page_text.strip()) > 0:
                        text_parts.append(page_text)
                        total_chars += len(page_text)
                    else:
                        # 检查是否有图像
                        image_list = page.get_images()
                        if image_list:
                            image_pages += 1
                
                doc.close()
                
                # 计算文本密度和图像比例
                if page_count > 0:
                    metadata["text_density"] = total_chars / page_count
                    metadata["image_ratio"] = image_pages / page_count
                
                # 判断PDF类型
                if metadata["is_encrypted"]:
                    metadata["pdf_type"] = "encrypted"
                    return "", page_count, "PyMuPDF", False, metadata
                elif total_chars > 0 and image_pages == 0:
                    metadata["pdf_type"] = "text_based"
                    text = "\n".join(text_parts)
                    engine = "PyMuPDF"
                    is_text_pdf = True
                elif total_chars > 0 and image_pages > 0:
                    metadata["pdf_type"] = "mixed"
                    text = "\n".join(text_parts)
                    engine = "PyMuPDF"
                    is_text_pdf = True  # 有文本，但可能需要OCR补充
                else:
                    metadata["pdf_type"] = "scanned"
                    is_text_pdf = False
                
            except Exception as e:
                self._log(f"PyMuPDF检测失败: {str(e)}")
        
        # 如果PyMuPDF未提取到足够文本，尝试pdfplumber
        min_text_length = self.config.min_text_length
        if (not text or len(text.strip()) < min_text_length) and _PDFPLUMBER_AVAILABLE:
            try:
                with pdfplumber.open(pdf_path) as pdf:
                    if page_count == 0:
                        page_count = len(pdf.pages)
                    
                    parts = []
                    for p in pdf.pages:
                        t = p.extract_text()
                        if t:
                            parts.append(t)
                    
                    extracted_text = "\n".join(parts)
                    if len(extracted_text.strip()) > len(text.strip()):
                        text = extracted_text
                        engine = "pdfplumber"
                        if text and len(text.strip()) > min_text_length:
                            is_text_pdf = True
                            if metadata["pdf_type"] == "unknown":
                                metadata["pdf_type"] = "text_based"
            except Exception as e:
                self._log(f"pdfplumber提取失败: {str(e)}")
        
        # 如果仍然失败，尝试pdfminer
        if (not text or len(text.strip()) < min_text_length) and _PDFMINER_AVAILABLE and pdfminer_extract_text:
            try:
                extracted_text = pdfminer_extract_text(str(pdf_path))
                if len(extracted_text.strip()) > len(text.strip()):
                    text = extracted_text
                    engine = "pdfminer"
                    if text and len(text.strip()) > min_text_length:
                        is_text_pdf = True
                        if metadata["pdf_type"] == "unknown":
                            metadata["pdf_type"] = "text_based"
            except Exception as e:
                self._log(f"pdfminer提取失败: {str(e)}")
        
        # 最终判断
        if not text or len(text.strip()) < min_text_length:
            if metadata["pdf_type"] == "unknown":
                metadata["pdf_type"] = "scanned"
            is_text_pdf = False
        
        # 文本质量评估
        if text:
            metadata["text_quality"] = self._assess_text_quality(text)
            # 检测编码
            try:
                text.encode('utf-8')
                metadata["encoding"] = "utf-8"
            except UnicodeEncodeError:
                try:
                    text.encode('gbk')
                    metadata["encoding"] = "gbk"
                except:
                    metadata["encoding"] = "unknown"
        
        return text.strip(), page_count, engine, is_text_pdf, metadata
    
    def _assess_text_quality(self, text: str) -> Dict[str, Any]:
        """
        评估文本质量
        
        :param text: 文本内容
        :return: 质量评估字典
        """
        quality = {
            "total_chars": len(text),
            "chinese_chars": len([c for c in text if '\u4e00' <= c <= '\u9fff']),
            "english_chars": len([c for c in text if c.isalpha() and ord(c) < 128]),
            "numeric_chars": len([c for c in text if c.isdigit()]),
            "whitespace_ratio": text.count(' ') / len(text) if text else 0,
            "has_mixed_lang": False,
        }
        
        # 判断是否中英文混合
        quality["has_mixed_lang"] = quality["chinese_chars"] > 0 and quality["english_chars"] > 0
        
        # 计算完整性（基于常见MSDS关键词）
        msds_keywords = ["产品名称", "CAS", "GHS", "危险性", "Hazard", "Product", "Section"]
        found_keywords = sum(1 for kw in msds_keywords if kw in text)
        quality["completeness_score"] = found_keywords / len(msds_keywords) if msds_keywords else 0
        
        return quality
    
    def _ocr_pdf(self, pdf_path: Path, pdf_metadata: Optional[Dict[str, Any]] = None) -> str:
        """
        对PDF进行OCR（扫描版PDF，增强版）
        
        :param pdf_path: PDF文件路径
        :param pdf_metadata: PDF元数据（可选）
        :return: OCR提取的文本
        """
        if not (_PYTESSERACT_AVAILABLE and _PIL_AVAILABLE and _PYMUPDF_AVAILABLE):
            return ""
        
        try:
            # 导入OCR增强器
            from .ocr_enhancer import OCREnhancer
            ocr_enhancer = OCREnhancer(config=self.config)
            
            doc = fitz.open(pdf_path)
            parts = []
            ocr_quality_scores = []
            
            dpi = self.config.ocr_dpi if self.config else 150
            
            for i in range(len(doc)):
                self._log(f"OCR处理第 {i+1}/{len(doc)} 页...")
                page = doc.load_page(i)
                pix = page.get_pixmap(dpi=dpi, alpha=False)
                
                try:
                    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                except Exception:
                    from io import BytesIO
                    buf = pix.tobytes("png")
                    img = Image.open(BytesIO(buf)).convert("RGB")
                
                # 使用OCR增强器进行识别
                ocr_text, ocr_metadata = ocr_enhancer.perform_ocr(img, dpi=dpi)
                
                if ocr_text and ocr_text.strip():
                    # 后处理文本
                    processed_text = ocr_enhancer.postprocess_text(ocr_text)
                    if processed_text:
                        parts.append(processed_text)
                        
                        # 评估OCR质量
                        quality = ocr_enhancer.assess_ocr_quality(processed_text, ocr_metadata)
                        ocr_quality_scores.append(quality.get("confidence", 0))
                        
                        # 如果置信度低，记录警告
                        if quality.get("confidence", 0) < 50:
                            self._log(f"警告：第 {i+1} 页OCR置信度较低 ({quality.get('confidence', 0):.1f}%)")
            
            doc.close()
            
            # 计算平均置信度
            if ocr_quality_scores:
                avg_confidence = sum(ocr_quality_scores) / len(ocr_quality_scores)
                self._log(f"OCR平均置信度: {avg_confidence:.1f}%")
            
            return "\n".join(parts)
        except Exception as e:
            self._log(f"OCR失败: {str(e)}")
            # 如果OCR增强器不可用，回退到基础OCR
            try:
                doc = fitz.open(pdf_path)
                parts = []
                for i in range(len(doc)):
                    page = doc.load_page(i)
                    pix = page.get_pixmap(dpi=150, alpha=False)
                    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    ocr_text = pytesseract.image_to_string(img, lang="chi_sim+eng")
                    if ocr_text and ocr_text.strip():
                        parts.append(ocr_text.strip())
                doc.close()
                return "\n".join(parts)
            except Exception:
                return ""
    
    def _parse_with_sds_parser(
        self, pdf_path: Path, text: str
    ) -> Optional[Dict[str, Any]]:
        """
        使用sds_parser解析
        
        :param pdf_path: PDF文件路径
        :param text: 提取的文本
        :return: 结构化数据
        """
        if not _SDS_PARSER_AVAILABLE:
            return None
        
        try:
            # sds_parser通常接受文件路径
            parsed = sds_parser.parse(str(pdf_path))
            if parsed:
                return self._convert_sds_parser_result(parsed)
        except Exception as e:
            self._log(f"sds_parser解析错误: {str(e)}")
        
        return None
    
    def _parse_with_tungsten(
        self, pdf_path: Path, text: str
    ) -> Optional[Dict[str, Any]]:
        """
        使用tungsten_sds解析
        
        :param pdf_path: PDF文件路径
        :param text: 提取的文本
        :return: 结构化数据
        """
        if not _TUNGSTEN_SDS_AVAILABLE:
            return None
        
        try:
            # tungsten_sds通常接受文件路径或文本
            parsed = tungsten_sds.parse(str(pdf_path))
            if parsed:
                return self._convert_tungsten_result(parsed)
        except Exception as e:
            self._log(f"tungsten_sds解析错误: {str(e)}")
        
        return None
    
    def _parse_with_custom_rules(self, text: str, template_type: str = PDFTemplateType.UNKNOWN) -> Dict[str, Any]:
        """
        使用自定义规则解析（fallback，支持模板特定规则）
        
        :param text: PDF文本内容
        :param template_type: PDF模板类型
        :return: 结构化数据
        """
        result: Dict[str, Any] = {}
        
        # 如果识别到模板，使用模板特定的解析规则
        if template_type != PDFTemplateType.UNKNOWN:
            from .pdf_template_detector import PDFTemplateDetector
            detector = PDFTemplateDetector()
            parsing_rules = detector.get_parsing_rules(template_type)
            
            # 使用模板预测的章节位置
            section_positions = detector.predict_section_positions(text, template_type)
            if not section_positions:
                # 如果模板预测失败，回退到通用识别
                section_positions = self._identify_sections(text)
        else:
            # 识别16个部分（通用方法）
            section_positions = self._identify_sections(text)
        
        # 提取各部分内容
        for section_num in range(1, 17):
            content = self._extract_section_content(text, section_num, section_positions)
            if content:
                parsed = self._parse_section_enhanced(section_num, content)
                if parsed:
                    result[f"section_{section_num}"] = parsed
                    result[f"section_{section_num}_raw"] = content
        
        return result
    
    def _identify_sections(self, text: str) -> Dict[int, int]:
        """
        识别各部分在文本中的位置
        
        :param text: 文本内容
        :return: {section_num: line_index}
        """
        positions: Dict[int, int] = {}
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            for section_num, patterns in SECTION_PATTERNS_ENHANCED.items():
                if section_num in positions:
                    continue
                
                # 检查中文模式
                for pattern_str in patterns.get("zh", []):
                    if re.search(pattern_str, line, re.IGNORECASE):
                        positions[section_num] = i
                        break
                
                # 检查英文模式
                if section_num not in positions:
                    for pattern_str in patterns.get("en", []):
                        if re.search(pattern_str, line, re.IGNORECASE):
                            positions[section_num] = i
                            break
        
        return positions
    
    def _extract_section_content(
        self, text: str, section_num: int, positions: Dict[int, int]
    ) -> str:
        """
        提取指定部分的内容
        
        :param text: 文本内容
        :param section_num: 部分编号
        :param positions: 各部分位置字典
        :return: 部分内容
        """
        lines = text.split('\n')
        start_pos = positions.get(section_num)
        
        if start_pos is None:
            return ""
        
        # 查找下一个部分的开始位置
        end_pos = len(lines)
        for next_section in range(section_num + 1, 17):
            if next_section in positions:
                end_pos = positions[next_section]
                break
        
        content_lines = lines[start_pos:end_pos]
        return '\n'.join(content_lines)
    
    def _parse_section_enhanced(
        self, section_num: int, content: str
    ) -> Dict[str, Any]:
        """
        增强的部分解析（提取结构化字段，使用专门的Section解析器）
        
        :param section_num: 部分编号
        :param content: 部分内容
        :return: 结构化字段字典
        """
        result: Dict[str, Any] = {}
        fields: Dict[str, Any] = {}
        
        # 使用专门的Section解析器
        try:
            if section_num == 1:
                from .section_parsers.section1_parser import Section1Parser
                parser = Section1Parser()
                fields = parser.parse(content)
            elif section_num == 2:
                from .section_parsers.section2_parser import Section2Parser
                parser = Section2Parser()
                fields = parser.parse(content)
            elif section_num == 3:
                from .section_parsers.section3_parser import Section3Parser
                parser = Section3Parser()
                fields = parser.parse(content)
            elif section_num == 8:
                from .section_parsers.section8_parser import Section8Parser
                parser = Section8Parser()
                fields = parser.parse(content)
            elif section_num == 9:
                from .section_parsers.section9_parser import Section9Parser
                parser = Section9Parser()
                fields = parser.parse(content)
            elif section_num == 11:
                from .section_parsers.section11_parser import Section11Parser
                parser = Section11Parser()
                fields = parser.parse(content)
            elif section_num == 12:
                # 第十二部分：生态学信息（使用旧方法，可后续添加专门解析器）
                fields.update(self._parse_section12_enhanced(content))
            elif section_num == 14:
                # 第十四部分：运输信息（使用旧方法，可后续添加专门解析器）
                fields.update(self._parse_section14_enhanced(content))
            else:
                # 第 4、5、6、7、10、13、15、16 部分：使用 keyword_extractor 提取字段
                try:
                    from .keyword_extractor import extract_fields_from_text
                    extracted = extract_fields_from_text(content)
                    if extracted:
                        fields.update(extracted)
                    else:
                        fields["content"] = content.strip()
                except Exception:
                    fields["content"] = content.strip()
        except Exception as e:
            # 如果解析器失败，回退到旧方法
            self._log(f"Section {section_num} 解析器失败，使用旧方法: {str(e)}")
            if section_num == 1:
                fields.update(self._parse_section1_enhanced(content))
            elif section_num == 2:
                fields.update(self._parse_section2_enhanced(content))
            elif section_num == 3:
                fields.update(self._parse_section3_enhanced(content))
            elif section_num == 8:
                fields.update(self._parse_section8_enhanced(content))
            elif section_num == 9:
                fields.update(self._parse_section9_enhanced(content))
            elif section_num == 11:
                fields.update(self._parse_section11_enhanced(content))
            elif section_num == 12:
                fields.update(self._parse_section12_enhanced(content))
            elif section_num == 14:
                fields.update(self._parse_section14_enhanced(content))
            else:
                try:
                    from .keyword_extractor import extract_fields_from_text
                    extracted = extract_fields_from_text(content)
                    if extracted:
                        fields.update(extracted)
                    else:
                        fields["content"] = content.strip()
                except Exception:
                    fields["content"] = content.strip()
        
        if fields:
            result["fields"] = fields
            result["raw_content"] = content.strip()
        
        return result
    
    def _parse_section1_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第一部分：化学品及企业标识（增强版）"""
        fields = {}
        
        # 产品名称
        patterns = [
            r"产品名称[：:]\s*(.+?)(?:\n|$)",
            r"Product\s*Name[：:]\s*(.+?)(?:\n|$)",
            r"Chemical\s*Name[：:]\s*(.+?)(?:\n|$)",
            r"物质名称[：:]\s*(.+?)(?:\n|$)",
        ]
        for pat in patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE)
            if m:
                fields["产品名称"] = m.group(1).strip()
                break
        
        # CAS号
        cas_pattern = r"CAS[号\s]*[：:]\s*(\d{2,7}-\d{2}-\d)"
        cas_match = re.search(cas_pattern, content, re.IGNORECASE)
        if cas_match:
            fields["CAS号"] = cas_match.group(1)
        
        # 分子式
        mol_patterns = [
            r"分子式[：:]\s*([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*)*)",
            r"Molecular\s*Formula[：:]\s*([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*)*)",
        ]
        for pat in mol_patterns:
            m = re.search(pat, content, re.IGNORECASE)
            if m:
                fields["分子式"] = m.group(1).strip()
                break
        
        # 分子量
        mw_patterns = [
            r"分子量[：:]\s*([0-9.]+)",
            r"Molecular\s*Weight[：:]\s*([0-9.]+)",
        ]
        for pat in mw_patterns:
            m = re.search(pat, content, re.IGNORECASE)
            if m:
                fields["分子量"] = m.group(1).strip()
                break
        
        # 公司信息
        company_patterns = [
            r"公司[：:]\s*(.+?)(?:\n|$)",
            r"Company[：:]\s*(.+?)(?:\n|$)",
        ]
        for pat in company_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE)
            if m:
                fields["公司名称"] = m.group(1).strip()
                break
        
        return fields
    
    def _parse_section2_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第二部分：危险性概述（增强版，支持H/P代码和描述）"""
        fields = {}
        
        # GHS分类
        ghs_patterns = [
            r"GHS\s*危险性类别[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"GHS\s*Classification[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"危险性类别[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        for pat in ghs_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                ghs_text = m.group(1).strip()
                # 清理文本
                ghs_text = re.sub(r'\s+', ' ', ghs_text)
                if len(ghs_text) < 500:
                    fields["GHS分类"] = ghs_text
                break
        
        # 信号词
        signal_patterns = [
            r"信号词[：:]\s*(危险|警告|Danger|Warning)",
            r"Signal\s*Word[：:]\s*(危险|警告|Danger|Warning)",
        ]
        for pat in signal_patterns:
            m = re.search(pat, content, re.IGNORECASE)
            if m:
                fields["信号词"] = m.group(1).strip()
                break
        
        # 危险性说明（H代码 + 描述）
        h_statements = self._extract_h_statements_with_descriptions(content)
        if h_statements:
            fields["危险性说明"] = "\n".join(h_statements)
        
        # 防范说明（P代码 + 描述，按类别分组）
        p_statements = self._extract_p_statements_with_descriptions(content)
        if p_statements:
            fields["防范说明"] = p_statements
        
        return fields
    
    def _extract_h_statements_with_descriptions(self, content: str) -> List[str]:
        """
        提取H代码及其描述
        
        :param content: 文本内容
        :return: H代码列表，格式：["H302 吞咽有害。", ...]
        """
        h_statements = []
        
        # 匹配H代码及其后的描述
        # 模式1: H302 吞咽有害。
        pattern1 = r"\b(H\d{3}(?:\+\d{3})?)\s+([^H\n]+?)(?=\n|H\d{3}|$)"
        matches1 = re.finditer(pattern1, content, re.IGNORECASE)
        for m in matches1:
            h_code = m.group(1).upper()
            desc = m.group(2).strip()
            # 清理描述（移除多余空格和标点）
            desc = re.sub(r'\s+', ' ', desc).strip('，。；：')
            if desc:
                h_statements.append(f"{h_code} {desc}")
        
        # 模式2: 如果模式1没找到，尝试查找单独的H代码
        if not h_statements:
            h_codes = re.findall(r"\b(H\d{3}(?:\+\d{3})?)\b", content, re.IGNORECASE)
            # 尝试从本地数据库获取描述
            try:
                from src.hazard_statement_database import HazardStatementDatabase
                db = HazardStatementDatabase()
                for h_code in h_codes:
                    h_code_upper = h_code.upper()
                    desc = db.lookup_description(h_code_upper)
                    if desc:
                        h_statements.append(f"{h_code_upper} {desc}")
                    else:
                        h_statements.append(h_code_upper)
            except Exception:
                # 如果数据库不可用，只返回代码
                h_statements = [h.upper() for h in h_codes]
        
        # 去重并保持顺序
        seen = set()
        unique_statements = []
        for stmt in h_statements:
            h_code_match = re.search(r'H\d{3}(?:\+\d{3})?', stmt, re.IGNORECASE)
            if h_code_match:
                h_code = h_code_match.group(0).upper()
                if h_code not in seen:
                    seen.add(h_code)
                    unique_statements.append(stmt)
        
        return unique_statements
    
    def _extract_p_statements_with_descriptions(self, content: str) -> str:
        """
        提取P代码及其描述，按类别分组
        
        :param content: 文本内容
        :return: 格式化的防范说明文本
        """
        p_by_category: Dict[str, List[str]] = {
            "预防措施": [],
            "事故响应": [],
            "安全储存": [],
            "废弃处置": [],
        }
        
        # 匹配P代码及其描述
        # 模式1: P264 作业后彻底清洗。
        pattern1 = r"\b(P\d{3}(?:\+\d{3})?)\s+([^P\n]+?)(?=\n|P\d{3}|预防措施|事故响应|安全储存|废弃处置|$)"
        matches1 = re.finditer(pattern1, content, re.IGNORECASE)
        
        p_statements_map: Dict[str, str] = {}
        for m in matches1:
            p_code = m.group(1).upper()
            desc = m.group(2).strip()
            desc = re.sub(r'\s+', ' ', desc).strip('，。；：')
            if desc:
                p_statements_map[p_code] = desc
        
        # 如果模式1没找到，尝试从本地数据库获取
        if not p_statements_map:
            p_codes = re.findall(r"\b(P\d{3}(?:\+\d{3})?)\b", content, re.IGNORECASE)
            try:
                from src.precaution_statement_database import PrecautionStatementDatabase
                db = PrecautionStatementDatabase()
                for p_code in p_codes:
                    p_code_upper = p_code.upper()
                    desc = db.lookup_description(p_code_upper)
                    if desc:
                        p_statements_map[p_code_upper] = desc
            except Exception:
                pass
        
        # 按类别分组P代码
        for p_code, desc in p_statements_map.items():
            category = self._classify_p_code(p_code)
            if category in p_by_category:
                p_by_category[category].append(f"{p_code} {desc}")
        
        # 构建格式化文本
        result_parts = []
        for category, statements in p_by_category.items():
            if statements:
                result_parts.append(category)
                result_parts.extend(statements)
                result_parts.append("")  # 空行分隔
        
        return "\n".join(result_parts).strip()
    
    def _classify_p_code(self, p_code: str) -> str:
        """
        根据P代码分类到防范类别
        
        :param p_code: P代码（如P201, P260, P301+P312等）
        :return: 类别名称
        """
        p_num_match = re.search(r'P(\d{3})', p_code.upper())
        if not p_num_match:
            return "预防措施"
        
        p_num = int(p_num_match.group(1))
        
        # P2xx: 预防措施
        if 200 <= p_num < 300:
            return "预防措施"
        # P3xx: 事故响应
        elif 300 <= p_num < 400:
            return "事故响应"
        # P4xx: 安全储存
        elif 400 <= p_num < 500:
            return "安全储存"
        # P5xx: 废弃处置
        elif 500 <= p_num < 600:
            return "废弃处置"
        else:
            return "预防措施"
    
    def _parse_section3_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第三部分：组成/成分信息（增强版，支持表格提取）"""
        fields = {}
        ingredients = []
        
        # 提取CAS号列表
        cas_pattern = r"\b(\d{2,7}-\d{2}-\d)\b"
        cas_matches = re.findall(cas_pattern, content)
        if cas_matches:
            fields["cas_numbers"] = list(set(cas_matches))
        
        # 尝试提取表格形式的成分信息
        ingredients = self._extract_ingredients_from_table_enhanced(content)
        if ingredients:
            fields["ingredients"] = ingredients
        
        return fields
    
    def _extract_ingredients_from_table_enhanced(
        self, content: str
    ) -> List[Dict[str, Any]]:
        """
        从表格中提取成分信息（增强版）
        
        :param content: 部分内容
        :return: 成分列表
        """
        ingredients = []
        lines = content.split('\n')
        
        # 查找包含CAS号的行
        for i, line in enumerate(lines):
            cas_match = re.search(r"(\d{2,7}-\d{2}-\d)", line)
            if cas_match:
                cas = cas_match.group(1)
                ingredient: Dict[str, Any] = {"cas_number": cas}
                
                # 尝试提取中文名称（包含中文字符）
                chinese_match = re.search(r"([\u4e00-\u9fff]+(?:[\u4e00-\u9fff\s]+)*)", line)
                if chinese_match:
                    ingredient["chinese_name"] = chinese_match.group(1).strip()
                
                # 尝试提取英文名称（字母单词）
                english_match = re.search(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)", line)
                if english_match:
                    ingredient["english_name"] = english_match.group(1).strip()
                
                # 提取含量（百分比）
                conc_match = re.search(r"(\d+\.?\d*)\s*%", line)
                if conc_match:
                    ingredient["concentration"] = conc_match.group(1) + "%"
                
                # 提取危险性类别
                hazard_match = re.search(r"(Acute\s*Tox\.?\s*\d+|Carc\.?\s*\d+|Skin\s*Sens\.?\s*\d+)", line, re.IGNORECASE)
                if hazard_match:
                    ingredient["hazard_category"] = hazard_match.group(1)
                
                if ingredient:
                    ingredients.append(ingredient)
        
        return ingredients
    
    def _parse_section8_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第八部分：接触控制/个体防护（增强版）"""
        fields: Dict[str, Any] = {}
        
        # 工程控制
        for pat in [
            r"工程控制[^：:]*[：:]\s*(.+?)(?=\n\n|职业接触限值|个体防护|呼吸系统|$)",
            r"Engineering\s*Control[^：:]*[：:]\s*(.+?)(?=\n\n|Occupational|Personal|Respiratory|$)",
        ]:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                fields["工程控制"] = m.group(1).strip()[:2000]
                break
        
        # 职业接触限值（整段或表格）
        for pat in [
            r"职业接触限值[^：:]*[：:]\s*(.+?)(?=\n\n[^\s]|工程控制|个体防护|呼吸系统|$)",
            r"Occupational\s*Exposure[^：:]*[：:]\s*(.+?)(?=\n\n[^\s]|Engineering|Personal|Respiratory|$)",
        ]:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                fields["职业接触限值"] = m.group(1).strip()[:3000]
                break
        
        # 呼吸系统防护、眼睛防护、手防护、皮肤和身体防护
        for key, patterns in [
            ("呼吸系统防护", [r"呼吸系统防护[^：:]*[：:]\s*(.+?)(?=\n\n|眼睛|手防护|皮肤|$)", r"Respiratory[^：:]*[：:]\s*(.+?)(?=\n\n|Eye|Hand|Skin|$)"]),
            ("眼睛防护", [r"眼睛防护[^：:]*[：:]\s*(.+?)(?=\n\n|手防护|皮肤|呼吸|$)", r"Eye\s*Protection[^：:]*[：:]\s*(.+?)(?=\n\n|Hand|Skin|Respiratory|$)"]),
            ("手防护", [r"手防护[^：:]*[：:]\s*(.+?)(?=\n\n|皮肤|呼吸|眼睛|$)", r"Hand\s*Protection[^：:]*[：:]\s*(.+?)(?=\n\n|Skin|Respiratory|Eye|$)"]),
            ("皮肤和身体防护", [r"皮肤和身体防护[^：:]*[：:]\s*(.+?)(?=\n\n|呼吸|眼睛|手|特殊|$)", r"Skin\s*and\s*Body[^：:]*[：:]\s*(.+?)(?=\n\n|Respiratory|Eye|Hand|Special|$)"]),
        ]:
            for pat in patterns:
                m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
                if m:
                    fields[key] = m.group(1).strip()[:1500]
                    break
        
        # 特殊条件下的特殊防护措施
        for pat in [
            r"特殊条件下的特殊防护措施[^：:]*[：:]\s*(.+?)$",
            r"Special\s*protection[^：:]*[：:]\s*(.+?)$",
        ]:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                fields["特殊条件下的特殊防护措施"] = m.group(1).strip()[:1500]
                break
        
        return fields
    
    def _parse_section9_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第九部分：理化性质（增强版）"""
        fields = {}
        
        patterns = {
            "沸点": [
                r"沸点[：:]\s*([0-9.]+)\s*[℃°C]",
                r"Boiling\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            ],
            "熔点": [
                r"熔点[：:]\s*([0-9.]+)\s*[℃°C]",
                r"Melting\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            ],
            "闪点": [
                r"闪点[：:]\s*([0-9.]+)\s*[℃°C]",
                r"Flash\s*Point[：:]\s*([0-9.]+)\s*[℃°C]",
            ],
            "密度": [
                r"密度[：:]\s*([0-9.]+)\s*(?:g/cm³|g/ml|kg/m³)",
                r"Density[：:]\s*([0-9.]+)",
            ],
            "分子量": [
                r"分子量[：:]\s*([0-9.]+)",
                r"Molecular\s*Weight[：:]\s*([0-9.]+)",
            ],
        }
        
        for field_name, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, content, re.IGNORECASE)
                if m:
                    fields[field_name] = m.group(1).strip()
                    break
        
        return fields
    
    def _parse_section11_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第十一部分：毒理学信息（增强版）"""
        fields = {}
        
        # LD50
        ld50_patterns = [
            r"LD50[：:]\s*(.+?)(?:\n|$)",
            r"LD\s*50[：:]\s*(.+?)(?:\n|$)",
        ]
        for pat in ld50_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE)
            if m:
                fields["LD50"] = m.group(1).strip()
                break
        
        # LC50
        lc50_patterns = [
            r"LC50[：:]\s*(.+?)(?:\n|$)",
            r"LC\s*50[：:]\s*(.+?)(?:\n|$)",
        ]
        for pat in lc50_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE)
            if m:
                fields["LC50"] = m.group(1).strip()
                break
        
        # 急性毒性
        acute_patterns = [
            r"急性毒性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Acute\s*Toxicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        for pat in acute_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                fields["急性毒性"] = m.group(1).strip()
                break
        
        return fields
    
    def _parse_section12_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第十二部分：生态学信息（增强版）"""
        fields = {}
        
        # 生态毒性
        eco_patterns = [
            r"生态毒性[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
            r"Ecotoxicity[：:]\s*(.+?)(?:\n\n|\n[A-Z]|$)",
        ]
        for pat in eco_patterns:
            m = re.search(pat, content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            if m:
                fields["生态毒性"] = m.group(1).strip()
                break
        
        return fields
    
    def _parse_section14_enhanced(self, content: str) -> Dict[str, Any]:
        """解析第十四部分：运输信息（增强版）"""
        fields = {}
        
        # UN编号
        un_patterns = [
            r"UN[号\s]*[：:]\s*([A-Z]{2,4}\d{4})",
            r"UN\s*No[：:]\s*([A-Z]{2,4}\d{4})",
        ]
        for pat in un_patterns:
            m = re.search(pat, content, re.IGNORECASE)
            if m:
                fields["UN编号"] = m.group(1).strip()
                break
        
        return fields
    
    def _convert_sds_parser_result(
        self, parsed: Any
    ) -> Optional[Dict[str, Any]]:
        """
        转换sds_parser结果到标准格式
        
        :param parsed: sds_parser解析结果
        :return: 标准格式字典
        """
        # sds_parser的具体格式需要根据实际库的API调整
        # 这里提供一个通用转换模板
        result: Dict[str, Any] = {}
        
        try:
            # 假设sds_parser返回的是字典或对象
            if isinstance(parsed, dict):
                for key, value in parsed.items():
                    # 尝试映射到section
                    section_num = self._map_key_to_section(key)
                    if section_num:
                        result[f"section_{section_num}"] = {"fields": value}
                    else:
                        result[key] = value
            elif hasattr(parsed, '__dict__'):
                # 对象类型
                for key, value in parsed.__dict__.items():
                    section_num = self._map_key_to_section(key)
                    if section_num:
                        result[f"section_{section_num}"] = {"fields": value}
                    else:
                        result[key] = value
        except Exception as e:
            self._log(f"转换sds_parser结果失败: {str(e)}")
            return None
        
        return result if result else None
    
    def _convert_tungsten_result(
        self, parsed: Any
    ) -> Optional[Dict[str, Any]]:
        """
        转换tungsten_sds结果到标准格式
        
        :param parsed: tungsten_sds解析结果
        :return: 标准格式字典
        """
        # 类似sds_parser的转换逻辑
        return self._convert_sds_parser_result(parsed)
    
    def _map_key_to_section(self, key: str) -> Optional[int]:
        """
        将字段名映射到部分编号
        
        :param key: 字段名
        :return: 部分编号或None
        """
        key_lower = key.lower()
        
        if "identification" in key_lower or "标识" in key_lower or "product" in key_lower:
            return 1
        elif "hazard" in key_lower or "危险性" in key_lower:
            return 2
        elif "composition" in key_lower or "成分" in key_lower or "ingredient" in key_lower:
            return 3
        elif "first" in key_lower or "急救" in key_lower:
            return 4
        elif "fire" in key_lower or "消防" in key_lower:
            return 5
        elif "spill" in key_lower or "泄漏" in key_lower:
            return 6
        elif "handling" in key_lower or "储存" in key_lower or "操作" in key_lower:
            return 7
        elif "exposure" in key_lower or "接触" in key_lower or "防护" in key_lower:
            return 8
        elif "physical" in key_lower or "理化" in key_lower:
            return 9
        elif "stability" in key_lower or "稳定性" in key_lower:
            return 10
        elif "toxicological" in key_lower or "毒理" in key_lower:
            return 11
        elif "ecological" in key_lower or "生态" in key_lower:
            return 12
        elif "disposal" in key_lower or "废弃" in key_lower:
            return 13
        elif "transport" in key_lower or "运输" in key_lower:
            return 14
        elif "regulatory" in key_lower or "法规" in key_lower:
            return 15
        elif "other" in key_lower or "其他" in key_lower:
            return 16
        
        return None
    
    def _map_to_msds_structure(
        self,
        structured_data: Dict[str, Any],
        raw_text: str,
        result: EnhancedPDFParseResult,
    ) -> EnhancedPDFParseResult:
        """
        将结构化数据映射到MSDS标准结构
        
        :param structured_data: 结构化数据
        :param raw_text: 原始文本
        :param result: 解析结果对象
        :return: 更新后的结果对象
        """
        # 映射各个部分
        for key, value in structured_data.items():
            if key.startswith("section_") and key.endswith("_raw"):
                section_num = int(key.replace("section_", "").replace("_raw", ""))
                result.raw_sections[section_num] = value
            elif key.startswith("section_"):
                section_num = int(key.replace("section_", ""))
                if isinstance(value, dict):
                    result.sections[section_num] = value
                else:
                    result.sections[section_num] = {"fields": value}
        
        return result
    
    def _extract_key_information(
        self, text: str, result: EnhancedPDFParseResult
    ) -> EnhancedPDFParseResult:
        """
        提取关键信息（产品名称、CAS号、成分等）
        
        :param text: 文本内容
        :param result: 解析结果对象
        :return: 更新后的结果对象
        """
        # 提取产品名称
        if not result.product_name:
            section1 = result.sections.get(1, {})
            fields = section1.get("fields", {})
            result.product_name = fields.get("产品名称") or fields.get("Product Name")
            
            # 如果第一部分没有，尝试从文本开头提取
            if not result.product_name:
                lines = text.split('\n')[:10]
                for line in lines:
                    if re.search(r"产品名称|Product\s*Name|Chemical\s*Name", line, re.IGNORECASE):
                        m = re.search(r"[：:]\s*(.+)", line)
                        if m:
                            result.product_name = m.group(1).strip()
                            break
        
        # 提取CAS号
        cas_pattern = r"\b(\d{2,7}-\d{2}-\d)\b"
        cas_matches = re.findall(cas_pattern, text)
        if cas_matches:
            result.cas_numbers = list(set(cas_matches))
        
        # 提取成分信息
        section3 = result.sections.get(3, {})
        fields = section3.get("fields", {})
        if "ingredients" in fields:
            result.ingredients = fields["ingredients"]
        elif "cas_numbers" in fields:
            # 如果有CAS号但没有成分列表，创建基本成分条目
            for cas in fields["cas_numbers"]:
                result.ingredients.append({"cas_number": cas})
        
        return result


def import_pdf_enhanced(
    pdf_path: str | Path,
    progress_callback: Optional[Callable[[str], None]] = None,
    use_ocr: bool = True,
    config: Optional[PDFImportConfig] = None,
) -> EnhancedPDFParseResult:
    """
    增强PDF导入函数（统一接口）
    
    :param pdf_path: PDF文件路径
    :param progress_callback: 进度回调函数
    :param use_ocr: 是否使用OCR
    :param config: PDF导入配置对象，如果为None则使用默认配置
    :return: EnhancedPDFParseResult
    """
    importer = EnhancedPDFImporter(
        progress_callback=progress_callback,
        config=config
    )
    return importer.import_pdf(
        pdf_path,
        use_ocr=use_ocr,
        use_sds_parser=config.enable_sds_parser if config else True,
        use_tungsten=config.enable_tungsten if config else True,
    )
