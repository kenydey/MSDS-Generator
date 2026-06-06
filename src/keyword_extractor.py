# -*- coding: utf-8 -*-
"""从纯文本中按关键词映射提取表单字段"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Tuple

_override_config_path: Path | None = None


def set_keyword_map_path(path: str | Path | None) -> None:
    """设置关键词映射配置路径覆盖；传 None 恢复默认。"""
    global _override_config_path
    _override_config_path = Path(path) if path else None


def load_keyword_map(config_path: str | Path | None = None) -> list[dict]:
    """加载 keyword_map.json。若未指定路径，使用项目根目录或 set_keyword_map_path 的覆盖。"""
    if config_path is None:
        if _override_config_path is not None:
            config_path = _override_config_path
        else:
            base = Path(__file__).resolve().parent.parent
            config_path = base / "keyword_map.json"
    path = Path(config_path)
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("mappings", [])


def extract_fields_from_text(
    text: str,
    keyword_map: list[dict] | None = None,
) -> dict[str, Any]:
    """
    从文本中智能识别关键词并提取对应字段值。
    支持「关键词：值」「关键词 值」、多行值（关键词行尾时取下一行）。
    """
    if keyword_map is None:
        keyword_map = load_keyword_map()
    result: dict[str, Any] = {}

    # 按映射最大关键词长度降序，优先匹配更具体的关键词
    keyword_map = sorted(
        keyword_map,
        key=lambda m: max(len(k) for k in m.get("keywords", []) or [0]),
        reverse=True,
    )

    lines = _normalize_lines(text)
    # 收集所有关键词用于多行值终止判断
    all_keywords = []
    for m in keyword_map:
        all_keywords.extend(m.get("keywords", []))
    all_keywords = list(dict.fromkeys(all_keywords))  # 去重保序

    for mapping in keyword_map:
        field = mapping.get("field")
        keywords = mapping.get("keywords", [])
        if not field or not keywords:
            continue
        value = _match_keyword_value(lines, keywords, all_keywords)
        if value is not None:
            result[field] = value

    return result


def extract_fields_from_text_with_sources(
    text: str,
    keyword_map: list[dict] | None = None,
    field_filter: set[str] | None = None,
) -> Tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    """
    从文本中按关键词映射提取字段，同时返回源文本和命中关键词。
    返回 (fields_dict, sources_dict, matched_keywords_dict)。
    field_filter: 若指定，仅提取这些字段（用于按 section 过滤）。
    """
    if keyword_map is None:
        keyword_map = load_keyword_map()
    fields: dict[str, Any] = {}
    sources: dict[str, str] = {}
    matched_kws: dict[str, str] = {}

    keyword_map = sorted(
        keyword_map,
        key=lambda m: max(len(k) for k in m.get("keywords", []) or [0]),
        reverse=True,
    )

    lines = _normalize_lines(text)
    all_keywords = []
    for m in keyword_map:
        all_keywords.extend(m.get("keywords", []))
    all_keywords = list(dict.fromkeys(all_keywords))

    for mapping in keyword_map:
        field = mapping.get("field")
        keywords = mapping.get("keywords", [])
        if not field or not keywords:
            continue
        if field_filter is not None and field not in field_filter:
            continue
        got = _match_keyword_value_with_source(lines, keywords, all_keywords)
        if got is not None:
            value, source_text, matched_kw = got
            fields[field] = value
            sources[field] = source_text
            matched_kws[field] = matched_kw

    return fields, sources, matched_kws


def _match_keyword_value_with_source(
    lines: list[str],
    keywords: list[str],
    all_keywords: list[str],
) -> Tuple[str, str, str] | None:
    """
    在行列表中查找任意关键词，提取值及源文本。
    返回 (value, source_text, matched_keyword) 或 None。
    """
    keywords = sorted(keywords, key=len, reverse=True)
    key_pattern = "|".join(re.escape(k) for k in keywords)
    pattern = re.compile(
        rf"(?:{key_pattern})\s*[：:]?\s*(.+)",
        re.IGNORECASE,
    )
    end_pattern = re.compile(
        rf"(?:{key_pattern})\s*[：:]?\s*$",
        re.IGNORECASE,
    )

    def _find_matched_keyword(line: str) -> str:
        line_lower = line.lower()
        for kw in keywords:
            if kw.lower() in line_lower:
                return kw
        return keywords[0] if keywords else ""

    for i, line in enumerate(lines):
        m = pattern.search(line)
        if m:
            val = m.group(1).strip()
            if val:
                return val, line, _find_matched_keyword(line)
        if end_pattern.search(line):
            collected_val, collected_source = _collect_multiline_value_with_source(
                lines, i + 1, all_keywords
            )
            if collected_val:
                source_text = line
                if collected_source:
                    source_text = line + "\n" + collected_source
                return collected_val, source_text, _find_matched_keyword(line)
    return None


def _collect_multiline_value_with_source(
    lines: list[str],
    start_idx: int,
    all_keywords: list[str],
    max_lines: int = 10,
) -> Tuple[str, str]:
    """
    从 start_idx 起收集连续行作为值，返回 (value, source_lines_text)。
    """
    section_pattern = re.compile(
        r"^(第\s*\d+\s*部分|Section\s+\d+|\d+\.\d+\s+\S)",
        re.IGNORECASE,
    )
    key_pattern = "|".join(re.escape(k) for k in sorted(all_keywords, key=len, reverse=True))
    next_keyword_pattern = None
    if all_keywords:
        try:
            next_keyword_pattern = re.compile(
                rf"^\s*(?:{key_pattern})\s*[：:]?\s*",
                re.IGNORECASE,
            )
        except re.error:
            pass

    parts = []
    for j in range(start_idx, min(start_idx + max_lines, len(lines))):
        ln = lines[j]
        if not ln.strip():
            break
        if next_keyword_pattern and next_keyword_pattern.match(ln):
            break
        if section_pattern.search(ln):
            break
        parts.append(ln.strip())
    value = "\n".join(parts) if parts else ""
    source = "\n".join(parts) if parts else ""
    return value, source


def _normalize_lines(text: str) -> list[str]:
    """归一化：按行分割，去除多余空白，保留非空行。"""
    if not text:
        return []
    out = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        s = line.strip()
        if s:
            out.append(s)
    return out


def _match_keyword_value(
    lines: list[str],
    keywords: list[str],
    all_keywords: list[str] | None = None,
) -> str | None:
    """
    在行列表中查找任意关键词，并提取其后的值。
    支持：
      - 「关键词：值」「关键词:值」同行
      - 「关键词 值」「关键词  值」
      - 「关键词：」行尾时取下一行及后续连续行（多行值）
    """
    # 关键词按长度降序，优先匹配更具体的
    keywords = sorted(keywords, key=len, reverse=True)
    key_pattern = "|".join(re.escape(k) for k in keywords)
    # 同行模式：关键词 + 可选冒号 + 值
    pattern = re.compile(
        rf"(?:{key_pattern})\s*[：:]?\s*(.+)",
        re.IGNORECASE,
    )
    # 行尾模式：关键词 + 可选冒号，行末无值
    end_pattern = re.compile(
        rf"(?:{key_pattern})\s*[：:]?\s*$",
        re.IGNORECASE,
    )

    for i, line in enumerate(lines):
        m = pattern.search(line)
        if m:
            val = m.group(1).strip()
            if val:
                return val
        # 行尾匹配：关键词在行末，取下一行及后续
        if end_pattern.search(line):
            collected = _collect_multiline_value(lines, i + 1, all_keywords or [])
            if collected:
                return collected
    return None


def _collect_multiline_value(
    lines: list[str],
    start_idx: int,
    all_keywords: list[str],
    max_lines: int = 10,
) -> str:
    """
    从 start_idx 起收集连续行作为值，直到空行、下一关键词或 section 标题。
    """
    section_pattern = re.compile(
        r"^(第\s*\d+\s*部分|Section\s+\d+|\d+\.\d+\s+\S)",
        re.IGNORECASE,
    )
    # 下一行是否为某关键词开头（用于终止）
    key_pattern = "|".join(re.escape(k) for k in sorted(all_keywords, key=len, reverse=True))
    next_keyword_pattern = None
    if all_keywords:
        try:
            next_keyword_pattern = re.compile(
                rf"^\s*(?:{key_pattern})\s*[：:]?\s*",
                re.IGNORECASE,
            )
        except re.error:
            next_keyword_pattern = None

    parts = []
    for j in range(start_idx, min(start_idx + max_lines, len(lines))):
        ln = lines[j]
        if not ln.strip():
            break
        # 若该行以另一关键词或 section 标题开头，终止
        if next_keyword_pattern and next_keyword_pattern.match(ln):
            break
        if section_pattern.search(ln):
            break
        parts.append(ln.strip())
    return "\n".join(parts) if parts else ""
