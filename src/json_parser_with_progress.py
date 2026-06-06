# -*- coding: utf-8 -*-
"""JSON 解析（带进度回调）：与 Word/PDF 导入流程一致，支持解析过程展示与 ImportPreviewDialog"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

SECTION_NAMES = [
    "第一部分 化学品及企业标识", "第二部分 危险性概述", "第三部分 组成/成分信息",
    "第四部分 急救措施", "第五部分 消防措施", "第六部分 泄漏应急措施",
    "第七部分 操作处置与储存", "第八部分 接触控制和个体防护", "第九部分 理化性质",
    "第十部分 稳定性和反应性", "第十一部分 毒理学信息", "第十二部分 生态学信息",
    "第十三部分 废弃处置", "第十四部分 运输信息", "第十五部分 法规信息",
    "第十六部分 其他信息",
]


def _is_load_form_data_format(data: Dict[str, Any]) -> bool:
    """判断是否为 load_form_data 格式（本程序保存的 MSDS 数据）"""
    if not isinstance(data, dict) or "sections" not in data:
        return False
    secs = data.get("sections") or {}
    if not isinstance(secs, dict):
        return False
    return any(k.startswith("section") for k in secs)


def _parse_load_form_data_with_progress(
    data: Dict[str, Any],
    progress_callback: Callable[[str], None],
) -> Dict[str, Any]:
    """
    解析 load_form_data 格式，返回与 parse_json_msds_with_progress 一致的结构。
    """
    form_data: Dict[str, Any] = {}
    sections: Dict[int, str] = {}
    field_sources: Dict[int, Dict[str, str]] = {}
    ingredients: List[Dict[str, str]] = []
    oel_rows: List[List[str]] = []

    secs = data.get("sections") or {}
    progress_callback("正在解析 load_form_data 格式...")

    for i in range(1, 17):
        section_id = f"section{i}"
        section_list = secs.get(section_id, [])
        if not section_list:
            continue

        progress_callback(f"正在映射第 {i} 部分 {SECTION_NAMES[i - 1]}...")
        parts = []
        for idx, item in enumerate(section_list):
            if not isinstance(item, dict):
                continue
            label = (item.get("label") or "").strip()
            value = item.get("value")
            if not label:
                continue
            val_str = str(value).strip() if value is not None else ""
            form_data[label] = val_str
            parts.append(f"{label}: {val_str}")

            json_path = f"{section_id}.{idx}.value"
            source = f"JSON路径: {json_path} | 原始值: {val_str[:80]}{'...' if len(val_str) > 80 else ''}"
            field_sources.setdefault(i, {})[label] = source
            progress_callback(f"  解析 {label}: 从 {section_id}.{idx} 提取 -> {val_str[:50]}{'...' if len(val_str) > 50 else ''}")

        if parts:
            sections[i] = "\n".join(parts)

    # 成分信息
    ing_data = data.get("ingredients", [])
    if isinstance(ing_data, list) and ing_data:
        progress_callback("正在解析成分信息...")
        for ing in ing_data:
            if isinstance(ing, dict):
                ingredients.append({
                    "chinese_name": str(ing.get("chinese_name", "") or "").strip(),
                    "english_name": str(ing.get("english_name", "") or "").strip(),
                    "cas_number": str(ing.get("cas_number", "") or "").strip(),
                    "concentration": str(ing.get("concentration", "") or "").strip(),
                })
        progress_callback(f"  解析 成分信息: 从 ingredients 提取 -> {len(ingredients)} 个成分")

    raw_text = json.dumps(data, ensure_ascii=False, indent=2)
    return {
        "success": bool(form_data or ingredients),
        "message": "load_form_data 格式解析成功",
        "form_data": form_data,
        "raw_text": raw_text,
        "meta": {
            "sections": sections,
            "ingredients": ingredients,
            "oel_rows": oel_rows,
            "field_sources": field_sources,
        },
    }


def parse_json_msds_with_progress(
    path: Path,
    progress_callback: Callable[[str], None],
) -> Dict[str, Any]:
    """
    解析 JSON MSDS 文档，带进度回调，返回 ImportPreviewDialog 所需格式。

    :param path: .json 文件路径
    :param progress_callback: 进度回调，接收进度文案
    :return: {success, message, form_data, raw_text, meta: {sections, ingredients, oel_rows, field_sources}}
    """
    path = Path(path).resolve()
    if not path.exists():
        return {
            "success": False,
            "message": f"文件不存在: {path}",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }

    if path.suffix.lower() != ".json":
        return {
            "success": False,
            "message": "仅支持 JSON 文件 (.json)",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }

    progress_callback("正在加载 JSON 文件...")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return {
            "success": False,
            "message": f"JSON 解析失败: {e}",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"读取文件失败: {e}",
            "form_data": {},
            "raw_text": "",
            "meta": {"sections": {}, "ingredients": [], "oel_rows": [], "field_sources": {}},
        }

    # load_form_data 格式
    if _is_load_form_data_format(data):
        return _parse_load_form_data_with_progress(data, progress_callback)

    # 通用 JSON 格式：使用 map_json_to_msds_sections_with_progress
    progress_callback("正在映射 JSON 到 MSDS 16 部分...")
    from .json_msds_adapter import (
        map_json_to_msds_sections_with_progress,
        extract_ingredients_from_json,
        flatten_json,
    )

    sections, field_sources = map_json_to_msds_sections_with_progress(data, progress_callback)
    ingredients = extract_ingredients_from_json(data)
    if ingredients and 3 in sections:
        sections[3]["ingredients"] = ingredients

    # 构建 form_data、sections 文本、oel_rows
    form_data = {}
    sections_text = {}
    oel_rows = []

    for sec_num, sec_data in sections.items():
        if not isinstance(sec_data, dict):
            continue
        parts = []
        for k, v in sec_data.items():
            if k == "ingredients":
                continue
            if v is not None and str(v).strip():
                form_data[k] = str(v).strip()
                parts.append(f"{k}: {v}")
        if parts:
            sections_text[sec_num] = "\n".join(parts)

    # 产品名称
    flat_data = flatten_json(data)
    product_name = None
    for key, value in (flat_data or {}).items():
        if "product_name" in key.lower() or "chemical_name" in key.lower():
            if not product_name and value:
                product_name = str(value)
            break
    if product_name and "产品名称" not in form_data:
        form_data["产品名称"] = product_name

    raw_text = json.dumps(data, ensure_ascii=False, indent=2)
    success = bool(sections or form_data or ingredients)

    return {
        "success": success,
        "message": "JSON 解析成功" if success else "JSON 解析成功，但未识别到 MSDS 字段",
        "form_data": form_data,
        "raw_text": raw_text,
        "meta": {
            "sections": sections_text,
            "ingredients": ingredients,
            "oel_rows": oel_rows,
            "field_sources": field_sources,
        },
    }
