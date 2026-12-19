# -*- coding: utf-8 -*-
"""解析 ADR 2025 Chapter 3.3 特殊规定并关联 Table A 使用情况。"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

import fitz

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
PDF = Path.home() / "Downloads" / "__Internal__+HR" / "adr-2025-dangerous-goods-road-english-vol-1.pdf"
TABLE = DB / "adr_table_a_2025.json"
OUT = DB / "adr_2025_special_provisions.json"


def clean_line(line: str) -> str:
    s = line.strip().replace("\xa0", " ")
    if re.fullmatch(r"-\s*\d+\s*-", s):
        return ""
    return re.sub(r"\s+", " ", s).strip()


def main() -> int:
    doc = fitz.open(str(PDF))
    provisions: Dict[str, Dict[str, Any]] = {}
    current: str | None = None
    for pno in range(609, 663):
        page = doc[pno - 1]
        # 只把左栏（x0 < 160）的独立数字当作特殊规定编号；表格单元格中的
        # 数字（如 581/582 的混合物表里的 63）不能误当新条款。
        for block in page.get_text("dict").get("blocks", []):
            for line_block in block.get("lines", []):
                line = clean_line("".join(sp.get("text", "") for sp in line_block.get("spans", [])))
                if not line:
                    continue
                x0 = float(line_block.get("bbox", (999, 0, 0, 0))[0])
                if x0 < 160 and re.fullmatch(r"\d{1,3}", line):
                    current = line
                    provisions.setdefault(current, {"id": current, "text": "", "page": pno})
                    continue
                if current:
                    provisions[current]["text"] += (" " if provisions[current]["text"] else "") + line
    for item in provisions.values():
        item["text"] = re.sub(r"\s+", " ", item["text"]).strip()

    table = json.loads(TABLE.read_text(encoding="utf-8"))
    used: Dict[str, Counter] = defaultdict(Counter)
    aliases: Dict[str, str] = {}
    for row in table.get("rows") or []:
        un = str(row.get("un") or "")
        for token in str(row.get("special_prov") or "").split():
            used[token][un] += 1
            if not token.isdigit():
                base = re.match(r"^(\d+)", token)
                if base and base.group(1) in provisions:
                    aliases[token] = base.group(1)
    for token, counter in used.items():
        target = token if token in provisions else aliases.get(token)
        if target and target in provisions:
            provisions[target].setdefault("used_by", [])
            for un in sorted(counter):
                if un not in provisions[target]["used_by"]:
                    provisions[target]["used_by"].append(un)
            provisions[target].setdefault("used_by_rows", 0)
            provisions[target]["used_by_rows"] += sum(counter.values())
            if target != token:
                provisions[target].setdefault("aliases", [])
                if token not in provisions[target]["aliases"]:
                    provisions[target]["aliases"].append(token)
    missing = sorted(token for token in used if token not in provisions and token not in aliases)
    payload = {
        "source": "ADR 2025 Chapter 3.3 (English volume I, PDF pages 609-662)",
        "version": "ADR 2025",
        "note": "特殊规定仅保存官方原文和 Table A 使用关系；自动规则只能执行能从原文明确判定的条款。",
        "provisions": provisions,
        "aliases": aliases,
        "used_count": len(used),
        "missing_used": missing,
        "quality": {
            "parsed": len(provisions),
            "used_ids": len(used),
            "missing_used": len(missing),
            "with_text": sum(1 for x in provisions.values() if x.get("text")),
        },
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload["quality"], ensure_ascii=False, indent=2))
    print("missing", missing[:50])
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
