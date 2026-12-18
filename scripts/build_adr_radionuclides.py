# -*- coding: utf-8 -*-
"""提取 ADR 2025 Table 2.2.7.2.2.1 具体核素 A1/A2 表。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_radionuclides.json"
PDF = Path.home() / "Downloads" / "__Internal__+HR" / "adr-2025-dangerous-goods-road-english-vol-1.pdf"


def parse_value(text: str) -> Any:
    text = text.strip()
    if text.lower().startswith("unlimited"):
        return "Unlimited"
    m = re.match(r"^(\d+(?:\.\d+)?)[x×]10(-?\d+)$", text.replace(" ", ""))
    if m:
        return float(m.group(1)) * (10 ** int(m.group(2)))
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def main() -> int:
    doc = fitz.open(str(PDF))
    rows: List[Dict[str, Any]] = []
    for page_number in range(228, 238):
        text = doc[page_number - 1].get_text()
        lines = [re.sub(r"\s+", " ", raw).strip() for raw in text.splitlines()]
        i = 0
        while i < len(lines):
            m = re.match(r"^([A-Z][a-z]?-\d+[a-z]?(?:\s*\([^)]*\))?)$", lines[i])
            if not m:
                i += 1
                continue
            name = m.group(1)
            tokens: List[str] = []
            j = i + 1
            while j < len(lines) and len(tokens) < 4:
                if re.match(r"^[A-Z][a-z]?-\d+[a-z]?(?:\s*\([a-z]\))?$", lines[j]):
                    break
                found = re.findall(r"Unlimited|\d+(?:\.\d+)?\s*[x×]\s*10\s*-?\d+|\d+(?:\.\d+)?", lines[j], re.I)
                tokens.extend(found)
                j += 1
            if len(tokens) >= 4:
                values = [parse_value(t) for t in tokens[:4]]
                if all(v is not None for v in values):
                    rows.append({
                        "radionuclide": name,
                        "a1_tbq": values[0],
                        "a2_tbq": values[1],
                        "exempt_concentration_bq_g": values[2],
                        "exempt_consignment_bq": values[3],
                        "source_page": page_number,
                        "source_table": "2.2.7.2.2.1",
                    })
            i = j
    doc.close()
    payload = {
        "source": "ADR 2025 Table 2.2.7.2.2.1",
        "version": "ADR 2025",
        "note": "个别核素 A1/A2；未列名核素使用 adr_2025_radioactive.json 的通用表。",
        "rows": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rows", len(rows), "written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
