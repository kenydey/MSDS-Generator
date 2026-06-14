# -*- coding: utf-8 -*-
"""
产品数字 ID 生成器。

结构：[数字段 3 或 4 位][后两位后缀版本号]
  3 位数字段 → 5 位 ID（如 10200）
  4 位数字段 → 6 位 ID（如 100400）
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

# 产品类别定义：name, 首位数字, 子段规则（None=仅首位, "50x"/"55x"=三位中第二三位范围）
PRODUCT_CATEGORIES: List[Dict[str, Any]] = [
    {"name": "碱性脱脂剂", "first_digit": "1", "sub_range": None},
    {"name": "酸性脱脂剂", "first_digit": "2", "sub_range": None},
    {"name": "表面活性剂", "first_digit": "3", "sub_range": None},
    {"name": "磷化", "first_digit": "4", "sub_range": None},
    {"name": "表调", "first_digit": "5", "sub_range": "55x"},
    {"name": "硅烷及含聚合物转化膜", "first_digit": "5", "sub_range": "50x"},
    {"name": "磷化添加剂", "first_digit": "6", "sub_range": None},
    {"name": "添加剂", "first_digit": "6", "sub_range": None},
    {"name": "油漆涂料", "first_digit": "7", "sub_range": None},
    {"name": "脱漆剂", "first_digit": "8", "sub_range": None},
    {"name": "酸洗", "first_digit": "8", "sub_range": None},
    {"name": "钝化", "first_digit": "9", "sub_range": None},
]

CATEGORY_NAMES: List[str] = [c["name"] for c in PRODUCT_CATEGORIES]

# 硬编码后缀 → 后两位
_FIXED_SUFFIX_MAP: Dict[str, str] = {
    "": "00",
    "/1": "01",
    "/2": "02",
    "/3": "03",
    "/4": "04",
    "/5": "05",
    "/6": "06",
    "/7": "07",
    "/8": "08",
    "/9": "09",
    "A": "01",
    "E": "05",
    "E1": "01",
    "E2": "02",
    "E3": "03",
    "E4": "04",
    "E5": "05",
    "E6": "06",
    "E7": "07",
    "E8": "08",
    "E9": "09",
}

# 前缀 + 3~4 位数字 + 可选后缀（空格分隔或紧贴）
_CODE_FULL_RE = re.compile(
    r"(?i)^([A-Z]{2,4})\s+(\d{3,4})(?:\s+([A-Z]\d*|/\d+)|([A-Z]|/\d+))?$"
)
_CODE_SEARCH_RE = re.compile(
    r"(?i)\b([A-Z]{2,4})\s+(\d{3,4})(?:\s+([A-Z]\d*|/\d+)|([A-Z]|/\d+))?\b"
)


@dataclass
class ParsedMyhCode:
    prefix: str
    number_core: str
    suffix: str
    raw: str

    @property
    def digits3(self) -> str:
        """兼容旧字段名。"""
        return self.number_core

    @property
    def normalized(self) -> str:
        suf = self.suffix or ""
        if suf and re.match(r"^[A-Z]\d+$", suf, re.I):
            return f"{self.prefix.upper()} {self.number_core} {suf.upper()}"
        return f"{self.prefix.upper()} {self.number_core}{suf}"


@dataclass
class ProductIdResult:
    product_id: str
    number_core: str
    version_suffix: str
    parsed: ParsedMyhCode
    ok: bool
    error: str = ""

    @property
    def digits3(self) -> str:
        return self.number_core


def get_category_def(category: str) -> Optional[Dict[str, Any]]:
    cat = (category or "").strip()
    for c in PRODUCT_CATEGORIES:
        if c["name"] == cat:
            return c
    return None


def _parse_code_match(m: re.Match) -> ParsedMyhCode:
    prefix = m.group(1).upper()
    number_core = m.group(2)
    suffix = (m.group(3) or m.group(4) or "").strip()
    if suffix and not suffix.startswith("/"):
        suffix = suffix.upper()
    return ParsedMyhCode(
        prefix=prefix,
        number_core=number_core,
        suffix=suffix,
        raw=m.string[m.start() : m.end()].strip(),
    )


def parse_myh_code(text: str) -> Optional[ParsedMyhCode]:
    """解析产品编号，如 MAK 102、AD 1004、MAO 501/3、MPV 904E、MAE 692 E1。"""
    raw = (text or "").strip().replace("\u3000", " ")
    if not raw:
        return None
    m = _CODE_FULL_RE.match(raw)
    if m:
        parsed = _parse_code_match(m)
        parsed.raw = raw
        return parsed
    m2 = _CODE_SEARCH_RE.search(raw)
    if m2:
        parsed = _parse_code_match(m2)
        parsed.raw = raw
        return parsed
    return None


def extract_myh_from_product_name(name: str) -> Optional[str]:
    """从「脱脂剂 MAK 101」等产品名称中提取产品编号。"""
    text = (name or "").strip()
    if not text:
        return None
    m = _CODE_SEARCH_RE.search(text.replace("\u3000", " "))
    if not m:
        return None
    return _parse_code_match(m).normalized


def _normalize_suffix_key(suffix: str) -> str:
    s = (suffix or "").strip()
    if not s:
        return ""
    if s.startswith("/"):
        return s
    return s.upper()


def _sub_range_matches(sub_range: Optional[str], number_core: str) -> bool:
    if not sub_range or len(number_core) != 3:
        return True
    if sub_range == "50x":
        return number_core[1] == "0"
    if sub_range == "55x":
        return number_core[1] == "5"
    return True


def validate_category_match(category: str, number_core: str) -> Tuple[bool, str]:
    """校验类别与数字段首位/子段是否匹配。"""
    cat_def = get_category_def(category)
    if not cat_def:
        return False, f"未知产品类别：{category}"
    core = (number_core or "").strip()
    if len(core) not in (3, 4) or not core.isdigit():
        return False, f"产品编号须含三位或四位数字，当前为：{core!r}"
    first = core[0]
    expected = cat_def["first_digit"]
    if first != expected:
        return False, (
            f"产品类别「{category}」要求编号首位为 {expected}，"
            f"但产品编号数字段为 {core}（首位 {first}）"
        )
    sub = cat_def.get("sub_range")
    if sub and not _sub_range_matches(sub, core):
        hint = "50x（如 501）" if sub == "50x" else "55x（如 559）"
        return False, (
            f"产品类别「{category}」要求编号符合 {hint} 段，"
            f"当前数字段为 {core}"
        )
    return True, ""


def _occupied_versions(
    number_core: str, registry: Dict[str, Dict[str, str]]
) -> set:
    occupied: set = set()
    reg = registry.get(number_core) or {}
    for v in reg.values():
        occupied.add(v)
    return occupied


def suffix_to_version(
    number_core: str,
    suffix: str,
    registry: Optional[Dict[str, Dict[str, str]]] = None,
    *,
    mutate_registry: bool = False,
) -> Tuple[str, Optional[str]]:
    """
    后缀 → 后两位版本号。
    返回 (version, error)。mutate_registry=True 时为新后缀分配并写入 registry。
    """
    reg = copy.deepcopy(registry or {})
    key = _normalize_suffix_key(suffix)
    number_core = (number_core or "").strip()

    if number_core not in reg:
        reg[number_core] = {}

    bucket = reg[number_core]

    if key in bucket:
        return bucket[key], None

    if key in _FIXED_SUFFIX_MAP:
        ver = _FIXED_SUFFIX_MAP[key]
        occupied = _occupied_versions(number_core, reg)
        if ver in occupied:
            for candidate in range(1, 100):
                cv = f"{candidate:02d}"
                if cv not in occupied:
                    ver = cv
                    break
            else:
                return "", f"数字段 {number_core} 下已无可用版本号"
        if mutate_registry and registry is not None:
            if number_core not in registry:
                registry[number_core] = {}
            registry[number_core][key] = ver
        return ver, None

    if key.startswith("/") and len(key) > 1:
        occupied = _occupied_versions(number_core, reg)
        for candidate in range(1, 100):
            cv = f"{candidate:02d}"
            if cv not in occupied:
                if mutate_registry and registry is not None:
                    if number_core not in registry:
                        registry[number_core] = {}
                    registry[number_core][key] = cv
                return cv, None
        return "", f"数字段 {number_core} 下复合后缀 {key!r} 无法分配版本号"

    if key and key[0].isalpha():
        occupied = _occupied_versions(number_core, reg)
        start = 2 if len(key) == 1 else 1
        for candidate in range(start, 100):
            cv = f"{candidate:02d}"
            if cv not in occupied:
                if mutate_registry and registry is not None:
                    if number_core not in registry:
                        registry[number_core] = {}
                    registry[number_core][key] = cv
                return cv, None
        return "", f"数字段 {number_core} 下后缀 {key!r} 无法分配版本号"

    return "", f"无法识别后缀：{suffix!r}"


def generate_product_id(
    myh_code: str,
    category: str = "",
    registry: Optional[Dict[str, Dict[str, str]]] = None,
    *,
    mutate_registry: bool = False,
) -> ProductIdResult:
    """根据产品编号（及可选类别）生成产品 ID（5 或 6 位）。"""
    parsed = parse_myh_code(myh_code)
    if not parsed:
        return ProductIdResult(
            product_id="",
            number_core="",
            version_suffix="",
            parsed=ParsedMyhCode("", "", "", myh_code or ""),
            ok=False,
            error="无法解析产品编号，格式如 MAK 102、AD 1004、MAO 501/3、MAE 692 E1",
        )

    if category:
        ok, err = validate_category_match(category, parsed.number_core)
        if not ok:
            return ProductIdResult(
                product_id="",
                number_core=parsed.number_core,
                version_suffix="",
                parsed=parsed,
                ok=False,
                error=err,
            )

    ver, err = suffix_to_version(
        parsed.number_core,
        parsed.suffix,
        registry,
        mutate_registry=mutate_registry,
    )
    if err:
        return ProductIdResult(
            product_id="",
            number_core=parsed.number_core,
            version_suffix="",
            parsed=parsed,
            ok=False,
            error=err,
        )

    product_id = f"{parsed.number_core}{ver}"
    return ProductIdResult(
        product_id=product_id,
        number_core=parsed.number_core,
        version_suffix=ver,
        parsed=parsed,
        ok=True,
    )


def infer_category_from_product_name(product_name: str, myh_code: str = "") -> str:
    """迁移辅助：从产品名称关键词推断类别。"""
    name = (product_name or "").lower()
    parsed = parse_myh_code(myh_code) if myh_code else extract_myh_from_product_name(product_name)
    if isinstance(parsed, str):
        parsed = parse_myh_code(parsed)
    prefix = parsed.prefix.upper() if parsed else ""

    prefix_map = {
        "MAK": "碱性脱脂剂",
        "AD": "碱性脱脂剂",
        "MTS": "表面活性剂",
        "MAP": "磷化",
        "MAA": "表调",
        "MAO": "硅烷及含聚合物转化膜",
        "MAE": "磷化添加剂",
        "MPV": "钝化",
        "MPS": "脱漆剂",
        "MAC": "酸洗",
    }
    if prefix in prefix_map:
        return prefix_map[prefix]

    if parsed and parsed.number_core.isdigit() and len(parsed.number_core) in (3, 4):
        first = parsed.number_core[0]
        digit_map = {
            "1": "碱性脱脂剂",
            "2": "酸性脱脂剂",
            "3": "表面活性剂",
            "4": "磷化",
            "5": "表调",
            "6": "添加剂",
            "7": "油漆涂料",
            "8": "脱漆剂",
            "9": "钝化",
        }
        if first in digit_map:
            return digit_map[first]

    if "脱脂" in name:
        if "酸" in name:
            return "酸性脱脂剂"
        return "碱性脱脂剂"
    if "表面活性" in name or "表活" in name:
        return "表面活性剂"
    if "磷化添加" in name or "硅烷添加" in name:
        return "磷化添加剂"
    if "磷化" in name:
        return "磷化"
    if "表调" in name:
        return "表调"
    if "硅烷" in name or "转化膜" in name:
        return "硅烷及含聚合物转化膜"
    if "钝化" in name:
        return "钝化"
    if "脱漆" in name:
        return "脱漆剂"
    if "酸洗" in name:
        return "酸洗"
    if "添加剂" in name:
        return "添加剂"
    if "油漆" in name or "涂料" in name:
        return "油漆涂料"
    return ""


def suggest_display_name(category: str, myh_code: str) -> str:
    """根据类别 + 产品编号建议中文产品名称。"""
    parsed = parse_myh_code(myh_code)
    if not parsed:
        return (myh_code or "").strip()
    short_names = {
        "碱性脱脂剂": "脱脂剂",
        "酸性脱脂剂": "酸性脱脂剂",
        "表面活性剂": "表面活性剂",
        "磷化": "磷化剂",
        "表调": "表调剂",
        "硅烷及含聚合物转化膜": "硅烷",
        "磷化添加剂": "磷化添加剂",
        "添加剂": "添加剂",
        "油漆涂料": "油漆涂料",
        "脱漆剂": "脱漆剂",
        "酸洗": "酸洗剂",
        "钝化": "钝化剂",
    }
    label = short_names.get(category, category) if category else ""
    code = parsed.normalized
    if label:
        return f"{label} {code}"
    return code
