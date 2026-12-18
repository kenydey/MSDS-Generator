# -*- coding: utf-8 -*-
"""把 JT/T 617.2/4/5/7 的 MinerU 结果整理成可查询规则表。"""

from __future__ import annotations

import json
import re
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "jtt617_rules_2018.json"
ARTIFACTS = ROOT / ".dsh-mineru" / "artifacts"


def _iter_tables(key: str):
    for f in sorted(ARTIFACTS.glob(f"*{key}*/chunks/chunk-*/*content_list.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in data:
            if item.get("type") != "table":
                continue
            html = str(item.get("table_body") or "")
            if not html:
                continue
            try:
                dfs = pd.read_html(StringIO(html))
            except Exception:
                continue
            for df in dfs:
                yield int(item.get("page_idx") or 0) + 1, df


def _rows(df: pd.DataFrame) -> List[List[str]]:
    def clean(x: Any) -> str:
        try:
            if pd.isna(x):
                return ""
        except Exception:
            pass
        return re.sub(r"\s+", " ", str(x)).strip()

    def dedupe(row):
        out = []
        for x in (clean(v) for v in row):
            if x and (not out or x != out[-1]):
                out.append(x)
        return out

    return [dedupe(row) for _, row in df.iterrows()]


def build() -> Dict[str, Any]:
    rules: Dict[str, Any] = {"parts": {}}

    # 617.2 分类规则
    class1 = []
    class3 = []
    toxic = []
    gas_groups = []
    for page, df in _iter_tables("JT-T617.2"):
        rows = _rows(df)
        flat = " ".join(" ".join(r) for r in rows)
        if "配装组代码" in flat and rows:
            class1 = rows
        elif "闪点" in flat and "包装类别" in flat and "初始沸点" in flat:
            class3 = rows
        elif "口服毒性" in flat and "包装类别" in flat:
            toxic = rows
        elif "组别代码" in flat and ("窒息" in flat or "易燃" in flat):
            gas_groups.extend(rows)
    rules["parts"]["617.2"] = {
        "class_1_compatibility_groups": class1,
        "class_3_packing_groups": class3,
        "toxic_packing_groups": toxic,
        "gas_groups": gas_groups,
    }

    # 617.4 包装指南
    packaging: Dict[str, Dict[str, Any]] = {}
    code_re = re.compile(r"(?<![A-Z0-9])(P\d{3}|IBC\d{3}|LP\d{3}|PP\d+|MP\d+|OP\d+|T\d{1,3}|TP\d{1,3})(?![A-Z0-9])")
    for page, df in _iter_tables("JT-T617.4"):
        text = " ".join(" ".join(r) for r in _rows(df))
        codes = sorted(set(code_re.findall(text)))
        if not codes:
            continue
        for code in codes:
            entry = packaging.setdefault(code, {"code": code, "texts": [], "pages": []})
            if text not in entry["texts"]:
                entry["texts"].append(text[:12000])
            if page not in entry["pages"]:
                entry["pages"].append(page)
    rules["parts"]["617.4"] = {"packaging_instructions": packaging}

    # 617.5 危险性识别号和标签
    hazard: Dict[str, str] = {}
    labels: List[List[str]] = []
    for page, df in _iter_tables("JT-T617.5"):
        rows = _rows(df)
        flat = " ".join(" ".join(r) for r in rows)
        if "危险性识别号" in flat and "含义" in flat:
            for row in rows[1:]:
                if len(row) >= 2 and row[0] and row[0] != "危险性识别号":
                    hazard[row[0]] = row[1]
        elif "图形" in flat and "危险货物类项号" in flat:
            labels = rows
    rules["parts"]["617.5"] = {
        "hazard_identification_numbers": hazard,
        "hazard_labels": labels,
    }

    # 617.7 隧道和灭火器
    tunnel: Dict[str, str] = {}
    extinguisher: List[List[str]] = []
    for page, df in _iter_tables("JT-T617.7"):
        rows = _rows(df)
        flat = " ".join(" ".join(r) for r in rows)
        if "隧道通行限制代码" in flat and "说明" in flat:
            for row in rows[1:]:
                if len(row) >= 2 and row[0]:
                    tunnel[row[0]] = row[1]
        elif "灭火器" in flat and rows:
            extinguisher = rows
    rules["parts"]["617.7"] = {
        "tunnel_restrictions": tunnel,
        "fire_extinguishers": extinguisher,
    }

    rules.update({
        "source": "JT/T 617.2/4/5/7-2018（用户提供，MinerU 解析）",
        "version": "2018",
        "note": "规则表用于查询/展示；分类和包装判定仍需结合 JT/T 617.1 及原文。",
    })
    return rules


def main() -> int:
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {OUT}")
    print("class3 rows", len(data["parts"]["617.2"]["class_3_packing_groups"]))
    print("packaging codes", len(data["parts"]["617.4"]["packaging_instructions"]))
    print("hazard codes", len(data["parts"]["617.5"]["hazard_identification_numbers"]))
    print("tunnel codes", len(data["parts"]["617.7"]["tunnel_restrictions"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
