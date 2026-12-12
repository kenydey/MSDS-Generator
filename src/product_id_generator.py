# -*- coding: utf-8 -*-
"""产品编号解析与产品 ID 生成。

产品编号结构：
    [产品编号前缀] [空格] [型号核 3/4/5 位数字][可选版本后缀]

示例：
    MAK 102
    MAK 102/1
    mak 102/1
    M-1 1004
    MAE 692 E1
    MAP 10001

产品 ID 结构：型号核 + 2 位版本号（3 位型号 → 5 位 ID，4 位 → 6 位，5 位 → 7 位）。
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional, Tuple

# 型号核：3～5 位数字
_CORE_RE = re.compile(r"^\d{3,5}$")
# 型号核 + 紧贴后缀，如 102/1、904E
_MODEL_TOKEN_RE = re.compile(
    r"^(?P<core>\d{3,5})(?P<suffix>/[0-9]+|[A-Za-z][0-9]{0,2})?$"
)
# 独立后缀 token，如 /1、A、E1
_SUFFIX_TOKEN_RE = re.compile(r"^(?:/[0-9]+|[A-Za-z][0-9]{0,2})$")
_SPACE_RE = re.compile(r"[\s\u3000]+")

# 硬编码后缀 → 后两位（沿用原有规则）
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


@dataclass
class ParsedMyhCode:
    prefix: str
    core: str
    suffix: str
    raw: str

    @property
    def prefix_key(self) -> str:
        return (self.prefix or "").casefold()

    @property
    def code_key(self) -> Tuple[str, str, str]:
        return (self.prefix_key, self.core, (self.suffix or "").upper())

    @property
    def normalized(self) -> str:
        """规范显示形式：/1 紧贴型号，字母后缀空格分隔。"""
        prefix = self.prefix or ""
        core = self.core or ""
        suffix = self.suffix or ""
        if not core:
            return (self.raw or "").strip()
        if not suffix:
            return f"{prefix} {core}".strip()
        if suffix.startswith("/"):
            return f"{prefix} {core}{suffix}".strip()
        # 字母+数字后缀（E1、E2…）保持空格分隔；单字母（A、E…）保持紧贴，
        # 与历史编号显示习惯一致。
        if re.match(r"^[A-Za-z]\d+$", suffix):
            return f"{prefix} {core} {suffix.upper()}".strip()
        return f"{prefix} {core}{suffix.upper()}".strip()

    # 兼容旧字段名
    @property
    def number_core(self) -> str:
        return self.core

    @property
    def digits3(self) -> str:
        return self.core


@dataclass
class ProductIdResult:
    product_id: str
    core: str
    version_suffix: str
    parsed: ParsedMyhCode
    ok: bool
    error: str = ""

    @property
    def number_core(self) -> str:
        return self.core

    @property
    def digits3(self) -> str:
        return self.core


def _normalize_text(text: str) -> str:
    return _SPACE_RE.sub(" ", str(text or "")).strip()


def _build_parsed(prefix: str, core: str, suffix: str, raw: str) -> Optional[ParsedMyhCode]:
    prefix = (prefix or "").strip()
    core = (core or "").strip()
    suffix = (suffix or "").strip()
    if not prefix or not _CORE_RE.match(core):
        return None
    if suffix and not _SUFFIX_TOKEN_RE.match(suffix):
        return None
    if suffix and not suffix.startswith("/"):
        suffix = suffix.upper()
    return ParsedMyhCode(prefix=prefix, core=core, suffix=suffix, raw=raw)


def _parse_model_rest(rest: str) -> Optional[Tuple[str, str]]:
    """把「型号核 + 可选后缀」解析为 (core, suffix)。"""
    tokens = [t for t in rest.split(" ") if t]
    if len(tokens) == 1:
        m = _MODEL_TOKEN_RE.match(tokens[0])
        if not m:
            return None
        return m.group("core"), (m.group("suffix") or "")
    if len(tokens) == 2:
        core_token, suffix_token = tokens
        if _CORE_RE.match(core_token) and _SUFFIX_TOKEN_RE.match(suffix_token):
            return core_token, suffix_token
    return None


def parse_myh_code(
    text: str,
    known_prefixes: Optional[Iterable[str]] = None,
) -> Optional[ParsedMyhCode]:
    """解析产品编号。

    known_prefixes 提供时，优先按已知前缀做最长匹配（大小写不敏感），
    这样前缀可以包含数字、中文、小写字母等任意字符。
    未提供时回退到通用 token 解析。
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    normalized = _normalize_text(raw)

    prefixes = [p for p in (known_prefixes or []) if str(p or "").strip()]
    prefixes.sort(key=lambda p: len(str(p)), reverse=True)
    lowered = normalized.casefold()
    for prefix in prefixes:
        p = str(prefix).strip()
        if lowered.startswith(p.casefold()) and len(normalized) > len(p):
            if normalized[len(p)].isspace():
                rest = normalized[len(p):].strip()
                parsed_rest = _parse_model_rest(rest)
                if parsed_rest:
                    return _build_parsed(p, parsed_rest[0], parsed_rest[1], raw)

    tokens = [t for t in normalized.split(" ") if t]
    if len(tokens) < 2:
        return None
    # 情况一：最后两个 token 是「型号核 + 独立后缀」
    if len(tokens) >= 3:
        core_token, suffix_token = tokens[-2], tokens[-1]
        if _CORE_RE.match(core_token) and _SUFFIX_TOKEN_RE.match(suffix_token):
            parsed = _build_parsed(" ".join(tokens[:-2]), core_token, suffix_token, raw)
            if parsed:
                return parsed
    # 情况二：最后一个 token 是「型号核 + 紧贴后缀」
    m = _MODEL_TOKEN_RE.match(tokens[-1])
    if m:
        parsed = _build_parsed(
            " ".join(tokens[:-1]), m.group("core"), (m.group("suffix") or ""), raw
        )
        if parsed:
            return parsed
    return None


def extract_myh_from_product_name(
    name: str,
    known_prefixes: Optional[Iterable[str]] = None,
) -> Optional[str]:
    """从「脱脂剂 MAK 101」等产品名称中提取完整产品编号。"""
    text = _normalize_text(name)
    if not text:
        return None

    prefixes = [str(p).strip() for p in (known_prefixes or []) if str(p or "").strip()]
    prefixes.sort(key=lambda p: len(p), reverse=True)
    lowered = text.casefold()
    for prefix in prefixes:
        needle = prefix.casefold()
        start = 0
        while True:
            idx = lowered.find(needle, start)
            if idx < 0:
                break
            before_ok = idx == 0 or text[idx - 1].isspace()
            after = idx + len(prefix)
            after_ok = after < len(text) and text[after].isspace()
            if before_ok and after_ok:
                parsed = parse_myh_code(text[idx:], [prefix])
                if parsed:
                    return parsed.normalized
            start = idx + 1

    tokens = [t for t in text.split(" ") if t]
    for i, token in enumerate(tokens):
        if i <= 0:
            continue
        # 型号 + 独立后缀（如 MAE 692 E1）
        if _CORE_RE.match(token) and i + 1 < len(tokens):
            if _SUFFIX_TOKEN_RE.match(tokens[i + 1]):
                parsed = _build_parsed(
                    tokens[i - 1], token, tokens[i + 1], tokens[i]
                )
                if parsed:
                    return parsed.normalized
        # 型号 + 紧贴后缀（如 102/1、904E），或纯型号
        m = _MODEL_TOKEN_RE.match(token)
        if m:
            parsed = _build_parsed(
                tokens[i - 1], m.group("core"), (m.group("suffix") or ""), token
            )
            if parsed:
                return parsed.normalized
    return None


def _normalize_suffix_key(suffix: str) -> str:
    s = (suffix or "").strip()
    if not s:
        return ""
    if s.startswith("/"):
        return s
    return s.upper()


def _occupied_versions(core: str, registry: Dict[str, Dict[str, str]]) -> set:
    occupied: set = set()
    reg = registry.get(core) or {}
    for v in reg.values():
        occupied.add(v)
    return occupied


def suffix_to_version(
    core: str,
    suffix: str,
    registry: Optional[Dict[str, Dict[str, str]]] = None,
    *,
    mutate_registry: bool = False,
) -> Tuple[str, Optional[str]]:
    """后缀 → 后两位版本号。返回 (version, error)。"""
    reg = copy.deepcopy(registry or {})
    key = _normalize_suffix_key(suffix)
    core = (core or "").strip()

    if core not in reg:
        reg[core] = {}
    bucket = reg[core]

    if key in bucket:
        return bucket[key], None

    if key in _FIXED_SUFFIX_MAP:
        ver = _FIXED_SUFFIX_MAP[key]
        occupied = _occupied_versions(core, reg)
        if ver in occupied:
            for candidate in range(1, 100):
                cv = f"{candidate:02d}"
                if cv not in occupied:
                    ver = cv
                    break
            else:
                return "", f"型号核 {core} 下已无可用版本号"
        if mutate_registry and registry is not None:
            if core not in registry:
                registry[core] = {}
            registry[core][key] = ver
        return ver, None

    if key.startswith("/") and len(key) > 1:
        occupied = _occupied_versions(core, reg)
        for candidate in range(1, 100):
            cv = f"{candidate:02d}"
            if cv not in occupied:
                if mutate_registry and registry is not None:
                    if core not in registry:
                        registry[core] = {}
                    registry[core][key] = cv
                return cv, None
        return "", f"型号核 {core} 下复合后缀 {key!r} 无法分配版本号"

    if key and key[0].isalpha():
        occupied = _occupied_versions(core, reg)
        start = 2 if len(key) == 1 else 1
        for candidate in range(start, 100):
            cv = f"{candidate:02d}"
            if cv not in occupied:
                if mutate_registry and registry is not None:
                    if core not in registry:
                        registry[core] = {}
                    registry[core][key] = cv
                return cv, None
        return "", f"型号核 {core} 下后缀 {key!r} 无法分配版本号"

    return "", f"无法识别后缀：{suffix!r}"


def _validate_against_config(parsed: ParsedMyhCode, config: Dict[str, Any]) -> Optional[str]:
    prefix = str(config.get("产品编号") or "").strip()
    identification = str(config.get("识别码") or "").strip()
    try:
        width = int(config.get("型号位数") or 0)
    except (TypeError, ValueError):
        width = 0
    if prefix and parsed.prefix_key != prefix.casefold():
        return f"产品编号前缀应为 {prefix!r}，当前为 {parsed.prefix!r}"
    if width and len(parsed.core) != width:
        return f"型号位数应为 {width}，当前为 {len(parsed.core)}（{parsed.core}）"
    if identification and not parsed.core.startswith(identification):
        return f"识别码应为 {identification!r}，当前型号为 {parsed.core}"
    return None


def generate_product_id(
    myh_code: str,
    config: Optional[Dict[str, Any]] = None,
    registry: Optional[Dict[str, Dict[str, str]]] = None,
    *,
    mutate_registry: bool = False,
) -> ProductIdResult:
    """根据产品编号生成产品 ID。

    config 提供时按公司类别配置校验前缀、位数和识别码；
    不提供时只做通用解析（兼容旧数据）。
    """
    known_prefixes = [str(config.get("产品编号"))] if config and config.get("产品编号") else None
    parsed = parse_myh_code(myh_code, known_prefixes)
    if not parsed:
        parsed = parse_myh_code(myh_code)
    if not parsed:
        return ProductIdResult(
            product_id="",
            core="",
            version_suffix="",
            parsed=ParsedMyhCode("", "", "", myh_code or ""),
            ok=False,
            error="无法解析产品编号，格式如「前缀 102」「前缀 102/1」「前缀 1004」",
        )

    if config:
        err = _validate_against_config(parsed, config)
        if err:
            return ProductIdResult(
                product_id="",
                core=parsed.core,
                version_suffix="",
                parsed=parsed,
                ok=False,
                error=err,
            )

    ver, err = suffix_to_version(
        parsed.core, parsed.suffix, registry, mutate_registry=mutate_registry
    )
    if err:
        return ProductIdResult(
            product_id="",
            core=parsed.core,
            version_suffix="",
            parsed=parsed,
            ok=False,
            error=err,
        )

    return ProductIdResult(
        product_id=f"{parsed.core}{ver}",
        core=parsed.core,
        version_suffix=ver,
        parsed=parsed,
        ok=True,
    )
