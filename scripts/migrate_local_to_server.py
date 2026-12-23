# -*- coding: utf-8 -*-
"""把 Windows 桌面版本地 JSON 数据一次性迁移到服务器用户文档库。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.remote_api_client import RemoteAPIError, RemoteMSDSClient


# 本地相对路径 -> 服务器文档名
MANAGED_FILES = [
    ("chemical_database/company_config.json", "company_config.json"),
    ("chemical_database/formula_config.json", "formula_config.json"),
    ("chemical_database/product_archive.json", "product_archive.json"),
    ("chemical_database/company_product_category.json", "company_product_category.json"),
    ("chemical_database/label_config.json", "label_config.json"),
    ("chemical_database/msds_config.json", "msds_config.json"),
    ("chemical_database/tds_config.json", "tds_config.json"),
    ("chemical_database/retrieval_cache.json", "retrieval_cache.json"),
]


def migrate(root: Path, client: RemoteMSDSClient, dry_run: bool = False) -> dict:
    result = {"uploaded": [], "skipped_missing": [], "conflicted": []}
    for rel, doc_name in MANAGED_FILES:
        path = root / rel
        if not path.exists():
            result["skipped_missing"].append(rel)
            continue
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"跳过无效 JSON {path}: {exc}")
            result["skipped_missing"].append(rel)
            continue
        if dry_run:
            print(f"[dry-run] {rel} -> /api/v1/documents/{doc_name}")
            result["uploaded"].append(doc_name)
            continue
        try:
            out = client.put_document(doc_name, content, 0)
            print(f"上传 {rel} -> {doc_name} revision={out['revision']}")
            result["uploaded"].append(doc_name)
        except RemoteAPIError as exc:
            if exc.status == 409:
                print(f"服务器已有 {doc_name}（revision 冲突），未覆盖")
                result["conflicted"].append(doc_name)
            else:
                raise
    return result


def main():
    p = argparse.ArgumentParser(description="迁移本地 JSON 到服务器")
    p.add_argument("--server", required=True)
    p.add_argument("--user", default="")
    p.add_argument("--password", default="")
    p.add_argument("--root", default=str(Path.cwd()))
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--insecure", action="store_true")
    args = p.parse_args()
    client = RemoteMSDSClient(args.server, verify=not args.insecure)
    if args.user:
        client.login(args.user, args.password)
    else:
        p.error("需要 --user/--password（或先用环境变量提供）")
    print(json.dumps(migrate(Path(args.root), client, dry_run=args.dry_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
