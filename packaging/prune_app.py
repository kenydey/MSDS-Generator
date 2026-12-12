# -*- coding: utf-8 -*-
"""裁剪 PyInstaller 产物中由可选科学计算依赖误带入的巨型包。

当前应用不使用 PyTorch / ONNX Runtime / gRPC；它们经由 scipy 的可选
array-api 兼容层被 PyInstaller 收集，会额外占用约 420 MB。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

PRUNE_NAMES = {
    "torch",
    "torchgen",
    "functorch",
    "onnxruntime",
    "grpc",
    "grpc_tools",
    "google",
    "lightning",
    "pytorch_lightning",
    "lightning_fabric",
    "torchmetrics",
    "nvidia",
}
PRUNE_PREFIXES = (
    "torch-",
    "onnxruntime-",
    "grpc-",
    "google_api_core-",
    "opentelemetry",
)


def main() -> int:
    app_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/MSDSGenerator")
    if not app_dir.is_dir():
        print(f"App directory not found: {app_dir}", file=sys.stderr)
        return 1
    removed = 0
    for child in list(app_dir.iterdir()):
        if not child.is_dir():
            continue
        if child.name in PRUNE_NAMES or child.name.startswith(PRUNE_PREFIXES):
            size = sum(f.stat().st_size for f in child.rglob("*") if f.is_file())
            shutil.rmtree(child, ignore_errors=True)
            removed += size
            print(f"removed {child.name} ({size / 1048576:.1f} MB)")
    print(f"pruned {removed / 1048576:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
