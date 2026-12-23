# -*- coding: utf-8 -*-
"""JSON 文档桥 -> 规范化服务器版本/审核/审计/文件模型迁移与校验。

服务端 CLI：python -m web.normalized --all
切换开关：MSDS_STORAGE_MODE=dual 表示保留 JSON 文档桥并写入规范化表；
未启用时依旧使用原文档模式。迁移可重复执行，按自然键 upsert，不重复插入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from web import db


VERSION_TABLES = {
    "formula_config.json": ("formula_versions", "formulas", "配方"),
    "msds_config.json": ("msds_versions", "msds_list", "MSDS"),
    "tds_config.json": ("tds_versions", "tds_list", "TDS"),
    "label_config.json": ("label_versions", "label_list", "标签"),
}


def storage_mode() -> str:
    return os.environ.get("MSDS_STORAGE_MODE", "documents").strip().lower()


def dual_write_enabled() -> bool:
    return storage_mode() in ("dual", "normalized")


def on_document_changed(owner_id: int, name: str) -> None:
    """文档保存后的双写钩子：只在 dual/normalized 模式启用。"""
    if not dual_write_enabled():
        return
    if name in VERSION_TABLES or name in ("audit_log.json", "user_templates.json"):
        migrate_user(int(owner_id))


def register_file_asset(owner_id: int, name: str, path: Path, category: str = "file") -> None:
    """登记单个用户文件资产（浏览器上传/API 上传都调用）。"""
    try:
        path = Path(path)
        if not path.is_file() or path.is_symlink():
            return
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO file_assets(owner_id,name,category,path,size,sha256,created_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner_id,name,category) DO UPDATE SET "
                "path=excluded.path, size=excluded.size, sha256=excluded.sha256",
                (int(owner_id), name, category, str(path), path.stat().st_size, digest,
                 datetime.now().isoformat(timespec="seconds")),
            )
            conn.commit()
    except Exception:
        pass


def remove_file_asset(owner_id: int, name: str, category: str = "file") -> None:
    try:
        with db.connect() as conn:
            conn.execute(
                "DELETE FROM file_assets WHERE owner_id=? AND name=? AND category=?",
                (int(owner_id), name, category),
            )
            conn.commit()
    except Exception:
        pass


def register_session_file_asset(owner_id: int, name: str, path: str, data: bytes) -> None:
    """登记位于桌面会话容器内的文件（网关无法直接 stat 容器路径）。"""
    try:
        digest = hashlib.sha256(data).hexdigest()
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO file_assets(owner_id,name,category,path,size,sha256,created_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner_id,name,category) DO UPDATE SET "
                "path=excluded.path, size=excluded.size, sha256=excluded.sha256",
                (int(owner_id), name, "session", str(path), len(data), digest,
                 datetime.now().isoformat(timespec="seconds")),
            )
            conn.commit()
    except Exception:
        pass


def sync_session_file_assets(owner_id: int, files: List[Dict[str, Any]]) -> None:
    """按会话实际文件列表实时校准 session 类资产（发现 exports、清理已删除文件）。"""
    try:
        now = datetime.now().isoformat(timespec="seconds")
        names = {str(f["name"]) for f in files if f.get("name")}
        with db.connect() as conn:
            existing = {
                r["name"]: r for r in conn.execute(
                    "SELECT name,sha256 FROM file_assets WHERE owner_id=? AND category='session'",
                    (int(owner_id),),
                ).fetchall()
            }
            for name in set(existing) - names:
                conn.execute(
                    "DELETE FROM file_assets WHERE owner_id=? AND name=? AND category='session'",
                    (int(owner_id), name),
                )
            for f in files:
                name = str(f.get("name") or "")
                if not name:
                    continue
                conn.execute(
                    "INSERT INTO file_assets(owner_id,name,category,path,size,sha256,created_at) "
                    "VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner_id,name,category) DO UPDATE SET "
                    "path=excluded.path, size=excluded.size",
                    (int(owner_id), name, "session", str(f.get("source") or ""),
                     int(f.get("size") or 0), str(existing[name]["sha256"]) if name in existing else "", now),
                )
            conn.commit()
    except Exception:
        pass


def _doc(owner_id: int, name: str, default: Any) -> Any:
    row = db.get_document(owner_id, name)
    if row is None:
        return default
    try:
        return json.loads(row["content_json"])
    except Exception:
        return default


def _natural_key(rec: Dict[str, Any], fallback: str) -> str:
    company = rec.get("公司名称") or rec.get("company") or ""
    product = rec.get("产品名称") or rec.get("name") or rec.get("产品ID") or ""
    version = rec.get("版本号") or rec.get("version") or rec.get("修订日期") or ""
    pid = rec.get("产品ID") or rec.get("id") or ""
    key = "|".join(str(x) for x in (company, product, pid, version)).strip("|")
    return key or fallback


def migrate_user(owner_id: int) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    now = datetime.now().isoformat(timespec="seconds")
    with db.connect() as conn:
        for doc_name, (table, list_key, label) in VERSION_TABLES.items():
            data = _doc(owner_id, doc_name, {list_key: []})
            rows = data.get(list_key, []) if isinstance(data, dict) else []
            if not isinstance(rows, list):
                rows = []
            count = 0
            for idx, rec in enumerate(rows):
                if not isinstance(rec, dict):
                    continue
                key = _natural_key(rec, f"{doc_name}:{idx}")
                conn.execute(
                    f"INSERT INTO {table}(owner_id,natural_key,data_json,source_revision,updated_at) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(owner_id,natural_key) DO UPDATE SET "
                    "data_json=excluded.data_json, updated_at=excluded.updated_at",
                    (owner_id, key, json.dumps(rec, ensure_ascii=False, default=str), 1, now),
                )
                count += 1
                # MSDS 记录中携带的审核签核信息抽为审核记录
                reviewer = rec.get("审核人") or rec.get("reviewed_by") or ""
                if reviewer or rec.get("reviewed_at"):
                    conn.execute(
                        "INSERT INTO review_records(owner_id,target_type,target_key,actor,action,data_json,created_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (owner_id, label, key, str(reviewer), "import", json.dumps({
                            "reviewed_at": rec.get("reviewed_at", ""),
                            "reviewed_fingerprint": rec.get("reviewed_fingerprint", ""),
                        }, ensure_ascii=False), now),
                    )
            counts[table] = count
        audit = _doc(owner_id, "audit_log.json", [])
        audit_count = 0
        for idx, rec in enumerate(audit if isinstance(audit, list) else []):
            if not isinstance(rec, dict):
                continue
            event_hash = hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
            conn.execute(
                "INSERT OR IGNORE INTO audit_events(owner_id,event_key,event_type,doc_type,doc_id,actor,changes_json,extra_json,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (owner_id, event_hash, str(rec.get("event_type", "")), str(rec.get("doc_type", "")),
                 str(rec.get("doc_id", "")), str(rec.get("user", "")),
                 json.dumps(rec.get("changes", []), ensure_ascii=False, default=str),
                 json.dumps(rec.get("extra", {}), ensure_ascii=False, default=str),
                 str(rec.get("time", now))),
            )
            audit_count += 1
        counts["audit_events"] = audit_count
        # 文件资产登记（网关用户文件目录）
        files_dir = db.data_dir() / "users" / str(owner_id) / "files"
        file_count = 0
        if files_dir.is_dir():
            for p in files_dir.iterdir():
                if not p.is_file() or p.is_symlink():
                    continue
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                conn.execute(
                    "INSERT INTO file_assets(owner_id,name,category,path,size,sha256,created_at) "
                    "VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner_id,name,category) DO UPDATE SET "
                    "size=excluded.size, sha256=excluded.sha256",
                    (owner_id, p.name, "file", str(p), p.stat().st_size, digest, now),
                )
                file_count += 1
        counts["file_assets"] = file_count
        # 用户模板/Logo/主题等数据（来自 user_templates 或 company_config 中模板引用）
        templates = _doc(owner_id, "user_templates.json", [])
        tcount = 0
        for idx, tpl in enumerate(templates if isinstance(templates, list) else []):
            if not isinstance(tpl, dict):
                continue
            name = str(tpl.get("name") or tpl.get("名称") or f"template-{idx + 1}")
            conn.execute(
                "INSERT INTO user_templates(owner_id,name,template_type,content_json,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(owner_id,name) DO UPDATE SET content_json=excluded.content_json, updated_at=excluded.updated_at",
                (owner_id, name, str(tpl.get("type") or tpl.get("类型") or "custom"),
                 json.dumps(tpl, ensure_ascii=False, default=str), now),
            )
            tcount += 1
        counts["user_templates"] = tcount
        conn.commit()
    return counts, normalized_counts(owner_id)


def normalized_counts(owner_id: int) -> Dict[str, int]:
    out = {}
    with db.connect() as conn:
        for table in ("formula_versions", "msds_versions", "tds_versions", "label_versions",
                      "review_records", "audit_events", "file_assets", "user_templates"):
            out[table] = int(conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE owner_id=?", (int(owner_id),),
            ).fetchone()[0])
    return out


def validate_migration(owner_id: int) -> Dict[str, Any]:
    docs = {}
    for doc_name, (_table, list_key, _label) in VERSION_TABLES.items():
        data = _doc(owner_id, doc_name, {list_key: []})
        docs[list_key] = len(data.get(list_key, []) if isinstance(data, dict) and isinstance(data.get(list_key), list) else [])
    counts = normalized_counts(owner_id)
    checks = {
        "formulas": {"document_rows": docs["formulas"], "normalized_rows": counts["formula_versions"], "ok": docs["formulas"] == counts["formula_versions"]},
        "msds": {"document_rows": docs["msds_list"], "normalized_rows": counts["msds_versions"], "ok": docs["msds_list"] == counts["msds_versions"]},
        "tds": {"document_rows": docs["tds_list"], "normalized_rows": counts["tds_versions"], "ok": docs["tds_list"] == counts["tds_versions"]},
        "labels": {"document_rows": docs["label_list"], "normalized_rows": counts["label_versions"], "ok": docs["label_list"] == counts["label_versions"]},
    }
    return {"ok": all(x["ok"] for x in checks.values()), "checks": checks, "counts": counts}


def list_normalized_versions(owner_id: int, kind: str, limit: int = 500) -> List[Dict[str, Any]]:
    kinds = {
        "formula": "formula_versions", "msds": "msds_versions",
        "tds": "tds_versions", "label": "label_versions",
    }
    table = kinds.get(kind)
    if not table:
        raise ValueError("kind 必须为 formula/msds/tds/label")
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT id,natural_key,data_json,updated_at FROM {table} "
            "WHERE owner_id=? ORDER BY id DESC LIMIT ?",
            (int(owner_id), int(limit)),
        ).fetchall()
    out = []
    for r in rows:
        try:
            data = json.loads(r["data_json"])
        except Exception:
            data = {}
        out.append({"id": r["id"], "natural_key": r["natural_key"], "updated_at": r["updated_at"], "data": data})
    return out


def normalized_storage_enabled() -> bool:
    return storage_mode() == "normalized"


def read_version_document(owner_id: int, name: str):
    """主路径切换到规范化版本表后，按文档名重建兼容 JSON 响应。"""
    if name not in VERSION_TABLES:
        return None
    table, list_key, _label = VERSION_TABLES[name]
    with db.connect() as conn:
        rows = conn.execute(
            f"SELECT data_json FROM {table} WHERE owner_id=? ORDER BY id", (int(owner_id),),
        ).fetchall()
    content = []
    for r in rows:
        try:
            content.append(json.loads(r["data_json"]))
        except Exception:
            pass
    return {"version": "1.0", list_key: content}


def write_version_document(owner_id: int, name: str, content: Any) -> None:
    """规范化模式写入：替换该用户的对应版本集合（保留自然键 upsert）。"""
    if name not in VERSION_TABLES:
        raise ValueError("该文档不属于规范化版本表")
    table, list_key, _label = VERSION_TABLES[name]
    rows = content.get(list_key, []) if isinstance(content, dict) else []
    if not isinstance(rows, list):
        raise ValueError(f"{list_key} 必须是列表")
    now = datetime.now().isoformat(timespec="seconds")
    keys = []
    with db.connect() as conn:
        for idx, rec in enumerate(rows):
            if not isinstance(rec, dict):
                continue
            key = _natural_key(rec, f"{name}:{idx}")
            keys.append(key)
            conn.execute(
                f"INSERT INTO {table}(owner_id,natural_key,data_json,source_revision,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(owner_id,natural_key) DO UPDATE SET "
                "data_json=excluded.data_json, updated_at=excluded.updated_at",
                (int(owner_id), key, json.dumps(rec, ensure_ascii=False, default=str), 1, now),
            )
        existing = conn.execute(
            f"SELECT id,natural_key FROM {table} WHERE owner_id=?", (int(owner_id),),
        ).fetchall()
        for row in existing:
            if row["natural_key"] not in keys:
                conn.execute(f"DELETE FROM {table} WHERE id=?", (row["id"],))
        conn.commit()


def main():
    p = argparse.ArgumentParser(description="迁移 JSON 文档为规范化服务器模型")
    p.add_argument("--all", action="store_true")
    p.add_argument("--user", default="")
    args = p.parse_args()
    db.init_db()
    users = []
    if args.all:
        with db.connect() as conn:
            users = [int(r["id"]) for r in conn.execute("SELECT id FROM users").fetchall()]
    elif args.user:
        u = db.get_user_by_username(args.user)
        if u is None:
            raise SystemExit("用户不存在")
        users = [int(u["id"])]
    else:
        p.error("请指定 --all 或 --user")
    for uid in users:
        counts, _ = migrate_user(uid)
        validation = validate_migration(uid)
        print(json.dumps({"user_id": uid, "migrated": counts, "validation": validation}, ensure_ascii=False, indent=2))
        if not validation["ok"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
