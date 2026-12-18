# -*- coding: utf-8 -*-
"""解析 ADR 2025 Volume I Part 2（分类规则）。

输出：
- chemical_database/adr_2025_part2.json

结构：
- pages：每页清洗后的文本；
- paragraphs：按 2.x.x.x 编号切分的段落；
- tables：PyMuPDF 检测到的表格；
- precedence：2.1.3.5.3 优先顺序的结构化列表；
- class_criteria：2.2.1 ~ 2.2.9 的段落/标题索引。

来源：用户提供的 adr-2025-dangerous-goods-road-english-vol-1.pdf。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_part2.json"
DEFAULT_PDF = Path.home() / "Downloads" / "__Internal__+HR" / "adr-2025-dangerous-goods-road-english-vol-1.pdf"

# PDF 1-based pages：Part 2 从第 121 页到第 286 页（Part 3 从 287 开始）。
START_PAGE = 121
END_PAGE = 286

PARA_RE = re.compile(r"^(2(?:\.\d+){1,5})(?=\s|$)\s*(.*)$")


def clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", (line or "").replace("\u00a0", " ")).strip()


def clean_page_text(text: str) -> str:
    lines = []
    for raw in (text or "").splitlines():
        line = clean_line(raw)
        if not line:
            continue
        if re.fullmatch(r"-\s*\d+\s*-", line):
            continue
        if line.startswith("Copyright ©"):
            continue
        if line in ("PART 2",):
            continue
        lines.append(line)
    return "\n".join(lines)


def extract_paragraphs(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    paragraphs: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None

    def flush():
        nonlocal current
        if current is not None:
            current["text"] = re.sub(r"\s+", " ", current["text"]).strip()
            if current["text"]:
                paragraphs.append(current)
        current = None

    for page in pages:
        for line in page["text"].splitlines():
            m = PARA_RE.match(line)
            if m:
                flush()
                current = {
                    "id": m.group(1),
                    "chapter": ".".join(m.group(1).split(".")[:2]),
                    "text": clean_line(m.group(2)),
                    "page": page["page"],
                }
            elif current is not None:
                current["text"] += " " + line
    flush()
    return paragraphs


def extract_tables(doc: fitz.Document, start: int, end: int) -> List[Dict[str, Any]]:
    tables: List[Dict[str, Any]] = []
    for page_number in range(start, end + 1):
        page = doc[page_number - 1]
        old_rotation = page.rotation
        if page_number == 127:
            page.set_rotation(90)
        try:
            found = page.find_tables()
        except Exception:
            page.set_rotation(old_rotation)
            continue
        for table in found.tables:
            rows = table.extract()
            if not rows or len(rows) < 2 or len(rows[0]) < 2:
                continue
            clean_rows = []
            for row in rows:
                cells = [clean_line(x if x is not None else "") for x in row]
                if any(cells):
                    clean_rows.append(cells)
            if len(clean_rows) < 2:
                continue
            tables.append({
                "page": page_number,
                "rows": clean_rows,
                "row_count": len(clean_rows),
                "col_count": max(len(r) for r in clean_rows),
                "rotated": page_number == 127,
            })
        page.set_rotation(old_rotation)
    return tables


def extract_precedence(paragraphs: List[Dict[str, Any]]) -> Dict[str, Any]:
    target = next((p for p in paragraphs if p["id"] == "2.1.3.5.3"), None)
    if not target:
        return {"source": "2.1.3.5.3", "items": []}
    text = target["text"]
    # 按 (a) ... (i) 打散；保留原始字母和原文，后续规则可人工复核。
    parts = re.split(r"\(\s*([a-z])\s*\)\s*", text)
    items: List[Dict[str, Any]] = []
    for i in range(1, len(parts), 2):
        letter = parts[i]
        body = parts[i + 1].strip() if i + 1 < len(parts) else ""
        items.append({"letter": letter, "text": body})
    return {
        "source": "ADR 2025 2.1.3.5.3",
        "paragraph_id": "2.1.3.5.3",
        "items": items,
        "note": "原始顺序；Class 1/5.2/7 等仍需要专门输入/试验数据，不能仅由名称推导。",
    }


def _parse_class_pg(label: str):
    text = clean_line(label)
    m = re.match(r"^(\d+(?:\.\d+)?)\s*,\s*([IVX]+)(?:\s+([A-Z]+))?$", text)
    if not m:
        return "", "", ""
    return m.group(1), m.group(2), (m.group(3) or "").upper()


def _context_pg(cls: str, row_label: str, col_label: str) -> str:
    for label in (row_label, col_label):
        c, pg, _ = _parse_class_pg(label)
        if c == cls and pg:
            return pg
    return ""


def _pair(cls: str, pg: str, row_label: str, col_label: str) -> Dict[str, str]:
    return {
        "class": cls,
        "pg": pg or _context_pg(cls, row_label, col_label),
        "source": "ADR 2025 2.1.3.10",
    }


def _parse_precedence_cell(raw: str, row_label: str, col_label: str) -> Dict[str, Any]:
    text = clean_line(raw)
    if not text:
        return {"raw": "", "winner": None}
    text = re.sub(r"\s+a$", "", text).strip()
    text = re.sub(r"^(\d+(?:\.\d+)?)\.([IVX]+)$", r"\1, \2", text)
    if "SOL LIQ" in text:
        rest = text.split("SOL LIQ", 1)[1].strip()
        pairs = re.findall(r"(\d+(?:\.\d+)?)(?:\s*,\s*([IVX]+))?", rest)
        if len(pairs) >= 2:
            solid = _pair(pairs[0][0], pairs[0][1], row_label, col_label)
            liquid = _pair(pairs[-1][0], pairs[-1][1], row_label, col_label)
            return {"raw": clean_line(raw), "solid": solid, "liquid": liquid, "winner": None}
    m = re.match(r"^(\d+(?:\.\d+)?)(?:\s*,\s*([IVX]+))?", text)
    if m:
        return {
            "raw": clean_line(raw),
            "winner": _pair(m.group(1), m.group(2) or "", row_label, col_label),
        }
    return {"raw": clean_line(raw), "winner": None}


def extract_precedence_matrix(doc: fitz.Document) -> Dict[str, Any]:
    # 该表在 PDF 中是横向排版的，必须旋转 90° 后才能按正常行列解析。
    page = doc[126]
    old_rotation = page.rotation
    page.set_rotation(90)
    try:
        tables = page.find_tables().tables
        if not tables:
            return {"page": 127, "columns": [], "rows": [], "cells": {}}
        data = tables[0].extract()
    finally:
        page.set_rotation(old_rotation)
    if not data or len(data) < 2:
        return {"page": 127, "columns": [], "rows": [], "cells": {}}
    columns = [clean_line(x) for x in data[0][1:]]
    rows: List[str] = []
    cells: Dict[str, Dict[str, Any]] = {}
    for raw_row in data[1:]:
        if not raw_row:
            continue
        row_label = clean_line(raw_row[0])
        if not row_label:
            continue
        rows.append(row_label)
        row_cells: Dict[str, Any] = {}
        for idx, col in enumerate(columns, start=1):
            raw = raw_row[idx] if idx < len(raw_row) else ""
            row_cells[col] = _parse_precedence_cell(raw, row_label, col)
        cells[row_label] = row_cells
    return {
        "page": 127,
        "source": "ADR 2025 2.1.3.10 Table of precedence of hazards",
        "columns": columns,
        "rows": rows,
        "cells": cells,
        "note": "SOL/LIQ 分别对应固体/液体；a 为原表脚注标记；6.1 的 DERMAL/ORAL/INHAL 保留原始标签。",
    }


def build(pdf: Path) -> Dict[str, Any]:
    doc = fitz.open(str(pdf))
    pages: List[Dict[str, Any]] = []
    for page_number in range(START_PAGE, END_PAGE + 1):
        text = clean_page_text(doc[page_number - 1].get_text())
        pages.append({"page": page_number, "text": text})
    paragraphs = extract_paragraphs(pages)
    tables = extract_tables(doc, START_PAGE, END_PAGE)
    precedence = extract_precedence(paragraphs)
    precedence_matrix = extract_precedence_matrix(doc)

    # ADR 的类编号不是简单的 2.2.4/2.2.5/2.2.6：
    # Class 4.1/4.2/4.3 用 2.2.41/42/43，Class 5.1/5.2 用 2.2.51/52，
    # Class 6.1/6.2 用 2.2.61/62。
    class_map = {
        "1": "2.2.1", "2": "2.2.2", "3": "2.2.3",
        "4.1": "2.2.41", "4.2": "2.2.42", "4.3": "2.2.43",
        "5.1": "2.2.51", "5.2": "2.2.52",
        "6.1": "2.2.61", "6.2": "2.2.62",
        "7": "2.2.7", "8": "2.2.8", "9": "2.2.9",
    }
    class_criteria = {}
    for cls_num, pid in class_map.items():
        class_paragraphs = [p for p in paragraphs if p["id"] == pid or p["id"].startswith(pid + ".")]
        heading_pages = [
            p["page"] for p in class_paragraphs
            if p["id"] == pid and re.search(r"\bClass\b", p["text"][:120])
        ]
        class_criteria[cls_num] = {
            "class": cls_num,
            "paragraph_prefix": pid,
            "paragraphs": len(class_paragraphs),
            "start_page": min(heading_pages) if heading_pages else min((p["page"] for p in class_paragraphs), default=None),
            "end_page": max((p["page"] for p in class_paragraphs), default=None),
        }

    doc.close()
    return {
        "source": "ADR 2025 Volume I, Part 2 — Classification procedures, test methods and criteria",
        "version": "ADR 2025",
        "effective_date": "2025-01-01",
        "pdf": str(pdf),
        "pages": pages,
        "paragraphs": paragraphs,
        "tables": tables,
        "precedence": precedence,
        "precedence_matrix": precedence_matrix,
        "class_criteria": class_criteria,
        "note": "Part 2 文本/规则索引；不是完整分类算法。Class 1/5.2/7 等仍需试验数据或主管机关批准。",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=str(DEFAULT_PDF))
    args = ap.parse_args()
    data = build(Path(args.pdf))
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("pages", len(data["pages"]))
    print("paragraphs", len(data["paragraphs"]))
    print("tables", len(data["tables"]))
    print("precedence items", len(data["precedence"]["items"]))
    print("precedence matrix", len(data["precedence_matrix"].get("rows") or []), "rows")
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
