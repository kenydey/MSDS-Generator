# -*- coding: utf-8 -*-
"""ADR 2025 Chapter 3.3 特殊规定查询与保守分类提示。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "chemical_database" / "adr_2025_special_provisions.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _token(value: Any) -> str:
    return str(value or "").strip().upper()


def lookup(number: str) -> Optional[Dict[str, Any]]:
    token = _token(number).replace(" ", "")
    if not token:
        return None
    data = _load()
    provisions = data.get("provisions") or {}
    target = token if token in provisions else (data.get("aliases") or {}).get(token)
    if not target or target not in provisions:
        return None
    item = dict(provisions[target])
    item["requested_id"] = token
    item["base_id"] = target
    return item


def for_row(row: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(row, dict):
        return []
    raw = row.get("special_provisions")
    if raw in (None, ""):
        raw = row.get("special_prov")
    if isinstance(raw, (list, tuple)):
        tokens = [str(x) for x in raw]
    else:
        tokens = str(raw or "").replace(",", " ").split()
    out: List[Dict[str, Any]] = []
    for token in tokens:
        item = lookup(token)
        if item:
            out.append(item)
    return out


def classify_text(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"\b(deleted|reserved)\b", low) or "已删除" in low or "保留" in low:
        return "deleted_or_reserved"
    if "not subject to the requirements of adr" in low or "not subject to adr" in low:
        return "not_subject"
    if "prohibited" in low:
        return "prohibited"
    if any(word in low for word in (" shall ", " shall be", " must ", " must be", "required to")):
        return "requirement"
    return "note"


def _conditional(text: str) -> bool:
    low = str(text or "").lower()
    # “The carriage of X with Y is prohibited.” 中的 with 是禁止对象描述，
    # 不是条件。先识别这类无条件禁止句式再检查条件标记。
    if re.search(r"\bthe carriage of .*\bis prohibited\b", low):
        real_condition = re.search(
            r"\b(unless|if|when|except|provided|only|containing|more than|less than|at or)\b",
            low,
        )
        if not real_condition:
            return False
    markers = (" when ", " if ", " unless ", " except ", " provided ", " only ",
               " containing ", " containing", " more than ", " less than ", " at or ", " with ")
    return any(marker in f" {low} " for marker in markers) or "(" in low


def _auto_condition(item: Dict[str, Any], context: Dict[str, Any]) -> Optional[bool]:
    """对明确的“contains ≤/> X % substance”数值条件做自动求值；其余返回 None。"""
    text = str(item.get("text") or "")
    low = text.lower()
    comp = context.get("composition") or context.get("composition_percent") or {}
    if not isinstance(comp, dict):
        comp = {}
    def value_for(name: str) -> Optional[float]:
        name = re.sub(r"^of\s+", "", name.strip().lower())
        for key, value in comp.items():
            k = str(key).strip().lower()
            if k == name or (name and (name in k or k in name)):
                try:
                    return float(str(value).replace("%", ""))
                except (TypeError, ValueError):
                    return None
        return None
    # contains not more than 0.1 % calcium carbide
    m = re.search(r"contains?\s+not\s+more\s+than\s+([\d.]+)\s*%\s*([a-z][a-z \-]+?)(?:[.;,]|\s+calculated|\s+provided|$)", low)
    if m:
        value = value_for(m.group(2))
        if value is None:
            return None
        return value <= float(m.group(1))
    # contains more than 20 % hydrocyanic acid / concentration > 72 %
    m = re.search(r"contains?\s+more\s+than\s+([\d.]+)\s*%\s*([a-z][a-z \-]+?)(?:[.;,]|\s+is|\s+provided|$)", low)
    if m:
        value = value_for(m.group(2))
        if value is None:
            return None
        return value > float(m.group(1))
    m = re.search(r"concentration\s+is\s+more\s+than\s+([\d.]+)\s*%", low)
    if m:
        value = value_for("concentration")
        if value is None:
            value = context.get("concentration_percent")
        if value is None:
            return None
        return float(value) > float(m.group(1))
    # contains less than 30 % or not less than 90 % silicon
    m = re.search(r"contains?\s+less\s+than\s+([\d.]+)\s*%\s*or\s+not\s+less\s+than\s+([\d.]+)\s*%\s*([a-z][a-z \-]+)", low)
    if m:
        value = value_for(m.group(3))
        if value is None:
            return None
        return value < float(m.group(1)) or value >= float(m.group(2))
    # concentration mg/kg (e.g. 305)
    m = re.search(r"concentrations?\s+of\s+not\s+more\s+than\s+([\d.]+)\s*mg/kg", low)
    if m and "concentration_mg_kg" in context:
        try:
            return float(context["concentration_mg_kg"]) <= float(m.group(1))
        except (TypeError, ValueError):
            return None
    # receptacles of 250 litres or less (e.g. 145)
    m = re.search(r"receptacles?\s+of\s+([\d.]+)\s*(?:litres|liters)\s+or\s+less", low)
    if m and "receptacle_capacity_l" in context:
        try:
            return float(context["receptacle_capacity_l"]) <= float(m.group(1))
        except (TypeError, ValueError):
            return None
    # capacity not exceeding 50 ml containing only non-toxic constituents (190/191)
    m = re.search(r"capacity\s+not\s+exceeding\s+([\d.]+)\s*ml", low)
    if m and "capacity_ml" in context and "non-toxic" in low:
        try:
            toxic = context.get("only_non_toxic_constituents")
            if toxic is None:
                return None
            return float(context["capacity_ml"]) <= float(m.group(1)) and bool(toxic)
        except (TypeError, ValueError):
            return None
    if "when coated" in low and "coated" in context and isinstance(context.get("coated"), bool):
        return bool(context["coated"])
    for key in ("condition", "condition_met"):
        if key in context and isinstance(context.get(key), bool):
            return bool(context.get(key))
    return None


def evaluate_special_provisions(value: Any, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """解析 special_provisions 并逐条给出条件性条款的保守求值结果。

    context 可用：
      conditions: {"48": true/false, ...} 由有资质人员给出的条件结果；
      composition: {"hydrocyanic acid": 10, ...} 百分比；
      concentration_percent、concentration_mg_kg、condition_met 等。
    """
    context = context if isinstance(context, dict) else {}
    explicit = context.get("conditions") or {}
    if isinstance(value, dict):
        raw = value.get("special_provisions")
        if raw in (None, ""):
            raw = value.get("special_prov")
    else:
        raw = value
    tokens = [x for x in re.split(r"[\s,;]+", str(raw or "").upper()) if x]
    items: List[Dict[str, Any]] = []
    missing: List[str] = []
    for token in tokens:
        item = lookup(token)
        if not item:
            missing.append(token)
            continue
        kind = classify_text(str(item.get("text") or ""))
        text = str(item.get("text") or "")
        conditional = _conditional(text)
        condition_result: Optional[bool] = None
        condition_source = ""
        if conditional:
            if str(token) in explicit and isinstance(explicit.get(str(token)), bool):
                condition_result = bool(explicit[str(token)])
                condition_source = "explicit_condition"
            else:
                auto = _auto_condition(item, context)
                if auto is not None:
                    condition_result = auto
                    condition_source = "auto_numeric_condition"
            if condition_result is True:
                evaluation = {"status": "applicable", "effect": kind}
            elif condition_result is False:
                evaluation = {"status": "not_applicable", "effect": kind}
            else:
                evaluation = {"status": "not_determinable", "effect": kind}
        else:
            evaluation = {"status": "applicable" if kind not in ("deleted_or_reserved",) else "deleted_or_reserved",
                          "effect": kind}
        items.append({
            "id": token,
            "base_id": item.get("id"),
            "page": item.get("page"),
            "kind": kind,
            "conditional": conditional,
            "condition_result": condition_result,
            "condition_source": condition_source,
            "evaluation": evaluation,
            "text": text,
        })
    hard_prohibited = [x["id"] for x in items if x["kind"] == "prohibited" and not x["conditional"]]
    not_subject = [x["id"] for x in items if x["kind"] == "not_subject" and not x["conditional"]]
    conditional = [x["id"] for x in items if x["conditional"]]
    requirements = [x["id"] for x in items if x["kind"] == "requirement"]
    evaluated = [x for x in items if x.get("evaluation", {}).get("status") == "applicable"]
    unresolved = [x for x in items if x.get("evaluation", {}).get("status") == "not_determinable"]
    return {
        "ids": [x["id"] for x in items if x["base_id"] == x["id"]],
        "items": items,
        "missing": missing,
        "hard_prohibited": hard_prohibited,
        "not_subject": not_subject,
        "conditional": conditional,
        "requirements": requirements,
        "applicable": [x["id"] for x in evaluated if x.get("conditional")],
        "not_applicable": [x["id"] for x in items if x.get("evaluation", {}).get("status") == "not_applicable"],
        "unresolved_conditions": [x["id"] for x in unresolved],
        "coverage": {
            "total_items": len(items),
            "conditional_items": sum(1 for x in items if x.get("conditional")),
            "condition_evaluated": sum(1 for x in items if x.get("condition_result") is not None),
            "not_determinable": len(unresolved),
        },
    }


def summary_text() -> str:
    data = _load()
    quality = data.get("quality") or {}
    return "\n".join([
        "ADR 2025 Chapter 3.3 特殊规定",
        f"已解析条款：{quality.get('parsed', 0)}",
        f"Table A 使用编号：{quality.get('used_ids', 0)}",
        f"无原文编号：{quality.get('missing_used', 0)}",
    ])


__all__ = ["lookup", "for_row", "classify_text", "evaluate_special_provisions", "summary_text"]
