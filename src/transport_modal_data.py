# -*- coding: utf-8 -*-
"""按运输方式加载外部授权规则表（IATA/IMDG/JT/T 617）。

文件位置：chemical_database/transport_modes/<mode>.json
未提供授权文件时返回 missing，不伪造完整规则。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from src.transport_database import normalize_un

BASE_DIR = Path(__file__).resolve().parent.parent
MODE_DIR = BASE_DIR / "chemical_database" / "transport_modes"

MODE_ALIASES = {
    "road": "road", "rail": "rail", "sea": "sea", "air": "air", "adr": "adr",
}
MODE_LABELS = {"road": "道路", "rail": "铁路", "sea": "海运", "air": "空运", "adr": "ADR 2025"}


def _load_file(mode: str, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    mode = MODE_ALIASES.get(str(mode or "").strip().lower(), "")
    if not mode:
        return {}
    root = Path(base_dir) if base_dir is not None else MODE_DIR
    path = root / f"{mode}.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "invalid", "rows": []}
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=8)
def _load_cached(mode: str) -> Dict[str, Any]:
    return _load_file(mode)


def load_mode_table(mode: str, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    mode = MODE_ALIASES.get(str(mode or "").strip().lower(), "")
    if not mode:
        return {"mode": "", "status": "invalid", "rows": []}
    data = _load_file(mode, base_dir) if base_dir is not None else _load_cached(mode)
    if not data:
        return {"mode": mode, "status": "missing", "rows": [], "authority": "", "version": ""}
    rows = data.get("rows") or []
    return {
        "mode": mode,
        "status": str(data.get("status") or ("complete" if rows else "partial")),
        "authority": str(data.get("authority") or ""),
        "version": str(data.get("version") or ""),
        "effective_date": str(data.get("effective_date") or ""),
        "checksum": str(data.get("checksum") or ""),
        "rows": rows if isinstance(rows, list) else [],
        "source_file": f"chemical_database/transport_modes/{mode}.json",
    }


def mode_table_status(mode: str, base_dir: Optional[Path] = None) -> str:
    return str(load_mode_table(mode, base_dir).get("status") or "missing")


def _norm_name(s: Any) -> str:
    return re.sub(r"[\s，,。．.；;、()（）/\\\-]+", "", str(s or "").upper())


def _row_pg(row: Dict[str, Any]) -> str:
    return str(row.get("pg") or row.get("packing_group") or "").strip().upper()


def lookup_mode_record(
    mode: str,
    un_number: Any,
    pg: Optional[str] = None,
    name: str = "",
    state: str = "",
    base_dir: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    table = load_mode_table(mode, base_dir)
    rows = table.get("rows") or []
    if not rows:
        return None
    want_un = normalize_un(un_number)
    candidates = [
        r for r in rows if isinstance(r, dict) and normalize_un(r.get("un") or r.get("un_number")) == want_un
    ]
    if not candidates:
        return None
    pg_norm = str(pg or "").strip().upper()
    if pg_norm:
        narrowed = [r for r in candidates if _row_pg(r) == pg_norm]
        if narrowed:
            candidates = narrowed
    if len(candidates) == 1:
        return dict(candidates[0])
    # 名称/物态打分；无法唯一确定时返回首条，由调用方结合 status 标暂定。
    name_norm = _norm_name(name)
    state_l = str(state or "").strip().lower()
    best_score = -1
    best_row: Optional[Dict[str, Any]] = None
    for r in candidates:
        psn = _norm_name(r.get("psn") or r.get("proper_shipping_name") or "")
        cn = _norm_name(r.get("name_cn") or "")
        en = _norm_name(r.get("name_en") or "")
        score = 0
        if name_norm and any(n and (name_norm == n or name_norm in n or n in name_norm) for n in (psn, cn, en)):
            score += 50
        if state_l:
            text = f"{psn} {_norm_name(r.get('name_cn') or '')}"
            if state_l in ("liquid", "液体") and any(k in text for k in ("熔融", "MOLTEN", "液体", "LIQUID")):
                score += 10
            if state_l in ("solid", "固体") and "熔融" not in text and "MOLTEN" not in text:
                score += 10
        if score > best_score:
            best_score, best_row = score, r
    return dict(best_row) if best_row is not None else None


def describe_mode_record(record: Dict[str, Any]) -> str:
    if not isinstance(record, dict):
        return ""
    bits: List[str] = []
    for key, label in (
        ("packing_instruction", "包装说明"),
        ("special_provisions", "特殊规定"),
        ("ibc_instruction", "IBC包装说明"),
        ("ibc_special", "IBC特殊规定"),
        ("tank_instruction", "罐体说明"),
        ("tank_special", "罐体特殊规定"),
        ("stowage_handling", "积载与操作"),
        ("segregation", "隔离"),
        ("properties_obs", "性质与观察"),
        ("limited_quantity", "有限数量"),
        ("excepted_quantity", "例外数量"),
        ("ems", "EmS"),
        ("mfag", "MFAG"),
        ("transport_category", "运输类别"),
        ("transport_special_package", "运输特殊规定(包件)"),
        ("transport_special_bulk", "运输特殊规定(散装)"),
        ("loading", "装卸"),
        ("handling", "操作"),
        ("hazard_id", "危险性识别号"),
        ("labels", "标签"),
        ("tank_inst", "罐体说明"),
        ("adr_tank", "ADR罐体代码"),
        ("adr_tank_special", "ADR罐体特殊规定"),
        ("tank_vehicle", "罐式车辆"),
        ("transport_packages", "运输特殊规定(包件)"),
        ("transport_bulk", "运输特殊规定(散装)"),
        ("operation", "操作"),
    ):
        value = record.get(key)
        if value not in (None, ""):
            bits.append(f"{label}: {value}")
    if record.get("source_page"):
        bits.append(f"页码: {record.get('source_page')}")
    return "；".join(bits)


__all__ = [
    "load_mode_table", "mode_table_status", "lookup_mode_record",
    "describe_mode_record", "MODE_LABELS",
]
