# -*- coding: utf-8 -*-
"""提取 ADR 2025 2.2.52.4 有机过氧化物表，建立 UN 3101–3120 映射。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
PART2 = ROOT / "chemical_database" / "adr_2025_part2.json"
OUT = ROOT / "chemical_database" / "adr_2025_organic_peroxides.json"


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def un_type_phase(un: str) -> Dict[str, str]:
    m = re.match(r"^31(0[1-9]|1[0-9]|20)$", clean(un))
    if not m:
        return {"type": "", "phase": ""}
    n = int(un)
    idx = (n - 3101) % 10
    return {
        "type": "BCDEF"[idx // 2],
        "phase": "liquid" if idx % 2 == 0 else "solid",
    }


def main() -> int:
    payload = json.loads(PART2.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for table in payload.get("tables") or []:
        page = table.get("page")
        if not (196 <= page <= 204):
            continue
        table_rows = table.get("rows") or []
        if not table_rows:
            continue
        labels = [clean(r[0]) for r in table_rows if r]
        data_by_label: Dict[str, List[str]] = {}
        for r in table_rows:
            label = clean(r[0]) if r else ""
            if label:
                data_by_label[label] = [clean(x) for x in r[1:]]
        names = data_by_label.get("ORGANIC PEROXIDE") or []
        if not names:
            continue
        max_cols = max(len(v) for v in data_by_label.values())
        last_name = ""
        for idx in range(max_cols):
            name = names[idx] if idx < len(names) else ""
            if name in ('"', "''", ""):
                name = last_name
            else:
                last_name = name
            def get(label: str) -> str:
                values = data_by_label.get(label) or []
                return values[idx] if idx < len(values) else ""
            un = get("Number (Generic entry)")
            if not name:
                continue
            info = un_type_phase(un)
            rows.append({
                "organic_peroxide": name,
                "concentration": get("Concentration (%)"),
                "un": un,
                "type": info["type"],
                "phase": info["phase"],
                "packing_method": get("Packing Method"),
                "control_temp_c": get("Control temperature (°C)"),
                "emergency_temp_c": get("Emergency temperature (°C)"),
                "diluent_a": get("Diluent type A (%)"),
                "diluent_b": get("Diluent type B 1) (%)"),
                "inert_solid": get("Inert solid (%)"),
                "water": get("Water"),
                "subsidiary_risks": get("Subsidiary hazards and remarks"),
                "source_page": page,
            })
    # 去重（同一条目可能跨页/重复）
    seen = set()
    unique = []
    for r in rows:
        key = (r["organic_peroxide"], r["concentration"], r["un"], r["packing_method"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(r)
    data = {
        "source": "ADR 2025 2.2.52.4 Table of organic peroxides",
        "version": "ADR 2025",
        "note": "UN 3101–3110 为无温度控制；3111–3120 为温度控制；类型 B–F。",
        "rows": unique,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rows", len(unique), "un", len({r["un"] for r in unique}), "written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
