# -*- coding: utf-8 -*-
"""产品编码服务：按公司类别配置解析、自动编号、变体编号和名称生成。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from src.company_product_category import (
    CompanyProductCategoryDatabase,
    config_key,
    normalize_prefix,
    validate_identification,
    validate_prefix,
)
from src.product_id_generator import (
    ParsedMyhCode,
    generate_product_id,
    parse_myh_code,
    suffix_to_version,
)


def _archive(archive: Any = None):
    if archive is not None:
        return archive
    from src.product_archive import ProductArchive

    return ProductArchive()


def get_database(db_folder=None) -> CompanyProductCategoryDatabase:
    return CompanyProductCategoryDatabase(db_folder)


def get_company_configs(company: str, db: Optional[CompanyProductCategoryDatabase] = None):
    database = db or get_database()
    return database.get_for_company(company)


def resolve_config(
    company: str,
    category: str = "",
    code: str = "",
    db: Optional[CompanyProductCategoryDatabase] = None,
) -> Optional[Dict[str, Any]]:
    """按类别或完整编号定位配置；无法唯一确定时返回 None。"""
    database = db or get_database()
    return database.find_config(company, category, code)


def format_config_label(
    config: Dict[str, Any],
    company_rows: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """类别下拉显示名：类别重复时带上前缀和位数以便区分。"""
    category = str(config.get("产品类别") or "").strip()
    prefix = normalize_prefix(config.get("产品编号"))
    try:
        width = int(config.get("型号位数") or 3)
    except (TypeError, ValueError):
        width = 3
    if company_rows:
        same_category = [
            r
            for r in company_rows
            if str(r.get("产品类别") or "").strip() == category
        ]
        if len(same_category) > 1:
            return f"{category}（{prefix} / {width}位）"
    return category or prefix


def parse_for_company(
    company: str, code: str, db: Optional[CompanyProductCategoryDatabase] = None
) -> Optional[ParsedMyhCode]:
    database = db or get_database()
    prefixes = [str(r.get("产品编号") or "") for r in database.get_for_company(company)]
    return parse_myh_code(code, prefixes)


def compose_names(config: Dict[str, Any], code: str) -> Tuple[str, str]:
    """返回 (中文产品名称, 英文产品名称)。"""
    code = (code or "").strip()
    category = str(config.get("产品类别") or "").strip()
    cn_base = str(config.get("中文名称") or "").strip() or category
    en_base = str(config.get("英文名称") or "").strip()
    cn_name = f"{cn_base} {code}".strip() if cn_base else code
    en_name = f"{en_base} {code}".strip() if en_base else ""
    return cn_name, en_name


def collect_models(
    company: str,
    config: Dict[str, Any],
    archive: Any = None,
) -> List[Dict[str, Any]]:
    """收集该公司该配置下已有的型号（含变体），按核去重。"""
    arch = _archive(archive)
    prefix = normalize_prefix(config.get("产品编号"))
    prefix_key = prefix.casefold()
    identification = str(config.get("识别码") or "").strip()
    try:
        width = int(config.get("型号位数") or 0)
    except (TypeError, ValueError):
        width = 0
    models: Dict[str, Dict[str, Any]] = {}
    for product in getattr(arch, "products", []):
        if company and (product.get("公司名称") or "").strip() != company:
            continue
        parsed = parse_myh_code((product.get("MYH产品编号") or "").strip(), [prefix])
        if not parsed:
            continue
        if parsed.prefix_key != prefix_key:
            continue
        if width and len(parsed.core) != width:
            continue
        if identification and not parsed.core.startswith(identification):
            continue
        entry = models.setdefault(
            parsed.core,
            {
                "core": parsed.core,
                "identification": parsed.core[: len(identification)] if identification else "",
                "sequence": _sequence_of(parsed.core, identification),
                "variants": [],
                "example_code": parsed.normalized,
                "name": (product.get("标准产品名称") or "").strip(),
            },
        )
        entry["variants"].append(
            {
                "suffix": parsed.suffix,
                "code": parsed.normalized,
                "product_id": (product.get("产品ID") or "").strip(),
                "name": (product.get("标准产品名称") or "").strip(),
            }
        )
        if not entry.get("name") and product.get("标准产品名称"):
            entry["name"] = (product.get("标准产品名称") or "").strip()
    return sorted(models.values(), key=lambda e: e.get("sequence", 0))


def _sequence_of(core: str, identification: str) -> int:
    ident = identification or ""
    seq = core[len(ident):] if ident and core.startswith(ident) else core
    try:
        return int(seq or 0)
    except (TypeError, ValueError):
        return 0


def next_model(
    company: str,
    config: Dict[str, Any],
    archive: Any = None,
) -> Tuple[str, Optional[str]]:
    """返回下一个可用型号核，以及错误信息。"""
    prefix = normalize_prefix(config.get("产品编号"))
    identification = str(config.get("识别码") or "").strip()
    try:
        width = int(config.get("型号位数") or 0)
    except (TypeError, ValueError):
        width = 0
    try:
        start = max(1, int(config.get("起始序号") or 1))
    except (TypeError, ValueError):
        start = 1
    ok, err = validate_prefix(prefix)
    if not ok:
        return "", err
    ok, err = validate_identification(identification, width)
    if not ok:
        return "", err
    seq_width = width - len(identification)
    capacity = 10 ** seq_width - 1
    models = collect_models(company, config, archive)
    used = {m.get("sequence", 0) for m in models}
    candidate = max([start - 1] + list(used)) + 1
    if candidate > capacity:
        return "", (
            f"该类别号段已用尽（{identification} 开头、{width} 位），"
            "请调整识别码、型号位数或起始序号"
        )
    return f"{identification}{str(candidate).zfill(seq_width)}", None


def _is_core_used(
    company: str, config: Dict[str, Any], core: str, archive: Any = None
) -> Tuple[bool, str]:
    for model in collect_models(company, config, archive):
        if model.get("core") == core:
            return True, model.get("example_code") or core
    return False, ""


def suggest_variant_suffix(
    company: str,
    config: Dict[str, Any],
    core: str,
    archive: Any = None,
) -> Tuple[str, Optional[str]]:
    """推荐 /1、/2 … 中第一个空闲后缀。"""
    arch = _archive(archive)
    registry = getattr(arch, "suffix_registry", {}) or {}
    for n in range(1, 10):
        key = f"/{n}"
        ver, err = suffix_to_version(core, key, registry)
        if not err and ver == f"{n:02d}":
            return key, None
    return "", "该型号核已无空闲的 /1～/9 后缀，请手动指定后缀"


def assign_new_code(
    company: str,
    config: Dict[str, Any],
    archive: Any = None,
) -> Dict[str, Any]:
    """为新产品分配新号：新核 + 空后缀。"""
    arch = _archive(archive)
    core, err = next_model(company, config, arch)
    if err:
        return {"ok": False, "error": err}
    prefix = normalize_prefix(config.get("产品编号"))
    registry = getattr(arch, "suffix_registry", {}) or {}
    for _ in range(100):
        code = f"{prefix} {core}"
        result = generate_product_id(code, config, registry)
        if not result.ok:
            return {"ok": False, "error": result.error}
        if not arch.is_id_taken(result.product_id, company=company):
            cn_name, en_name = compose_names(config, code)
            return {
                "ok": True,
                "code": code,
                "core": core,
                "suffix": "",
                "product_id": result.product_id,
                "chinese_name": cn_name,
                "english_name": en_name,
                "parsed": result.parsed,
            }
        # 理论上不会发生；为极端历史数据保留跳号保护
        try:
            seq = int(core[len(str(config.get("识别码") or "")):]) + 1
        except (TypeError, ValueError):
            return {"ok": False, "error": f"产品 ID {result.product_id} 已被占用"}
        seq_width = int(config.get("型号位数") or 3) - len(str(config.get("识别码") or ""))
        if seq > 10 ** seq_width - 1:
            return {"ok": False, "error": "该类别号段已用尽"}
        core = f"{config.get('识别码')}{str(seq).zfill(seq_width)}"
    return {"ok": False, "error": "连续分配失败，请检查编号配置"}


def assign_variant_code(
    company: str,
    config: Dict[str, Any],
    core: str,
    suffix: str = "",
    archive: Any = None,
) -> Dict[str, Any]:
    """为已有型号核分配变体编号。"""
    arch = _archive(archive)
    core = (core or "").strip()
    if not core:
        return {"ok": False, "error": "请选择或输入型号核"}
    if len(core) != int(config.get("型号位数") or 0):
        return {"ok": False, "error": "型号核位数与类别配置不一致"}
    identification = str(config.get("识别码") or "").strip()
    if identification and not core.startswith(identification):
        return {"ok": False, "error": f"型号核必须以识别码 {identification} 开头"}
    if not suffix:
        suffix, err = suggest_variant_suffix(company, config, core, arch)
        if err:
            return {"ok": False, "error": err}
    prefix = normalize_prefix(config.get("产品编号"))
    code = f"{prefix} {core}{suffix}" if suffix.startswith("/") else f"{prefix} {core} {suffix}"
    result = generate_product_id(code, config, arch.suffix_registry)
    if not result.ok:
        return {"ok": False, "error": result.error}
    if arch.is_id_taken(result.product_id, company=company):
        return {
            "ok": False,
            "error": f"产品 ID {result.product_id} 已被该公司的其他编号占用",
        }
    cn_name, en_name = compose_names(config, result.parsed.normalized)
    return {
        "ok": True,
        "code": result.parsed.normalized,
        "core": core,
        "suffix": suffix,
        "product_id": result.product_id,
        "chinese_name": cn_name,
        "english_name": en_name,
        "parsed": result.parsed,
    }


def validate_manual_code(
    company: str,
    config: Dict[str, Any],
    code: str,
    archive: Any = None,
    owner_product_id: str = "",
) -> Dict[str, Any]:
    """校验手动输入的完整编号。"""
    arch = _archive(archive)
    parsed = parse_myh_code(code, [normalize_prefix(config.get("产品编号"))])
    if not parsed:
        return {"ok": False, "error": "无法解析产品编号，格式如「前缀 102」或「前缀 102/1」"}
    result = generate_product_id(code, config, arch.suffix_registry)
    if not result.ok:
        return {"ok": False, "error": result.error, "parsed": parsed}
    if not parsed.suffix:
        used, example = _is_core_used(company, config, parsed.core, arch)
        if used:
            return {
                "ok": False,
                "error": (
                    f"型号核 {parsed.core} 已被 {example} 使用；"
                    "如需新增小改动/稀释版本，请添加版本后缀，如 /1"
                ),
                "parsed": parsed,
            }
    if arch.is_id_taken(
        result.product_id, company=company, owner_product_id=owner_product_id
    ):
        return {
            "ok": False,
            "error": f"产品 ID {result.product_id} 已被该公司占用，请更换型号或后缀",
            "parsed": parsed,
        }
    cn_name, en_name = compose_names(config, parsed.normalized)
    return {
        "ok": True,
        "code": parsed.normalized,
        "core": parsed.core,
        "suffix": parsed.suffix,
        "product_id": result.product_id,
        "chinese_name": cn_name,
        "english_name": en_name,
        "parsed": parsed,
    }


def config_sort_key(config: Dict[str, Any]):
    return config_key(config)
