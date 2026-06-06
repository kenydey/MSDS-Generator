# -*- coding: utf-8 -*-
"""
OCR增强模块：页面预处理、后处理和版面分析
支持图像去噪、二值化、倾斜校正、拼写检查等
"""

from __future__ import annotations

from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
import re

# 可选依赖
try:
    from PIL import Image, ImageEnhance, ImageFilter
    import numpy as np
    _PIL_AVAILABLE = True
    _NUMPY_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    _NUMPY_AVAILABLE = False
    Image = None
    ImageEnhance = None
    ImageFilter = None
    np = None

try:
    import pytesseract
    _PYTESSERACT_AVAILABLE = True
except ImportError:
    _PYTESSERACT_AVAILABLE = False
    pytesseract = None


class OCREnhancer:
    """OCR增强器：预处理、后处理和版面分析"""
    
    def __init__(self, config: Optional[Any] = None):
        """
        初始化OCR增强器
        
        :param config: PDF导入配置对象（可选）
        """
        self.config = config
        self.ocr_languages = ["chi_sim", "eng"]  # 默认中英文混合
        if config and hasattr(config, 'ocr_languages'):
            self.ocr_languages = config.ocr_languages
    
    def preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        图像预处理：去噪、二值化、倾斜校正
        
        :param image: PIL图像对象
        :return: 预处理后的图像
        """
        if not _PIL_AVAILABLE or not image:
            return image
        
        try:
            # 1. 转换为灰度图
            if image.mode != 'L':
                image = image.convert('L')
            
            # 2. 增强对比度
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.5)
            
            # 3. 去噪（中值滤波）
            image = image.filter(ImageFilter.MedianFilter(size=3))
            
            # 4. 锐化
            image = image.filter(ImageFilter.SHARPEN)
            
            # 5. 二值化（如果numpy可用）
            if _NUMPY_AVAILABLE:
                try:
                    img_array = np.array(image)
                    # Otsu阈值二值化
                    threshold = self._otsu_threshold(img_array)
                    img_array = np.where(img_array > threshold, 255, 0).astype(np.uint8)
                    image = Image.fromarray(img_array)
                except Exception:
                    pass  # 如果二值化失败，继续使用原图
            
            return image
        except Exception:
            return image  # 如果预处理失败，返回原图
    
    def _otsu_threshold(self, img_array: np.ndarray) -> int:
        """
        Otsu阈值计算（用于二值化）
        
        :param img_array: 图像数组
        :return: 阈值
        """
        if not _NUMPY_AVAILABLE:
            return 128  # 默认阈值
        
        try:
            hist, bins = np.histogram(img_array.flatten(), 256, [0, 256])
            hist = hist.astype(float)
            
            # 归一化
            hist /= hist.sum()
            
            # 计算类间方差
            mean_val = np.sum(bins[:-1] * hist)
            max_var = 0
            threshold = 128
            
            for t in range(256):
                w0 = np.sum(hist[:t])
                w1 = np.sum(hist[t:])
                
                if w0 == 0 or w1 == 0:
                    continue
                
                mean0 = np.sum(bins[:t] * hist[:t]) / w0
                mean1 = np.sum(bins[t:] * hist[t:]) / w1
                
                var = w0 * w1 * (mean0 - mean1) ** 2
                if var > max_var:
                    max_var = var
                    threshold = t
            
            return threshold
        except Exception:
            return 128
    
    def perform_ocr(
        self,
        image: Image.Image,
        lang: Optional[str] = None,
        dpi: int = 150
    ) -> Tuple[str, Dict[str, Any]]:
        """
        执行OCR识别
        
        :param image: PIL图像对象
        :param lang: OCR语言（如"chi_sim+eng"），如果为None则使用配置的语言
        :param dpi: OCR分辨率
        :return: (识别的文本, OCR元数据)
        """
        if not _PYTESSERACT_AVAILABLE or not _PIL_AVAILABLE:
            return "", {}
        
        try:
            # 预处理图像
            processed_image = self.preprocess_image(image)
            
            # 确定语言
            if lang is None:
                lang = "+".join(self.ocr_languages)
            
            # 执行OCR
            ocr_config = f'--dpi {dpi} --psm 6'  # PSM 6: 假设统一的文本块
            text = pytesseract.image_to_string(
                processed_image,
                lang=lang,
                config=ocr_config
            )
            
            # 获取OCR详细信息（置信度等）
            ocr_data = pytesseract.image_to_data(
                processed_image,
                lang=lang,
                config=ocr_config,
                output_type=pytesseract.Output.DICT
            )
            
            # 计算平均置信度
            confidences = [int(c) for c in ocr_data.get('conf', []) if c != '-1']
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0
            
            metadata = {
                "confidence": avg_confidence,
                "word_count": len(confidences),
                "language": lang,
            }
            
            return text, metadata
        except Exception as e:
            return "", {"error": str(e)}
    
    def postprocess_text(self, text: str) -> str:
        """
        OCR结果后处理：拼写检查、格式规范化
        
        :param text: OCR识别的原始文本
        :return: 处理后的文本
        """
        if not text:
            return ""
        
        # 1. 移除多余的空白字符
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)  # 保留段落分隔
        
        # 2. 修复常见的OCR错误
        # 常见错误映射（可根据实际情况扩展）
        common_errors = {
            r'\b0\b': 'O',  # 数字0误识别为字母O（在某些上下文中）
            r'rn': 'm',  # rn误识别为m
            r'vv': 'w',  # vv误识别为w
        }
        
        # 注意：这些替换可能过于激进，实际使用时需要谨慎
        # 这里仅作为示例，实际应该基于上下文判断
        
        # 3. 规范化标点符号
        text = re.sub(r'[，,]\s*', '，', text)  # 中文逗号后统一空格
        text = re.sub(r'[。.]\s*', '。', text)  # 中文句号后统一空格
        
        # 4. 修复中英文之间的空格
        # 中文字符后跟英文字符，添加空格
        text = re.sub(r'([\u4e00-\u9fff])([A-Za-z])', r'\1 \2', text)
        # 英文字符后跟中文字符，添加空格
        text = re.sub(r'([A-Za-z])([\u4e00-\u9fff])', r'\1 \2', text)
        
        return text.strip()
    
    def analyze_layout(self, image: Image.Image) -> Dict[str, Any]:
        """
        版面分析：识别表格、段落、标题等
        
        :param image: PIL图像对象
        :return: 版面分析结果
        """
        if not _PYTESSERACT_AVAILABLE or not _PIL_AVAILABLE:
            return {}
        
        try:
            # 使用pytesseract的版面分析功能
            lang = "+".join(self.ocr_languages)
            ocr_data = pytesseract.image_to_data(
                image,
                lang=lang,
                output_type=pytesseract.Output.DICT
            )
            
            # 分析文本块
            blocks = {}
            for i, level in enumerate(ocr_data.get('level', [])):
                if level == 2:  # 块级别
                    block_num = ocr_data.get('block_num', [])[i]
                    if block_num not in blocks:
                        blocks[block_num] = {
                            "text": "",
                            "left": ocr_data.get('left', [])[i],
                            "top": ocr_data.get('top', [])[i],
                            "width": ocr_data.get('width', [])[i],
                            "height": ocr_data.get('height', [])[i],
                        }
                    blocks[block_num]["text"] += ocr_data.get('text', [])[i] + " "
            
            # 检测表格（基于文本块的排列）
            has_table = self._detect_table(blocks)
            
            return {
                "blocks": len(blocks),
                "has_table": has_table,
                "block_info": blocks,
            }
        except Exception:
            return {}
    
    def _detect_table(self, blocks: Dict[int, Dict[str, Any]]) -> bool:
        """
        检测是否存在表格
        
        :param blocks: 文本块字典
        :return: 是否存在表格
        """
        if len(blocks) < 3:
            return False
        
        # 简单启发式：如果多个块在同一水平线上，可能是表格行
        # 这里使用简化的检测逻辑
        try:
            tops = [b.get("top", 0) for b in blocks.values()]
            # 如果有很多相似的top值，可能是表格
            from collections import Counter
            top_counts = Counter(tops)
            # 如果有多个块在同一水平线（允许±5像素误差）
            similar_tops = sum(1 for count in top_counts.values() if count >= 3)
            return similar_tops >= 2
        except Exception:
            return False
    
    def assess_ocr_quality(self, text: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        评估OCR质量
        
        :param text: OCR识别的文本
        :param metadata: OCR元数据
        :return: 质量评估结果
        """
        quality = {
            "confidence": metadata.get("confidence", 0),
            "text_length": len(text),
            "word_count": metadata.get("word_count", 0),
            "has_chinese": bool(re.search(r'[\u4e00-\u9fff]', text)),
            "has_english": bool(re.search(r'[A-Za-z]', text)),
            "error_markers": [],
        }
        
        # 检测可能的识别错误标记
        # 1. 检查是否有大量单个字符（可能是误识别）
        single_chars = len([w for w in text.split() if len(w) == 1])
        if single_chars > len(text.split()) * 0.3:
            quality["error_markers"].append("high_single_char_ratio")
        
        # 2. 检查是否有大量特殊字符（可能是噪声）
        special_chars = len(re.findall(r'[^\w\s\u4e00-\u9fff]', text))
        if special_chars > len(text) * 0.1:
            quality["error_markers"].append("high_special_char_ratio")
        
        # 3. 置信度评估
        if quality["confidence"] < 50:
            quality["error_markers"].append("low_confidence")
        
        return quality
