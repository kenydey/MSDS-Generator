# -*- coding: utf-8 -*-
"""OEL 多来源差异检查与来源优先级。

注意：不同国家/机构的 OEL 定义不同，数值不同不必然是错误；
本模块只生成提示，不删除或改动原始限值。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
PRIORITY_PATH = ROOT / "chemical_database" / "oel_source_priority.json"

DEFAULT_PRIORITY_BY_REGION: Dict[str, List[str]] = {
    "中国": ["GBZ 2.1-2019", "EH40", "ACGIH TLV", "OSHA PEL", "NIOSH REL", "EU IOELV", "Cal/OSHA PEL"],
    "美国": ["OSHA PEL", "Cal/OSHA PEL", "NIOSH REL", "ACGIH TLV", "GBZ 2.1-2019", "EH40", "EU IOELV"],
    "欧盟": ["EU IOELV", "EH40", "ACGIH TLV", "GBZ 2.1-2019", "OSHA PEL", "Cal/OSHA PEL", "NIOSH REL"],
    "英国": ["EH40", "EU IOELV", "ACGIH TLV", "OSHA PEL", "NIOSH REL", "GBZ 2.1-2019"],
}


def _norm(s: Any) -> str:
    return re.sub(r"[\s\-_/]+", "", str(s or "").strip().upper())


def _type_group(limit_type: str) -> str:
    t = str(limit_type or "").upper()
    if "STEL" in t or "SHORT" in t:
        return "STEL"
    if "CEIL" in t or "(C)" in t:
        return "CEILING"
    if "MAC" in t:
        return "MAC"
    if "PEAK" in t:
        return "PEAK"
    if "TWA" in t or "PC-TWA" in t or "REL" in t or "TLV" in t:
        return "TWA"
    return t or "OTHER"


def _value_key(text: str) -> Tuple[str, str]:
    s = str(text or "").strip().replace("／", "/").replace("³", "3")
    m = re.search(r"([<>≤≥]?\s*\d+(?:\.\d+)?)\s*(ppm|mg/m3|mg/l|µg/m3|ug/m3|%)?", s, re.I)
    if not m:
        return s.upper(), ""
    return re.sub(r"\s+", "", m.group(1)), (m.group(2) or "").lower()


def conflicts(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        comp = _norm(r.get("组分名称") or r.get("名称"))
        cas = _norm(r.get("CAS No.") or r.get("CAS"))
        typ = _type_group(str(r.get("类型") or ""))
        if not (comp or cas):
            continue
        groups.setdefault((comp, cas, typ), []).append({
            "source": str(r.get("标准来源") or ""),
            "limit": str(r.get("限值") or ""),
            "value_key": _value_key(str(r.get("限值") or "")),
            "region": str(r.get("区域") or ""),
        })
    out: List[Dict[str, Any]] = []
    for (comp, cas, typ), items in groups.items():
        if len(items) < 2:
            continue
        values = {item["value_key"] for item in items if item["value_key"][0]}
        if len(values) <= 1:
            continue
        out.append({
            "组分名称": comp, "CAS No.": cas, "类型组": typ,
            "values": items, "distinct_values": len(values),
            "reason": "同一组分/同一类型组存在多个不同数值，按来源核对",
        })
    return out


def priority_map() -> Dict[str, List[str]]:
    if PRIORITY_PATH.exists():
        try:
            data = json.loads(PRIORITY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("by_region"), dict):
                return {str(k): list(v) for k, v in data["by_region"].items() if isinstance(v, list)}
        except (OSError, json.JSONDecodeError):
            pass
    return DEFAULT_PRIORITY_BY_REGION


def priority_for_source(source: str, region: Optional[str] = None) -> int:
    order = priority_map().get(str(region or ""), [])
    s = str(source or "").upper()
    for i, token in enumerate(order):
        if token.upper() in s or s in token.upper():
            return i
    return len(order) + 1


def sort_rows(rows: Iterable[Dict[str, Any]], region: Optional[str] = None) -> List[Dict[str, Any]]:
    return sorted(
        [r for r in rows if isinstance(r, dict)],
        key=lambda r: (priority_for_source(str(r.get("标准来源") or ""), region),
                       str(r.get("标准来源") or ""), str(r.get("类型") or "")),
    )


def summary_text(rows: Iterable[Dict[str, Any]]) -> str:
    items = conflicts(rows)
    if not items:
        return "OEL 多来源检查：未发现同组分/同类型组的数值差异。"
    lines = [f"OEL 多来源检查：发现 {len(items)} 组差异（仅提示，不自动改值）"]
    for item in items[:30]:
        lines.append(f"- {item['组分名称']} ({item['CAS No.'] or '-'}) {item['类型组']}:")
        for v in item["values"]:
            lines.append(f"    {v['source'] or '未知来源'}: {v['limit']}")
    return "\n".join(lines)


__all__ = ["DEFAULT_PRIORITY_BY_REGION", "conflicts", "priority_for_source", "sort_rows", "summary_text"]
