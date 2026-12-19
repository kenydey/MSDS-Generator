# -*- coding: utf-8 -*-
"""运输规则覆盖与缺口报告。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
REPORT_PATH = DB / "transport_gap_report.json"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _un_set(rows: List[Dict[str, Any]]) -> Set[str]:
    out: Set[str] = set()
    for r in rows or []:
        if isinstance(r, dict):
            un = str(r.get("un") or r.get("UN") or "").strip()
            if un:
                out.add(un)
    return out


def _mode_rows(mode: str) -> List[Dict[str, Any]]:
    path = DB / "transport_modes" / f"{mode}.json"
    data = _load_json(path)
    rows = data.get("rows") or []
    return rows if isinstance(rows, list) else []


def build_report(write: bool = True) -> Dict[str, Any]:
    gb_rows = _load_json(DB / "gb12268_2025.json").get("rows") or []
    gb = _un_set(gb_rows)
    jt_rows = _load_json(DB / "jtt617_3_2018.json").get("rows") or []
    jt = _un_set(jt_rows)
    un_rows = _load_json(DB / "un_tdg_2013_zh.json").get("rows") or []
    un = _un_set(un_rows)
    un_dgl_rows = _load_json(DB / "un_dgl_source.json").get("rows") or []
    adr_rows = _load_json(DB / "adr_table_a_2025.json").get("rows") or []

    def coverage(name: str, rows: List[Dict[str, Any]], status: str) -> Dict[str, Any]:
        us = _un_set(rows)
        missing = sorted(gb - us)
        extra = sorted(us - gb)
        return {
            "name": name, "status": status, "rows": len(rows), "unique_un": len(us),
            "missing_vs_gb": len(missing), "extra_vs_gb": len(extra),
            "missing_sample": missing[:30], "extra_sample": extra[:30],
        }

    modes: Dict[str, Any] = {}
    for mode in ("road", "rail", "sea", "air", "adr"):
        path = DB / "transport_modes" / f"{mode}.json"
        data = _load_json(path)
        rows = data.get("rows") or []
        modes[mode] = {
            "file_exists": path.exists(),
            "status": str(data.get("status") or ("missing" if not path.exists() else "unknown")),
            "authority": str(data.get("authority") or ""),
            "version": str(data.get("version") or ""),
            "rows": len(rows) if isinstance(rows, list) else 0,
            "unique_un": len(_un_set(rows if isinstance(rows, list) else [])),
        }
    report = {
        "schema": "msds-transport-gap-report",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "reference": "GB 12268-2025 (current runtime basis)",
        "gb12268": {"rows": len(gb_rows), "unique_un": len(gb)},
        "jtt617_3": coverage("JT/T 617.3-2018", jt_rows, "complete"),
        "un_tdg_2013": coverage("UN 2013 Part 3", un_rows, "historical-reference"),
        "un_dgl_source": coverage("UN Model Regulations DGL (source PDF)", un_dgl_rows, "partial/source-version"),
        "adr_table_a_2025": coverage("ADR 2025 Table A", adr_rows, "complete/reference"),
        "modes": modes,
        "notes": [
            "JT/T 617.3-2018 表已清洗（class/PG OCR、禁运/不受限状态规范化）；与 GB 12268-2025 的覆盖差异见 jtt617_road_crosswalk.json。",
            "IATA 66 版中文文件是增编（amendment），不是完整 DGR。",
            "IMDG 2024 Amendment 42-24 DGL 已清洗并接入 sea.json（2857 行）。",
            "Class 1/5.2 缺少专项选型时保持 not_determinable。",
        ],
    }
    if write:
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            from src.dataset_registry import build_manifest
            build_manifest()
        except Exception:
            pass
    return report


def summary_text() -> str:
    report = build_report(write=True)
    g = report.get("jtt617_3") or {}
    u = report.get("un_tdg_2013") or {}
    modes = report.get("modes") or {}
    lines = [
        "运输数据覆盖报告",
        f"基准：{report.get('reference')}（{report.get('gb12268', {}).get('unique_un', 0)} UN）",
        f"JT/T 617.3：{g.get('rows', 0)} 行 / {g.get('unique_un', 0)} UN，缺 {g.get('missing_vs_gb', 0)}，多 {g.get('extra_vs_gb', 0)}",
        f"UN 2013：{u.get('rows', 0)} 行 / {u.get('unique_un', 0)} UN，缺 {u.get('missing_vs_gb', 0)}",
        f"UN DGL 原始 PDF：{report.get('un_dgl_source', {}).get('rows', 0)} 行 / {report.get('un_dgl_source', {}).get('unique_un', 0)} UN",
        f"ADR 2025 Table A：{report.get('adr_table_a_2025', {}).get('rows', 0)} 行 / {report.get('adr_table_a_2025', {}).get('unique_un', 0)} UN",
        "运输方式：",
    ]
    for mode in ("road", "rail", "sea", "air", "adr"):
        m = modes.get(mode) or {}
        lines.append(
            f"- {mode}: {m.get('status', 'missing')} / {m.get('rows', 0)} 行 / {m.get('unique_un', 0)} UN"
        )
    lines.append("注意：IATA/IMDG 当前为增编/修正案，不是完整表；空运/海运保持暂定。")
    return "\n".join(lines)


__all__ = ["build_report", "summary_text", "REPORT_PATH"]
