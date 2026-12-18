# -*- coding: utf-8 -*-
"""提取 ADR 2025 2.2.62.1.4.1 Category A 指示性病原体清单。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_infectious_pathogens.json"
PDF = Path.home() / "Downloads" / "__Internal__+HR" / "adr-2025-dangerous-goods-road-english-vol-1.pdf"


def rows_from_page(doc: fitz.Document, page_number: int, un: str, host: str) -> List[Dict[str, Any]]:
    text = doc[page_number - 1].get_text()
    # 只取该 UN 段落之后的文本，避免把页眉/类别说明混入。
    idx = text.find(un)
    if idx < 0:
        return []
    body = text[idx + len(un):]
    # 到下一个 UN / 章节号 / 页脚之前截断。
    stop = re.search(r"\n\s*(?:UN No\.|2\.2\.|a\s*$)", body, re.M)
    if stop:
        body = body[:stop.start()]
    rows: List[Dict[str, Any]] = []
    for raw in body.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if line.startswith("Infectious substances") or line in ("Microorganism", "only", "affecting humans", "affecting animals"):
            continue
        if line.startswith("UN No."):
            continue
        cultures = "cultures only" in line.lower()
        name = re.sub(r"\s*\(cultures only\)\s*a?\s*$", "", line, flags=re.I).strip().rstrip(" a").strip()
        if not name or len(name) < 3:
            continue
        rows.append({
            "pathogen": name,
            "category": "A",
            "host": host,
            "un": un,
            "cultures_only": cultures,
            "source_page": page_number,
            "source_paragraph": "2.2.62.1.4.1",
        })
    return rows


def main() -> int:
    doc = fitz.open(str(PDF))
    human = rows_from_page(doc, 220, "UN No. 2814", "human")
    animal = rows_from_page(doc, 221, "UN No. 2900", "animal")
    doc.close()
    payload = {
        "source": "ADR 2025 2.2.62.1.4.1 indicative examples",
        "version": "ADR 2025",
        "note": "Category A 指示性清单；Category B 适用于不符合 A 的感染性物质（UN 3373）。",
        "rows": human + animal,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("human", len(human), "animal", len(animal), "total", len(human) + len(animal))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
