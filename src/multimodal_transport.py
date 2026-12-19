# -*- coding: utf-8 -*-
"""多运输模式比较与审计摘要（道路 / ADR / 海运；可选空运/铁路）。"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Optional, Sequence

DEFAULT_MODES = ("road", "adr", "sea")
MODE_LABELS = {"road": "道路 JT/T 617", "adr": "ADR 2025", "sea": "IMDG 2024", "air": "空运 IATA", "rail": "铁路"}
COMPARE_FIELDS = (
    ("UN编号", "联合国编号"),
    ("运输名称英文", "PSN"),
    ("运输危险类别", "Class/Sub-risk"),
    ("包装类别", "PG"),
)


def _clean(value: Any) -> str:
    return str(value or "").strip().upper()


def compare_mode_infos(mode_infos: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = [r for r in mode_infos if isinstance(r, dict)]
    conflicts: List[Dict[str, Any]] = []
    for key, label in COMPARE_FIELDS:
        values = {}
        for row in rows:
            value = _clean(row.get(key))
            if value:
                values.setdefault(value, []).append(str(row.get("运输方式") or row.get("运输方式代码") or ""))
        if len(values) > 1:
            conflicts.append({
                "field": key, "label": label,
                "values": {v: modes for v, modes in values.items()},
                "message": f"{label} 多模式不一致：" + "；".join(f"{v} ({'/'.join(modes)})" for v, modes in values.items()),
            })
    return conflicts


def build_mode_comparison(
    assessment: Any,
    ingredients: Optional[Sequence[Dict[str, Any]]] = None,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
    preferred_un: Optional[str] = None,
    modes: Sequence[str] = DEFAULT_MODES,
) -> Dict[str, Any]:
    from src.transport_service import build_transport_info
    infos: List[Dict[str, Any]] = []
    for mode in modes:
        try:
            info = build_transport_info(
                assessment, ingredients, per_ingredient_data,
                mixture_properties=mixture_properties, preferred_un=preferred_un, mode=mode,
            )
        except Exception as exc:
            info = {"运输方式代码": mode, "运输方式": MODE_LABELS.get(mode, mode),
                    "状态": "error", "规则完整性": f"查询失败: {exc}"}
        infos.append(info)
    conflicts = compare_mode_infos(infos)
    summary = {
        "modes": [
            {
                "mode": i.get("运输方式代码"),
                "label": MODE_LABELS.get(str(i.get("运输方式代码") or ""), i.get("运输方式")),
                "status": i.get("状态"),
                "un": i.get("UN编号", ""), "psn": i.get("运输名称", ""),
                "class": i.get("运输危险类别", ""), "pg": i.get("包装类别", ""),
                "coverage": i.get("规则完整性", ""),
            } for i in infos
        ],
        "conflicts": conflicts,
        "mode_status": {i.get("运输方式代码"): i.get("状态") for i in infos},
        "mode_coverage": {i.get("运输方式代码"): i.get("规则完整性") for i in infos},
    }
    raw = json.dumps(summary, ensure_ascii=False, sort_keys=True, default=str)
    summary["fingerprint"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    lines = ["多模式运输比较（仅供参考，以各模式规则和主管机关要求为准）："]
    for info in infos:
        lines.append(
            f"[{MODE_LABELS.get(str(info.get('运输方式代码') or ''), info.get('运输方式') or info.get('运输方式代码'))}] 状态={info.get('状态') or '未知'}；"
            f"UN={info.get('UN编号') or '未确定'}；PSN={info.get('运输名称') or '未确定'}；"
            f"Class={info.get('运输危险类别') or '未确定'}；PG={info.get('包装类别') or '未确定'}；"
            f"规则={info.get('规则完整性') or ''}"
        )
        if info.get("IMDG信息") and info.get("运输方式代码") == "sea":
            lines.append("  IMDG: " + str(info.get("IMDG信息")))
        if info.get("ADR信息") and info.get("运输方式代码") == "adr":
            lines.append("  ADR: " + str(info.get("ADR信息")).replace("\n", " | ")[:500])
        for note in (info.get("假设") or [])[:3]:
            lines.append("  提示: " + str(note))
    if conflicts:
        lines.append("多模式冲突：")
        lines.extend("  - " + c["message"] for c in conflicts)
    else:
        lines.append("未发现 UN/PSN/Class/PG 的明确多模式冲突。")
    summary["comparison_text"] = "\n".join(lines)
    summary["mode_infos"] = infos
    return summary


__all__ = ["build_mode_comparison", "compare_mode_infos", "DEFAULT_MODES"]
