# -*- coding: utf-8 -*-
"""Windows 客户端 / 命令行使用的 MSDS 服务器 HTTPS API 客户端。

Windows 版本通过此模块访问服务器 API，不直接连接服务器数据库。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests


class RemoteAPIError(RuntimeError):
    def __init__(self, status: int, message: Any):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message


class RemoteMSDSClient:
    def __init__(self, base_url: str, token: str = "", *, timeout: int = 60, verify: bool = True):
        self.base_url = (base_url or "").rstrip("/")
        if not self.base_url.startswith(("https://", "http://")):
            raise ValueError("服务器地址必须以 https:// 或 http:// 开头")
        self.token = token
        self.timeout = timeout
        self.verify = verify

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        kwargs.setdefault("timeout", self.timeout)
        kwargs.setdefault("verify", self.verify)
        kwargs["headers"] = self._headers(kwargs.pop("headers", None))
        try:
            resp = requests.request(method, self.base_url + path, **kwargs)
        except requests.RequestException as exc:
            raise RemoteAPIError(0, f"无法连接服务器：{exc}") from exc
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise RemoteAPIError(resp.status_code, detail)
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def login(self, username: str, password: str, days: int = 30) -> Dict[str, Any]:
        data = self._request(
            "POST", "/api/v1/auth/login",
            json={"username": username, "password": password, "days": days},
        )
        self.token = data["token"]
        return data

    def me(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/me")

    def list_products(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/v1/products")

    def get_product(self, product_id: int) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/products/{int(product_id)}")

    def create_product(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/api/v1/products", json=payload)

    def update_product(self, product_id: int, payload: Dict[str, Any], revision: Optional[int] = None) -> Dict[str, Any]:
        rev = int(revision if revision is not None else payload.get("revision", 0))
        return self._request(
            "PUT", f"/api/v1/products/{int(product_id)}", json=payload,
            headers={"If-Match": str(rev)},
        )

    def delete_product(self, product_id: int) -> None:
        self._request("DELETE", f"/api/v1/products/{int(product_id)}")

    def list_documents(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/v1/documents")

    def get_document(self, name: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/documents/{name}")

    def put_document(self, name: str, content: Any, expected_revision: int) -> Dict[str, Any]:
        return self._request(
            "PUT", f"/api/v1/documents/{name}", json={"content": content},
            headers={"If-Match": str(int(expected_revision))},
        )

    def upload_file(self, local_path: str | Path) -> Dict[str, Any]:
        path = Path(local_path)
        with path.open("rb") as fh:
            return self._request("POST", "/api/v1/files", files={"file": (path.name, fh)})

    def list_files(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/v1/files")

    def download_file(self, name: str, destination: str | Path) -> Path:
        dest = Path(destination)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            resp = requests.get(
                self.base_url + f"/api/v1/files/{name}", headers=self._headers(),
                timeout=self.timeout, verify=self.verify,
            )
        except requests.RequestException as exc:
            raise RemoteAPIError(0, f"下载失败：{exc}") from exc
        if resp.status_code >= 400:
            raise RemoteAPIError(resp.status_code, resp.text)
        dest.write_bytes(resp.content)
        return dest


def sync_documents_pull(client: RemoteMSDSClient, local_dir: str | Path) -> int:
    """把服务器上的用户文档拉到本地目录，保存 revision 便于后续乐观锁推送。"""
    folder = Path(local_dir)
    folder.mkdir(parents=True, exist_ok=True)
    revisions_path = folder / ".remote_revisions.json"
    revisions = {}
    try:
        revisions = json.loads(revisions_path.read_text(encoding="utf-8"))
    except Exception:
        revisions = {}
    count = 0
    for item in client.list_documents():
        name = item["name"]
        if not name.endswith(".json"):
            name += ".json"
        doc = client.get_document(item["name"])
        (folder / name).write_text(json.dumps(doc.get("content"), ensure_ascii=False, indent=2), encoding="utf-8")
        revisions[name] = {"remote_name": item["name"], "revision": int(doc["revision"])}
        count += 1
    revisions_path.write_text(json.dumps(revisions, ensure_ascii=False, indent=2), encoding="utf-8")
    return count


def sync_documents_push(client: RemoteMSDSClient, local_dir: str | Path) -> Dict[str, List[str]]:
    """把本地 *.json 文档推送到服务器；revision 冲突的文档保持本地并记录。"""
    folder = Path(local_dir)
    revisions_path = folder / ".remote_revisions.json"
    revisions = {}
    if revisions_path.exists():
        revisions = json.loads(revisions_path.read_text(encoding="utf-8"))
    result = {"pushed": [], "conflicted": []}
    for file in sorted(folder.glob("*.json")):
        meta = revisions.get(file.name, {})
        remote_name = meta.get("remote_name", file.name)
        expected = int(meta.get("revision", 0))
        content = json.loads(file.read_text(encoding="utf-8"))
        try:
            out = client.put_document(remote_name, content, expected)
            revisions[file.name] = {"remote_name": remote_name, "revision": int(out["revision"])}
            result["pushed"].append(file.name)
        except RemoteAPIError as exc:
            if exc.status == 409:
                result["conflicted"].append(file.name)
            else:
                raise
    revisions_path.write_text(json.dumps(revisions, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="MSDS Generator 服务器 API 客户端")
    p.add_argument("--server", required=True, help="例如 https://msds.example.com:18443")
    p.add_argument("--token", default=os.environ.get("MSDS_API_TOKEN", ""))
    p.add_argument("--user", default=os.environ.get("MSDS_API_USER", ""))
    p.add_argument("--password", default=os.environ.get("MSDS_API_PASSWORD", ""))
    p.add_argument("--insecure", action="store_true", help="跳过 TLS 证书校验（仅测试环境）")
    p.add_argument("--timeout", type=int, default=60)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("login")
    sub.add_parser("me")
    sub.add_parser("list-products")
    sub.add_parser("list-docs")
    pull = sub.add_parser("pull-docs"); pull.add_argument("--dir", required=True)
    push = sub.add_parser("push-docs"); push.add_argument("--dir", required=True)
    up = sub.add_parser("upload"); up.add_argument("file")
    dl = sub.add_parser("download"); dl.add_argument("name"); dl.add_argument("--out", required=True)
    sub.add_parser("list-files")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    client = RemoteMSDSClient(args.server, args.token, timeout=args.timeout, verify=not args.insecure)
    if args.command == "login" or (not client.token and args.user and args.command != "login"):
        if not args.user or not args.password:
            print("需要 --user/--password 或 MSDS_API_USER/MSDS_API_PASSWORD")
            return 2
        data = client.login(args.user, args.password)
        if args.command == "login":
            print(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
    if args.command == "me":
        print(json.dumps(client.me(), ensure_ascii=False, indent=2))
    elif args.command == "list-products":
        print(json.dumps(client.list_products(), ensure_ascii=False, indent=2))
    elif args.command == "list-docs":
        print(json.dumps(client.list_documents(), ensure_ascii=False, indent=2))
    elif args.command == "pull-docs":
        print("已拉取", sync_documents_pull(client, args.dir), "个文档")
    elif args.command == "push-docs":
        print(json.dumps(sync_documents_push(client, args.dir), ensure_ascii=False, indent=2))
    elif args.command == "upload":
        print(json.dumps(client.upload_file(args.file), ensure_ascii=False, indent=2))
    elif args.command == "download":
        print("已保存：", client.download_file(args.name, args.out))
    elif args.command == "list-files":
        print(json.dumps(client.list_files(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
