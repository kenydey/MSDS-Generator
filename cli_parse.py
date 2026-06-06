# -*- coding: utf-8 -*-
"""命令行：解析指定文件并输出 form_data"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 允许以脚本方式运行
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

# 将 ghostscript/bin 加入 PATH，供 Camelot 使用
import os
ghostscript_bin = project_root / "ghostscript" / "bin"
if ghostscript_bin.exists():
    path_var = os.environ.get("PATH", "")
    gs_path = str(ghostscript_bin)
    if gs_path not in path_var:
        os.environ["PATH"] = gs_path + os.pathsep + path_var

from src.file_manager import parse_uploaded_file, is_supported, SUPPORTED_EXTENSIONS_READABLE


def main() -> None:
    ap = argparse.ArgumentParser(description="解析 Word/PDF/JSON/TXT，输出表单数据")
    ap.add_argument("file", type=Path, help="待解析文件路径")
    ap.add_argument(
        "--keyword-map",
        type=Path,
        default=None,
        help="关键词映射 JSON 路径（默认使用 keyword_map.json）",
    )
    ap.add_argument(
        "--raw",
        action="store_true",
        help="同时输出提取的原始文本",
    )
    args = ap.parse_args()

    p = args.file
    if not p.exists():
        print(f"错误：文件不存在 {p}", file=sys.stderr)
        sys.exit(1)
    if not is_supported(p):
        print(f"错误：不支持该格式。支持：{SUPPORTED_EXTENSIONS_READABLE}", file=sys.stderr)
        sys.exit(1)

    kw = {} if args.keyword_map is None else {"keyword_map_path": args.keyword_map}
    out = parse_uploaded_file(p, **kw)

    if not out["success"]:
        print(out["message"], file=sys.stderr)
        sys.exit(1)

    print(json.dumps(out["form_data"], ensure_ascii=False, indent=2))
    if args.raw and out.get("raw_text"):
        print("\n--- 原始文本 ---\n", file=sys.stderr)
        print(out["raw_text"][:2000], file=sys.stderr)
        if len(out["raw_text"]) > 2000:
            print("\n...", file=sys.stderr)


if __name__ == "__main__":
    main()
