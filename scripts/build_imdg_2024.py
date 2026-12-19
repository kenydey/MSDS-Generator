# -*- coding: utf-8 -*-
"""清洗并接入 IMDG Code 2024 Amendment 42-24 DGL。

数据来源：
- 官方英文 PDF：IMDG_Code-amdt_42_24.pdf
- 用户提供的 18 列 JSON/XLSX：imdg_dgl_full18_final.*

清洗策略：
- 英文 DGL 字段以官方 PDF 表格为准；
- 中文/德文名称从用户 JSON 匹配补充；
- JSON 中的空行/错位行进入 quarantine；
- 保留 UN+Class+PG 的多变体行；
- 输出详细数据与 transport_modes/sea.json。
"""

from __future__ import annotations

import argparse
import collections
import difflib
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
DEFAULT_JSON = Path.home() / "Downloads" / "imdg_dgl_full18_final.json"
DEFAULT_PDF = Path.home() / "Downloads" / "IMDG_Code-amdt_42_24.pdf"
DETAIL_OUT = DB / "imdg_dgl_2024.json"
SEA_OUT = DB / "transport_modes" / "sea.json"
GB_PATH = DB / "gb12268_2025.json"


def clean_cell(value: Any) -> str:
    s = str(value or "").replace("\xa0", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if s in ("–", "—", "-"):
        return ""
    return s


def clean_name(value: Any) -> str:
    s = clean_cell(value)
    # PDF 表格中的换行已转空格；行末连字符后的空格合并。
    s = re.sub(r"-\s+", "-", s)
    return s


def clean_zh(value: Any) -> str:
    s = clean_cell(value)
    s = re.sub(r"\s*[!！]+\s*$", "", s).strip()
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", s)
    s = re.sub(r"\s+([，。；、（）])", r"\1", s)
    s = re.sub(r"([，。；、（）])\s+", r"\1", s)
    s = re.sub(r"\s*[,，;；:：]+\s*$", "", s).strip()
    s = re.sub(r"\(\s*\)", "", s).strip()
    return s


def norm(value: Any) -> str:
    return re.sub(r"[^A-Z0-9%]+", "", str(value or "").upper())


def cls_norm(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "").upper())


def pg_norm(value: Any) -> str:
    s = clean_cell(value).upper()
    return "" if s in ("-", "–", "—", "N/A") else s


def base_class(cls: str) -> str:
    s = str(cls or "").strip()
    return "1" if re.match(r"^1\.", s) else s


def extract_pdf_rows(pdf_path: Path) -> List[Dict[str, Any]]:
    doc = fitz.open(str(pdf_path))
    rows: List[Dict[str, Any]] = []
    # Part 3 chapter 3.2 DGL starts around PDF page 592 and ends at page 764.
    for pno in range(592, 765):
        page = doc[pno - 1]
        try:
            tables = page.find_tables().tables
        except Exception:
            continue
        for table in tables:
            data = table.extract()
            if not data:
                continue
            header = " ".join(str(x or "") for x in data[0])[:300]
            if "Proper shipping name" not in header:
                continue
            for r in data[1:]:
                if not r or len(r) < 20:
                    continue
                raw_un = str(r[0] or "").strip()
                if len(raw_un) != 4 or not raw_un.isdigit():
                    continue
                rows.append({
                    "un": raw_un,
                    "name_en": clean_name(r[1]),
                    "class_div": clean_cell(r[2]),
                    "subsidiary_risk": clean_cell(r[3]),
                    "packing_group": pg_norm(r[4]),
                    "special_prov": clean_cell(r[5]),
                    "limited_qty": clean_cell(r[6]),
                    "excepted_qty": clean_cell(r[7]),
                    "packing_inst": clean_cell(r[8]),
                    "special_packing": clean_cell(r[9]),
                    "ibc_inst": clean_cell(r[10]),
                    "ibc_special": clean_cell(r[11]),
                    "tank_inst": clean_cell(r[14]),
                    "tank_special": clean_cell(r[15]),
                    "ems": clean_cell(r[16]),
                    "stowage_handling": clean_cell(r[17]),
                    "segregation": clean_cell(r[18]),
                    "properties_obs": clean_cell(r[19]),
                    "source_page": pno,
                })
    return rows


def clean_gb_zh(value: Any) -> str:
    s = clean_zh(value)
    s = s.replace("$200\\mL/m^3$", "200 mL/m³")
    s = s.replace("$500\\LC_{50}$", "500 LC₅₀")
    s = s.replace("$200\\ mL/m^3$", "200 mL/m³")
    s = s.replace("$500\\ LC_{50}$", "500 LC₅₀")
    s = s.replace("$200\\text{mL/m}^3$", "200 mL/m³")
    return s


def fill_zh_from_gb(rows: List[Dict[str, Any]]) -> int:
    """仅补缺失中文：使用 GB 12268-2025 对应 UN/Class/PG 的中文名称。"""
    if not GB_PATH.exists():
        return 0
    gb = json.loads(GB_PATH.read_text(encoding="utf-8"))
    by_key: Dict[Tuple[str, str, str], str] = {}
    for r in gb.get("rows") or []:
        key = (str(r.get("un") or ""), cls_norm(r.get("class")), pg_norm(r.get("pg")))
        if list(r.get("name_cn") or ""):
            by_key.setdefault(key, clean_gb_zh(r.get("name_cn")))
    filled = 0
    for row in rows:
        if row.get("name_zh"):
            row.setdefault("name_zh_source", "json")
            continue
        key = (str(row.get("un") or ""), cls_norm(row.get("class_div")), pg_norm(row.get("packing_group")))
        zh = by_key.get(key, "")
        if not zh:
            key2 = (key[0], key[1], "")
            zh = by_key.get(key2, "")
        if zh:
            row["name_zh"] = zh
            row["name_cn"] = zh
            row["name_zh_source"] = "GB 12268-2025"
            row["name_zh_status"] = "present"
            filled += 1
        else:
            row["name_zh_source"] = ""
    return filled


def load_json_rows(json_path: Path) -> List[Dict[str, Any]]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else list(data.get("rows") or [])


def match_rows(pdf_rows: List[Dict[str, Any]], json_rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    json_by_key: Dict[Tuple[str, str, str], List[Tuple[int, Dict[str, Any]]]] = collections.defaultdict(list)
    for idx, row in enumerate(json_rows):
        key = (str(row.get("un_number") or "").strip(), cls_norm(row.get("class_div")), pg_norm(row.get("packing_group")))
        json_by_key[key].append((idx, row))
    used = set()
    matched: List[Dict[str, Any]] = []
    pdf_only: List[Dict[str, Any]] = []

    def pick(candidates, pdf_name):
        # 优先完全同名（去标点/空格），再按相似度，再保持原顺序。
        target = norm(pdf_name)
        for idx, row in candidates:
            if idx not in used and norm(row.get("name_en")) == target:
                return idx, row
        best = None
        for idx, row in candidates:
            if idx in used:
                continue
            score = difflib.SequenceMatcher(None, target, norm(row.get("name_en"))).ratio()
            if best is None or score > best[0]:
                best = (score, idx, row)
        return (best[1], best[2]) if best else (None, None)

    for pdf in pdf_rows:
        key = (pdf["un"], cls_norm(pdf["class_div"]), pg_norm(pdf["packing_group"]))
        candidates = json_by_key.get(key, [])
        idx, jr = pick(candidates, pdf["name_en"])
        if jr is None:
            # 某些行在 JSON 中只有 UN+Class 或 UN+PG 变体；进行同 UN 相似度匹配。
            candidates = []
            for (u, _c, _p), vals in json_by_key.items():
                if u == pdf["un"]:
                    candidates.extend(vals)
            idx, jr = pick(candidates, pdf["name_en"])
        if jr is None:
            pdf_only.append(pdf)
            continue
        used.add(idx)
        row = dict(pdf)
        # PDF 表格偶有合并单元格导致空值；仅在这些字段为空时用 JSON 回退。
        fallback = {
            "name_en": clean_name(jr.get("name_en")),
            "class_div": clean_cell(jr.get("class_div")),
            "subsidiary_risk": clean_cell(jr.get("subsidiary_risk")),
            "packing_group": pg_norm(jr.get("packing_group")),
            "special_prov": clean_cell(jr.get("special_prov")),
            "limited_qty": clean_cell(jr.get("limited_qty")),
            "excepted_qty": clean_cell(jr.get("excepted_qty")),
            "packing_inst": clean_cell(jr.get("packing_inst")),
            "special_packing": clean_cell(jr.get("special_packing")),
            "ibc_inst": clean_cell(jr.get("ibc_inst")),
            "ibc_special": clean_cell(jr.get("ibc_special")),
            "tank_inst": clean_cell(jr.get("tank_inst")),
            "tank_special": clean_cell(jr.get("tank_special")),
            "ems": clean_cell(jr.get("ems")),
            "stowage_handling": clean_cell(jr.get("stowage_handling")),
            "segregation": clean_cell(jr.get("segregation")),
            "properties_obs": clean_cell(jr.get("properties_obs")),
        }
        for _k, _v in fallback.items():
            if not row.get(_k) and _v:
                row[_k] = _v
        row["name_zh"] = clean_zh(jr.get("name_zh"))
        row["name_de"] = clean_cell(jr.get("name_de"))
        row["name_en_raw"] = str(jr.get("name_en") or "")
        row["json_match"] = "matched"
        row["name_zh_status"] = "present" if row["name_zh"] else "missing"
        row["class"] = base_class(row["class_div"])
        row["classification_code"] = row["class_div"]
        row["psn"] = row["name_en"]
        row["name_cn"] = row["name_zh"]
        row["pg"] = row["packing_group"]
        row["special_provisions"] = row["special_prov"]
        row["limited_quantity"] = row["limited_qty"]
        row["excepted_quantity"] = row["excepted_qty"]
        row["packing_instruction"] = row["packing_inst"]
        row["tank"] = row["tank_inst"]
        matched.append(row)

    # JSON 行的匹配以 used 标记为准；用于 quarantine。
    json_only = []
    for idx, row in enumerate(json_rows):
        if idx in used:
            continue
        json_only.append({"un_number": str(row.get("un_number") or ""),
                          "name_en": str(row.get("name_en") or ""),
                          "name_zh": str(row.get("name_zh") or ""),
                          "class_div": str(row.get("class_div") or ""),
                          "reason": "JSON 行未匹配官方 PDF DGL 条目"})

    # PDF-only 行补齐标准字段，中文留空，不伪造。
    for pdf in pdf_only:
        row = dict(pdf)
        row.update({
            "name_zh": "", "name_de": "", "name_en_raw": "", "json_match": "pdf-only",
            "name_zh_status": "missing", "class": base_class(row["class_div"]),
            "classification_code": row["class_div"], "psn": row["name_en"],
            "name_cn": "", "pg": row["packing_group"],
            "special_provisions": row["special_prov"],
            "limited_quantity": row["limited_qty"],
            "excepted_quantity": row["excepted_qty"],
            "packing_instruction": row["packing_inst"], "tank": row["tank_inst"],
            "warnings": ["official PDF-only entry; Chinese/German name unavailable"],
        })
        matched.append(row)
    matched.sort(key=lambda r: (r.get("source_page") or 0, r.get("un") or "", r.get("class_div") or "", r.get("packing_group") or "", r.get("name_en") or ""))
    return matched, pdf_only, json_only


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(DEFAULT_JSON))
    ap.add_argument("--pdf", default=str(DEFAULT_PDF))
    ap.add_argument("--no-xlsx", action="store_true")
    args = ap.parse_args()
    json_path = Path(args.json)
    pdf_path = Path(args.pdf)
    raw = load_json_rows(json_path)
    pdf_rows = extract_pdf_rows(pdf_path)
    rows, pdf_only, json_only = match_rows(pdf_rows, raw)
    zh_filled_from_gb = fill_zh_from_gb(rows)

    # 原始 JSON 与 XLSX 的一致性检查（如果 XLSX 可用）。
    xlsx_consistent: Optional[bool] = None
    xlsx_path = json_path.with_suffix(".xlsx")
    if not args.no_xlsx and xlsx_path.exists():
        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(xlsx_path), read_only=True, data_only=True)
            ws = wb.active
            it = ws.iter_rows(values_only=True)
            headers = [str(x or "") for x in next(it)]
            xrows = list(it)
            xlsx_consistent = len(xrows) == len(raw) and all(
                all(str((r[k] if r[k] is not None else "")) == str(raw[i].get(h) or "")
                    for k, h in enumerate(headers) if h in raw[i])
                for i, r in enumerate(xrows)
            )
        except Exception:
            xlsx_consistent = False

    quality = {
        "pdf_rows": len(pdf_rows),
        "json_rows": len(raw),
        "clean_rows": len(rows),
        "unique_un": len({r["un"] for r in rows}),
        "pdf_only_rows": len(pdf_only),
        "json_only_rows": len(json_only),
        "rows_with_zh": sum(1 for r in rows if r.get("name_zh")),
        "rows_without_zh": sum(1 for r in rows if not r.get("name_zh")),
        "rows_zh_filled_from_gb": zh_filled_from_gb,
        "rows_with_empty_en": sum(1 for r in rows if not r.get("name_en")),
        "xlsx_consistent": xlsx_consistent,
        "official_pdf": "IMDG_Code-amdt_42_24.pdf (954 pages)",
        "official_source": "IMDG Code Amendment 42-24, 2024 Edition",
    }
    detail = {
        "source": "IMDG Code Amendment 42-24 (2024 Edition) Dangerous Goods List",
        "authority": "International Maritime Organization (IMO)",
        "version": "42-24 (2024 Edition)",
        "effective_date": "2026-01-01",
        "mode": "sea",
        "status": "complete",
        "note": "英文 DGL 字段以官方 PDF 表格为准；中文/德文名称从用户提供 JSON 匹配补充；缺失中文用 GB 12268-2025 同 UN/Class/PG 名称补齐；未匹配行隔离；不伪造缺失数据。",
        "official_pdf": pdf_path.name,
        "source_json": json_path.name,
        "rows": rows,
        "quarantine": json_only,
        "quality": quality,
    }
    blob = json.dumps(detail, ensure_ascii=False, indent=2)
    checksum = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    detail["checksum"] = checksum
    DETAIL_OUT.write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")

    mode = {
        "mode": "sea",
        "authority": detail["authority"],
        "version": detail["version"],
        "effective_date": detail["effective_date"],
        "status": "complete",
        "note": detail["note"],
        "source_file": "chemical_database/imdg_dgl_2024.json",
        "checksum": hashlib.sha256(json.dumps(
            {k: v for k, v in detail.items() if k != "checksum"}, ensure_ascii=False, indent=2
        ).encode("utf-8")).hexdigest(),
        "rows": rows,
        "quality": quality,
        "quarantine": json_only,
    }
    SEA_OUT.parent.mkdir(exist_ok=True)
    SEA_OUT.write_text(json.dumps(mode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(quality, ensure_ascii=False, indent=2))
    print("written", DETAIL_OUT)
    print("written", SEA_OUT)
    if json_only:
        print("quarantine", [(r["un_number"], r["name_en"][:80], r["class_div"]) for r in json_only[:20]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
