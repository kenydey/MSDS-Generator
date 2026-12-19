# -*- coding: utf-8 -*-
"""ADR 2025 Table A 查询、歧义处理与基础差异校验。"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

from src.transport_database import normalize_un
from src.transport_modal_data import load_mode_table


def _norm_name(value: Any) -> str:
    return re.sub(r"[\s，,。．.；;、()（）/\\\-]+", "", str(value or "").upper())


def _row_pg(row: Dict[str, Any]) -> str:
    return str(row.get("pg") or row.get("packing_group") or "").strip().upper()


@lru_cache(maxsize=1)
def _adr_rows() -> List[Dict[str, Any]]:
    table = load_mode_table("adr")
    rows = table.get("rows") or []
    return [r for r in rows if isinstance(r, dict)]


def _adr_code(row: Dict[str, Any]) -> str:
    return str(row.get("class_code") or row.get("classification_code") or "").strip()


def _class_compatible(expected: str, adr_class: str, adr_code: str) -> bool:
    expected = str(expected or "").strip().upper()
    adr_class = str(adr_class or "").strip().upper()
    adr_code = str(adr_code or "").strip().upper()
    if not expected:
        return True
    if expected in (adr_class, adr_code):
        return True
    # GB 的 Class 1 使用 1.1D，ADR 的 class=1、class_code=1.1D。
    if adr_class == "1" and expected == adr_code:
        return True
    # Class 2 的 GB 类别可能是 2.1/2.2/2.3，而 ADR 的 class 是 2。
    if adr_class == "2" and expected.startswith("2."):
        return True
    return False


def lookup_adr(
    un_number: Any,
    pg: Optional[str] = None,
    name: str = "",
    state: str = "",
    class_value: str = "",
    class_code: str = "",
) -> Dict[str, Any]:
    """严格查找 ADR 行，返回 matched / ambiguous / not_found。"""
    want_un = normalize_un(un_number)
    rows = _adr_rows()
    candidates = [r for r in rows if normalize_un(r.get("un") or r.get("un_number")) == want_un]
    if not candidates:
        return {"status": "not_found", "row": None, "candidates": [], "warnings": ["ADR Table A 未找到该 UN"]}

    pg_norm = str(pg or "").strip().upper()
    warnings: List[str] = []
    if pg_norm:
        narrowed = [r for r in candidates if _row_pg(r) == pg_norm]
        if narrowed:
            candidates = narrowed
        else:
            return {"status": "not_found", "row": None, "candidates": [dict(r) for r in candidates[:10]],
                    "warnings": [f"ADR Table A 中该 UN 未找到包装类别 {pg_norm}"]}

    expected = str(class_value or class_code or "").strip().upper()
    if expected:
        narrowed = [r for r in candidates if _class_compatible(expected, r.get("class"), _adr_code(r))]
        if narrowed:
            candidates = narrowed
        else:
            return {"status": "not_found", "row": None, "candidates": [dict(r) for r in candidates[:10]],
                    "warnings": [f"ADR Table A 中该 UN 未找到类别/分类代码 {expected}"]}

    name_norm = _norm_name(name)
    if name_norm:
        scored = []
        for r in candidates:
            names = [
                _norm_name(r.get("psn")),
                _norm_name(r.get("name_en")),
                _norm_name(r.get("name_cn")),
            ]
            score = 0
            if any(n and name_norm == n for n in names):
                score = 3
            elif any(n and (name_norm in n or n in name_norm) for n in names):
                score = 2
            elif any(n and (len(n) >= 4 and n[:4] in name_norm) for n in names):
                score = 1
            scored.append((score, r))
        best = max((s for s, _ in scored), default=0)
        if best:
            candidates = [r for s, r in scored if s == best]
        else:
            warnings.append("名称未匹配，按当前 UN/类别/包装类别候选处理")

    if len(candidates) == 1:
        return {"status": "matched", "row": dict(candidates[0]), "candidates": [dict(candidates[0])], "warnings": warnings}
    return {
        "status": "ambiguous",
        "row": None,
        "candidates": [dict(r) for r in candidates[:10]],
        "warnings": warnings + [f"ADR Table A 有 {len(candidates)} 个候选，无法唯一确定"],
    }


def _normalize_label(value: Any) -> str:
    return re.sub(r"[\s,，;；]+", "+", str(value or "").strip().upper()).strip("+")


def compare_adr_with_base(adr_row: Dict[str, Any], base: Dict[str, Any]) -> List[str]:
    """比较 ADR 行与 GB/JT/T 基础运输结果，返回差异说明。"""
    warnings: List[str] = []
    if not isinstance(adr_row, dict) or not isinstance(base, dict):
        return warnings
    adr_un = normalize_un(adr_row.get("un") or adr_row.get("un_number"))
    base_un = normalize_un(base.get("un") or base.get("un_number") or base.get("UN编号"))
    if adr_un and base_un and adr_un != base_un:
        warnings.append(f"ADR UN {adr_un} 与基础 UN {base_un} 不一致")

    adr_class = str(adr_row.get("class") or "").strip()
    adr_code = _adr_code(adr_row)
    base_class = str(base.get("class") or base.get("运输危险类别") or "").strip()
    if base_class and adr_class and not _class_compatible(base_class, adr_class, adr_code):
        warnings.append(f"ADR 类别 {adr_class}/{adr_code} 与基础类别 {base_class} 不一致")

    adr_pg = _row_pg(adr_row)
    base_pg = str(base.get("pg") or base.get("packing_group") or base.get("包装类别") or "").strip().upper()
    if adr_pg and base_pg and adr_pg != base_pg:
        warnings.append(f"ADR 包装类别 {adr_pg} 与基础包装类别 {base_pg} 不一致")

    adr_limited = str(adr_row.get("limited_quantity") or "").strip()
    base_limited = str(base.get("limited_qty") or base.get("limited") or base.get("有限数量") or "").strip()
    if adr_limited and base_limited and adr_limited != base_limited:
        warnings.append(f"ADR 有限数量 {adr_limited} 与基础有限数量 {base_limited} 不一致")

    adr_packing = str(adr_row.get("packing_instruction") or "").strip()
    base_packing = str(base.get("packing_inst") or base.get("packaging") or base.get("包装指南") or "").strip()
    if adr_packing and base_packing and adr_packing != base_packing:
        adr_tokens = set(adr_packing.upper().split())
        base_tokens = set(base_packing.upper().split())
        # ADR 可能比 GB 多出 R001 等要求；一方包含另一方时不视为冲突。
        if not (adr_tokens <= base_tokens or base_tokens <= adr_tokens):
            warnings.append(f"ADR 包装说明 {adr_packing} 与基础包装说明 {base_packing} 不一致")
    return warnings


def format_adr_block(row: Optional[Dict[str, Any]], status: str = "", warnings: Optional[List[str]] = None) -> str:
    """生成 SDS 第 14 部分使用的 ADR 多行文本。"""
    if not row:
        lines = ["ADR 2025（欧洲道路）：未匹配到唯一条目，需人工确认。"]
        if status:
            lines.append(f"ADR 查询状态：{status}")
        lines.extend(str(w) for w in (warnings or []) if w)
        return "\n".join(lines)
    fields = [
        ("运输类别 / 隧道限制代码", "transport_category"),
        ("特殊规定（编号）", "special_provisions"),
        ("包装说明", "packing_instruction"),
        ("特殊包装规定", "special_packing"),
        ("混合包装规定", "mixed_packing"),
        ("有限数量", "limited_quantity"),
        ("例外数量", "excepted_quantity"),
        ("便携式罐体说明", "portable_tank"),
        ("便携式罐体特殊规定", "portable_tank_special"),
        ("ADR 罐体代码", "adr_tank"),
        ("ADR 罐体特殊规定", "adr_tank_special"),
        ("罐式运输车辆", "tank_vehicle"),
        ("运输特殊规定（包件）", "transport_packages"),
        ("运输特殊规定（散装）", "transport_bulk"),
        ("装卸规定", "loading"),
        ("操作规定", "operation"),
        ("危险性识别号", "hazard_id"),
    ]
    lines = ["ADR 2025（欧洲道路）："]
    for label, key in fields:
        value = row.get(key)
        if value not in (None, ""):
            lines.append(f"{label}：{value}")
    try:
        from src.adr_special_provisions import evaluate_special_provisions
        sp = evaluate_special_provisions(row)
        if sp.get("items"):
            lines.append("特殊规定原文：")
            for item in sp["items"]:
                text = str(item.get("text") or "")
                if len(text) > 500:
                    text = text[:497] + "..."
                lines.append(f"  {item.get('id')}: {text}")
        if sp.get("hard_prohibited"):
            lines.append("特殊规定提示：疑似无条件禁止，需核对原文和主管机关要求")
        elif sp.get("conditional"):
            lines.append("特殊规定提示：存在条件性条款，需逐条核对：" + "、".join(sp["conditional"]))
        if sp.get("missing"):
            lines.append("特殊规定提示：以下编号未解析：" + "、".join(sp["missing"]))
    except Exception:
        pass
    if status:
        lines.append(f"ADR 查询状态：{status}")
    for warning in warnings or []:
        if warning:
            lines.append(f"ADR 校验提示：{warning}")
    return "\n".join(lines)


__all__ = ["lookup_adr", "compare_adr_with_base", "format_adr_block"]
