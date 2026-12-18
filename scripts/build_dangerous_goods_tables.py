# -*- coding: utf-8 -*-
"""从原始 PDF 重建 UN DGL 与 ADR 2025 Table A（使用 PyMuPDF 的列结构）。

来源：
- 03b_DGL.pdf：UN Model Regulations 第 3 部分危险货物一览表
- adr-2025-dangerous-goods-road-english-vol-1.pdf：ADR 2025 Table A

输出：
- chemical_database/un_dgl_source.json
- chemical_database/adr_table_a_2025.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database"


def clean(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if s.endswith("!"):
        s = s[:-1].rstrip()
    return s


def parse_un_dgl(path: Path) -> List[Dict[str, Any]]:
    doc = fitz.open(str(path))
    rows: List[Dict[str, Any]] = []
    for page_index, page in enumerate(doc):
        tables = page.find_tables()
        for table in tables.tables:
            data = table.extract()
            for row in data:
                if not row or len(row) < 11:
                    continue
                un = clean(row[0])
                if not re.fullmatch(r"\d{4}", un):
                    continue
                rows.append({
                    "un": un,
                    "name_desc": clean(row[1]),
                    "class_div": clean(row[2]),
                    "subsidiary": clean(row[3]),
                    "packing_group": clean(row[4]),
                    "special_prov": clean(row[5]),
                    "limited_qty": clean(row[6]),
                    "packing_inst": clean(row[7]),
                    "ibc_inst": clean(row[8]),
                    "tank_inst": clean(row[9]),
                    "tank_special": clean(row[10]),
                    "source_page": page_index + 1,
                })
    doc.close()
    return rows


def _adr_table(doc: fitz.Document):  # type: ignore[no-untyped-def]
    left: List[Dict[str, Any]] = []
    right: List[Dict[str, Any]] = []
    for page_index, page in enumerate(doc):
        for table in page.find_tables().tables:
            data = table.extract()
            if not data:
                continue
            header = " ".join(clean(x).lower() for x in data[0])
            if "un no." in header and "class" in header and "name and description" in header:
                for row in data:
                    if not row or len(row) < 14:
                        continue
                    un = clean(row[0])
                    if not re.fullmatch(r"\d{4}", un):
                        continue
                    left.append({
                        "un": un,
                        "name_desc": clean(row[1]),
                        "class": clean(row[2]),
                        "class_code": clean(row[3]),
                        "packing_group": clean(row[4]),
                        "labels": clean(row[5]),
                        "special_prov": clean(row[6]),
                        "limited_qty": clean(row[7]),
                        "excepted_qty": clean(row[8]),
                        "packing_inst": clean(row[9]),
                        "special_packing": clean(row[10]),
                        "mixed_packing": clean(row[11]),
                        "portable_tank": clean(row[12]),
                        "portable_tank_special": clean(row[13]),
                        "source_page": page_index + 1,
                    })
            elif "adr tank" in header:
                for row in data:
                    if not row or len(row) < 11:
                        continue
                    un = clean(row[9])
                    if not re.fullmatch(r"\d{4}", un):
                        continue
                    right.append({
                        "un": un,
                        "name_desc_right": clean(row[10]),
                        "adr_tank": clean(row[0]),
                        "adr_tank_special": clean(row[1]),
                        "tank_vehicle": clean(row[2]),
                        "transport_category": clean(row[3]),
                        "transport_packages": clean(row[4]),
                        "transport_bulk": clean(row[5]),
                        "loading": clean(row[6]),
                        "operation": clean(row[7]),
                        "hazard_id": clean(row[8]),
                        "source_page_right": page_index + 1,
                    })
    return left, right


def parse_adr(path: Path) -> List[Dict[str, Any]]:
    doc = fitz.open(str(path))
    # Table A starts at 0-based page 298 and ends before Chapter 3.3 at 0-based 608.
    sub = fitz.open()
    sub.insert_pdf(doc, from_page=298, to_page=607)
    left, right = _adr_table(sub)
    sub.close()
    doc.close()
    # pair by UN; duplicates are variants in source order
    from collections import defaultdict, deque
    by_un: Dict[str, deque] = defaultdict(deque)
    for row in right:
        by_un[row["un"]].append(row)
    merged: List[Dict[str, Any]] = []
    for row in left:
        queue = by_un.get(row["un"])
        if not queue:
            continue
        rr = queue.popleft()
        merged.append({**row, **{k: v for k, v in rr.items() if k != "un"}})
    return merged


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--un-pdf", default=str(Path.home() / "Downloads" / "__Internal__+HR" / "03b_DGL.pdf"))
    ap.add_argument("--adr-pdf", default=str(Path.home() / "Downloads" / "__Internal__+HR" / "adr-2025-dangerous-goods-road-english-vol-1.pdf"))
    args = ap.parse_args()

    un_rows = parse_un_dgl(Path(args.un_pdf))
    un_payload = {
        "source": "UN Model Regulations Part 3 Dangerous Goods List（用户提供 03b_DGL.pdf，PyMuPDF 表格解析）",
        "version": "source PDF metadata 2004；条目至 UN 3468，使用前确认版本",
        "note": "按原表 11 列重建；不采用之前错位的 un_dgl_11cols.json。",
        "rows": un_rows,
    }
    (OUT / "un_dgl_source.json").write_text(json.dumps(un_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    adr_rows = parse_adr(Path(args.adr_pdf))
    adr_payload = {
        "source": "ADR 2025 Table A: Dangerous Goods List（用户提供 adr-2025-dangerous-goods-road-english-vol-1.pdf，PyMuPDF 表格解析）",
        "version": "ADR 2025（applicable as from 1 January 2025）",
        "effective_date": "2025-01-01",
        "note": "左页 14 列 + 右页 9 列合并；同一 UN 的多个 PG/条目保留为多行。",
        "rows": adr_rows,
    }
    (OUT / "adr_table_a_2025.json").write_text(json.dumps(adr_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 供 transport_service 的 ADR 模式查询的标准化道路表。
    mode_rows = []
    for r in adr_rows:
        mode_rows.append({
            "un": r.get("un", ""), "name_en": r.get("name_desc", ""), "psn": r.get("name_desc", ""),
            "name_cn": "", "class": r.get("class", ""), "classification_code": r.get("class_code", ""),
            "pg": r.get("packing_group", ""), "labels": r.get("labels", ""),
            "special_provisions": r.get("special_prov", ""),
            "limited_quantity": r.get("limited_qty", ""), "excepted_quantity": r.get("excepted_qty", ""),
            "packing_instruction": r.get("packing_inst", ""),
            "special_packing": r.get("special_packing", ""),
            "mixed_packing": r.get("mixed_packing", ""),
            "portable_tank": r.get("portable_tank", ""),
            "portable_tank_special": r.get("portable_tank_special", ""),
            "adr_tank": r.get("adr_tank", ""), "adr_tank_special": r.get("adr_tank_special", ""),
            "tank_vehicle": r.get("tank_vehicle", ""),
            "transport_category": r.get("transport_category", ""),
            "transport_packages": r.get("transport_packages", ""),
            "transport_bulk": r.get("transport_bulk", ""),
            "loading": r.get("loading", ""), "operation": r.get("operation", ""),
            "hazard_id": r.get("hazard_id", ""), "source_page": r.get("source_page", ""),
        })
    mode = {
        "mode": "adr", "authority": "ADR 2025", "version": "2025",
        "effective_date": "2025-01-01", "status": "complete",
        "note": "ADR 2025 Table A；供欧洲道路运输参考，不等于中国 JT/T 617。",
        "rows": mode_rows,
    }
    blob = json.dumps(mode, ensure_ascii=False, indent=2)
    mode["checksum"] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    modes_dir = OUT / "transport_modes"
    modes_dir.mkdir(exist_ok=True)
    (modes_dir / "adr.json").write_text(json.dumps(mode, ensure_ascii=False, indent=2), encoding="utf-8")

    print("UN DGL rows", len(un_rows), "unique UN", len({r["un"] for r in un_rows}))
    print("ADR Table A rows", len(adr_rows), "unique UN", len({r["un"] for r in adr_rows}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
