# -*- coding: utf-8 -*-
"""
PDF导入功能配置管理
统一管理PDF导入相关的配置参数、超时时间、文件限制等
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Dict, Any
from pathlib import Path


@dataclass
class PDFImportConfig:
    """PDF导入配置类"""
    
    # 文件限制
    max_file_size_mb: int = 100  # 最大文件大小（MB）
    min_text_length: int = 50  # 最小有效文本长度
    
    # 超时配置（秒）
    text_extraction_timeout: float = 30.0  # 文本提取超时
    ocr_timeout_per_page: float = 10.0  # 每页OCR超时
    parsing_timeout: float = 60.0  # 解析超时
    template_detection_timeout: float = 15.0  # 模板检测超时
    
    # OCR配置
    ocr_dpi: int = 150  # OCR分辨率
    ocr_languages: list[str] = field(default_factory=lambda: ["chi_sim", "eng"])  # OCR语言
    
    # 解析配置
    enable_sds_parser: bool = True  # 启用sds_parser
    enable_tungsten: bool = True  # 启用tungsten_sds
    enable_custom_rules: bool = True  # 启用自定义规则解析
    enable_template_detection: bool = True  # 启用模板检测
    
    # 日志配置
    log_level: str = "INFO"  # 日志级别：DEBUG, INFO, WARNING, ERROR
    log_format: str = "[%(asctime)s] %(levelname)s: %(message)s"  # 日志格式
    
    # 依赖库缓存
    _dependency_cache: Dict[str, bool] = field(default_factory=dict)
    
    def check_dependency(self, lib_name: str) -> bool:
        """
        检查依赖库是否可用（带缓存）
        
        :param lib_name: 库名称（如 'pdfplumber', 'pytesseract'）
        :return: 是否可用
        """
        if lib_name in self._dependency_cache:
            return self._dependency_cache[lib_name]
        
        available = False
        try:
            if lib_name == "pdfplumber":
                import pdfplumber
                available = True
            elif lib_name == "PyMuPDF" or lib_name == "fitz":
                import fitz
                available = True
            elif lib_name == "pdfminer":
                from pdfminer.high_level import extract_text
                available = True
            elif lib_name == "pytesseract":
                import pytesseract
                available = True
            elif lib_name == "Pillow" or lib_name == "PIL":
                from PIL import Image
                available = True
            elif lib_name == "sds_parser":
                import sds_parser
                available = True
            elif lib_name == "tungsten_sds":
                import tungsten_sds
                available = True
            elif lib_name == "pandas":
                import pandas
                available = True
        except ImportError:
            available = False
        
        self._dependency_cache[lib_name] = available
        return available
    
    def clear_dependency_cache(self):
        """清除依赖库缓存"""
        self._dependency_cache.clear()
    
    def validate_file_size(self, file_path: Path) -> tuple[bool, Optional[str]]:
        """
        验证文件大小
        
        :param file_path: 文件路径
        :return: (是否有效, 错误信息)
        """
        if not file_path.exists():
            return False, f"文件不存在: {file_path}"
        
        file_size_mb = file_path.stat().st_size / (1024 * 1024)
        if file_size_mb > self.max_file_size_mb:
            return False, f"文件大小 ({file_size_mb:.2f}MB) 超过限制 ({self.max_file_size_mb}MB)"
        
        return True, None
    
    def get_available_engines(self) -> Dict[str, bool]:
        """
        获取所有可用引擎的状态
        
        :return: 引擎名称到可用性的映射
        """
        return {
            "pdfplumber": self.check_dependency("pdfplumber"),
            "PyMuPDF": self.check_dependency("PyMuPDF"),
            "pdfminer": self.check_dependency("pdfminer"),
            "pytesseract": self.check_dependency("pytesseract"),
            "Pillow": self.check_dependency("Pillow"),
            "sds_parser": self.check_dependency("sds_parser"),
            "tungsten_sds": self.check_dependency("tungsten_sds"),
        }


# 默认配置实例
DEFAULT_CONFIG = PDFImportConfig()
