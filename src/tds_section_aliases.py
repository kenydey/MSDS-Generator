# -*- coding: utf-8 -*-
"""TDS 9 节标题别名、归一化与匹配（导入解析共用）"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

# canonical 标题（与 UI 一致）
TDS_SECTION_TITLES: List[str] = [
    "产品简介",
    "产品应用",
    "所需化学品",
    "使用指导",
    "槽液控制",
    "设备材料",
    "储存",
    "劳动防护及环境保护",
    "废水处理",
]

TDS_SECTION_ALIASES: Dict[str, List[str]] = {
    "section1": [
        "产品简介", "简介", "产品概述", "概述", "产品介绍", "产品说明",
        "1.产品简介", "1、产品简介", "1 产品简介", "一、产品简介", "第一节 产品简介",
    ],
    "section2": [
        "产品应用", "应用领域", "应用范围", "用途", "适用范围", "使用范围",
        "2.产品应用", "2、产品应用", "2 产品应用", "二、产品应用", "第二节 产品应用",
    ],
    "section3": [
        "所需化学品", "所需化学药品", "化学品需求", "配套化学品", "配套原料",
        "所需原料", "原材料",
        "3.所需化学品", "3、所需化学品", "3 所需化学品", "三、所需化学品",
    ],
    "section4": [
        "使用指导", "使用指南", "使用方法", "操作指导", "操作说明",
        "使用说明", "施工指导", "施工方法",
        "4.使用指导", "4、使用指导", "4 使用指导", "四、使用指导",
    ],
    "section5": [
        "槽液控制", "槽液管理", "槽液参数", "槽液维护", "控制参数", "浴液控制",
        "5.槽液控制", "5、槽液控制", "5 槽液控制", "五、槽液控制",
    ],
    "section6": [
        "设备材料", "设备与材料", "设备及材料", "设备/材料", "推荐设备", "设备要求",
        "6.设备材料", "6、设备材料", "6 设备材料", "六、设备材料",
    ],
    "section7": [
        "储存", "存储", "贮存", "包装储存", "储存条件", "贮存条件", "包装与储存",
        "7.储存", "7、储存", "7 储存", "七、储存",
    ],
    "section8": [
        "劳动防护及环境保护", "劳动及环境保护", "劳动防护与环境",
        "劳动防护和环境保护", "劳保及环保", "个人防护与环保",
        "安全防护及环保", "劳动保护与环境保护", "安全与环保", "劳动防护",
        "8.劳动防护及环境保护", "8、劳动防护", "8 劳动防护",
    ],
    "section9": [
        "废水处理", "污水处理", "废液处理", "排放处理", "废水排放",
        "9.废水处理", "9、废水处理", "9 废水处理", "九、废水处理",
    ],
}

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

_PREFIX_NUM_RE = re.compile(
    r"^\s*(?:"
    r"\d+[.、．)\]]\s*|"
    r"[一二三四五六七八九][、.．]\s*|"
    r"第[一二三四五六七八九\d]+[节部分]\s*"
    r")+",
    re.UNICODE,
)


def section_key_to_index(key: str) -> int:
    if key.startswith("section") and key[7:].isdigit():
        return int(key[7:])
    return 0


def get_canonical_title(section_key: str) -> str:
    idx = section_key_to_index(section_key) - 1
    if 0 <= idx < len(TDS_SECTION_TITLES):
        return TDS_SECTION_TITLES[idx]
    return ""


def normalize_section_heading(text: str) -> str:
    """去空白、全半角、去编号前缀与尾部冒号"""
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", str(text))
    s = s.replace("\u3000", " ").strip()
    s = re.sub(r"\s+", "", s)
    s = _PREFIX_NUM_RE.sub("", s)
    s = s.rstrip("：:")
    return s


def _build_alias_lookup() -> List[Tuple[str, str, str]]:
    """(normalized_alias, section_key, original_alias) 按别名长度降序"""
    rows: List[Tuple[str, str, str]] = []
    for key, aliases in TDS_SECTION_ALIASES.items():
        canonical = get_canonical_title(key)
        seen = set()
        for alias in [canonical] + list(aliases):
            norm = normalize_section_heading(alias)
            if not norm or norm in seen:
                continue
            seen.add(norm)
            rows.append((norm, key, alias))
    rows.sort(key=lambda x: len(x[0]), reverse=True)
    return rows


_ALIAS_LOOKUP = _build_alias_lookup()


def match_section_key(heading: str) -> Optional[str]:
    """返回 section1~section9，未匹配则 None"""
    norm = normalize_section_heading(heading)
    if not norm:
        return None

    matches: List[Tuple[str, str, str]] = []
    for alias_norm, key, _orig in _ALIAS_LOOKUP:
        if norm == alias_norm or alias_norm in norm or norm in alias_norm:
            if len(norm) <= 20 or len(alias_norm) <= 20 or norm == alias_norm:
                matches.append((alias_norm, key, _orig))

    if not matches:
        return None
    if len(matches) == 1:
        return matches[0][1]

    matches.sort(key=lambda x: (-len(x[0]), section_key_to_index(x[1])))
    return matches[0][1]


def build_section_regex_patterns() -> Dict[str, List[str]]:
    """为每节生成 re 模式，用于 PDF/文本切分"""
    patterns: Dict[str, List[str]] = {}
    cn_nums = ["一", "二", "三", "四", "五", "六", "七", "八", "九"]
    for i, key in enumerate(
        [f"section{j}" for j in range(1, 10)], start=1
    ):
        aliases = TDS_SECTION_ALIASES.get(key, [])
        canonical = get_canonical_title(key)
        unique = list(dict.fromkeys([canonical] + aliases))
        escaped = [re.escape(a) for a in unique if a]
        alt = "|".join(escaped)
        section_patterns = [
            rf"(?:{alt})",
            rf"(?:\d+[.、．)\]]\s*)?(?:{alt})",
        ]
        cn = cn_nums[i - 1]
        section_patterns.append(
            rf"第\s*[{cn}{i}]\s*[节部分][：:\s]*(?:{alt})?"
        )
        patterns[key] = section_patterns
    return patterns


def find_section_positions(text: str) -> List[Tuple[int, str, str]]:
    """
    在全文中查找各节标题位置。
    返回 [(char_index, section_key, matched_text), ...] 按位置排序。
    """
    if not text:
        return []
    patterns = build_section_regex_patterns()
    found: List[Tuple[int, str, str, int]] = []

    for key in [f"section{i}" for i in range(1, 10)]:
        for pat in patterns.get(key, []):
            try:
                for m in re.finditer(pat, text, re.IGNORECASE | re.MULTILINE):
                    line_start = text.rfind("\n", 0, m.start()) + 1
                    line_end = text.find("\n", m.end())
                    if line_end < 0:
                        line_end = len(text)
                    line = text[line_start:line_end].strip()
                    if len(line) > 80:
                        continue
                    matched_key = match_section_key(line) or key
                    found.append((m.start(), matched_key, line, len(line)))
            except re.error:
                continue

    found.sort(key=lambda x: x[0])
    deduped: List[Tuple[int, str, str]] = []
    seen_keys = set()
    for pos, key, line, _ in found:
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append((pos, key, line))
    return deduped
