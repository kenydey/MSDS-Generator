# -*- coding: utf-8 -*-
"""直接调用 MinerU Precision API 解析 PDF（使用本机 dsh-mineru 的 token）。

用法：
    python scripts/mineru_api_parse.py "path/to/file.pdf" --output "name"

对于超过 200 页的 PDF，按 200 页切片提交，输出到
.dsh-mineru/artifacts/<name>_<timestamp>/chunk-<n>/。
本脚本不打印 token；token 从 MINERU_API_TOKEN 环境变量或
~/.dsh/.credentials.yaml 读取。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import requests
import yaml

BASE = "https://mineru.net"
ROOT = Path(__file__).resolve().parent.parent


def _token() -> str:
    token = os.environ.get("MINERU_API_TOKEN", "").strip()
    if token:
        return token
    path = Path.home() / ".dsh" / ".credentials.yaml"
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        refs = data.get("refs") or {}
        value = refs.get("MINERU_API_TOKEN")
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise SystemExit("未找到 MINERU_API_TOKEN")


def _headers(token: str) -> dict:
    return {"Authorization": "Bearer " + token, "Content-Type": "application/json"}


def _submit(path: Path, page_start: int, page_end: int, token: str) -> tuple[str, str]:
    name = f"{path.stem}-p{page_start}-{page_end}.pdf"
    body = {
        "files": [{
            "name": name,
            "is_ocr": False,
            "page_ranges": f"{page_start}-{page_end}",
        }],
        "model_version": "vlm",
        "enable_formula": True,
        "enable_table": True,
        "language": "ch",
    }
    resp = requests.post(
        BASE + "/api/v4/file-urls/batch", headers=_headers(token),
        json=body, timeout=120,
    )
    payload = resp.json()
    if payload.get("code") != 0:
        raise RuntimeError(f"MinerU 提交失败: {payload}")
    data = payload.get("data") or {}
    batch_id = data.get("batch_id")
    upload_url = (data.get("file_urls") or [None])[0]
    if not batch_id or not upload_url:
        raise RuntimeError(f"MinerU 返回缺少 batch_id/file_urls: {payload}")
    with path.open("rb") as f:
        up = requests.put(upload_url, data=f, timeout=300)
    up.raise_for_status()
    return batch_id, name


def _wait(batch_id: str, token: str, timeout: int = 1800) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = requests.get(
            BASE + f"/api/v4/extract-results/batch/{batch_id}",
            headers={"Authorization": "Bearer " + token}, timeout=120,
        )
        payload = resp.json()
        if payload.get("code") != 0:
            raise RuntimeError(f"MinerU 查询失败: {payload}")
        rows = (payload.get("data") or {}).get("extract_result") or []
        if rows and all(r.get("state") in ("done", "failed") for r in rows):
            return rows[0]
        time.sleep(5)
    raise TimeoutError(f"MinerU 超时: {batch_id}")


def _download(url: str, dest: Path) -> None:
    resp = requests.get(url, timeout=600, stream=True)
    resp.raise_for_status()
    with dest.open("wb") as f:
        for chunk in resp.iter_content(1024 * 1024):
            if chunk:
                f.write(chunk)


def parse_pdf(pdf: Path, out_root: Path, token: str, chunk_pages: int = 200) -> None:
    import fitz  # PyMuPDF

    doc = fitz.open(str(pdf))
    pages = doc.page_count
    doc.close()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = out_root / f"{pdf.stem}_{stamp}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "chunks").mkdir(exist_ok=True)
    metas = []
    for idx, start in enumerate(range(1, pages + 1, chunk_pages), 1):
        end = min(pages, start + chunk_pages - 1)
        print(f"[{pdf.name}] chunk {idx}: pages {start}-{end}", flush=True)
        batch_id, name = _submit(pdf, start, end, token)
        row = _wait(batch_id, token)
        meta = {"index": idx, "range": f"{start}-{end}", "batchId": batch_id,
                "state": row.get("state"), "name": row.get("file_name"),
                "errCode": row.get("err_code"), "errMsg": row.get("err_msg")}
        metas.append(meta)
        if row.get("state") == "failed":
            raise RuntimeError(f"chunk {idx} 解析失败: {row.get('err_msg')} {row.get('err_code')}")
        zip_path = run_dir / "chunks" / f"chunk-{idx}.zip"
        _download(row["full_zip_url"], zip_path)
        dest = run_dir / "chunks" / f"chunk-{idx}"
        dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(dest)
        print(f"[{pdf.name}] chunk {idx} done -> {dest}", flush=True)
    (run_dir / "run.json").write_text(json.dumps({
        "plugin": "mineru-api-direct", "source": str(pdf), "sourceName": pdf.name,
        "api": "precision", "mode": "precision", "modelVersion": "vlm",
        "createdAt": datetime.now().isoformat(), "totalPages": pages,
        "chunks": metas, "state": "done",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成: {run_dir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--output-root", default=str(ROOT / ".dsh-mineru" / "artifacts"))
    args = ap.parse_args()
    token = _token()
    parse_pdf(Path(args.pdf), Path(args.output_root), token)


if __name__ == "__main__":
    main()
