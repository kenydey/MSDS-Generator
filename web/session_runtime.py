# -*- coding: utf-8 -*-
"""原版 PySide6 桌面版的每用户浏览器会话运行时。

网关通过 Docker SDK 启动独立会话容器；容器内由 Xvfb + x11vnc + noVNC
提供浏览器显示，并运行项目原版 MSDSGenerator PySide6 程序。
"""

from __future__ import annotations

import os
import secrets
import threading
import time
import io
import tarfile
from dataclasses import dataclass
from typing import Any, Dict, Optional


class SessionRuntimeError(RuntimeError):
    pass


@dataclass
class RuntimeSession:
    user_id: int
    username: str
    token: str
    container_name: str
    created_at: float
    last_seen: float


class DockerSessionManager:
    """单实例、每用户一个 PySide6 会话容器的生命周期管理。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._by_user: Dict[int, RuntimeSession] = {}
        self._by_token: Dict[str, RuntimeSession] = {}
        self.idle_timeout = int(os.environ.get("MSDS_SESSION_IDLE_TIMEOUT", "1800"))

    @property
    def image(self) -> str:
        return os.environ.get("MSDS_SESSION_IMAGE", "msds-session:latest")

    @property
    def network(self) -> str:
        return os.environ.get("MSDS_SESSION_NETWORK", "msds_net")

    @staticmethod
    def container_name(user_id: int) -> str:
        return f"msds-ui-{int(user_id)}"

    @staticmethod
    def volume_name(user_id: int) -> str:
        return f"msds_user_{int(user_id)}"

    def _client(self):
        try:
            import docker
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise SessionRuntimeError(
                "服务器缺少 Docker Python SDK，请安装 requirements-web.txt 中的 docker 包"
            ) from exc
        try:
            return docker.from_env()
        except Exception as exc:
            raise SessionRuntimeError(f"无法连接 Docker：{exc}") from exc

    def _get_container(self, user_id: int):
        client = self._client()
        try:
            return client.containers.get(self.container_name(user_id))
        except Exception:
            return None
        finally:
            try:
                client.close()
            except Exception:
                pass

    def ensure_session(self, user_id: int, username: str) -> RuntimeSession:
        """返回现有会话；没有则创建独立容器与会话 token。"""
        uid = int(user_id)
        with self._lock:
            old = self._by_user.get(uid)
            if old is not None and token_alive(old, self.idle_timeout):
                old.last_seen = time.time()
                return old
            if old is not None:
                self._drop_memory_session(old)
        try:
            import docker
            client = docker.from_env()
        except Exception as exc:
            raise SessionRuntimeError(
                "无法连接 Docker 或缺少 docker SDK；请确认网关已挂载 /var/run/docker.sock "
                f"并安装 requirements-web.txt。底层错误：{exc}"
            ) from exc
        name = self.container_name(uid)
        volume = self.volume_name(uid)
        try:
            try:
                volume_obj = client.volumes.get(volume)
            except Exception:
                volume_obj = client.volumes.create(name=volume, labels={"msds.user_id": str(uid)})
            try:
                container = client.containers.get(name)
                container.reload()
                if container.status != "running":
                    container.start()
            except Exception:
                container = client.containers.run(
                    self.image,
                    name=name,
                    detach=True,
                    network=self.network,
                    volumes={volume_obj.name: {"bind": "/data", "mode": "rw"}},
                    environment={
                        "MSDS_SESSION_USER": str(username),
                        "MSDS_SESSION_UID": str(uid),
                    },
                    labels={"msds.session": "1", "msds.user_id": str(uid)},
                    mem_limit=os.environ.get("MSDS_SESSION_MEMORY", "1g"),
                    pids_limit=int(os.environ.get("MSDS_SESSION_PIDS", "256")),
                    shm_size=os.environ.get("MSDS_SESSION_SHM", "512m"),
                    security_opt=["no-new-privileges:true"],
                    restart_policy={"Name": "unless-stopped"},
                )
            token = secrets.token_urlsafe(24)
            sess = RuntimeSession(
                user_id=uid, username=str(username), token=token,
                container_name=name, created_at=time.time(), last_seen=time.time(),
            )
            with self._lock:
                self._by_user[uid] = sess
                self._by_token[token] = sess
            return sess
        except RuntimeSessionError:
            raise
        except Exception as exc:
            raise SessionRuntimeError(
                f"启动 PySide6 桌面会话失败：{exc}。请确认镜像 {self.image} 已构建，"
                f"内部网络 {self.network} 存在。"
            ) from exc
        finally:
            try:
                client.close()
            except Exception:
                pass

    def get_by_token(self, token: str) -> Optional[RuntimeSession]:
        if not token:
            return None
        with self._lock:
            sess = self._by_token.get(token)
            if sess is None:
                return None
            if not token_alive(sess, self.idle_timeout):
                self._drop_memory_session(sess)
                return None
            sess.last_seen = time.time()
            return sess

    def get_for_user(self, user_id: int) -> Optional[RuntimeSession]:
        with self._lock:
            sess = self._by_user.get(int(user_id))
            if sess is None:
                return None
            if not token_alive(sess, self.idle_timeout):
                self._drop_memory_session(sess)
                return None
            return sess

    def stop_user(self, user_id: int) -> None:
        with self._lock:
            sess = self._by_user.get(int(user_id))
            if sess is not None:
                self._drop_memory_session(sess)
        try:
            client = self._client()
        except SessionRuntimeError:
            return
        try:
            try:
                container = client.containers.get(self.container_name(user_id))
                container.stop(timeout=10)
                container.remove(force=True)
            except Exception:
                pass
        finally:
            try:
                client.close()
            except Exception:
                pass

    def _drop_memory_session(self, sess: RuntimeSession) -> None:
        self._by_token.pop(sess.token, None)
        if self._by_user.get(sess.user_id) is sess:
            self._by_user.pop(sess.user_id, None)

    def cleanup_idle(self) -> None:
        now = time.time()
        with self._lock:
            expired = [s for s in self._by_user.values() if now - s.last_seen > self.idle_timeout]
            for sess in expired:
                self._drop_memory_session(sess)
        # 不在锁内执行 Docker stop；下次启动会自动检查并复用/重启容器。
        # 真正停止由显式 logout 或管理员操作完成，避免后台线程误杀导出中的会话。

    def active_user_ids(self) -> list:
        with self._lock:
            return [uid for uid, sess in self._by_user.items() if token_alive(sess, self.idle_timeout)]

    def sync_file_assets(self, user_id: int) -> int:
        """扫描用户的会话工作区并同步 file_assets（供网关后台监听调用）。"""
        files = self.list_session_files(int(user_id))
        try:
            from web import normalized
            normalized.sync_session_file_assets(int(user_id), files)
        except Exception:
            pass
        return len(files)

    def _running_container(self, user_id: int):
        client = self._client()
        try:
            container = client.containers.get(self.container_name(user_id))
            container.reload()
            if container.status != "running":
                return None, client
            return container, client
        except Exception:
            try:
                client.close()
            except Exception:
                pass
            return None, None

    def upload_to_session(self, user_id: int, name: str, data: bytes) -> bool:
        """把浏览器上传文件推到该用户会话工作区 /data/workspace/user_files。"""
        container, client = self._running_container(user_id)
        if container is None:
            return False
        try:
            container.exec_run(["mkdir", "-p", "/data/workspace/user_files", "/data/workspace/exports"])
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                info = tarfile.TarInfo(name=name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            container.put_archive("/data/workspace/user_files", buf.getvalue())
            return True
        except Exception:
            return False
        finally:
            try:
                client.close()
            except Exception:
                pass

    def delete_session_file(self, user_id: int, name: str) -> bool:
        """删除桌面会话工作区 user_files 中的文件（不触碰 exports）。"""
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            return False
        container, client = self._running_container(user_id)
        if container is None:
            return False
        try:
            out = container.exec_run(["rm", "-f", f"/data/workspace/user_files/{name}"])
            return int(out.exit_code) == 0
        except Exception:
            return False
        finally:
            try:
                client.close()
            except Exception:
                pass

    def list_session_files(self, user_id: int) -> list:
        """列出会话工作区 user_files 与 exports 中的文件（返回 name/size/source）。"""
        container, client = self._running_container(user_id)
        if container is None:
            return []
        try:
            out = container.exec_run([
                "find", "/data/workspace/user_files", "/data/workspace/exports",
                "-maxdepth", "1", "-type", "f", "-printf", "%p\\t%s\\n",
            ])
            text = (out.output or b"").decode("utf-8", "replace")
            files = []
            for line in text.splitlines():
                if "\t" not in line:
                    continue
                path, size = line.rsplit("\t", 1)
                files.append({"name": os.path.basename(path), "size": int(size), "source": path})
            return files
        except Exception:
            return []
        finally:
            try:
                client.close()
            except Exception:
                pass

    def get_session_file(self, user_id: int, source: str):
        """读取会话 user_files/exports 中的文件字节；source 必须是允许目录内的纯文件名。"""
        allowed = ("/data/workspace/user_files/", "/data/workspace/exports/")
        if not source.startswith(allowed) or "/" in source.rsplit("/", 1)[-1] or ".." in source:
            return None
        if os.path.basename(source) in ("", ".", ".."):
            return None
        container, client = self._running_container(user_id)
        if container is None:
            return None
        try:
            stream, stat = container.get_archive(source)
            raw = b"".join(stream)
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tar:
                members = [m for m in tar.getmembers() if m.isfile()]
                if not members:
                    return None
                fh = tar.extractfile(members[0])
                return fh.read() if fh is not None else None
        except Exception:
            return None
        finally:
            try:
                client.close()
            except Exception:
                pass


def token_alive(sess: RuntimeSession, idle_timeout: int) -> bool:
    return time.time() - sess.last_seen <= max(60, int(idle_timeout))


_manager: Optional[DockerSessionManager] = None
_manager_lock = threading.Lock()


def get_session_manager() -> DockerSessionManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = DockerSessionManager()
        return _manager


def reset_session_manager_for_tests() -> None:
    global _manager
    with _manager_lock:
        _manager = None


__all__ = [
    "DockerSessionManager", "RuntimeSession", "SessionRuntimeError",
    "get_session_manager", "reset_session_manager_for_tests",
]
