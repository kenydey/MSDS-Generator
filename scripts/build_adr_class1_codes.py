# -*- coding: utf-8 -*-
"""提取 ADR 2025 2.2.1.1.4 附近 Class 1 分类代码 → UN 条目表。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
PART2 = ROOT / "chemical_database" / "adr_2025_part2.json"
OUT = ROOT / "chemical_database" / "adr_2025_class1_codes.json"


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def split_entries(text: str) -> List[Dict[str, str]]:
    text = clean(text)
    # 以 4 位 UN 号为边界拆分。
    parts = re.split(r"\s+(?=\d{4}\s)", text)
    out = []
    for part in parts:
        m = re.match(r"^(\d{4})\s+(.*)$", part.strip())
        if m:
            out.append({"un": m.group(1), "name": clean(m.group(2))})
    return out


def main() -> int:
    data = json.loads(PART2.read_text(encoding="utf-8"))
    table = next((t for t in data.get("tables") or [] if t.get("page") == 143), None)
    rows = []
    if table:
        for r in table.get("rows") or []:
            if not r or len(r) < 2:
                continue
            code = clean(r[0])
            if code == "Classification code (see 2.2.1.1.4)":
                continue
            entries = split_entries(r[1])
            if code:
                m = re.match(r"^(1\.\d)([A-Z])$", code)
                division = m.group(1) if m else ""
                group = m.group(2) if m else ""
            else:
                division = ""
                group = ""
            rows.append({
                "classification_code": code,
                "division": division,
                "compatibility_group": group,
                "entries": entries,
                "notes": clean(r[1]) if not entries else "",
                "source_page": 143,
                "source_paragraph": "2.2.1.1.4 / 2.2.1.3",
            })
    payload = {
        "source": "ADR 2025 Part 2, classification codes for Class 1",
        "version": "ADR 2025",
        "note": "分类代码 = 项别 + 配装组；试验系列 1–8 的详细判据在 UN Manual of Tests and Criteria，不在本表。",
        "rows": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("codes", len(rows), "with entries", sum(bool(r["entries"]) for r in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
