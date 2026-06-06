# -*- coding: utf-8 -*-
"""
文件模板管理：列表、加载、保存、删除模板。
模板存放在 chemical_database/templates/ 下，单文件一模板 {template_id}.json。
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


# 字体文件名到 Word 字体名的映射（用于 docx）
FONT_FILE_TO_NAME = {
    "simsun.ttc": "宋体",
    "simhei.ttf": "黑体",
    "simfang.ttf": "仿宋",
    "simkai.ttf": "楷体",
    "msyh.ttc": "微软雅黑",
    "msyhbd.ttc": "微软雅黑",
    "arial.ttf": "Arial",
    "times.ttf": "Times New Roman",
}
# 兼容旧模板：字体名到 fonts/ 文件名的映射
FONT_NAME_TO_FILE = {
    "微软雅黑": "msyh.ttc",
    "宋体": "simsun.ttc",
    "黑体": "simhei.ttf",
    "楷体": "simkai.ttf",
    "仿宋": "simfang.ttf",
    "Arial": "arial.ttf",
    "Times New Roman": "times.ttf",
    "Calibri": "arial.ttf",
}
FONTS_CN = ["微软雅黑", "宋体", "黑体", "楷体", "仿宋"]
FONTS_EN = ["Arial", "Times New Roman", "Calibri"]


def _project_root(base_folder: Optional[Path] = None) -> Path:
    """项目根目录"""
    if base_folder is not None:
        return Path(base_folder)
    return Path(__file__).resolve().parent.parent


def _fonts_dir(base_folder: Optional[Path] = None) -> Path:
    """fonts 目录路径"""
    return _project_root(base_folder) / "fonts"


def list_fonts_from_project(base_folder: Optional[Path] = None) -> List[str]:
    """扫描 project_root/fonts/ 目录，返回 .ttf、.ttc 文件名列表（排序）"""
    d = _fonts_dir(base_folder)
    if not d.exists():
        return []
    result = []
    for f in d.iterdir():
        if f.is_file() and f.suffix.lower() in (".ttf", ".ttc"):
            result.append(f.name)
    return sorted(result, key=lambda x: x.lower())


def resolve_font_path(font_value: str, base_folder: Optional[Path] = None) -> Optional[Path]:
    """
    将模板中的 font_cn/font_en 解析为完整路径。
    font_value 可能是：fonts/ 下文件名（simsun.ttc）、或旧格式字体名（宋体）。
    返回 Path 或 None。
    """
    v = (font_value or "").strip()
    if not v:
        return None
    fonts_d = _fonts_dir(base_folder)
    # 若已是文件名形式
    if v.lower().endswith((".ttf", ".ttc")):
        p = fonts_d / v
        if p.exists():
            return p
        return None
    # 旧格式字体名映射
    fname = FONT_NAME_TO_FILE.get(v)
    if fname:
        p = fonts_d / fname
        if p.exists():
            return p
    # 直接按文件名尝试
    p = fonts_d / v
    if p.exists():
        return p
    return None


def _templates_dir(base_folder: Optional[Path] = None) -> Path:
    if base_folder is None:
        base_folder = Path(__file__).parent.parent / "chemical_database"
    d = Path(base_folder) / "templates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_template_data(template_id: str = "", name: str = "") -> Dict[str, Any]:
    return {
        "id": template_id or str(uuid.uuid4()),
        "name": name or "未命名模板",
        "page_margin_top": "1.0",
        "page_margin_bottom": "1.0",
        "page_margin_left": "1.0",
        "page_margin_right": "1.0",
        "page_width": "8.27",
        "page_height": "11.69",
        "footer_text": "",
        "logo_path": "",
        "logo_position": "居右",
        "product_version_position": "居左",
        "font_cn": "simsun.ttc",
        "font_en": "arial.ttf",
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }


def list_templates(base_folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    列出所有模板（仅 id、name、updated_at 等摘要，用于下拉列表）。
    返回按 updated_at 倒序的列表。
    """
    d = _templates_dir(base_folder)
    result = []
    for f in d.glob("*.json"):
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            result.append({
                "id": data.get("id", f.stem),
                "name": data.get("name", f.stem),
                "updated_at": data.get("updated_at", ""),
            })
        except Exception:
            continue
    result.sort(key=lambda x: (x.get("updated_at") or ""), reverse=True)
    return result


def load_template(template_id: str, base_folder: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """加载单个模板完整数据。不存在或解析失败返回 None。"""
    if not (template_id or "").strip():
        return None
    d = _templates_dir(base_folder)
    path = d / f"{template_id.strip()}.json"
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 补齐默认字段
        default = _default_template_data()
        for k in default:
            if k not in data:
                data[k] = default[k]
        data["id"] = data.get("id") or template_id
        return data
    except Exception:
        return None


def save_template(
    template_id: str,
    data: Dict[str, Any],
    base_folder: Optional[Path] = None,
) -> str:
    """
    保存模板。若 data 中有 id/name 等会一并写入。
    返回最终使用的 template_id（可能与传入相同，或新建时为新 id）。
    """
    d = _templates_dir(base_folder)
    tid = (template_id or "").strip() or data.get("id") or str(uuid.uuid4())
    data = dict(data)
    data["id"] = tid
    data["updated_at"] = datetime.now().isoformat()
    if "created_at" not in data or not data["created_at"]:
        data["created_at"] = data["updated_at"]
    path = d / f"{tid}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return tid


def delete_template(template_id: str, base_folder: Optional[Path] = None) -> bool:
    """删除指定模板文件。返回是否删除成功。"""
    if not (template_id or "").strip():
        return False
    d = _templates_dir(base_folder)
    path = d / f"{template_id.strip()}.json"
    if path.exists():
        try:
            path.unlink()
            return True
        except Exception:
            return False
    return False


def get_default_template_id(base_folder: Optional[Path] = None) -> Optional[str]:
    """
    应用默认模板 ID（可选）。当前实现：取列表第一个模板的 id；无则返回 None。
    后续可改为从配置或环境读取。
    """
    templates = list_templates(base_folder)
    if templates:
        return templates[0].get("id")
    return None
