# -*- coding: utf-8 -*-
"""
JSON MSDS 解析适配器：多格式支持、智能字段映射、数据标准化、模板自动填充。
提供统一接口，供 MSDS 生成程序「从 JSON 导入」使用。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

# 导入格式化函数
try:
    from src.auto_fill import format_h_statements, format_p_statements
except ImportError:
    def format_h_statements(h_codes):
        if isinstance(h_codes, list):
            return "\n".join([f"H{h}" for h in h_codes if h])
        return str(h_codes) if h_codes else ""
    
    def format_p_statements(p_codes):
        if isinstance(p_codes, list):
            return "\n".join([f"P{p}" for p in p_codes if p])
        return str(p_codes) if p_codes else ""

# 可选 JSON 处理库
try:
    import jsonpath_ng
    _JSONPATH_AVAILABLE = True
except ImportError:
    _JSONPATH_AVAILABLE = False

try:
    import jmespath
    _JMESPATH_AVAILABLE = True
except ImportError:
    _JMESPATH_AVAILABLE = False


# MSDS 字段映射表（JSON 键 → MSDS 部分/字段）
FIELD_MAPPING = {
    # 第一部分：化学品及企业标识
    "product_name": {"section": 1, "field": "产品名称"},
    "product_name_en": {"section": 1, "field": "Product Name"},
    "chemical_name": {"section": 1, "field": "产品名称"},
    "company": {"section": 1, "field": "公司"},
    "company_name": {"section": 1, "field": "公司"},
    "address": {"section": 1, "field": "地址"},
    "phone": {"section": 1, "field": "电话"},
    "email": {"section": 1, "field": "Email"},
    "emergency_phone": {"section": 1, "field": "应急咨询电话"},
    "sds_number": {"section": 1, "field": "SDS编号"},
    "fax": {"section": 1, "field": "传真"},
    "postal_code": {"section": 1, "field": "邮编"},
    "recommended_use": {"section": 1, "field": "推荐用途"},
    "restricted_use": {"section": 1, "field": "限制用途"},
    "cas_number": {"section": 1, "field": "CAS号"},
    "cas": {"section": 1, "field": "CAS号"},
    
    # 第二部分：危险性概述
    "ghs_classification": {"section": 2, "field": "GHS危险性类别"},
    "ghs_class": {"section": 2, "field": "GHS危险性类别"},
    "signal_word": {"section": 2, "field": "信号词"},
    "hazard_statements": {"section": 2, "field": "危险性说明"},
    "h_statements": {"section": 2, "field": "危险性说明"},
    "h_codes": {"section": 2, "field": "H代码"},
    "precautionary_statements": {"section": 2, "field": "防范说明"},
    "p_statements": {"section": 2, "field": "防范说明"},
    "p_codes": {"section": 2, "field": "P代码"},
    "pictograms": {"section": 2, "field": "GHS象形图"},
    
    # 第三部分：组成/成分信息
    "ingredients": {"section": 3, "field": "ingredients"},
    "components": {"section": 3, "field": "ingredients"},
    "composition": {"section": 3, "field": "ingredients"},
    "chemical_type": {"section": 3, "field": "化学品类型"},
    
    # 第九部分：理化性质
    "density": {"section": 9, "field": "密度(g/cm³)"},
    "boiling_point": {"section": 9, "field": "沸点(°C)"},
    "melting_point": {"section": 9, "field": "熔点(°C)"},
    "flash_point": {"section": 9, "field": "闪点(°C)"},
    "autoignition_temp": {"section": 9, "field": "自燃温度(°C)"},
    "vapor_pressure": {"section": 9, "field": "蒸气压(kPa)"},
    "molecular_weight": {"section": 9, "field": "分子量"},
    "molecular_formula": {"section": 9, "field": "分子式"},
    
    # 第十一部分：毒理学信息
    "ld50_oral": {"section": 11, "field": "急性经口LD50(mg/kg)"},
    "lc50_inhalation": {"section": 11, "field": "急性吸入LC50(mg/L)"},
    "acute_toxicity": {"section": 11, "field": "急性毒性"},
    
    # 第十四部分：运输信息
    "un_number": {"section": 14, "field": "联合国危险货物编号(UN号)"},
    "un_no": {"section": 14, "field": "联合国危险货物编号(UN号)"},
    "transport_name": {"section": 14, "field": "联合国运输名称"},
    "packing_group": {"section": 14, "field": "包装类别"},
    "transport_class": {"section": 14, "field": "联合国危险性分类"},
}


def normalize_cas_number(cas: Any) -> Optional[str]:
    """标准化 CAS 号格式"""
    if not cas:
        return None
    cas_str = str(cas).strip()
    # 移除空格和特殊字符，保留数字和连字符
    cas_str = re.sub(r'[^\d-]', '', cas_str)
    # 验证格式：XXXXX-XX-X
    if re.match(r'^\d{2,7}-\d{2}-\d$', cas_str):
        return cas_str
    return cas_str if cas_str else None


def normalize_concentration(conc: Any) -> Optional[str]:
    """标准化浓度值"""
    if conc is None:
        return None
    conc_str = str(conc).strip()
    # 移除 % 符号（如果存在）
    conc_str = re.sub(r'%', '', conc_str).strip()
    try:
        val = float(conc_str)
        return f"{val}%"
    except ValueError:
        return conc_str if conc_str else None


def extract_ingredients_from_json(data: Any) -> List[Dict[str, Any]]:
    """从 JSON 数据中提取成分信息"""
    ingredients = []
    
    # 尝试多种可能的键名
    ingredient_keys = ["ingredients", "components", "composition", "constituents", "substances"]
    ingredient_data = None
    
    for key in ingredient_keys:
        if isinstance(data, dict) and key in data:
            ingredient_data = data[key]
            break
    
    if not ingredient_data:
        return ingredients
    
    # 如果是列表
    if isinstance(ingredient_data, list):
        for item in ingredient_data:
            if isinstance(item, dict):
                ing = {}
                # 提取中文名称
                for k in ["chinese_name", "name_zh", "name_cn", "名称", "中文名称"]:
                    if k in item and item[k]:
                        ing["chinese_name"] = str(item[k]).strip()
                        break
                # 提取英文名称
                for k in ["english_name", "name_en", "name", "English Name", "英文名称"]:
                    if k in item and item[k]:
                        ing["english_name"] = str(item[k]).strip()
                        break
                # 提取 CAS 号
                for k in ["cas_number", "cas", "CAS", "CAS号"]:
                    if k in item and item[k]:
                        ing["cas_number"] = normalize_cas_number(item[k])
                        break
                # 提取浓度
                for k in ["concentration", "content", "percentage", "含量", "浓度", "%"]:
                    if k in item and item[k] is not None:
                        ing["concentration"] = normalize_concentration(item[k])
                        break
                if ing:
                    ingredients.append(ing)
    
    # 如果是字典（单个成分或键值对）
    elif isinstance(ingredient_data, dict):
        # 检查是否为单个成分对象
        if any(k in ingredient_data for k in ["cas_number", "cas", "CAS"]):
            ing = {}
            for k in ["chinese_name", "name_zh", "名称"]:
                if k in ingredient_data:
                    ing["chinese_name"] = str(ingredient_data[k]).strip()
                    break
            for k in ["english_name", "name_en", "name", "英文名称"]:
                if k in ingredient_data:
                    ing["english_name"] = str(ingredient_data[k]).strip()
                    break
            for k in ["cas_number", "cas", "CAS", "CAS号"]:
                if k in ingredient_data:
                    ing["cas_number"] = normalize_cas_number(ingredient_data[k])
                    break
            for k in ["concentration", "content", "含量", "浓度"]:
                if k in ingredient_data:
                    ing["concentration"] = normalize_concentration(ingredient_data[k])
                    break
            if ing:
                ingredients.append(ing)
    
    return ingredients


def _is_ingredient_nested_key(json_key_lower: str) -> bool:
    """判断扁平化后的键是否属于成分列表内嵌字段（如 ingredients.0.cas）。"""
    nested_markers = (
        "ingredients.", "components.", "composition.", "constituents.", "substances.",
    )
    return any(json_key_lower.startswith(m) for m in nested_markers)


def flatten_json(data: Any, parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
    """将嵌套 JSON 扁平化为键值对"""
    items = []
    
    if isinstance(data, dict):
        for k, v in data.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, (dict, list)):
                items.extend(flatten_json(v, new_key, sep=sep).items())
            else:
                items.append((new_key, v))
    elif isinstance(data, list):
        for i, item in enumerate(data):
            new_key = f"{parent_key}{sep}{i}" if parent_key else str(i)
            if isinstance(item, (dict, list)):
                items.extend(flatten_json(item, new_key, sep=sep).items())
            else:
                items.append((new_key, item))
    else:
        items.append((parent_key, data))
    
    return dict(items)


def map_json_to_msds_sections(data: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
    """将 JSON 数据映射到 MSDS 16 部分"""
    sections: Dict[int, Dict[str, Any]] = {}
    
    # 扁平化 JSON（如果嵌套）
    flat_data = flatten_json(data)
    
    # 直接映射（精确匹配）
    for json_key, value in flat_data.items():
        json_key_lower = json_key.lower()
        # 检查精确匹配
        if json_key_lower in FIELD_MAPPING:
            mapping = FIELD_MAPPING[json_key_lower]
            section_num = mapping["section"]
            field_name = mapping["field"]
            
            # 特殊处理：H代码和P代码需要格式化
            if field_name == "危险性说明" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_h_statements(value)
                elif isinstance(value, str) and value.strip():
                    # 尝试从字符串中提取H代码
                    h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if h_codes:
                        value = format_h_statements(h_codes)
            elif field_name == "防范说明" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_p_statements(value)
                elif isinstance(value, str) and value.strip():
                    # 尝试从字符串中提取P代码
                    p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if p_codes:
                        value = format_p_statements(p_codes)
            elif field_name == "H代码" and isinstance(value, (list, str)):
                # H代码字段应该映射到危险性说明
                if isinstance(value, list):
                    value = format_h_statements(value)
                elif isinstance(value, str):
                    h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if h_codes:
                        value = format_h_statements(h_codes)
                sections.setdefault(section_num, {})["危险性说明"] = value
                continue
            elif field_name == "P代码" and isinstance(value, (list, str)):
                # P代码字段应该映射到防范说明
                if isinstance(value, list):
                    value = format_p_statements(value)
                elif isinstance(value, str):
                    p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if p_codes:
                        value = format_p_statements(p_codes)
                sections.setdefault(section_num, {})["防范说明"] = value
                continue
            
            sections.setdefault(section_num, {})[field_name] = value
        else:
            # 模糊匹配（键名包含关键词）
            # 跳过成分列表内嵌键（ingredients.0.cas 等），它们已由 extract_ingredients_from_json 单独处理，
            # 否则会误把成分级 CAS 覆盖到第一部分的「CAS号」。
            if _is_ingredient_nested_key(json_key_lower):
                continue
            for mapped_key, mapping in FIELD_MAPPING.items():
                if mapped_key in json_key_lower or json_key_lower in mapped_key:
                    section_num = mapping["section"]
                    field_name = mapping["field"]
                    
                    # 特殊处理：H代码和P代码需要格式化
                    if field_name == "危险性说明" and isinstance(value, (list, str)):
                        if isinstance(value, list):
                            value = format_h_statements(value)
                        elif isinstance(value, str) and value.strip():
                            h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                            if h_codes:
                                value = format_h_statements(h_codes)
                    elif field_name == "防范说明" and isinstance(value, (list, str)):
                        if isinstance(value, list):
                            value = format_p_statements(value)
                        elif isinstance(value, str) and value.strip():
                            p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                            if p_codes:
                                value = format_p_statements(p_codes)
                    
                    sections.setdefault(section_num, {})[field_name] = value
                    break
    
    # 特殊处理：成分信息
    ingredients = extract_ingredients_from_json(data)
    if ingredients:
        sections.setdefault(3, {})["ingredients"] = ingredients
    
    return sections


def _format_value_preview(value: Any, max_len: int = 80) -> str:
    """将值格式化为预览字符串"""
    if value is None:
        return ""
    s = str(value).strip()
    if len(s) > max_len:
        return s[:max_len] + "..."
    return s


def map_json_to_msds_sections_with_progress(
    data: Dict[str, Any],
    progress_callback: Callable[[str], None],
) -> Tuple[Dict[int, Dict[str, Any]], Dict[int, Dict[str, str]]]:
    """
    将 JSON 数据映射到 MSDS 16 部分，带进度回调和 field_sources。
    返回 (sections, field_sources)，field_sources 格式为 JSON路径: xxx | 原始值: yyy
    """
    sections: Dict[int, Dict[str, Any]] = {}
    field_sources: Dict[int, Dict[str, str]] = {}

    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    flat_data = flatten_json(data)
    _progress("正在扁平化 JSON 结构...")

    for json_key, value in flat_data.items():
        json_key_lower = json_key.lower()
        field_name = None
        section_num = None
        raw_value = value

        if json_key_lower in FIELD_MAPPING:
            mapping = FIELD_MAPPING[json_key_lower]
            section_num = mapping["section"]
            field_name = mapping["field"]

            if field_name == "危险性说明" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_h_statements(value)
                elif isinstance(value, str) and value.strip():
                    h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if h_codes:
                        value = format_h_statements(h_codes)
            elif field_name == "防范说明" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_p_statements(value)
                elif isinstance(value, str) and value.strip():
                    p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if p_codes:
                        value = format_p_statements(p_codes)
            elif field_name == "H代码" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_h_statements(value)
                elif isinstance(value, str):
                    h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if h_codes:
                        value = format_h_statements(h_codes)
                sections.setdefault(section_num, {})["危险性说明"] = value
                field_sources.setdefault(section_num, {})["危险性说明"] = f"JSON路径: {json_key} | 原始值: {_format_value_preview(raw_value)}"
                _progress(f"  解析 危险性说明: 从 {json_key} 提取 -> {_format_value_preview(value)}")
                continue
            elif field_name == "P代码" and isinstance(value, (list, str)):
                if isinstance(value, list):
                    value = format_p_statements(value)
                elif isinstance(value, str):
                    p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                    if p_codes:
                        value = format_p_statements(p_codes)
                sections.setdefault(section_num, {})["防范说明"] = value
                field_sources.setdefault(section_num, {})["防范说明"] = f"JSON路径: {json_key} | 原始值: {_format_value_preview(raw_value)}"
                _progress(f"  解析 防范说明: 从 {json_key} 提取 -> {_format_value_preview(value)}")
                continue

            sections.setdefault(section_num, {})[field_name] = value
            field_sources.setdefault(section_num, {})[field_name] = f"JSON路径: {json_key} | 原始值: {_format_value_preview(raw_value)}"
            _progress(f"  解析 {field_name}: 从 {json_key} 提取 -> {_format_value_preview(value)}")
        else:
            for mapped_key, mapping in FIELD_MAPPING.items():
                if mapped_key in json_key_lower or json_key_lower in mapped_key:
                    section_num = mapping["section"]
                    field_name = mapping["field"]

                    if field_name == "危险性说明" and isinstance(value, (list, str)):
                        if isinstance(value, list):
                            value = format_h_statements(value)
                        elif isinstance(value, str) and value.strip():
                            h_codes = re.findall(r'H\d+(?:\+\d+)*', value, re.IGNORECASE)
                            if h_codes:
                                value = format_h_statements(h_codes)
                    elif field_name == "防范说明" and isinstance(value, (list, str)):
                        if isinstance(value, list):
                            value = format_p_statements(value)
                        elif isinstance(value, str) and value.strip():
                            p_codes = re.findall(r'P\d+(?:\+\d+)*', value, re.IGNORECASE)
                            if p_codes:
                                value = format_p_statements(p_codes)

                    sections.setdefault(section_num, {})[field_name] = value
                    field_sources.setdefault(section_num, {})[field_name] = f"JSON路径: {json_key} | 原始值: {_format_value_preview(raw_value)}"
                    _progress(f"  解析 {field_name}: 从 {json_key} 提取 -> {_format_value_preview(value)}")
                    break

    ingredients = extract_ingredients_from_json(data)
    if ingredients:
        sections.setdefault(3, {})["ingredients"] = ingredients
        _progress(f"  解析 成分信息: 从 ingredients/components 提取 -> {len(ingredients)} 个成分")

    return sections, field_sources


def parse_json_msds(path: str | Path) -> Any:
    """
    解析 MSDS/SDS JSON 文档：多格式支持 + 智能映射 + MSDS 结构化解析。
    返回 MSDSParseResult，与 parse_msds_file 一致。
    """
    from .msds_parser import MSDSParser, MSDSParseResult

    path = Path(path)
    if not path.exists():
        return MSDSParseResult(success=False, message=f"文件不存在: {path}")
    
    if path.suffix.lower() != ".json":
        return MSDSParseResult(success=False, message="仅支持 JSON 文件 (.json)")

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return MSDSParseResult(
            raw_text="",
            success=False,
            message=f"JSON 解析失败: {e}",
        )
    except Exception as e:
        return MSDSParseResult(
            raw_text="",
            success=False,
            message=f"读取文件失败: {e}",
        )

    # 映射 JSON 到 MSDS 部分
    sections = map_json_to_msds_sections(data)
    try:
        from src.msds_database import _normalize_sections
        sections = _normalize_sections(sections)
    except ImportError:
        pass
    
    # 提取产品名称和 CAS 号
    product_name = None
    cas_numbers = []
    
    flat_data = flatten_json(data)
    for key, value in flat_data.items():
        key_lower = key.lower()
        if "product_name" in key_lower or "chemical_name" in key_lower:
            if not product_name:
                product_name = str(value)
        if "cas" in key_lower and value:
            cas = normalize_cas_number(value)
            if cas:
                cas_numbers.append(cas)
    
    # 提取成分中的 CAS 号
    ingredients = extract_ingredients_from_json(data)
    for ing in ingredients:
        if "cas_number" in ing and ing["cas_number"]:
            cas_numbers.append(ing["cas_number"])
    
    cas_numbers = list(set(cas_numbers))  # 去重
    
    # 构建 MSDSParseResult
    result = MSDSParseResult(
        sections=sections,
        product_name=product_name,
        cas_numbers=cas_numbers,
        ingredients=ingredients,
        success=bool(sections or product_name or cas_numbers or ingredients),
        message="JSON 解析成功" if (sections or product_name or cas_numbers or ingredients) else "JSON 解析成功，但未识别到MSDS字段",
        raw_text=json.dumps(data, ensure_ascii=False, indent=2),
    )
    
    return result
