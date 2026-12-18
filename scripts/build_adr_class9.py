# -*- coding: utf-8 -*-
"""提取 ADR 2025 2.2.9.3 Class 9 杂项条目 M1–M11。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
PART2 = ROOT / "chemical_database" / "adr_2025_part2.json"
OUT = ROOT / "chemical_database" / "adr_2025_class9_entries.json"

GROUPS = {
    "M1": "Substances which, on inhalation as fine dust, may endanger health",
    "M2": "Substances and articles which, in the event of fire, may form dioxins",
    "M3": "Substances evolving flammable vapour",
    "M4": "Lithium batteries and sodium ion batteries",
    "M5": "Life-saving appliances",
    "M6": "Environmentally hazardous substances, liquid",
    "M7": "Environmentally hazardous substances, solid",
    "M8": "Genetically modified micro-organisms and organisms",
    "M9": "Elevated temperature liquid",
    "M10": "Elevated temperature solid",
    "M11": "Other substances and articles presenting a danger during carriage",
}


def main() -> int:
    data = json.loads(PART2.read_text(encoding="utf-8"))
    chunks = [str(p.get("text") or "") for p in data.get("paragraphs") or []
              if str(p.get("id") or "").startswith("2.2.9.3")]
    text = " ".join(chunks)
    # 以 M1..M11 切分；只保留出现的组。
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"\bM(\d{1,2})\b", text)]
    rows: List[Dict[str, Any]] = []
    for idx, (pos, num) in enumerate(marks):
        end = marks[idx + 1][0] if idx + 1 < len(marks) else len(text)
        body = text[pos:end].strip()
        body = re.sub(r"^M\d{1,2}\s*", "", body).strip()
        uns = []
        for u in re.findall(r"\b(\d{4})\b", body):
            if u not in uns:
                uns.append(u)
        rows.append({
            "group": f"M{num}",
            "description": GROUPS.get(f"M{num}", ""),
            "un_numbers": uns,
            "raw": body,
            "source_paragraph": "2.2.9.3",
        })
    payload = {
        "source": "ADR 2025 2.2.9.3 List of entries",
        "version": "ADR 2025",
        "note": "M6/M7 为水生环境条目；M1–M11 的条文原文与 UN 号列表保留供后续规则细化。",
        "groups": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("groups", len(rows), "un", sum(len(r["un_numbers"]) for r in rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
