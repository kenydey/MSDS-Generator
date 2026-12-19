# -*- coding: utf-8 -*-
"""P6 transport golden 与关键回归测试入口。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = [
    "tests/test_transport_golden.py",
    "tests/test_multimodal_transport.py",
    "tests/test_class7_class8_flow.py",
    "tests/test_un_manual_class1_rules.py",
    "tests/test_adr_special_provisions.py",
    "tests/test_dangerous_goods_tables.py",
    "tests/test_transport_modal_data.py",
    "tests/test_transport_classification_engine.py",
    "tests/test_classification_engine.py",
]


def main() -> int:
    full = "--full" in sys.argv[1:]
    targets = ["tests"] if full else TARGETS
    print("P6 regression:", "full suite" if full else f"{len(targets)} targeted files")
    return subprocess.call([sys.executable, "-m", "pytest", *targets, "-q"], cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
