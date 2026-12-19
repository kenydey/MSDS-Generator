# -*- coding: utf-8 -*-
"""清洗 JT/T 617.3-2018 道路品名表并生成与 GB 12268-2025 的交叉校验。"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "chemical_database"
JT = DB / "jtt617_3_2018.json"
ROAD = DB / "transport_modes" / "road.json"
GB = DB / "gb12268_2025.json"
CROSSWALK = DB / "jtt617_road_crosswalk.json"

CLASS_MAP = {"三": "3", "二": "2", "一": "1"}
PG_MAP = {"1": "I", "2": "II", "3": "III"}


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    out["un"] = clean(out.get("un"))
    cls = clean(out.get("class"))
    out["class"] = CLASS_MAP.get(cls, cls)
    raw_pg = clean(out.get("pg"))
    out["pg_raw"] = raw_pg
    out["road_restriction"] = ""
    out["road_status"] = "subject"
    if "禁运" in raw_pg:
        out["road_status"] = "prohibited"
        out["road_restriction"] = raw_pg
        out["pg"] = ""
    elif "不受" in raw_pg:
        out["road_status"] = "not_subject"
        out["road_restriction"] = raw_pg
        out["pg"] = ""
    else:
        pg = PG_MAP.get(raw_pg, raw_pg)
        if pg not in ("", "I", "II", "III"):
            out["road_status"] = "not_applicable_or_special"
            out["road_restriction"] = raw_pg
            pg = ""
        out["pg"] = pg
    for key in ("name_cn", "name_en", "marks", "special", "limited", "excepted",
                "packaging", "special_packaging", "mixed_packing", "portable_tank",
                "portable_tank_special", "tank_code", "tank_special", "tank_vehicle",
                "transport_category", "transport_special_package", "transport_special_bulk",
                "loading", "handling", "hazard_id", "classification_code"):
        if key in out:
            out[key] = clean(out.get(key))
    return out


def main() -> int:
    jt_data = json.loads(JT.read_text(encoding="utf-8"))
    road_data = json.loads(ROAD.read_text(encoding="utf-8"))
    gb_data = json.loads(GB.read_text(encoding="utf-8"))
    jt_rows = [normalize_row(r) for r in jt_data.get("rows") or []]
    road_rows = [normalize_row(r) for r in road_data.get("rows") or []]
    # 两份行应一一对应；以 JT 原表为准。
    if len(jt_rows) != len(road_rows):
        raise SystemExit(f"JT rows {len(jt_rows)} != road rows {len(road_rows)}")
    quality = {
        "rows": len(jt_rows),
        "unique_un": len({r["un"] for r in jt_rows}),
        "normalized_class": sum(1 for r in jt_rows if r.get("class") != next(
            (x.get("class") for x in (jt_data.get("rows") or []) if x.get("un") == r.get("un")), r.get("class"))),
        "nonstandard_pg": sum(1 for r in jt_rows if r.get("road_status") != "subject"),
        "prohibited": sum(1 for r in jt_rows if r.get("road_status") == "prohibited"),
        "not_subject": sum(1 for r in jt_rows if r.get("road_status") == "not_subject"),
        "blank_classification_code": sum(1 for r in jt_rows if not r.get("classification_code")),
    }
    # 交叉覆盖（按 UN；版本/分类代码体系不同，不做逐字段强行覆盖）。
    road_un = {r["un"] for r in jt_rows}
    gb_un = {str(r.get("un") or "") for r in gb_data.get("rows") or []}
    crosswalk = {
        "source": "JT/T 617.3-2018 cleaned vs GB 12268-2025",
        "jt_rows": len(jt_rows),
        "jt_unique_un": len(road_un),
        "gb_rows": len(gb_data.get("rows") or []),
        "gb_unique_un": len(gb_un),
        "overlap_un": len(road_un & gb_un),
        "jt_only_un": sorted(road_un - gb_un),
        "gb_only_un": sorted(gb_un - road_un),
        "notes": [
            "JT/T 617.3-2018 与 GB 12268-2025 是不同版本/规则体系；本报告只做覆盖交叉核对，不把版本差异当作 OCR 错误。",
            "JT/T 617 的 class 2 使用 class=2 + marks 细项；GB 的 class 可能为 2.1/2.2/2.3，直接按 class 字符串比较会产生版本差异。",
            "JT/T 617 的道路状态（禁运/不受限制）已从 pg 字段分离到 road_status / road_restriction。",
        ],
        "quality": quality,
    }
    # 写入 JT/T 原表；保留原有元数据。
    jt_data["rows"] = jt_rows
    jt_data["normalization"] = "scripts/build_jtt617_road.py"
    jt_data["quality"] = quality
    JT.write_text(json.dumps(jt_data, ensure_ascii=False, indent=2), encoding="utf-8")
    # road 模式表
    road_meta = {
        "mode": "road",
        "authority": "JT/T 617.3-2018",
        "version": "2018",
        "effective_date": "2019-07-01",
        "status": "complete",
        "status_note": "JT/T 617.3-2018 表内 2901 行已清洗；class/PG OCR 及禁运/不受限状态已规范化；与 GB 12268-2025 的覆盖差异见 jtt617_road_crosswalk.json。",
        "source_file": "chemical_database/jtt617_3_2018.json",
        "rows": road_rows,
        "quality": quality,
    }
    # 保持字段与旧 road 模式一致，同时补充状态字段。
    ROAD.write_text(json.dumps(road_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    CROSSWALK.write_text(json.dumps(crosswalk, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(quality, ensure_ascii=False, indent=2))
    print("written", JT, ROAD, CROSSWALK)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
