# -*- coding: utf-8 -*-
"""ADR 2025 Class 9 杂项条目 M1–M11 查询。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_class9_entries.json"
TABLE_A_PATH = BASE_DIR / "chemical_database" / "adr_2025_class9_table_a.json"
INDEX_PATH = BASE_DIR / "chemical_database" / "adr_2025_class9_index.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def groups() -> List[Dict[str, Any]]:
    return [dict(r) for r in _load().get("groups") or []]


def lookup_group(code: str) -> Dict[str, Any]:
    target = str(code or "").strip().upper()
    for row in _load().get("groups") or []:
        if str(row.get("group") or "").upper() == target:
            return dict(row)
    return {}


def lookup_un(un: str) -> List[Dict[str, Any]]:
    target = str(un or "").replace("UN", "").strip()
    out = []
    for row in _load().get("groups") or []:
        if target in (row.get("un_numbers") or []):
            out.append(dict(row))
    return out


def classify_misc_group(description: str, liquid: bool = False) -> str:
    """根据文字线索给出 M 组；只做候选提示，不替代 Table A/主管机关判断。"""
    text = str(description or "").lower()
    if "asbestos" in text or "石棉" in text:
        return "M1"
    if "polychlorinated" in text or "polyhalogenated" in text or "pcb" in text or "多氯" in text:
        return "M2"
    if "polymer beads" in text or "evolving flammable vapour" in text or "可发性" in text:
        return "M3"
    if ("lithium" in text or "sodium ion" in text) and ("batter" in text or "电池" in text):
        return "M4"
    if "life-saving" in text or "safety devices" in text or "救生" in text:
        return "M5"
    if "environmentally hazardous" in text or "aquatic" in text or "水生" in text:
        return "M6" if liquid else "M7"
    if "genetically modified" in text or "基因修饰" in text:
        return "M8"
    if "elevated temperature" in text or "高温" in text:
        return "M9" if liquid else "M10"
    if "miscellaneous" in text or "other" in text or "其他" in text:
        return "M11"
    return ""


def table_a_rows() -> List[Dict[str, Any]]:
    if not TABLE_A_PATH.exists():
        return []
    try:
        data = json.loads(TABLE_A_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [dict(r) for r in data.get("rows") or []]


def lookup_table_a(un: str) -> List[Dict[str, Any]]:
    target = str(un or "").replace("UN", "").strip()
    return [r for r in table_a_rows() if str(r.get("un") or "") == target]


def recommend_group(description: str = "", un: str = "", liquid: bool = False) -> Dict[str, Any]:
    """优先用 Table A 名称/别名/UN 精确匹配，再退回文字线索。"""
    matches = find_entries(name=description, un=un)
    if matches:
        groups = sorted({str(r.get("classification_code") or "") for r in matches
                         if str(r.get("classification_code") or "").startswith("M")})
        if len(groups) == 1:
            return {"group": groups[0], "un": str(matches[0].get("un") or ""),
                    "packing_group": str(matches[0].get("packing_group") or ""),
                    "basis": "ADR Table A 精确匹配",
                    "status": "ambiguous" if len(matches) > 1 else "matched",
                    "candidates": matches}
        if len(groups) > 1:
            return {"group": "", "un": str(matches[0].get("un") or ""),
                    "packing_group": "", "basis": "Table A 多组歧义",
                    "status": "ambiguous", "candidates": matches}
    group = classify_misc_group(description, liquid=liquid)
    return {"group": group, "un": str(un or ""), "packing_group": "",
            "basis": "文字线索" if group else "", "status": "matched" if group else "not_found",
            "candidates": []}


def pg_for(un: str = "", group: str = "") -> str:
    """返回 Table A 中明确给出的 Class 9 PG（II/III），不推断未列明情况。"""
    if un:
        for row in lookup_table_a(un):
            pg = str(row.get("packing_group") or "").strip().upper()
            if pg in ("II", "III"):
                return pg
    if group:
        pgs = {
            str(row.get("packing_group") or "").strip().upper()
            for row in table_a_rows()
            if str(row.get("classification_code") or "") == str(group)
        }
        pgs = {p for p in pgs if p in ("II", "III")}
        if len(pgs) == 1:
            return next(iter(pgs))
    return ""


def _load_index() -> Dict[str, Any]:
    if not INDEX_PATH.exists():
        return {}
    try:
        data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _norm_name(value: str) -> str:
    import re as _re
    return _re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", " ", str(value or "").upper()).strip()


def find_entries(name: str = "", un: str = "") -> List[Dict[str, Any]]:
    data = _load_index()
    rows = data.get("rows") or []
    indices = []
    if un:
        indices.extend((data.get("by_un") or {}).get(str(un).replace("UN", "").strip(), []))
    if name:
        # 先精确别名，再对完整名称做包含匹配（用于名称变体）。
        key = _norm_name(name)
        exact = (data.get("by_name") or {}).get(key)
        if exact:
            indices.extend(exact)
        else:
            for alias_key, ids in (data.get("by_name") or {}).items():
                if key and (key in alias_key or alias_key in key):
                    indices.extend(ids)
    seen = []
    for idx in indices:
        if idx not in seen and 0 <= idx < len(rows):
            seen.append(idx)
    return [dict(rows[i]) for i in seen]


def validate_entry(name: str = "", un: str = "", proposed_pg: str = "") -> Dict[str, Any]:
    """用 Table A 的 PG 与 special_prov 校验条目；不做法律解释。"""
    matches = find_entries(name=name, un=un)
    proposed = str(proposed_pg or "").strip().upper()
    if not matches:
        return {"status": "not_found", "entries": [], "special_provisions": []}
    if len(matches) > 1:
        if proposed:
            filtered = [r for r in matches if str(r.get("packing_group") or "").strip().upper() == proposed]
            if len(filtered) == 1:
                matches = filtered
            else:
                return {"status": "ambiguous" if filtered else "pg_conflict",
                        "entries": filtered or matches,
                        "special_provisions": sorted({x for r in matches for x in (r.get("special_provisions") or [])})}
        else:
            return {"status": "ambiguous", "entries": matches,
                    "special_provisions": sorted({x for r in matches for x in (r.get("special_provisions") or [])})}
    row = matches[0]
    pg = str(row.get("packing_group") or "").strip().upper()
    if "NOT SUBJECT" in pg:
        return {"status": "not_applicable", "entries": matches,
                "special_provisions": row.get("special_provisions") or [], "row": row}
    if proposed and pg and proposed != pg:
        return {"status": "pg_conflict", "entries": matches,
                "special_provisions": row.get("special_provisions") or [], "row": row}
    return {"status": "matched", "entries": matches,
            "special_provisions": row.get("special_provisions") or [], "row": row}


def recommend_battery(chemistry: str, configuration: str,
                      test_38_3_passed: bool = True) -> Dict[str, Any]:
    """ADR 2.2.9.1.7 锂电池/钠离子电池条目推荐（2.2.9.1.7.1/1.7.2）。"""
    chem = str(chemistry or "").strip().lower().replace("-", "_")
    config = str(configuration or "").strip().lower().replace("-", "_")
    mapping = {
        "lithium_metal": {
            "standalone": ("3090", "LITHIUM METAL BATTERIES"),
            "contained_in_equipment": ("3091", "LITHIUM METAL BATTERIES CONTAINED IN EQUIPMENT"),
            "packed_with_equipment": ("3091", "LITHIUM METAL BATTERIES PACKED WITH EQUIPMENT"),
            "installed_in_cargo_transport_unit": ("3536", "LITHIUM BATTERIES INSTALLED IN CARGO TRANSPORT UNIT"),
        },
        "lithium_ion": {
            "standalone": ("3480", "LITHIUM ION BATTERIES"),
            "contained_in_equipment": ("3481", "LITHIUM ION BATTERIES CONTAINED IN EQUIPMENT"),
            "packed_with_equipment": ("3481", "LITHIUM ION BATTERIES PACKED WITH EQUIPMENT"),
            "installed_in_cargo_transport_unit": ("3536", "LITHIUM BATTERIES INSTALLED IN CARGO TRANSPORT UNIT"),
        },
        "sodium_ion": {
            "standalone": ("3551", "SODIUM ION BATTERIES"),
            "contained_in_equipment": ("3552", "SODIUM ION BATTERIES CONTAINED IN EQUIPMENT"),
            "packed_with_equipment": ("3552", "SODIUM ION BATTERIES PACKED WITH EQUIPMENT"),
        },
    }
    hit = (mapping.get(chem) or {}).get(config)
    if not hit:
        return {"status": "not_determinable", "un": "", "psn": "", "group": "M4",
                "basis": "电池化学体系/安装方式未匹配 2.2.9.1.7"}
    if not test_38_3_passed:
        return {"status": "not_accepted", "un": hit[0], "psn": hit[1], "group": "M4",
                "basis": "未满足 Manual of Tests and Criteria 38.3 测试要求"}
    return {"status": "matched", "un": hit[0], "psn": hit[1], "group": "M4",
            "basis": "ADR 2.2.9.1.7 电池条目"}


def recommend_gmo(genetically_modified: bool = True, infectious: bool = False,
                  refrigerated: bool = False) -> Dict[str, Any]:
    if infectious:
        return {"status": "not_determinable", "un": "", "psn": "", "group": "", "basis": "需先排除 Class 6.2"}
    if not genetically_modified:
        return {"status": "not_applicable", "un": "", "psn": "", "group": "", "basis": "非 GMO"}
    return {"status": "provisional", "un": "3245", "psn": "GENETICALLY MODIFIED MICROORGANISMS or GENETICALLY MODIFIED ORGANISMS",
            "group": "M8", "basis": "ADR 2.2.9.1.11" + ("，冷藏液氮变体需核对" if refrigerated else "")}


def recommend_other(description: str, liquid: bool = False) -> Dict[str, Any]:
    rec = recommend_group(description=description, liquid=liquid)
    return {"status": rec.get("status", "not_found"), "group": rec.get("group") or "M11",
            "un": rec.get("un") or "", "basis": rec.get("basis") or "2.2.9.1.14 / Table A"}


def section_1_12_status() -> Dict[str, Any]:
    return {"section": "2.2.9.1.12", "status": "deleted",
            "note": "ADR 2025 2.2.9.1.12 为已删除章节，不生成规则。"}


def summary_text() -> str:
    rows = groups()
    return "\n".join([
        "ADR 2025 Class 9 杂项条目",
        f"组：{len(rows)}",
        f"UN 条目数：{sum(len(r.get('un_numbers') or []) for r in rows)}",
    ])


__all__ = ["groups", "lookup_group", "lookup_un", "classify_misc_group", "summary_text"]
