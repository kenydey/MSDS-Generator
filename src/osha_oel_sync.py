# -*- coding: utf-8 -*-
"""抓取并解析 OSHA Annotated PEL Tables Z-1/Z-2/Z-3。

功能：
- 从 OSHA 官网抓取三张结构化 HTML 表；
- 解析 OSHA PEL、Cal/OSHA PEL、NIOSH REL、ACGIH 索引链接及 CAS；
- 写入 SQLite（默认 chemical_database/oel_osha_annotated.sqlite3）；
- 可选 --postgres-url 写入 PostgreSQL；
- 不依赖页面固定排版：按表名映射列，跳过表头，保留原始行 JSON。
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE = ROOT / "chemical_database" / "oel_osha_annotated.sqlite3"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

PAGES = {
    "Z-1": "https://www.osha.gov/annotated-pels/table-z-1",
    "Z-2": "https://www.osha.gov/annotated-pels/table-z-2",
    "Z-3": "https://www.osha.gov/annotated-pels/table-z-3",
}

# 列顺序来自 OSHA Annotated PEL Tables 当前页面；脚本同时检查列数。
COLUMNS = {
    "Z-1": ["substance", "cas", "osha_ppm", "osha_mg_m3", "cal_osha", "niosh_rel", "acgih_ref"],
    "Z-2": ["substance", "osha_twa", "osha_ceiling", "osha_peak", "osha_peak_duration",
            "cal_osha", "niosh_rel", "acgih_ref"],
    "Z-3": ["substance", "osha_mppcf", "osha_mg_m3", "cal_osha", "niosh_rel", "acgih_ref"],
}


@dataclass
class OshaTable:
    name: str
    url: str
    raw_rows: List[Dict[str, str]] = field(default_factory=list)
    limits: List[Dict[str, str]] = field(default_factory=list)
    fetched_at: str = ""


def clean_cell(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    s = str(value).replace("\xa0", " ").replace("\u200b", " ")
    s = s.replace("\r", " ").replace("\n", " ")
    return " ".join(s.split()).strip()


def _is_header_row(values: Sequence[str]) -> bool:
    joined = " ".join(values).lower()
    if not any(v.strip() for v in values):
        return True
    return (
        "substance" in joined
        or "regulatory limits" in joined
        or "recommended limits" in joined
        or "osha pel" in joined
        or "cal/osha pel" in joined
        or "niosh rel" in joined
        or "acceptable ceiling" in joined
        or "maximum peak" in joined
        or "complimentary access" in joined
    )


def parse_html(html: str, table_name: str, source_url: str) -> OshaTable:
    soup = BeautifulSoup(html, "html.parser")
    cols = COLUMNS[table_name]
    out = OshaTable(name=table_name, url=source_url)
    table_index = 0
    for table in soup.find_all("table"):
        try:
            dfs = pd.read_html(StringIO(str(table)))
        except Exception:
            continue
        for df in dfs:
            if df.shape[1] < len(cols):
                continue
            table_index += 1
            for ridx, row in df.iterrows():
                vals = [clean_cell(row.iloc[i]) for i in range(len(cols))]
                if _is_header_row(vals):
                    continue
                if not vals[0]:
                    continue
                rec = {cols[i]: vals[i] for i in range(len(cols))}
                rec["_row"] = str(ridx)
                rec["_table"] = table_name
                rec["_source_url"] = source_url
                out.raw_rows.append(rec)
            break  # 一个 HTML table 只取主表
    out.limits = _limits_from_rows(out.raw_rows, table_name)
    return out


def _add_limit(rows: List[Dict[str, str]], raw: Dict[str, str], source: str,
               limit_type: str, limit_text: str) -> None:
    text = clean_cell(limit_text)
    if not text or text in ("—", "-", "N/A"):
        return
    rows.append({
        "table_name": raw.get("_table", ""),
        "row_index": raw.get("_row", ""),
        "substance": raw.get("substance", ""),
        "cas": raw.get("cas", ""),
        "source": source,
        "limit_type": limit_type,
        "limit_text": text,
        "source_url": raw.get("_source_url", ""),
    })


def _limits_from_rows(raw_rows: List[Dict[str, str]], table_name: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for raw in raw_rows:
        if table_name == "Z-1":
            ppm = raw.get("osha_ppm", "")
            mg = raw.get("osha_mg_m3", "")
            combined = "; ".join(x for x in (f"{ppm} ppm" if ppm else "", f"{mg} mg/m3" if mg else "") if x)
            _add_limit(out, raw, "OSHA PEL", "TWA", combined)
            _add_limit(out, raw, "Cal/OSHA PEL", "TWA", raw.get("cal_osha", ""))
            _add_limit(out, raw, "NIOSH REL", "REL", raw.get("niosh_rel", ""))
        elif table_name == "Z-2":
            _add_limit(out, raw, "OSHA PEL", "TWA", raw.get("osha_twa", ""))
            _add_limit(out, raw, "OSHA PEL", "Ceiling", raw.get("osha_ceiling", ""))
            _add_limit(out, raw, "OSHA PEL", "Peak", raw.get("osha_peak", ""))
            duration = raw.get("osha_peak_duration", "")
            if duration:
                out.append({
                    "table_name": raw.get("_table", ""), "row_index": raw.get("_row", ""),
                    "substance": raw.get("substance", ""), "cas": raw.get("cas", ""),
                    "source": "OSHA PEL", "limit_type": "Maximum duration",
                    "limit_text": duration, "source_url": raw.get("_source_url", ""),
                })
            _add_limit(out, raw, "Cal/OSHA PEL", "TWA/STEL/Ceiling", raw.get("cal_osha", ""))
            _add_limit(out, raw, "NIOSH REL", "TWA/STEL/Ceiling", raw.get("niosh_rel", ""))
        elif table_name == "Z-3":
            _add_limit(out, raw, "OSHA PEL", "mppcf", raw.get("osha_mppcf", ""))
            _add_limit(out, raw, "OSHA PEL", "mg/m3", raw.get("osha_mg_m3", ""))
            _add_limit(out, raw, "Cal/OSHA PEL", "TWA", raw.get("cal_osha", ""))
            _add_limit(out, raw, "NIOSH REL", "TWA", raw.get("niosh_rel", ""))
    return out


def fetch_page(url: str, timeout: int = 90, retries: int = 3) -> str:
    last = None
    for attempt in range(retries):
        try:
            resp = requests.get(
                url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"},
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.text
        except Exception as exc:
            last = exc
            if attempt + 1 < retries:
                time.sleep(2 + attempt * 2)
    raise RuntimeError(f"抓取失败 {url}: {last}")


def fetch_all(timeout: int = 90) -> List[OshaTable]:
    fetched_at = datetime.now().isoformat(timespec="seconds")
    tables: List[OshaTable] = []
    for name, url in PAGES.items():
        html = fetch_page(url, timeout=timeout)
        table = parse_html(html, name, url)
        table.fetched_at = fetched_at
        tables.append(table)
        time.sleep(1)
    return tables


def _sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS osha_raw (
            table_name TEXT NOT NULL,
            row_index TEXT NOT NULL,
            substance TEXT,
            cas TEXT,
            values_json TEXT,
            source_url TEXT,
            fetched_at TEXT,
            PRIMARY KEY (table_name, row_index)
        );
        CREATE TABLE IF NOT EXISTS oel_limits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL,
            row_index TEXT,
            substance TEXT,
            cas TEXT,
            source TEXT,
            limit_type TEXT,
            limit_text TEXT,
            source_url TEXT,
            fetched_at TEXT
        );
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """
    )


def write_sqlite(tables: List[OshaTable], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        _sqlite_schema(conn)
        conn.execute("DELETE FROM osha_raw")
        conn.execute("DELETE FROM oel_limits")
        raw_count = limit_count = 0
        for table in tables:
            fetched_at = getattr(table, "fetched_at", "")
            for r in table.raw_rows:
                conn.execute(
                    "INSERT OR REPLACE INTO osha_raw VALUES (?,?,?,?,?,?,?)",
                    (table.name, r.get("_row", ""), r.get("substance", ""), r.get("cas", ""),
                     json.dumps(r, ensure_ascii=False), table.url, fetched_at),
                )
                raw_count += 1
            for r in table.limits:
                conn.execute(
                    "INSERT INTO oel_limits (table_name,row_index,substance,cas,source,limit_type,limit_text,source_url,fetched_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (r["table_name"], r.get("row_index", ""), r.get("substance", ""), r.get("cas", ""),
                     r.get("source", ""), r.get("limit_type", ""), r.get("limit_text", ""),
                     r.get("source_url", ""), fetched_at),
                )
                limit_count += 1
        for key, value in (("source", "OSHA Annotated PEL Tables Z-1/Z-2/Z-3"),
                           ("fetched_at", datetime.now().isoformat(timespec="seconds"))):
            conn.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
        conn.commit()
        return raw_count, limit_count
    finally:
        conn.close()


def write_postgres(tables: List[OshaTable], url: str) -> int:
    """可选 PostgreSQL 写入；使用 SQLAlchemy + psycopg2。"""
    try:
        from sqlalchemy import create_engine, text
    except ImportError as exc:
        raise RuntimeError("PostgreSQL 需要 SQLAlchemy：pip install sqlalchemy psycopg2-binary") from exc
    engine = create_engine(url, future=True)
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS osha_raw (
                table_name TEXT NOT NULL, row_index TEXT NOT NULL, substance TEXT, cas TEXT,
                values_json TEXT, source_url TEXT, fetched_at TEXT,
                PRIMARY KEY (table_name, row_index)
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS oel_limits (
                id SERIAL PRIMARY KEY, table_name TEXT, row_index TEXT, substance TEXT, cas TEXT,
                source TEXT, limit_type TEXT, limit_text TEXT, source_url TEXT, fetched_at TEXT
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)
        """))
        conn.execute(text("DELETE FROM osha_raw"))
        conn.execute(text("DELETE FROM oel_limits"))
        count = 0
        for table in tables:
            fetched_at = getattr(table, "fetched_at", "")
            for r in table.raw_rows:
                conn.execute(text("""
                    INSERT INTO osha_raw VALUES (:table_name,:row_index,:substance,:cas,:values_json,:source_url,:fetched_at)
                """), {
                    "table_name": table.name, "row_index": r.get("_row", ""),
                    "substance": r.get("substance", ""), "cas": r.get("cas", ""),
                    "values_json": json.dumps(r, ensure_ascii=False),
                    "source_url": table.url, "fetched_at": fetched_at,
                })
                count += 1
            for r in table.limits:
                conn.execute(text("""
                    INSERT INTO oel_limits (table_name,row_index,substance,cas,source,limit_type,limit_text,source_url,fetched_at)
                    VALUES (:table_name,:row_index,:substance,:cas,:source,:limit_type,:limit_text,:source_url,:fetched_at)
                """), {**r, "fetched_at": fetched_at})
        conn.execute(text("INSERT INTO meta VALUES ('source','OSHA Annotated PEL Tables Z-1/Z-2/Z-3') ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value"))
        conn.execute(text("INSERT INTO meta VALUES ('fetched_at',:v) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value"), {"v": datetime.now().isoformat(timespec="seconds")})
    return count


def sync(sqlite_path: Optional[Path] = None, postgres_url: Optional[str] = None,
         timeout: int = 90, write_sqlite_flag: bool = True) -> Dict[str, Any]:
    tables = fetch_all(timeout=timeout)
    summary = {"tables": {}, "fetched_at": datetime.now().isoformat(timespec="seconds")}
    for table in tables:
        summary["tables"][table.name] = {"raw": len(table.raw_rows), "limits": len(table.limits), "url": table.url}
    if write_sqlite_flag:
        raw_count, limit_count = write_sqlite(tables, sqlite_path or DEFAULT_SQLITE)
        summary["sqlite"] = {"path": str(sqlite_path or DEFAULT_SQLITE), "raw": raw_count, "limits": limit_count}
    if postgres_url:
        summary["postgres"] = {"url": postgres_url, "raw": write_postgres(tables, postgres_url)}
    try:
        from src.dataset_registry import build_manifest
        manifest = build_manifest()
        summary["manifest"] = {"generated_at": manifest.get("generated_at"), "datasets": len(manifest.get("datasets") or {})}
    except Exception as exc:
        summary["manifest_error"] = str(exc)
    try:
        from src.audit_log import append_audit
        append_audit(
            "data_sync", "osha_oel", "OSHA Annotated PEL Tables", "系统",
            extra={"fetched_at": summary.get("fetched_at"), "tables": summary.get("tables")},
        )
    except Exception:
        pass
    return summary


__all__ = [
    "OshaTable", "clean_cell", "parse_html", "fetch_page", "fetch_all",
    "write_sqlite", "write_postgres", "sync", "DEFAULT_SQLITE",
]
