# -*- coding: utf-8 -*-
"""建立 ADR 2025 Class 9 Table A 的完整名称/别名/UN/多变体索引。"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
TABLE_A = ROOT / "chemical_database" / "adr_table_a_2025.json"
BILINGUAL = ROOT / "chemical_database" / "transport_modes" / "adr.json"
OUT = ROOT / "chemical_database" / "adr_2025_class9_index.json"


def norm(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]+", " ", str(value or "").upper()).strip()


def aliases(name: str, name_cn: str = "") -> List[str]:
    out: List[str] = []

    def add(value: str) -> None:
        value = str(value or "").strip(" ,;()")
        if value and value not in out:
            out.append(value)

    add(name)
    add(name_cn)
    # "A or B" 变体
    for part in re.split(r"\s+or\s+", name, flags=re.I):
        add(part)
    # 括号中的别名：ZINC DITHIONITE (ZINC HYDROSULPHITE)
    for inner in re.findall(r"\(([^)]+)\)", name):
        add(inner)
        for part in re.split(r",", inner):
            add(part)
    # 去掉括号后的基础名称
    add(re.sub(r"\([^)]*\)", "", name).strip(" ,;"))
    return out


def main() -> int:
    table = json.loads(TABLE_A.read_text(encoding="utf-8"))
    bilingual = json.loads(BILINGUAL.read_text(encoding="utf-8"))
    cn_rows = [r for r in bilingual.get("rows") or [] if str(r.get("class") or "") == "9"]
    rows: List[Dict[str, Any]] = []
    for row in table.get("rows") or []:
        if str(row.get("class") or "") != "9":
            continue
        un = str(row.get("un") or "")
        name = str(row.get("name_desc") or "")
        cn = ""
        for c in cn_rows:
            if str(c.get("un") or "") == un and str(c.get("name_en") or "").strip() == name.strip():
                cn = str(c.get("name_cn") or "")
                break
        if not cn:
            cn = next((str(c.get("name_cn") or "") for c in cn_rows
                       if str(c.get("un") or "") == un), "")
        rows.append({
            "un": un,
            "name": name,
            "name_cn": cn,
            "aliases": aliases(name, cn),
            "classification_code": row.get("class_code"),
            "packing_group": row.get("packing_group"),
            "labels": row.get("labels"),
            "special_prov": row.get("special_prov"),
            "special_provisions": [x for x in str(row.get("special_prov") or "").split() if x],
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
    by_un: Dict[str, List[int]] = defaultdict(list)
    by_name: Dict[str, List[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        by_un[row["un"]].append(i)
        for alias in row["aliases"]:
            by_name[norm(alias)].append(i)
    payload = {
        "source": "ADR 2025 Table A Class 9 + ADR bilingual names",
        "version": "ADR 2025",
        "note": "按名称/别名/UN 建立索引；同一 UN 可有液体、固体或温度变体。",
        "rows": rows,
        "by_un": dict(by_un),
        "by_name": {k: sorted(set(v)) for k, v in by_name.items()},
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rows", len(rows), "name keys", len(by_name), "written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
