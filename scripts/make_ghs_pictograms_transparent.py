# -*- coding: utf-8 -*-
"""
将 GHS 象形图 PNG 中的黑色/深色像素转为透明。
若 PDF 导出后象形图仍带黑底（且 drawImage 已使用 mask='auto'），
可运行本脚本处理 pictograms 目录下的 PNG，使背景透明。

用法（在项目根目录）:
  python scripts/make_ghs_pictograms_transparent.py
  python scripts/make_ghs_pictograms_transparent.py --backup   # 先备份原图
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    pictograms_dir = root / "pictograms"
    if not pictograms_dir.exists():
        print(f"未找到目录: {pictograms_dir}", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(description="将 GHS 象形图黑底转为透明")
    parser.add_argument("--backup", action="store_true", help="处理前备份原图为 .png.bak")
    parser.add_argument("--threshold", type=int, default=30, help="低于此 RGB 和的像素视为黑/深色并透明化 (默认 30)")
    args = parser.parse_args()

    try:
        from PIL import Image
    except ImportError:
        print("请先安装 Pillow: pip install Pillow", file=sys.stderr)
        sys.exit(1)

    count = 0
    for path in sorted(pictograms_dir.glob("GHS*.png")):
        try:
            img = Image.open(path).convert("RGBA")
        except Exception as e:
            print(f"跳过 {path.name}: {e}", file=sys.stderr)
            continue
        data = img.getdata()
        thresh = args.threshold
        new_data = []
        for item in data:
            r, g, b, a = item
            if (r + g + b) <= thresh:
                new_data.append((r, g, b, 0))
            else:
                new_data.append(item)
        img.putdata(new_data)
        if args.backup and not Path(str(path) + ".bak").exists():
            path.rename(str(path) + ".bak")
        img.save(path, "PNG")
        count += 1
        print(f"已处理: {path.name}")
    print(f"共处理 {count} 个文件。")


if __name__ == "__main__":
    main()
