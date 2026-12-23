# -*- coding: utf-8 -*-
"""在线版基础存储：SQLite 持久化、用户密码和服务端会话。

在线版不依赖端口型数据库服务；SQLite 文件保存在 DATA_DIR 中，便于单机 VPS
部署和备份。所有数据库连接短生命周期，开启 WAL 和 busy_timeout。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def data_dir() -> Path:
    raw = os.environ.get("MSDS_DATA_DIR", "").strip()
    path = Path(raw) if raw else Path(__file__).resolve().parent.parent / "web_data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "msds_web.sqlite3"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path()), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
    except sqlite3.Error:
        pass
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'editor',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    csrf_token TEXT NOT NULL,
    expires REAL NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    name_en TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '1.0',
    revision_date TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    emergency_phone TEXT NOT NULL DEFAULT '',
    product_code TEXT NOT NULL DEFAULT '',
    ingredients_json TEXT NOT NULL DEFAULT '[]',
    physical_props_json TEXT NOT NULL DEFAULT '[]',
    physical_test_data_json TEXT NOT NULL DEFAULT '{}',
    sections_json TEXT NOT NULL DEFAULT '{}',
    retrieval_json TEXT NOT NULL DEFAULT '{}',
    transport_mode TEXT NOT NULL DEFAULT 'road',
    status TEXT NOT NULL DEFAULT 'draft',
    reviewed_by TEXT NOT NULL DEFAULT '',
    reviewed_at TEXT NOT NULL DEFAULT '',
    reviewed_fingerprint TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS api_tokens (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS user_documents (
    owner_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    content_json TEXT NOT NULL DEFAULT 'null',
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, name),
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS formula_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, natural_key TEXT NOT NULL,
    data_json TEXT NOT NULL, source_revision INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL,
    UNIQUE(owner_id, natural_key), FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS msds_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, natural_key TEXT NOT NULL,
    data_json TEXT NOT NULL, source_revision INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL,
    UNIQUE(owner_id, natural_key), FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tds_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, natural_key TEXT NOT NULL,
    data_json TEXT NOT NULL, source_revision INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL,
    UNIQUE(owner_id, natural_key), FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS label_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, natural_key TEXT NOT NULL,
    data_json TEXT NOT NULL, source_revision INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL,
    UNIQUE(owner_id, natural_key), FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS review_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, target_type TEXT NOT NULL,
    target_key TEXT NOT NULL, actor TEXT NOT NULL DEFAULT '', action TEXT NOT NULL DEFAULT '',
    data_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, event_key TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT '', doc_type TEXT NOT NULL DEFAULT '', doc_id TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '', changes_json TEXT NOT NULL DEFAULT '[]', extra_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL, UNIQUE(owner_id, event_key),
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS file_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'file', path TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
    UNIQUE(owner_id, name, category), FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS user_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
    template_type TEXT NOT NULL DEFAULT 'custom', content_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL, UNIQUE(owner_id, name),
    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
);
"""


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        prod_cols = {row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()}
        if "revision" not in prod_cols:
            conn.execute("ALTER TABLE products ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
        row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        if not row or int(row["n"]) == 0:
            username = (os.environ.get("MSDS_ADMIN_USER") or "admin").strip()
            password = os.environ.get("MSDS_ADMIN_PASSWORD") or ""
            generated = not bool(password)
            if generated and uid is not None:
                password = secrets.token_urlsafe(14)
            uid = create_user(username, password, role="admin")
            if uid is None:
                print("[msds-web] 无法创建管理员：请把 MSDS_ADMIN_PASSWORD 设置为至少 8 位", flush=True)
            if generated:
                # 不写入仓库/镜像，只在首次启动的输出中提示管理员。
                print(f"[msds-web] 首次启动已创建管理员 {username}，临时密码：{password}", flush=True)
        # 清理已过期会话
        conn.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
        conn.commit()


def hash_password(password: str, iterations: int = 240_000) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations),
        )
        return hmac.compare_digest(digest.hex(), expected)
    except Exception:
        return False


def create_user(username: str, password: str, role: str = "editor") -> Optional[int]:
    username = (username or "").strip()
    if not username or len(password or "") < 8:
        return None
    if role not in ("admin", "editor", "reviewer", "viewer"):
        role = "editor"
    try:
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                (username, hash_password(password), role, _now()),
            )
            conn.commit()
            return int(cur.lastrowid)
    except sqlite3.IntegrityError:
        return None


def get_user_by_username(username: str) -> Optional[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE username=? COLLATE NOCASE", ((username or "").strip(),)
        ).fetchone()


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    with connect() as conn:
        return conn.execute("SELECT * FROM users WHERE id=?", (int(user_id),)).fetchone()


def update_password(user_id: int, new_password: str) -> bool:
    if len(new_password or "") < 8:
        return False
    with connect() as conn:
        conn.execute(
            "UPDATE users SET password_hash=? WHERE id=?",
            (hash_password(new_password), int(user_id)),
        )
        conn.commit()
    return True


def list_users() -> List[sqlite3.Row]:
    with connect() as conn:
        return list(conn.execute("SELECT id,username,role,created_at FROM users ORDER BY id").fetchall())


def create_session(user_id: int, days: int = 7) -> Dict[str, Any]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires = time.time() + days * 86400
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions(token,user_id,csrf_token,expires) VALUES(?,?,?,?)",
            (token, int(user_id), csrf, expires),
        )
        conn.commit()
    return {"token": token, "csrf_token": csrf, "expires": expires}


def get_session(token: str) -> Optional[sqlite3.Row]:
    if not token:
        return None
    with connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE token=?", (token,)).fetchone()
        if row is None:
            return None
        if float(row["expires"]) < time.time():
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
            conn.commit()
            return None
        return row


def delete_session(token: str) -> None:
    if not token:
        return
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token=?", (token,))
        conn.commit()


def _json_load(text: Any, default: Any) -> Any:
    try:
        value = json.loads(text or "")
        return value if isinstance(value, type(default)) else default
    except Exception:
        return default


def product_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    out = dict(row)
    for key, default in (
        ("ingredients_json", []), ("physical_props_json", []),
        ("physical_test_data_json", {}), ("sections_json", {}), ("retrieval_json", {}),
    ):
        short = key[:-5] if key.endswith("_json") else key
        out[short] = _json_load(out.get(key), default)
    return out


def create_product(owner_id: int, **fields: Any) -> int:
    now = _now()
    cols = ["owner_id", "created_at", "updated_at"]
    vals = [int(owner_id), now, now]
    for key in (
        "company", "name", "name_en", "version", "revision_date",
        "address", "phone", "email", "emergency_phone", "product_code",
        "ingredients_json", "physical_props_json", "physical_test_data_json",
        "sections_json", "retrieval_json", "transport_mode",
    ):
        if key in fields:
            cols.append(key)
            vals.append(fields[key])
    placeholders = ",".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(f"INSERT INTO products({','.join(cols)}) VALUES({placeholders})", vals)
        conn.commit()
        return int(cur.lastrowid)


def list_products(user: sqlite3.Row) -> List[sqlite3.Row]:
    with connect() as conn:
        if str(user["role"]) == "admin":
            return list(conn.execute("SELECT * FROM products ORDER BY updated_at DESC, id DESC").fetchall())
        return list(conn.execute(
            "SELECT * FROM products WHERE owner_id=? ORDER BY updated_at DESC, id DESC",
            (int(user["id"]),),
        ).fetchall())


def get_product(product_id: int) -> Optional[sqlite3.Row]:
    with connect() as conn:
        return conn.execute("SELECT * FROM products WHERE id=?", (int(product_id),)).fetchone()


def can_access_product(user: sqlite3.Row, product: sqlite3.Row) -> bool:
    return str(user["role"]) == "admin" or int(product["owner_id"]) == int(user["id"])


def save_product(product_id: int, **fields: Any) -> None:
    allowed = (
        "company", "name", "name_en", "version", "revision_date",
        "address", "phone", "email", "emergency_phone", "product_code",
        "ingredients_json", "physical_props_json", "physical_test_data_json",
        "sections_json", "retrieval_json", "transport_mode", "status",
        "reviewed_by", "reviewed_at", "reviewed_fingerprint",
    )
    cols, vals = [], []
    for key in allowed:
        if key in fields:
            cols.append(f"{key}=?")
            vals.append(fields[key])
    cols.append("revision=revision+1")
    cols.append("updated_at=?")
    vals.append(_now())
    vals.append(int(product_id))
    with connect() as conn:
        conn.execute(f"UPDATE products SET {','.join(cols)} WHERE id=?", vals)
        conn.commit()


def delete_product(product_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM products WHERE id=?", (int(product_id),))
        conn.commit()


def create_api_token(user_id: int, days: int = 30) -> str:
    token = secrets.token_urlsafe(36)
    expires = time.time() + days * 86400
    with connect() as conn:
        conn.execute(
            "INSERT INTO api_tokens(token,user_id,expires,created_at) VALUES(?,?,?,?)",
            (token, int(user_id), expires, _now()),
        )
        conn.commit()
    return token


def get_user_by_api_token(token: str) -> Optional[sqlite3.Row]:
    if not token:
        return None
    with connect() as conn:
        row = conn.execute("SELECT * FROM api_tokens WHERE token=?", (token,)).fetchone()
        if row is None:
            return None
        if float(row["expires"]) < time.time():
            conn.execute("DELETE FROM api_tokens WHERE token=?", (token,))
            conn.commit()
            return None
        return get_user(int(row["user_id"]))


def revoke_api_token(token: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM api_tokens WHERE token=?", (token,))
        conn.commit()


def list_documents(owner_id: int) -> List[sqlite3.Row]:
    with connect() as conn:
        return list(conn.execute(
            "SELECT name, revision, updated_at FROM user_documents WHERE owner_id=? ORDER BY name",
            (int(owner_id),),
        ).fetchall())


def get_document(owner_id: int, name: str) -> Optional[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM user_documents WHERE owner_id=? AND name=?",
            (int(owner_id), name),
        ).fetchone()


def save_document_if_revision(
    owner_id: int, name: str, content_json: str, expected_revision: Optional[int],
) -> tuple[bool, int]:
    """乐观锁保存文档；expected_revision 为 0 表示新建。返回 (ok, current_revision)。"""
    now = _now()
    with connect() as conn:
        row = conn.execute(
            "SELECT revision FROM user_documents WHERE owner_id=? AND name=?",
            (int(owner_id), name),
        ).fetchone()
        current = int(row["revision"]) if row else 0
        if expected_revision is not None and int(expected_revision) != current:
            return False, current
        if row is None:
            conn.execute(
                "INSERT INTO user_documents(owner_id,name,content_json,revision,updated_at) VALUES(?,?,?,?,?)",
                (int(owner_id), name, content_json, 1, now),
            )
            new_rev = 1
        else:
            conn.execute(
                "UPDATE user_documents SET content_json=?, revision=revision+1, updated_at=? "
                "WHERE owner_id=? AND name=?",
                (content_json, now, int(owner_id), name),
            )
            new_rev = current + 1
        conn.commit()
        return True, new_rev
