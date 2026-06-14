# -*- coding: utf-8 -*-
"""
运输法规查表（IATA/IMDG/Labels 等）

说明：本模块使用静态字典实现最小可用的 IATA/IMDG 映射。
后续可逐步扩充表项与 stowage/segregation 规则。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


# IATA 包装说明（示例表，按 UN + PG）
IATA_TABLE: Dict[str, Dict[str, Dict[str, str]]] = {
    "UN 2924": {
        "II": {"PAX": "352", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 2920": {
        "II": {"PAX": "854", "CAO": "856"},
        "III": {"PAX": "856", "CAO": "858"},
    },
    "UN 1993": {
        "I": {"PAX": "353", "CAO": "364"},
        "II": {"PAX": "353", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 1760": {
        "II": {"PAX": "851", "CAO": "855"},
        "III": {"PAX": "853", "CAO": "855"},
    },
    "UN 1992": {
        "II": {"PAX": "353", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 2810": {
        "I": {"PAX": "660", "CAO": "667"},
        "II": {"PAX": "660", "CAO": "667"},
        "III": {"PAX": "663", "CAO": "667"},
    },
    "UN 1114": {
        "II": {"PAX": "353", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
}


_GB12268_CACHE: Optional[Dict[str, Any]] = None
_GB12268_PATH = Path(__file__).resolve().parent.parent / "chemical_database" / "gb12268_2025.json"

# 静态回退（JSON 不可用时）
_GB12268_FALLBACK: Dict[str, Dict[str, Any]] = {
    "1114": {"name_cn": "苯", "name_en": "Benzene", "class": "3", "pg": "II", "marine_pollutant": False},
    "1993": {"name_cn": "易燃液体，未另作规定的", "name_en": "Flammable liquid, n.o.s.", "class": "3", "pg": "III", "marine_pollutant": False},
    "1760": {"name_cn": "腐蚀性液体，未另作规定的", "name_en": "Corrosive liquid, n.o.s.", "class": "8", "pg": "II", "marine_pollutant": False},
    "2810": {"name_cn": "毒性物质，液体，未另作规定的", "name_en": "Toxic liquid, organic, n.o.s.", "class": "6.1", "pg": "III", "marine_pollutant": False},
}


def _normalize_un_key(un_no: str) -> str:
    s = (un_no or "").strip().upper()
    s = re.sub(r"^UN\s*", "", s)
    return s


def load_gb12268() -> Dict[str, Any]:
    """加载 GB 12268-2025 查表 JSON（运行时只读）。"""
    global _GB12268_CACHE
    if _GB12268_CACHE is not None:
        return _GB12268_CACHE
    data: Dict[str, Any] = {"entries": dict(_GB12268_FALLBACK)}
    try:
        if _GB12268_PATH.is_file():
            raw = json.loads(_GB12268_PATH.read_text(encoding="utf-8"))
            if isinstance(raw.get("entries"), dict):
                data["entries"] = {**_GB12268_FALLBACK, **raw["entries"]}
            if raw.get("meta"):
                data["meta"] = raw["meta"]
    except Exception:
        pass
    _GB12268_CACHE = data
    return data


def lookup_un(un_no: str) -> Optional[Dict[str, Any]]:
    """按 UN 号查 GB 12268-2025 品名表；失败回退静态子集。"""
    key = _normalize_un_key(un_no)
    if not key:
        return None
    entries = load_gb12268().get("entries") or {}
    rec = entries.get(key)
    if rec:
        return dict(rec)
    un_key = f"UN {key}"
    if un_key in IATA_TABLE or un_key in IMDG_TABLE:
        return {"name_cn": "", "name_en": "", "class": "", "pg": "", "marine_pollutant": False}
    return None


def validate_transport_fields(section14_items: List[Dict[str, Any]]) -> List[str]:
    """第 14 节 UN 字段与 12268 查表结果对比，返回警告消息列表。"""
    try:
        from src.pdf_import_constants import resolve_section_field
    except ImportError:
        def resolve_section_field(items, *labels):  # type: ignore
            for item in items or []:
                lab = (item.get("label") or "").strip()
                if lab in labels:
                    return str(item.get("value") or "").strip()
            return ""

    issues: List[str] = []
    un_raw = resolve_section_field(section14_items, "联合国危险货物编号(UN号)", "UN编号", "UN号")
    if not un_raw:
        return issues
    rec = lookup_un(un_raw)
    if not rec:
        issues.append(f"UN { _normalize_un_key(un_raw) } 未在 GB 12268-2025 子集中找到")
        return issues
    declared_class = resolve_section_field(
        section14_items, "联合国危险性分类", "运输危险类别", "运输分类",
    )
    declared_pg = resolve_section_field(section14_items, "包装类别", "包装组")
    ref_class = str(rec.get("class") or "").strip()
    ref_pg = str(rec.get("pg") or "").strip()
    if ref_class and declared_class and ref_class not in declared_class.replace("类", ""):
        issues.append(f"危险性分类与 GB 12268 参考值不一致（表:{ref_class}，填:{declared_class}）")
    if ref_pg and declared_pg and ref_pg.upper() not in declared_pg.upper():
        issues.append(f"包装类别与 GB 12268 参考值不一致（表:{ref_pg}，填:{declared_pg}）")
    return issues


# IMDG 简化信息（EmS 等）
IMDG_TABLE: Dict[str, Dict[str, str]] = {
    "UN 2924": {"EmS": "F-E, S-C"},
    "UN 2920": {"EmS": "F-E, S-C"},
    "UN 1993": {"EmS": "F-E, S-E"},
    "UN 1760": {"EmS": "F-A, S-B"},
    "UN 1992": {"EmS": "F-E, S-D"},
    "UN 2810": {"EmS": "F-A, S-A"},
}


def labels_from_classes(main_class: str, sub_risk: Optional[str] = None) -> List[str]:
    """根据主类/副危险给出标签名称（简化）。"""
    labels = []
    if main_class == "3" or (main_class or "").startswith("3"):
        labels.append("Flammable Liquid")
    if main_class == "8" or (main_class or "").startswith("8"):
        labels.append("Corrosive")
    if main_class == "6.1" or (main_class or "").startswith("6.1") or "6.1" in (main_class or ""):
        labels.append("Toxic")
    if sub_risk:
        sr = str(sub_risk)
        if "3" in sr and "Flammable Liquid" not in labels:
            labels.append("Flammable Liquid")
        if "8" in sr and "Corrosive" not in labels:
            labels.append("Corrosive")
        if "6.1" in sr and "Toxic" not in labels:
            labels.append("Toxic")
    return labels


def map_regulations(un_no: str, pg: str, main_class: str, sub_risk: str, marine_pollutant: bool) -> Dict[str, Any]:
    """根据 UN/PG 查表并返回 IATA/IMDG/Labels/注意事项等。"""
    un_key = (un_no or "").strip()
    pg_key = (pg or "").strip().upper()

    iata = ""
    try:
        rec = IATA_TABLE.get(un_key, {}).get(pg_key)
        if rec:
            iata = f"PAX: {rec.get('PAX','—')}, CAO: {rec.get('CAO','—')}"
    except Exception:
        iata = ""

    imdg = ""
    try:
        rec = IMDG_TABLE.get(un_key)
        if rec:
            imdg = f"EmS: {rec.get('EmS','—')}"
    except Exception:
        imdg = ""

    labels = labels_from_classes(main_class, sub_risk)

    ehs = "是" if marine_pollutant else "否"

    # 简化 stowage/segregation（可扩展）
    stowage = "远离热源与氧化剂；按法规进行隔离堆装。"
    if marine_pollutant:
        stowage = "海运按海洋污染物要求隔离堆装；避免泄漏入海。"

    return {
        "包装标志": labels,
        "IATA包装说明": iata or "无资料",
        "IMDG信息": imdg or "无资料",
        "环境危害与海洋污染物": ehs,
        "运输注意事项": stowage,
    }

