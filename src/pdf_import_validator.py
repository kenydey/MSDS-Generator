# -*- coding: utf-8 -*-
"""
PDF导入验证器
确保导入数据的安全性和完整性，防止数据丢失
"""

from __future__ import annotations

import re
from typing import Dict, Any, List, Optional, Tuple, Set
from dataclasses import dataclass, field
from copy import deepcopy


@dataclass
class ValidationWarning:
    """验证警告"""
    field_name: str
    section_num: int
    warning_type: str  # suspicious, missing, inconsistent, format_error
    message: str
    severity: str = "medium"  # low, medium, high


@dataclass
class ValidationError:
    """验证错误"""
    field_name: str
    section_num: int
    error_type: str  # invalid_format, missing_required, inconsistency
    message: str


@dataclass
class ValidationResult:
    """验证结果"""
    is_valid: bool
    errors: List[ValidationError] = field(default_factory=list)
    warnings: List[ValidationWarning] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)


def _preview_dict_to_import_data(preview_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    将 preview_dict（form_data + meta）转为 validate_import_data 期望的格式。
    """
    try:
        from .pdf_import_constants import SECTION_FIELDS
    except ImportError:
        SECTION_FIELDS = {}
    form_data = preview_dict.get("form_data") or {}
    meta = preview_dict.get("meta") or {}
    ingredients = meta.get("ingredients") or []
    sections: Dict[int, Dict[str, Any]] = {}
    for sec_num in range(1, 17):
        field_names = SECTION_FIELDS.get(sec_num, [])
        fields = {fn: form_data[fn] for fn in field_names if fn in form_data and form_data[fn] is not None}
        if fields:
            sections[sec_num] = {"fields": fields}
    product_name = form_data.get("产品名称") or form_data.get("Product Name") or ""
    cas_numbers: List[str] = []
    for ing in ingredients:
        if isinstance(ing, dict):
            cas = ing.get("cas_number") or ing.get("CAS号") or ""
            if cas:
                cas_numbers.append(str(cas))
    return {
        "sections": sections,
        "product_name": product_name,
        "cas_numbers": cas_numbers,
        "ingredients": ingredients,
        "raw_text": preview_dict.get("raw_text", ""),
    }


class PDFImportValidator:
    """PDF导入验证器：数据完整性、格式验证、一致性检查"""
    
    # 必填字段（按章节）
    REQUIRED_FIELDS = {
        1: ["产品名称"],  # 第一部分至少需要产品名称
        2: [],  # 第二部分可选（但建议有GHS分类或H代码）
        3: [],  # 第三部分可选
    }
    
    # CAS号格式
    CAS_PATTERN = re.compile(r'^\d{2,7}-\d{2}-\d$')
    
    # H代码格式
    H_CODE_PATTERN = re.compile(r'\b(H\d{3}(?:\+\d{3})*)\b', re.IGNORECASE)
    
    # P代码格式
    P_CODE_PATTERN = re.compile(r'\b(P\d{3}(?:\+\d{3})*)\b', re.IGNORECASE)
    
    def __init__(self):
        """初始化验证器"""
        pass
    
    def validate_import_data(
        self,
        import_data: Dict[str, Any],
        existing_data: Optional[Dict[str, Any]] = None
    ) -> ValidationResult:
        """
        验证导入数据
        
        :param import_data: 要导入的数据（EnhancedPDFParseResult格式）
        :param existing_data: 现有表单数据（可选，用于冲突检测）
        :return: 验证结果
        """
        result = ValidationResult(is_valid=True)
        
        # 1. 数据完整性检查
        completeness_result = self._check_completeness(import_data)
        result.errors.extend(completeness_result.errors)
        result.warnings.extend(completeness_result.warnings)
        
        # 2. 数据格式验证
        format_result = self._validate_formats(import_data)
        result.errors.extend(format_result.errors)
        result.warnings.extend(format_result.warnings)
        
        # 3. 数据一致性检查
        consistency_result = self._check_consistency(import_data)
        result.errors.extend(consistency_result.errors)
        result.warnings.extend(consistency_result.warnings)
        
        # 4. 冲突检测（如果提供了现有数据）
        if existing_data:
            conflict_result = self._detect_conflicts(import_data, existing_data)
            result.warnings.extend(conflict_result.warnings)
        
        # 5. 生成摘要
        result.summary = self._generate_summary(import_data, result)
        
        # 判断是否有效（有错误则无效）
        result.is_valid = len(result.errors) == 0
        
        return result
    
    def validate_preview_dict(
        self,
        preview_dict: Dict[str, Any],
        existing_data: Optional[Dict[str, Any]] = None,
    ):
        """
        验证 preview_dict 格式（ImportPreviewDialog 使用的格式）。
        :param preview_dict: { form_data, meta: { sections, ingredients, oel_rows } }
        :param existing_data: 现有表单数据（可选）
        :return: ValidationResult
        """
        import_data = _preview_dict_to_import_data(preview_dict)
        return self.validate_import_data(import_data, existing_data)
    
    def _check_completeness(
        self,
        import_data: Dict[str, Any]
    ) -> ValidationResult:
        """
        检查数据完整性
        
        :param import_data: 导入数据
        :return: 验证结果
        """
        result = ValidationResult(is_valid=True)
        
        sections = import_data.get("sections", {})
        
        # 检查必填字段
        for section_num, required_fields in self.REQUIRED_FIELDS.items():
            if section_num not in sections:
                if required_fields:
                    result.errors.append(ValidationError(
                        field_name="",
                        section_num=section_num,
                        error_type="missing_required",
                        message=f"缺少第{section_num}部分"
                    ))
                continue
            
            section_data = sections[section_num]
            fields = section_data.get("fields", {})
            
            for field_name in required_fields:
                if field_name not in fields or not fields[field_name]:
                    result.errors.append(ValidationError(
                        field_name=field_name,
                        section_num=section_num,
                        error_type="missing_required",
                        message=f"第{section_num}部分缺少必填字段: {field_name}"
                    ))
        
        # 检查关键信息
        if not import_data.get("product_name"):
            result.warnings.append(ValidationWarning(
                field_name="product_name",
                section_num=1,
                warning_type="missing",
                message="未找到产品名称",
                severity="high"
            ))
        
        if not import_data.get("cas_numbers") and not import_data.get("ingredients"):
            result.warnings.append(ValidationWarning(
                field_name="ingredients",
                section_num=3,
                warning_type="missing",
                message="未找到成分信息",
                severity="medium"
            ))
        
        return result
    
    def _validate_formats(
        self,
        import_data: Dict[str, Any]
    ) -> ValidationResult:
        """
        验证数据格式
        
        :param import_data: 导入数据
        :return: 验证结果
        """
        result = ValidationResult(is_valid=True)
        
        sections = import_data.get("sections", {})
        
        # 验证各章节字段格式
        for section_num, section_data in sections.items():
            fields = section_data.get("fields", {})
            
            for field_name, field_value in fields.items():
                if not field_value:
                    continue
                
                # CAS号验证
                if "CAS" in field_name or "cas" in field_name.lower():
                    if isinstance(field_value, str):
                        if not self.CAS_PATTERN.match(field_value):
                            result.errors.append(ValidationError(
                                field_name=field_name,
                                section_num=section_num,
                                error_type="invalid_format",
                                message=f"无效的CAS号格式: {field_value}"
                            ))
                    elif isinstance(field_value, list):
                        for cas in field_value:
                            if isinstance(cas, str) and not self.CAS_PATTERN.match(cas):
                                result.warnings.append(ValidationWarning(
                                    field_name=field_name,
                                    section_num=section_num,
                                    warning_type="format_error",
                                    message=f"可疑的CAS号格式: {cas}",
                                    severity="medium"
                                ))
                
                # H代码验证
                if "H代码" in field_name or "Hazard" in field_name or "危险性说明" in field_name:
                    if isinstance(field_value, str):
                        h_codes = self.H_CODE_PATTERN.findall(field_value)
                        if not h_codes and field_value.strip():
                            result.warnings.append(ValidationWarning(
                                field_name=field_name,
                                section_num=section_num,
                                warning_type="format_error",
                                message=f"未找到有效的H代码: {field_value[:50]}",
                                severity="low"
                            ))
                
                # P代码验证
                if "P代码" in field_name or "Precaution" in field_name or "防范说明" in field_name:
                    if isinstance(field_value, str):
                        p_codes = self.P_CODE_PATTERN.findall(field_value)
                        if not p_codes and field_value.strip():
                            result.warnings.append(ValidationWarning(
                                field_name=field_name,
                                section_num=section_num,
                                warning_type="format_error",
                                message=f"未找到有效的P代码: {field_value[:50]}",
                                severity="low"
                            ))
                
                # 数值验证
                numeric_fields = ["沸点", "熔点", "闪点", "密度", "分子量",
                                 "Boiling Point", "Melting Point", "Flash Point", "Density", "Molecular Weight"]
                if field_name in numeric_fields:
                    if isinstance(field_value, str):
                        try:
                            numeric_str = re.sub(r'[^\d.]', '', field_value)
                            if numeric_str:
                                float(numeric_str)
                        except (ValueError, TypeError):
                            result.warnings.append(ValidationWarning(
                                field_name=field_name,
                                section_num=section_num,
                                warning_type="format_error",
                                message=f"可疑的数值格式: {field_value}",
                                severity="medium"
                            ))
        
        return result
    
    def _check_consistency(
        self,
        import_data: Dict[str, Any]
    ) -> ValidationResult:
        """
        检查数据一致性
        
        :param import_data: 导入数据
        :return: 验证结果
        """
        result = ValidationResult(is_valid=True)
        
        sections = import_data.get("sections", {})
        
        # 检查CAS号一致性（第一部分和第三部分）
        section1_cas = []
        section3_cas = []
        
        if 1 in sections:
            section1_fields = sections[1].get("fields", {})
            cas_field = section1_fields.get("CAS号") or section1_fields.get("CAS Number")
            if cas_field:
                if isinstance(cas_field, str):
                    section1_cas = [cas_field]
                elif isinstance(cas_field, list):
                    section1_cas = cas_field
        
        if 3 in sections:
            section3_fields = sections[3].get("fields", {})
            # 成分列表实际存放在顶层 import_data["ingredients"]（见 _preview_dict_to_import_data），
            # 而非 sections[3]["fields"]["ingredients"]。
            ingredients = import_data.get("ingredients") or section3_fields.get("ingredients", [])
            if isinstance(ingredients, list):
                for ing in ingredients:
                    if isinstance(ing, dict):
                        cas = ing.get("cas_number") or ing.get("CAS号")
                        if cas:
                            section3_cas.append(cas)
        
        # 比较CAS号
        if section1_cas and section3_cas:
            section1_set = set(section1_cas)
            section3_set = set(section3_cas)
            
            if section1_set != section3_set:
                missing_in_section3 = section1_set - section3_set
                missing_in_section1 = section3_set - section1_set
                
                if missing_in_section3:
                    result.warnings.append(ValidationWarning(
                        field_name="CAS号",
                        section_num=3,
                        warning_type="inconsistent",
                        message=f"第三部分缺少以下CAS号: {', '.join(missing_in_section3)}",
                        severity="medium"
                    ))
                
                if missing_in_section1:
                    result.warnings.append(ValidationWarning(
                        field_name="CAS号",
                        section_num=1,
                        warning_type="inconsistent",
                        message=f"第一部分缺少以下CAS号: {', '.join(missing_in_section1)}",
                        severity="low"
                    ))
        
        # 检查GHS分类与H代码的一致性
        if 2 in sections:
            section2_fields = sections[2].get("fields", {})
            ghs_classification = section2_fields.get("GHS分类") or section2_fields.get("GHS Classification")
            h_statements = section2_fields.get("危险性说明") or section2_fields.get("Hazard Statements")
            
            if ghs_classification and h_statements:
                # 简单的启发式检查：如果GHS分类提到某些危害，H代码应该对应
                # 这里简化处理，实际可以更复杂
                if "Acute Tox" in str(ghs_classification) and "H302" not in str(h_statements) and "H300" not in str(h_statements):
                    result.warnings.append(ValidationWarning(
                        field_name="GHS分类",
                        section_num=2,
                        warning_type="inconsistent",
                        message="GHS分类提到急性毒性，但H代码中未找到对应的H300-H304",
                        severity="low"
                    ))
        
        return result
    
    def _detect_conflicts(
        self,
        import_data: Dict[str, Any],
        existing_data: Dict[str, Any]
    ) -> ValidationResult:
        """
        检测与现有数据的冲突
        
        :param import_data: 导入数据
        :param existing_data: 现有数据
        :return: 验证结果
        """
        result = ValidationResult(is_valid=True)
        
        # 检查产品名称冲突
        import_product_name = import_data.get("product_name", "").strip()
        existing_product_name = existing_data.get("product_name", "").strip()
        
        if import_product_name and existing_product_name:
            if import_product_name.lower() != existing_product_name.lower():
                result.warnings.append(ValidationWarning(
                    field_name="product_name",
                    section_num=1,
                    warning_type="conflict",
                    message=f"产品名称不一致: 现有='{existing_product_name}', 导入='{import_product_name}'",
                    severity="high"
                ))
        
        # 检查CAS号冲突
        import_cas = set(import_data.get("cas_numbers", []))
        existing_cas = set(existing_data.get("cas_numbers", []))
        
        if import_cas and existing_cas:
            conflicting_cas = import_cas & existing_cas
            if conflicting_cas:
                # 如果CAS号相同，检查成分信息是否一致
                result.warnings.append(ValidationWarning(
                    field_name="cas_numbers",
                    section_num=3,
                    warning_type="conflict",
                    message=f"检测到相同的CAS号: {', '.join(conflicting_cas)}，请确认成分信息是否一致",
                    severity="medium"
                ))
        
        return result
    
    def _generate_summary(
        self,
        import_data: Dict[str, Any],
        validation_result: ValidationResult
    ) -> Dict[str, Any]:
        """
        生成验证摘要
        
        :param import_data: 导入数据
        :param validation_result: 验证结果
        :return: 摘要字典
        """
        sections = import_data.get("sections", {})
        
        # 统计字段数量
        total_fields = 0
        for section_data in sections.values():
            fields = section_data.get("fields", {})
            total_fields += len(fields)
        
        # 统计各章节覆盖情况
        section_coverage = {}
        for section_num in range(1, 17):
            has_data = section_num in sections
            if has_data:
                section_data = sections[section_num]
                fields = section_data.get("fields", {})
                section_coverage[section_num] = {
                    "has_data": True,
                    "field_count": len(fields)
                }
            else:
                section_coverage[section_num] = {
                    "has_data": False,
                    "field_count": 0
                }
        
        summary = {
            "total_sections": len(sections),
            "total_fields": total_fields,
            "section_coverage": section_coverage,
            "error_count": len(validation_result.errors),
            "warning_count": len(validation_result.warnings),
            "has_product_name": bool(import_data.get("product_name")),
            "has_cas_numbers": bool(import_data.get("cas_numbers")),
            "has_ingredients": bool(import_data.get("ingredients")),
            "page_count": import_data.get("page_count", 0),
        }
        
        return summary
    
    def create_import_preview(
        self,
        import_data: Dict[str, Any],
        existing_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        创建导入预览（用于用户确认）
        
        :param import_data: 导入数据
        :param existing_data: 现有数据
        :return: 预览信息
        """
        validation_result = self.validate_import_data(import_data, existing_data)
        
        preview = {
            "validation": validation_result,
            "import_summary": self._generate_summary(import_data, validation_result),
            "changes": self._calculate_changes(import_data, existing_data) if existing_data else None,
        }
        
        return preview
    
    def _calculate_changes(
        self,
        import_data: Dict[str, Any],
        existing_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        计算变更列表
        
        :param import_data: 导入数据
        :param existing_data: 现有数据
        :return: 变更列表
        """
        changes = {
            "new_fields": [],
            "modified_fields": [],
            "conflicting_fields": [],
        }
        
        import_sections = import_data.get("sections", {})
        existing_sections = existing_data.get("sections", {})
        
        # 比较各章节字段
        all_section_nums = set(list(import_sections.keys()) + list(existing_sections.keys()))
        
        for section_num in all_section_nums:
            import_fields = import_sections.get(section_num, {}).get("fields", {})
            existing_fields = existing_sections.get(section_num, {}).get("fields", {})
            
            # 新字段
            for field_name in import_fields:
                if field_name not in existing_fields:
                    changes["new_fields"].append({
                        "section_num": section_num,
                        "field_name": field_name,
                        "value": import_fields[field_name],
                    })
            
            # 修改的字段
            for field_name in import_fields:
                if field_name in existing_fields:
                    import_value = import_fields[field_name]
                    existing_value = existing_fields[field_name]
                    
                    if import_value != existing_value:
                        changes["modified_fields"].append({
                            "section_num": section_num,
                            "field_name": field_name,
                            "old_value": existing_value,
                            "new_value": import_value,
                        })
        
        return changes
