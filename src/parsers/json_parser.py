# -*- coding: utf-8 -*-
"""JSON 解析：智能字段映射 + 多格式支持，直接加载为表单数据"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import BaseParser, ParseResult


class JSONParser(BaseParser):
    supported_extensions = [".json"]

    def parse(self, path: str | Path) -> ParseResult:
        path = Path(path)
        if not path.exists():
            return ParseResult(success=False, message=f"文件不存在: {path}")

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            return ParseResult(
                success=False,
                message=f"JSON 解析失败: {e}",
            )
        except Exception as e:
            return ParseResult(success=False, message=f"读取文件失败: {e}")

        # 优先使用 JSON MSDS 适配器进行智能映射
        try:
            from ..json_msds_adapter import map_json_to_msds_sections, flatten_json
            sections = map_json_to_msds_sections(data)
            # 将 sections 转换为 form_data（扁平化）
            form_data = {}
            for section_num, section_data in sections.items():
                for field, value in section_data.items():
                    form_data[f"section_{section_num}_{field}"] = value
            # 也保留原始扁平数据
            flat_data = flatten_json(data)
            form_data.update(flat_data)
        except ImportError:
            # 回退到基础解析
            form_data = self._normalize_form_data(data)

        raw = json.dumps(data, ensure_ascii=False, indent=2)
        return ParseResult(
            raw_text=raw,
            form_data=form_data,
            success=True,
            message="JSON 已加载为表单数据（智能映射）",
            meta={"keys": list(form_data.keys())[:20]},  # 限制元数据大小
        )

    def _normalize_form_data(self, data: Any) -> dict[str, Any]:
        """将 JSON 转为扁平表单字段。若为对象则直接使用；若为列表则取首项或忽略。"""
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items()}
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return {str(k): v for k, v in data[0].items()}
        return {"_raw": data}
