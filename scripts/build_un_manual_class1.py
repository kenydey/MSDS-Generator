# -*- coding: utf-8 -*-
"""解析 UN Manual of Tests and Criteria Rev.8 Part I 的 Class 1 試験 1-8 数据。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "un_manual_class1.json"
DEFAULT_PDF = Path.home() / "Downloads" / "ST_SG_AC.10_11_Rev.8e_WEB.pdf"

START_PAGE = 24
END_PAGE = 231


def clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", (line or "").replace("\u00a0", " ")).strip()


def clean_page(text: str) -> str:
    lines = []
    for raw in (text or "").splitlines():
        line = clean_line(raw)
        if not line:
            continue
        if re.fullmatch(r"-\s*\d+\s*-", line):
            continue
        if line.startswith("Copyright ©"):
            continue
        lines.append(line)
    return "\n".join(lines)


def extract_pages(doc: fitz.Document) -> List[Dict[str, Any]]:
    return [
        {"page": n, "text": clean_page(doc[n - 1].get_text())}
        for n in range(START_PAGE, END_PAGE + 1)
    ]


def extract_paragraphs(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    pattern = re.compile(r"^(\d{1,2}(?:\.\d+){1,5})(?=\s|$)\s*(.*)$")

    def flush() -> None:
        nonlocal current
        if current is not None:
            current["text"] = re.sub(r"\s+", " ", current["text"]).strip()
            if current["text"]:
                out.append(current)
        current = None

    for page in pages:
        for line in page["text"].splitlines():
            m = pattern.match(line)
            if m:
                flush()
                pid = m.group(1)
                current = {
                    "id": pid,
                    "section": pid.split(".")[0],
                    "text": clean_line(m.group(2)),
                    "page": page["page"],
                }
            elif current is not None:
                current["text"] += " " + line
    flush()
    return out


def extract_test_types(paragraphs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for p in paragraphs:
        if p["section"] not in {"11", "12", "13", "14", "15", "16", "17", "18"}:
            continue
        text = p["text"]
        m = re.search(r"^\s*Test\s+(\d+)\s*\(([a-z])\)(?:\s*\(([ivx]+)\))?\s*[:：]\s*(.*)$", text, re.I)
        if not m:
            continue
        n, letter, sub, name = m.group(1), m.group(2).upper(), (m.group(3) or "").upper(), clean_line(m.group(4))
        code = f"{n}({letter})" + (f"({sub})" if sub else "")
        key = (p["section"], code, p["id"])
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "test_series": n,
            "code": code,
            "name": name[:160],
            "paragraph": p["id"],
            "page": p["page"],
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=str(DEFAULT_PDF))
    args = ap.parse_args()
    doc = fitz.open(args.pdf)
    pages = extract_pages(doc)
    paragraphs = extract_paragraphs(pages)
    tests = extract_test_types(paragraphs)
    by_id = {p["id"]: p for p in paragraphs}
    for test in tests:
        prefix = str(test["paragraph"]) + "."
        criteria = []
        for p in paragraphs:
            if not str(p["id"]).startswith(prefix):
                continue
            text = str(p["text"])
            if "criteria" in text.lower() or "method of assessing" in text.lower():
                criteria.append({"id": p["id"], "page": p["page"], "text": text})
        test["criteria"] = criteria
    figures = []
    for page in pages:
        for m in re.finditer(r"Figure\s+(10\.[0-9]+[a-z]?(?:\([a-z]\))?)\s*:", page["text"]):
            figures.append({"figure": m.group(1), "page": page["page"]})
    doc.close()
    data = {
        "source": "UN Manual of Tests and Criteria Rev.8 (2023), Part I, Class 1",
        "version": "Rev.8",
        "pdf": str(args.pdf),
        "paragraphs": paragraphs,
        "test_types": tests,
        "figures": figures,
        "pages": pages,
        "note": "Part I 第 24-231 页的清洗文本；试验判据原文可按段落 id 查询。",
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("pages", len(pages), "paragraphs", len(paragraphs), "tests", len(tests), "figures", len(figures))
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
