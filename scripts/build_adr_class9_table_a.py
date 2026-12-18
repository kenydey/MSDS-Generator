# -*- coding: utf-8 -*-
"""从 ADR 2025 Table A 中提取 Class 9 条目。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
TABLE_A = ROOT / "chemical_database" / "adr_table_a_2025.json"
OUT = ROOT / "chemical_database" / "adr_2025_class9_table_a.json"


def main() -> int:
    data = json.loads(TABLE_A.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for row in data.get("rows") or []:
        if str(row.get("class") or "") != "9":
            continue
        rows.append({
            "un": row.get("un"),
            "name": row.get("name_desc"),
            "class": "9",
            "classification_code": row.get("class_code"),
            "packing_group": row.get("packing_group"),
            "labels": row.get("labels"),
            "special_prov": row.get("special_prov"),
            "limited_qty": row.get("limited_qty"),
            "excepted_qty": row.get("excepted_qty"),
            "packing_inst": row.get("packing_inst"),
            "special_packing": row.get("special_packing"),
            "mixed_packing": row.get("mixed_packing"),
            "portable_tank": row.get("portable_tank"),
            "adr_tank": row.get("adr_tank"),
            "transport_category": row.get("transport_category"),
            "hazard_id": row.get("hazard_id"),
            "source_page": row.get("source_page"),
        })
    payload = {
        "source": "ADR 2025 Table A, Class 9 rows",
        "version": "ADR 2025",
        "note": "Table A 中 Class 9 的完整 51 行；M1-M11 分类代码保留。",
        "rows": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rows", len(rows), "codes", sorted({r["classification_code"] for r in rows}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
