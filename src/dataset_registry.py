# -*- coding: utf-8 -*-
"""本地数据集版本清单（checksum / 行数 / 抓取时间 / 来源）。

用于：
- 数据质量检查；
- 备份前确认数据版本；
- 更新 OSHA 数据后刷新清单；
- 后续自动更新和审计。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
MANIFEST_PATH = DB / "dataset_manifest.json"

# name -> (relative path, kind)
DATASETS: Dict[str, tuple] = {
    "oel_osha_sqlite": ("chemical_database/oel_osha_annotated.sqlite3", "sqlite"),
    "oel_crosswalk": ("chemical_database/oel_crosswalk_2026.json", "json"),
    "oel_supplied": ("chemical_database/oel_supplied_2026.json", "json"),
    "acgih_2024": ("chemical_database/acgih_2024.json", "json"),
    "dnel_dguv_2026": ("chemical_database/dnel_dguv_2026.json", "json"),
    "dnel_echa_2026": ("chemical_database/dnel_echa_2026.json", "json"),
    "pnec_norman_2026": ("chemical_database/pnec_norman_2026.json", "json"),
    "jtt617_3_2018": ("chemical_database/jtt617_3_2018.json", "json"),
    "jtt617_sections_2018": ("chemical_database/jtt617_sections_2018.json", "json"),
    "jtt617_road_crosswalk": ("chemical_database/jtt617_road_crosswalk.json", "json"),
    "jtt617_rules_2018": ("chemical_database/jtt617_rules_2018.json", "json"),
    "un_tdg_2013_zh": ("chemical_database/un_tdg_2013_zh.json", "json"),
    "un_dgl_source": ("chemical_database/un_dgl_source.json", "json"),
    "adr_table_a_2025": ("chemical_database/adr_table_a_2025.json", "json"),
    "adr_table_a_2025_trilingual": ("chemical_database/adr_table_a_2025_trilingual.json", "json"),
    "adr_2025_part2": ("chemical_database/adr_2025_part2.json", "json"),
    "adr_2025_class_criteria": ("chemical_database/adr_2025_class_criteria.json", "json"),
    "adr_2025_transport_rules": ("chemical_database/adr_2025_transport_rules.json", "json"),
    "adr_2025_infectious_pathogens": ("chemical_database/adr_2025_infectious_pathogens.json", "json"),
    "adr_2025_organic_peroxides": ("chemical_database/adr_2025_organic_peroxides.json", "json"),
    "adr_2025_class1_codes": ("chemical_database/adr_2025_class1_codes.json", "json"),
    "adr_2025_radioactive": ("chemical_database/adr_2025_radioactive.json", "json"),
    "adr_2025_radionuclides": ("chemical_database/adr_2025_radionuclides.json", "json"),
    "adr_2025_aquatic_m_factors": ("chemical_database/adr_2025_aquatic_m_factors.json", "json"),
    "adr_2025_class1_test_series": ("chemical_database/adr_2025_class1_test_series.json", "json"),
    "adr_2025_class9_entries": ("chemical_database/adr_2025_class9_entries.json", "json"),
    "un_manual_class1": ("chemical_database/un_manual_class1.json", "json"),
    "adr_2025_class8_flow": ("chemical_database/adr_2025_class8_flow.json", "json"),
    "adr_2025_class7_package": ("chemical_database/adr_2025_class7_package.json", "json"),
    "adr_2025_class9_table_a": ("chemical_database/adr_2025_class9_table_a.json", "json"),
    "adr_2025_class9_index": ("chemical_database/adr_2025_class9_index.json", "json"),
    "adr_2025_special_provisions": ("chemical_database/adr_2025_special_provisions.json", "json"),
    "transport_modes": ("chemical_database/transport_modes", "dir"),
    "imdg_dgl_2024": ("chemical_database/imdg_dgl_2024.json", "json"),
    # transport_gap_report 是带时间戳的生成型报告，不入清单（否则每次重生成都误报变化）
    "gb12268_2025": ("chemical_database/gb12268_2025.json", "json"),
    "gb6944_2025": ("chemical_database/gb6944_2025.json", "json"),
    "oel_gbz2_2019": ("chemical_database/oel_gbz2_2019.json", "json"),
    "oel_eh40": ("chemical_database/oel_eh40.json", "json"),
}


_TEXT_SUFFIXES = {".json", ".csv", ".tsv", ".txt", ".md"}


def _sha256(path: Path) -> str:
    """文件 sha256。文本文件先把 CRLF/CR 归一化为 LF 再算，
    避免 Windows 工作区与仓库/CI 的换行差异导致清单校验误报。"""
    data = path.read_bytes()
    if path.suffix.lower() in _TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()


def _json_info(path: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            rows = data.get("rows") or data.get("records") or data.get("items")
            info["rows"] = len(rows) if isinstance(rows, list) else 0
            for key in ("source", "version", "license", "fetched_at"):
                if data.get(key):
                    info[key] = str(data.get(key))
    except Exception:
        pass
    return info


def _sqlite_info(path: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {"rows": 0, "limits": 0}
    try:
        conn = sqlite3.connect(str(path))
        try:
            info["rows"] = conn.execute("SELECT COUNT(*) FROM osha_raw").fetchone()[0]
        except Exception:
            pass
        try:
            info["limits"] = conn.execute("SELECT COUNT(*) FROM oel_limits").fetchone()[0]
        except Exception:
            pass
        try:
            meta = dict(conn.execute("SELECT key,value FROM meta").fetchall())
            for key in ("source", "fetched_at"):
                if meta.get(key):
                    info[key] = str(meta[key])
        except Exception:
            pass
        conn.close()
    except Exception:
        pass
    return info


def dataset_entry(name: str) -> Optional[Dict[str, Any]]:
    spec = DATASETS.get(name)
    if not spec:
        return None
    rel, kind = spec
    path = ROOT / rel
    if not path.exists():
        return {"name": name, "path": rel, "kind": kind, "exists": False}
    entry: Dict[str, Any] = {
        "name": name, "path": rel, "kind": kind, "exists": True,
        "size": path.stat().st_size if path.is_file() else sum(p.stat().st_size for p in path.rglob("*") if p.is_file()),
        "sha256": _sha256(path) if path.is_file() else _dir_hash(path),
    }
    if kind == "json":
        entry.update(_json_info(path))
    elif kind == "sqlite":
        entry.update(_sqlite_info(path))
    elif kind == "dir":
        files = [p for p in path.rglob("*") if p.is_file()]
        entry["files"] = [str(p.relative_to(ROOT)) for p in files]
        entry["rows"] = 0
    return entry


def _dir_hash(path: Path) -> str:
    h = hashlib.sha256()
    for file in sorted(p for p in path.rglob("*") if p.is_file()):
        h.update(str(file.relative_to(path)).encode("utf-8"))
        h.update(_sha256(file).encode("ascii"))
    return h.hexdigest()


def build_manifest() -> Dict[str, Any]:
    datasets: Dict[str, Any] = {}
    for name in DATASETS:
        entry = dataset_entry(name)
        if entry is not None:
            datasets[name] = entry
    manifest = {
        "schema": "msds-dataset-manifest",
        "version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "datasets": datasets,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return {}
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def verify_manifest() -> Dict[str, Any]:
    manifest = load_manifest()
    issues: List[str] = []
    changed: List[str] = []
    missing: List[str] = []
    if not manifest:
        return {"ok": False, "issues": ["缺少 dataset_manifest.json"], "changed": [], "missing": []}
    datasets = manifest.get("datasets") or {}
    # 必须以 DATASETS 规范全集为准：清单被截断/删除条目不能算通过。
    for name, spec in DATASETS.items():
        old = datasets.get(name)
        if not isinstance(old, dict):
            missing.append(name)
            issues.append(f"清单缺少数据集条目：{name}")
            continue
        rel, kind = spec
        if str(old.get("path") or "") != rel or str(old.get("kind") or "") != kind:
            issues.append(f"清单条目路径/类型与规范不符：{name}")
            changed.append(name)
            continue
        path = ROOT / rel
        if not path.exists():
            missing.append(name)
            continue
        current = _sha256(path) if path.is_file() else _dir_hash(path)
        if current != old.get("sha256"):
            changed.append(name)
    for name in datasets:
        if name not in DATASETS:
            issues.append(f"清单包含未知数据集：{name}")
            changed.append(name)
    if missing:
        issues.append("缺少数据文件或条目：" + "、".join(missing))
    if changed:
        issues.append("数据文件/清单已变化，需刷新清单：" + "、".join(changed))
    return {"ok": not issues, "issues": issues, "changed": changed, "missing": missing,
            "count": len(datasets), "generated_at": manifest.get("generated_at", "")}


def freshness_report(max_age_days: int = 180) -> Dict[str, Any]:
    manifest = load_manifest()
    now = datetime.now()
    stale: List[Dict[str, Any]] = []
    for name, entry in (manifest.get("datasets") or {}).items():
        if not isinstance(entry, dict) or not entry.get("path"):
            continue
        path = ROOT / entry["path"]
        if not path.exists():
            continue
        stamp = str(entry.get("fetched_at") or "").strip()
        when = None
        if stamp:
            try:
                when = datetime.fromisoformat(stamp)
            except ValueError:
                when = None
        if when is None:
            when = datetime.fromtimestamp(path.stat().st_mtime)
        age = now - when
        if age > timedelta(days=max_age_days):
            stale.append({"name": name, "age_days": age.days, "when": when.isoformat(timespec="seconds")})
    return {"max_age_days": max_age_days, "stale": stale, "ok": not stale}


def summary_text() -> str:
    manifest = load_manifest()
    result = verify_manifest()
    lines = ["本地数据版本清单：" + ("通过" if result["ok"] else "需要检查")]
    if manifest:
        lines.append(f"生成时间：{manifest.get('generated_at', '')}，共 {len(manifest.get('datasets') or {})} 个数据集")
        for name, entry in (manifest.get("datasets") or {}).items():
            if not isinstance(entry, dict):
                continue
            if entry.get("kind") == "sqlite":
                detail = f"rows={entry.get('rows', 0)}, limits={entry.get('limits', 0)}"
            elif entry.get("kind") == "dir":
                detail = f"files={len(entry.get('files') or [])}"
            else:
                detail = f"rows={entry.get('rows', 0)}"
            lines.append(f"- {name}: {detail}")
    for issue in result.get("issues") or []:
        lines.append(f"问题：{issue}")
    fresh = freshness_report()
    if fresh.get("stale"):
        lines.append("数据新鲜度提示（超过 180 天）：")
        for item in fresh["stale"]:
            lines.append(f"- {item['name']}：{item['age_days']} 天")
    else:
        lines.append("数据新鲜度：通过（180 天内）")
    return "\n".join(lines)


__all__ = [
    "DATASETS", "build_manifest", "load_manifest", "verify_manifest",
    "summary_text", "MANIFEST_PATH",
]
