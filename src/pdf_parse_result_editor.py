# -*- coding: utf-8 -*-
"""
PDF解析结果编辑器
提供可编辑的解析结果数据结构，支持字段编辑、验证和编辑历史。

待接入：若需撤销/重做或置信度展示可接入 ImportPreviewDialog，
将 EditableParseResult.from_enhanced_pdf_result 作为预览数据底层结构。
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, List, Optional, Callable, Tuple
from copy import deepcopy
import json


@dataclass
class EditableField:
    """可编辑字段"""
    name: str  # 字段名称
    value: Any  # 字段值
    original_value: Any  # 原始值
    section_num: int  # 所属章节
    is_modified: bool = False  # 是否已修改
    confidence: float = 1.0  # 置信度（0-1）
    raw_text: str = ""  # 原始文本片段（用于验证）


@dataclass
class EditableSection:
    """可编辑章节"""
    section_num: int
    title: str
    fields: Dict[str, EditableField] = field(default_factory=dict)
    raw_content: str = ""  # 原始内容
    is_complete: bool = True  # 是否完整


@dataclass
class EditableParseResult:
    """可编辑的解析结果"""
    sections: Dict[int, EditableSection] = field(default_factory=dict)
    product_name: Optional[str] = None
    cas_numbers: List[str] = field(default_factory=list)
    ingredients: List[Dict[str, Any]] = field(default_factory=list)
    raw_text: str = ""  # 完整原始文本
    page_count: int = 0
    
    # 编辑历史
    _edit_history: List[Dict[str, Any]] = field(default_factory=list)
    _history_index: int = -1  # 当前历史位置
    _max_history_size: int = 50  # 最大历史记录数
    
    def add_field(
        self,
        section_num: int,
        field_name: str,
        value: Any,
        confidence: float = 1.0,
        raw_text: str = ""
    ) -> EditableField:
        """
        添加字段
        
        :param section_num: 章节编号
        :param field_name: 字段名称
        :param value: 字段值
        :param confidence: 置信度
        :param raw_text: 原始文本片段
        :return: EditableField对象
        """
        if section_num not in self.sections:
            # 创建新章节
            from .pdf_import_constants import get_section_name
            self.sections[section_num] = EditableSection(
                section_num=section_num,
                title=get_section_name(section_num)
            )
        
        section = self.sections[section_num]
        
        # 创建字段
        field_obj = EditableField(
            name=field_name,
            value=value,
            original_value=value,
            section_num=section_num,
            confidence=confidence,
            raw_text=raw_text
        )
        
        section.fields[field_name] = field_obj
        return field_obj
    
    def edit_field(
        self,
        section_num: int,
        field_name: str,
        new_value: Any,
        validate: bool = True
    ) -> Tuple[bool, Optional[str]]:
        """
        编辑字段
        
        :param section_num: 章节编号
        :param field_name: 字段名称
        :param new_value: 新值
        :param validate: 是否验证
        :return: (是否成功, 错误信息)
        """
        if section_num not in self.sections:
            return False, f"章节 {section_num} 不存在"
        
        section = self.sections[section_num]
        if field_name not in section.fields:
            return False, f"字段 {field_name} 不存在"
        
        field_obj = section.fields[field_name]
        
        # 验证新值
        if validate:
            is_valid, error_msg = self._validate_field_value(field_name, new_value)
            if not is_valid:
                return False, error_msg
        
        # 保存历史
        self._save_edit_history({
            "action": "edit_field",
            "section_num": section_num,
            "field_name": field_name,
            "old_value": field_obj.value,
            "new_value": new_value,
        })
        
        # 更新字段
        field_obj.value = new_value
        field_obj.is_modified = (new_value != field_obj.original_value)
        
        return True, None
    
    def delete_field(
        self,
        section_num: int,
        field_name: str
    ) -> bool:
        """
        删除字段
        
        :param section_num: 章节编号
        :param field_name: 字段名称
        :return: 是否成功
        """
        if section_num not in self.sections:
            return False
        
        section = self.sections[section_num]
        if field_name not in section.fields:
            return False
        
        # 保存历史
        field_obj = section.fields[field_name]
        self._save_edit_history({
            "action": "delete_field",
            "section_num": section_num,
            "field_name": field_name,
            "old_value": field_obj.value,
        })
        
        del section.fields[field_name]
        return True
    
    def get_field(
        self,
        section_num: int,
        field_name: str
    ) -> Optional[EditableField]:
        """
        获取字段
        
        :param section_num: 章节编号
        :param field_name: 字段名称
        :return: EditableField对象或None
        """
        if section_num not in self.sections:
            return None
        
        section = self.sections[section_num]
        return section.fields.get(field_name)
    
    def get_all_modified_fields(self) -> List[EditableField]:
        """
        获取所有已修改的字段
        
        :return: 已修改字段列表
        """
        modified = []
        for section in self.sections.values():
            for field_obj in section.fields.values():
                if field_obj.is_modified:
                    modified.append(field_obj)
        return modified
    
    def get_low_confidence_fields(self, threshold: float = 0.7) -> List[EditableField]:
        """
        获取低置信度字段
        
        :param threshold: 置信度阈值
        :return: 低置信度字段列表
        """
        low_confidence = []
        for section in self.sections.values():
            for field_obj in section.fields.values():
                if field_obj.confidence < threshold:
                    low_confidence.append(field_obj)
        return low_confidence
    
    def undo(self) -> bool:
        """
        撤销上一次编辑
        
        :return: 是否成功
        """
        if self._history_index < 0:
            return False
        
        history_item = self._edit_history[self._history_index]
        self._history_index -= 1
        
        # 执行撤销操作
        if history_item["action"] == "edit_field":
            section_num = history_item["section_num"]
            field_name = history_item["field_name"]
            old_value = history_item["old_value"]
            
            if section_num in self.sections:
                section = self.sections[section_num]
                if field_name in section.fields:
                    field_obj = section.fields[field_name]
                    field_obj.value = old_value
                    field_obj.is_modified = (old_value != field_obj.original_value)
                    return True
        
        elif history_item["action"] == "delete_field":
            # 恢复删除的字段（需要保存完整信息）
            # 这里简化处理，实际应该保存完整的字段信息
            pass
        
        return False
    
    def redo(self) -> bool:
        """
        重做上一次撤销
        
        :return: 是否成功
        """
        if self._history_index >= len(self._edit_history) - 1:
            return False
        
        self._history_index += 1
        history_item = self._edit_history[self._history_index]
        
        # 执行重做操作
        if history_item["action"] == "edit_field":
            section_num = history_item["section_num"]
            field_name = history_item["field_name"]
            new_value = history_item["new_value"]
            
            return self.edit_field(section_num, field_name, new_value, validate=False)[0]
        
        return False
    
    def _save_edit_history(self, history_item: Dict[str, Any]):
        """
        保存编辑历史
        
        :param history_item: 历史记录项
        """
        # 移除当前位置之后的历史（如果存在）
        if self._history_index < len(self._edit_history) - 1:
            self._edit_history = self._edit_history[:self._history_index + 1]
        
        # 添加新历史
        self._edit_history.append(history_item)
        self._history_index = len(self._edit_history) - 1
        
        # 限制历史大小
        if len(self._edit_history) > self._max_history_size:
            self._edit_history = self._edit_history[-self._max_history_size:]
            self._history_index = len(self._edit_history) - 1
    
    def _validate_field_value(
        self,
        field_name: str,
        value: Any
    ) -> Tuple[bool, Optional[str]]:
        """
        验证字段值
        
        :param field_name: 字段名称
        :param value: 字段值
        :return: (是否有效, 错误信息)
        """
        # CAS号验证
        if "CAS" in field_name or "cas" in field_name.lower():
            if isinstance(value, str):
                import re
                if not re.match(r'^\d{2,7}-\d{2}-\d$', value):
                    return False, "无效的CAS号格式"
        
        # 数值验证
        if field_name in ["沸点", "熔点", "闪点", "密度", "分子量", "Boiling Point", "Melting Point", "Flash Point", "Density", "Molecular Weight"]:
            if isinstance(value, str):
                try:
                    # 尝试提取数值
                    import re
                    numeric_str = re.sub(r'[^\d.]', '', value)
                    if numeric_str:
                        float(numeric_str)
                except (ValueError, TypeError):
                    return False, "无效的数值格式"
        
        # H代码验证
        if "H代码" in field_name or "Hazard" in field_name:
            if isinstance(value, str):
                import re
                h_codes = re.findall(r'\b(H\d{3}(?:\+\d{3})*)\b', value, re.IGNORECASE)
                if not h_codes and value.strip():
                    return False, "未找到有效的H代码"
        
        # P代码验证
        if "P代码" in field_name or "Precaution" in field_name:
            if isinstance(value, str):
                import re
                p_codes = re.findall(r'\b(P\d{3}(?:\+\d{3})*)\b', value, re.IGNORECASE)
                if not p_codes and value.strip():
                    return False, "未找到有效的P代码"
        
        return True, None
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典（用于序列化）
        
        :return: 字典表示
        """
        result = {
            "sections": {},
            "product_name": self.product_name,
            "cas_numbers": self.cas_numbers,
            "ingredients": self.ingredients,
            "raw_text": self.raw_text,
            "page_count": self.page_count,
        }
        
        for section_num, section in self.sections.items():
            result["sections"][section_num] = {
                "title": section.title,
                "raw_content": section.raw_content,
                "is_complete": section.is_complete,
                "fields": {
                    name: {
                        "value": field_obj.value,
                        "original_value": field_obj.original_value,
                        "is_modified": field_obj.is_modified,
                        "confidence": field_obj.confidence,
                        "raw_text": field_obj.raw_text,
                    }
                    for name, field_obj in section.fields.items()
                }
            }
        
        return result
    
    @classmethod
    def from_enhanced_pdf_result(
        cls,
        pdf_result: Any  # EnhancedPDFParseResult
    ) -> 'EditableParseResult':
        """
        从EnhancedPDFParseResult创建EditableParseResult
        
        :param pdf_result: EnhancedPDFParseResult对象
        :return: EditableParseResult对象
        """
        editable = cls()
        editable.product_name = pdf_result.product_name
        editable.cas_numbers = pdf_result.cas_numbers.copy()
        editable.ingredients = deepcopy(pdf_result.ingredients)
        editable.raw_text = pdf_result.raw_text
        editable.page_count = pdf_result.page_count
        
        # 转换章节
        for section_num, section_data in pdf_result.sections.items():
            from .pdf_import_constants import get_section_name
            section = EditableSection(
                section_num=section_num,
                title=get_section_name(section_num),
                raw_content=pdf_result.raw_sections.get(section_num, ""),
                is_complete=True
            )
            
            # 转换字段
            fields = section_data.get("fields", {})
            for field_name, field_value in fields.items():
                field_obj = EditableField(
                    name=field_name,
                    value=field_value,
                    original_value=field_value,
                    section_num=section_num,
                    confidence=0.8,  # 默认置信度
                    raw_text=""
                )
                section.fields[field_name] = field_obj
            
            editable.sections[section_num] = section
        
        return editable
    
    def to_enhanced_pdf_result_format(self) -> Dict[str, Any]:
        """
        转换为EnhancedPDFParseResult格式（用于导入）
        
        :return: 字典格式的解析结果
        """
        result = {
            "sections": {},
            "product_name": self.product_name,
            "cas_numbers": self.cas_numbers,
            "ingredients": self.ingredients,
            "raw_text": self.raw_text,
            "page_count": self.page_count,
        }
        
        for section_num, section in self.sections.items():
            fields = {
                name: field_obj.value
                for name, field_obj in section.fields.items()
            }
            
            result["sections"][section_num] = {
                "fields": fields,
                "raw_content": section.raw_content,
            }
        
        return result
