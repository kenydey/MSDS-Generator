# -*- coding: utf-8 -*-
"""提取 ADR 2025 Class 7 2.2.7.2.4/2.2.7.2.5 包装分类文本与表格。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
PART2 = ROOT / "chemical_database" / "adr_2025_part2.json"
OUT = ROOT / "chemical_database" / "adr_2025_class7_package.json"

SECTIONS = ["2.2.7.2.4", "2.2.7.2.5", "2.2.7.2.6"]


def main() -> int:
    data = json.loads(PART2.read_text(encoding="utf-8"))
    paragraphs = data.get("paragraphs") or []
    out: Dict[str, Any] = {
        "source": "ADR 2025 2.2.7.2.4 / 2.2.7.2.5 / 2.2.7.2.6",
        "version": "ADR 2025",
        "sections": {},
        "tables": [],
        "missing_sections": [],
    }
    for prefix in SECTIONS:
        rows = [
            {"id": p.get("id"), "page": p.get("page"), "text": p.get("text")}
            for p in paragraphs
            if str(p.get("id") or "") == prefix or str(p.get("id") or "").startswith(prefix + ".")
        ]
        if not rows:
            out["missing_sections"].append(prefix)
        out["sections"][prefix] = rows
    out["tables"] = [
        t for t in data.get("tables") or [] if 240 <= int(t.get("page") or 0) <= 248
    ]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("sections", {k: len(v) for k, v in out["sections"].items()},
          "tables", len(out["tables"]), "missing", out["missing_sections"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
