# -*- coding: utf-8 -*-
"""把 MinerU 解析出的 GB 12268-2025 表格整理为运行时可用的 JSON。

MinerU 的 content_list.json 中每个表格块的 table_body 是 HTML；本脚本展开
13 栏并保留同一 UN 的多个包装类别/浓度变体。GB 12268-2025 中部分 UN 号
对应多行（如 UN 1133 的 PG I/II/III、UN 1790 的两种浓度），因此输出同时
包含完整 rows 列表和按 UN 去重的 entries 兼容视图。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def _default_content() -> str:
    candidates = sorted(
        (ROOT / ".dsh-mineru" / "artifacts").glob("*/content_list.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return str(candidates[0]) if candidates else ""

# 常见次要危险性组合；用于拆分 MinerU 中 “6.18”“38”“5.16.1” 这类粘连。
_SUB_CODES = sorted(
    ["1", "2.1", "2.2", "2.3", "3", "4.1", "4.2", "4.3", "5.1", "5.2", "6.1", "6.2", "7", "8", "9"],
    key=len, reverse=True,
)


def _text(v: Any) -> str:
    s = str(v or "").strip()
    if s.lower() == "nan" or s in ("—", "-", "–"):
        return ""
    return re.sub(r"\s+", " ", s)


def _clean_cn(v: Any) -> str:
    s = re.sub(r"\s+", "", _text(v))
    s = s.replace(",", "，")
    s = s.replace("（炮)", "（炮）")
    return s


def _clean_class(v: Any) -> str:
    s = _text(v).upper().replace(" ", "")
    return s if re.fullmatch(r"[1-9](?:\.[1-6])?[A-S]?", s) else s


def _clean_pg(v: Any) -> str:
    s = _text(v).upper()
    return s if s in ("I", "II", "III") else ""


def _clean_sub(v: Any) -> str:
    s = _text(v).upper().replace("，", ",").replace(" ", "")
    if not s:
        return ""
    if "见" in s or "规章范本" in s:
        return _text(v)
    # 先按逗号/空格分，再将粘连的组合拆成已知危险类别代码。
    chunks = [c for c in re.split(r"[,，\s]+", _text(v).upper()) if c]
    codes: List[str] = []
    for chunk in chunks:
        rest = chunk
        while rest:
            found = next((code for code in _SUB_CODES if rest.startswith(code)), "")
            if found:
                codes.append(found)
                rest = rest[len(found):]
            else:
                codes.append(rest)
                break
    # 去重但保留顺序
    seen = set()
    out = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return ", ".join(out)


def _space_packaging(v: Any) -> str:
    s = _text(v)
    if not s or s == "0":
        return s
    # P130LP101 / P001IBC02 / PP67L1 / TP1TP8 / P112(a)P112(b)
    s = re.sub(r"(?<=[0-9)])(?=[A-Z])", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _space_quantity(v: Any) -> str:
    s = _text(v)
    return re.sub(r"(?<=\d)(?=(?:kg|g|mL|L)\b)", " ", s)


def _pg_rank(v: str) -> int:
    return {"I": 1, "II": 2, "III": 3}.get(v, 9)


def get_table_rows(content_list_path: Path) -> List[Dict[str, Any]]:
    data = json.loads(content_list_path.read_text(encoding="utf-8"))
    tables = [x for x in data if isinstance(x, dict) and x.get("type") == "table" and x.get("table_body")]
    rows: List[Dict[str, Any]] = []
    sequence = 0
    for table in tables:
        df = pd.read_html(io.StringIO(table["table_body"]))[0].astype(str)
        for _, r in df.iterrows():
            cells = [str(r.iloc[i]).strip() for i in range(min(13, len(r)))]
            if len(cells) < 13 or not re.fullmatch(r"\d{4}", cells[0]):
                continue
            un = cells[0]
            strength = _clean_class(cells[3])
            # GB 12268-2025 的 UN0190 是第 1 类“爆炸性物质样品”，标准表该格为
            # 类别“1”而非某个项别；MinerU 对单字符单元格有时识别为破折号。
            if un == "0190" and not strength:
                strength = "1"
            row = {
                "un": un,
                "name_cn": _clean_cn(cells[1]),
                "name_en": _text(cells[2]),
                "class": strength,
                "sub_risk": _clean_sub(cells[4]),
                "pg": _clean_pg(cells[5]),
                "special": _text(cells[6]),
                "limited": _space_quantity(cells[7]),
                "excepted": _text(cells[8]),
                "packaging": _space_packaging(cells[9]),
                "special_packaging": _space_packaging(cells[10]),
                "tank": _space_packaging(cells[11]),
                "tank_special": _space_packaging(cells[12]),
                "marine_pollutant": un in ("3077", "3082"),
                "source_page": int(table.get("page_idx", 0)) + 1,
                "sequence": sequence,
            }
            sequence += 1
            rows.append(row)
    rows.sort(key=lambda x: (int(x["un"]), _pg_rank(x["pg"]), x["sequence"]))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--content-list", default=_default_content())
    parser.add_argument("--output", default=str(ROOT / "chemical_database" / "gb12268_2025.json"))
    args = parser.parse_args()

    rows = get_table_rows(Path(args.content_list))
    by_un: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_un[row["un"]].append(row)
    entries: Dict[str, Dict[str, Any]] = {}
    variants: Dict[str, int] = {}
    for un, group in by_un.items():
        # 兼容运行时的按 UN 查表：取 PG 最严格的一行；完整多行仍在 rows。
        entries[un] = {k: v for k, v in group[0].items() if k != "sequence"}
        if len(group) > 1:
            variants[un] = len(group)
    ordered_rows = [{k: v for k, v in r.items() if k != "sequence"} for r in rows]
    source_pdf = ROOT / "documents" / "GB12268-2025.pdf"
    source_sha = ""
    if source_pdf.exists():
        h = hashlib.sha256()
        with source_pdf.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        source_sha = h.hexdigest()
    meta = {
        "standard": "GB 12268-2025",
        "title": "危险货物品名表",
        "source_pdf": "documents/GB12268-2025.pdf",
        "source_sha256": source_sha,
        "extraction": "MinerU precision (vlm) table extraction, 13 columns, pages 12-388",
        "extraction_note": (
            "完整表共 2861 行；同一 UN 可能有多行（包装类别/浓度差异），完整数据在 rows 中；"
            "entries 为按 UN 去重的兼容视图（取最严格 PG 行）。特殊规定、包装代码等单元格"
            "由 MinerU 合并了原表空格，保留原值以便追溯。"
        ),
        "entry_count": len(ordered_rows),
        "unique_un_count": len(entries),
        "multi_variant_un_count": len(variants),
        "variants": variants,
        "class_counts": dict(sorted(Counter(r["class"] for r in ordered_rows).items())),
    }
    out = {"meta": meta, "entries": entries, "rows": ordered_rows}
    Path(args.output).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "entry_count": meta["entry_count"],
        "unique_un_count": meta["unique_un_count"],
        "multi_variant_un_count": meta["multi_variant_un_count"],
        "class_counts": meta["class_counts"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
