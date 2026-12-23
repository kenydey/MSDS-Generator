# -*- coding: utf-8 -*-
"""Windows 桌面版远程 API 数据后端、离线缓存与冲突队列。

通过 MSDS_REMOTE_CONFIG（默认 ~/.msds_server_connection.json）启用远程模式。
原有桌面 JSON 数据库用文档 API 双向同步，不把数据库端口暴露给客户端。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from src.remote_api_client import RemoteAPIError, RemoteMSDSClient


def config_path() -> Path:
    return Path(os.environ.get("MSDS_REMOTE_CONFIG") or (Path.home() / ".msds_server_connection.json"))


def cache_dir() -> Path:
    p = Path(os.environ.get("MSDS_REMOTE_CACHE_DIR") or (Path.home() / ".msds_remote_cache"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_connection_config() -> Dict[str, Any]:
    cfg = _read_json(config_path(), {})
    return cfg if isinstance(cfg, dict) else {}


def save_connection(server: str, token: str, username: str, verify: bool = True) -> None:
    _write_json(config_path(), {
        "server": server.rstrip("/"), "token": token, "username": username, "verify": bool(verify),
    })


def clear_connection() -> None:
    try:
        config_path().unlink(missing_ok=True)
    except Exception:
        pass


def is_remote_enabled() -> bool:
    cfg = get_connection_config()
    return bool(cfg.get("server") and cfg.get("token"))


def get_client() -> RemoteMSDSClient:
    cfg = get_connection_config()
    if not cfg.get("server") or not cfg.get("token"):
        raise RuntimeError("尚未配置服务器连接")
    return RemoteMSDSClient(cfg["server"], cfg["token"], verify=bool(cfg.get("verify", True)))


def _meta_path() -> Path:
    return cache_dir() / ".remote_revisions.json"


def _pending_dir() -> Path:
    p = cache_dir() / "pending"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_status() -> Dict[str, Any]:
    cfg = get_connection_config()
    pending = [p.name for p in _pending_dir().glob("*.json")]
    return {
        "enabled": is_remote_enabled(),
        "server": cfg.get("server", ""),
        "username": cfg.get("username", ""),
        "online": bool(cfg.get("online", True)),
        "last_error": cfg.get("last_error", ""),
        "pending_conflicts": sorted(pending),
    }


def _set_status(**updates: Any) -> None:
    cfg = get_connection_config()
    if cfg:
        cfg.update(updates)
        _write_json(config_path(), cfg)


def load_document(name: str, default: Any) -> Any:
    """远程优先读取；网络失败时回退本地缓存。非远程模式返回 default。"""
    if not is_remote_enabled():
        return default
    cfg = get_connection_config()
    cache_file = cache_dir() / name
    try:
        client = get_client()
        doc = client.get_document(name)
        content = doc.get("content")
        _write_json(cache_file, content)
        meta = _read_json(_meta_path(), {})
        meta[name] = {"revision": int(doc.get("revision", 0)), "updated_at": doc.get("updated_at", "")}
        _write_json(_meta_path(), meta)
        _set_status(online=True, last_error="")
        return content
    except RemoteAPIError as exc:
        if exc.status == 404:
            _set_status(online=True, last_error="")
            return default
        _set_status(online=False, last_error=str(exc))
    except Exception as exc:
        _set_status(online=False, last_error=str(exc))
    if cache_file.exists():
        return _read_json(cache_file, default)
    return default


def save_document(name: str, content: Any) -> str:
    """远程保存；返回 synced / conflict / offline。冲突时写入 pending 不覆盖服务器。"""
    if not is_remote_enabled():
        return "local"
    cache_file = cache_dir() / name
    _write_json(cache_file, content)
    meta = _read_json(_meta_path(), {})
    expected = int((meta.get(name) or {}).get("revision", 0))
    try:
        client = get_client()
        out = client.put_document(name, content, expected)
        meta[name] = {"revision": int(out.get("revision", expected + 1)), "updated_at": ""}
        _write_json(_meta_path(), meta)
        pending = _pending_dir() / name
        pending.unlink(missing_ok=True)
        _set_status(online=True, last_error="")
        return "synced"
    except RemoteAPIError as exc:
        if exc.status == 409:
            _write_json(_pending_dir() / name, content)
            _set_status(online=True, last_error="版本冲突，待合并")
            return "conflict"
        _write_json(_pending_dir() / name, content)
        _set_status(online=False, last_error=str(exc))
        return "offline"
    except Exception as exc:
        _write_json(_pending_dir() / name, content)
        _set_status(online=False, last_error=str(exc))
        return "offline"


def resolve_conflict(name: str, strategy: str) -> Dict[str, Any]:
    """处理冲突：pull = 采用服务器版本；push = 用本地 pending 强制提交。"""
    client = get_client()
    pending_path = _pending_dir() / name
    if strategy == "pull":
        doc = client.get_document(name)
        _write_json(cache_dir() / name, doc.get("content"))
        meta = _read_json(_meta_path(), {})
        meta[name] = {"revision": int(doc["revision"]), "updated_at": doc.get("updated_at", "")}
        _write_json(_meta_path(), meta)
        pending_path.unlink(missing_ok=True)
        return {"name": name, "resolution": "server", "revision": doc["revision"]}
    if strategy == "push":
        if not pending_path.exists():
            raise RuntimeError("没有待提交的本地版本")
        local = _read_json(pending_path, None)
        doc = client.get_document(name)
        out = client.put_document(name, local, int(doc["revision"]))
        meta = _read_json(_meta_path(), {})
        meta[name] = {"revision": int(out["revision"]), "updated_at": ""}
        _write_json(_meta_path(), meta)
        _write_json(cache_dir() / name, local)
        pending_path.unlink(missing_ok=True)
        return {"name": name, "resolution": "local", "revision": out["revision"]}
    raise ValueError("strategy 必须为 pull 或 push")
