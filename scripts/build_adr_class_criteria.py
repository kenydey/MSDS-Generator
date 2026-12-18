# -*- coding: utf-8 -*-
"""把 ADR 2025 Part 2 的 Class 1–9 判定条件/PG 阈值整理成可查询数据。

注意：这里整理的是“可审计的阈值和条件”，不是替代主管机关/试验的完整分类器。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
PART2 = ROOT / "chemical_database" / "adr_2025_part2.json"
OUT = ROOT / "chemical_database" / "adr_2025_class_criteria.json"

PREFIX = {
    "1": "2.2.1", "2": "2.2.2", "3": "2.2.3",
    "4.1": "2.2.41", "4.2": "2.2.42", "4.3": "2.2.43",
    "5.1": "2.2.51", "5.2": "2.2.52",
    "6.1": "2.2.61", "6.2": "2.2.62",
    "7": "2.2.7", "8": "2.2.8", "9": "2.2.9",
}

THRESHOLDS: Dict[str, List[Dict[str, Any]]] = {
    "1": [
        {"criterion": "test_series", "value": "1-8", "source_paragraph": "2.2.1.1.1",
         "note": "爆炸品分类依赖试验系列；不能由名称或普通理化数据推断。"},
    ],
    "2": [
        {"criterion": "flammable_gas_lower_limit", "operator": "<=", "value": 13, "unit": "vol%", "source_paragraph": "2.2.2.1.5"},
        {"criterion": "flammable_range", "operator": ">=", "value": 12, "unit": "percentage points", "source_paragraph": "2.2.2.1.5"},
        {"criterion": "oxidizing_power", "operator": ">", "value": 23.5, "unit": "%", "source_paragraph": "2.2.2.1.5"},
        {"criterion": "toxic_gas_lc50", "operator": "<=", "value": 5000, "unit": "ml/m3 (ppm)", "source_paragraph": "2.2.2.1.5"},
    ],
    "3": [
        {"criterion": "initial_boiling_point_c", "operator": "<=", "value": 35, "packing_group": "I", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "flash_point_c", "operator": "<", "value": 23, "packing_group": "II", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "initial_boiling_point_c", "operator": ">", "value": 35, "packing_group": "II", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "flash_point_c", "operator": ">=", "value": 23, "packing_group": "III", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "flash_point_c", "operator": "<=", "value": 60, "packing_group": "III", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "initial_boiling_point_c", "operator": ">", "value": 35, "packing_group": "III", "source_paragraph": "2.2.3.1.3"},
        {"criterion": "viscous_liquid", "value": True, "note": "闪点<23℃的黏性液体可按 32.3 试验判 PG III；见 2.2.3.1.4。", "source_paragraph": "2.2.3.1.4"},
    ],
    "4.1": [
        {"criterion": "burning_time_s", "operator": "<", "value": 45, "unit": "s per 100 mm", "packing_group": "II/III", "source_paragraph": "2.2.41.1.8"},
        {"criterion": "metal_powder_spread_time_min", "operator": "<=", "value": 5, "packing_group": "II", "source_paragraph": "2.2.41.1.8"},
        {"criterion": "metal_powder_spread_time_min", "operator": ">", "value": 5, "packing_group": "III", "source_paragraph": "2.2.41.1.8"},
    ],
    "4.2": [
        {"criterion": "pyrophoric", "value": True, "packing_group": "I", "source_paragraph": "2.2.42.1.8"},
        {"criterion": "self_heating_2_5cm_at_140c", "value": True, "packing_group": "II", "source_paragraph": "2.2.42.1.8"},
        {"criterion": "self_heating_10cm_at_140c", "value": True, "packing_group": "III", "source_paragraph": "2.2.42.1.8"},
    ],
    "4.3": [
        {"criterion": "flammable_gas_rate", "operator": ">=", "value": 10, "unit": "L/kg per minute", "packing_group": "I", "source_paragraph": "2.2.43.1.8"},
        {"criterion": "flammable_gas_rate", "operator": ">=", "value": 20, "unit": "L/kg per hour", "packing_group": "II", "source_paragraph": "2.2.43.1.8"},
        {"criterion": "flammable_gas_rate", "operator": ">", "value": 1, "unit": "L/kg per hour", "packing_group": "III", "source_paragraph": "2.2.43.1.8"},
    ],
    "5.1": [
        {"criterion": "oxidizing_solid_test", "value": "O.1/O.3", "packing_group": "I/II/III", "source_paragraph": "2.2.51.1.8",
         "note": "按与标准混合物燃烧时间比较，不是简单数值阈值。"},
        {"criterion": "oxidizing_liquid_test", "value": "O.2", "packing_group": "I/II/III", "source_paragraph": "2.2.51.1.10",
         "note": "按压力上升时间与标准混合物比较。"},
    ],
    "5.2": [
        {"criterion": "organic_peroxide_type", "value": "A-G", "source_paragraph": "2.2.52.1.1",
         "note": "无常规 PG；需提供 SADT、控制温度和应急温度等试验/配方数据。"},
    ],
    "6.1": [
        {"criterion": "oral_ld50_mg_kg", "operator": "<=", "value": 5, "packing_group": "I", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "oral_ld50_mg_kg", "operator": ">", "value": 5, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "oral_ld50_mg_kg", "operator": "<=", "value": 50, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "oral_ld50_mg_kg", "operator": ">", "value": 50, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "oral_ld50_mg_kg", "operator": "<=", "value": 300, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "dermal_ld50_mg_kg", "operator": "<=", "value": 50, "packing_group": "I", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "dermal_ld50_mg_kg", "operator": ">", "value": 50, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "dermal_ld50_mg_kg", "operator": "<=", "value": 200, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "dermal_ld50_mg_kg", "operator": ">", "value": 200, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "dermal_ld50_mg_kg", "operator": "<=", "value": 1000, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_dust_mist_lc50_mg_l", "operator": "<=", "value": 0.2, "packing_group": "I", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_dust_mist_lc50_mg_l", "operator": ">", "value": 0.2, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_dust_mist_lc50_mg_l", "operator": "<=", "value": 2, "packing_group": "II", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_dust_mist_lc50_mg_l", "operator": ">", "value": 2, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_dust_mist_lc50_mg_l", "operator": "<=", "value": 4, "packing_group": "III", "source_paragraph": "2.2.61.1.7"},
        {"criterion": "inhalation_vapor_lc50_ppmv", "operator": "<=", "value": 1000, "packing_group": "I", "source_paragraph": "2.2.61.1.8"},
        {"criterion": "inhalation_vapor_lc50_ppmv", "operator": "<=", "value": 3000, "packing_group": "II", "source_paragraph": "2.2.61.1.8"},
        {"criterion": "inhalation_vapor_lc50_ppmv", "operator": "<=", "value": 5000, "packing_group": "III", "source_paragraph": "2.2.61.1.8"},
    ],
    "6.2": [
        {"criterion": "infectious_category", "value": "A/B", "source_paragraph": "2.2.62.1.1",
         "note": "Category A 对应 UN 2814/2900；Category B 对应 UN 3373；需病原体/培养物信息。"},
    ],
    "7": [
        {"criterion": "radionuclide_activity", "value": "activity concentration and total activity", "source_paragraph": "2.2.7.1.1",
         "note": "需要核素、活度、包装类型和运输指数，不能由普通 GHS 数据判定。"},
    ],
    "8": [
        {"criterion": "skin_corrosion_exposure_min", "operator": "<=", "value": 3, "packing_group": "I", "source_paragraph": "2.2.8.1.5.3"},
        {"criterion": "skin_corrosion_exposure_min", "operator": ">", "value": 3, "packing_group": "II", "source_paragraph": "2.2.8.1.5.3"},
        {"criterion": "skin_corrosion_exposure_min", "operator": "<=", "value": 60, "packing_group": "II", "source_paragraph": "2.2.8.1.5.3"},
        {"criterion": "skin_corrosion_exposure_min", "operator": ">", "value": 60, "packing_group": "III", "source_paragraph": "2.2.8.1.5.3"},
        {"criterion": "skin_corrosion_exposure_min", "operator": "<=", "value": 240, "packing_group": "III", "source_paragraph": "2.2.8.1.5.3"},
    ],
    "9": [
        {"criterion": "aquatic_environment", "value": "Acute 1 / Chronic 1 / Chronic 2", "source_paragraph": "2.2.9.1.10.3",
         "note": "按 ADR 2.2.9.1.10 的水生环境标准；PG 为 II/III（见 2.2.9.1.15）。"},
    ],
}


def main() -> int:
    payload = json.loads(PART2.read_text(encoding="utf-8"))
    paragraphs = {str(p.get("id")): p for p in payload.get("paragraphs") or []}
    classes: Dict[str, Any] = {}
    for cls, prefix in PREFIX.items():
        cls_paragraphs = [
            p for p in payload.get("paragraphs") or []
            if str(p.get("id") or "") == prefix or str(p.get("id") or "").startswith(prefix + ".")
        ]
        thresholds = THRESHOLDS.get(cls, [])
        missing = [t["source_paragraph"] for t in thresholds if t.get("source_paragraph") not in paragraphs]
        if missing:
            raise RuntimeError(f"Class {cls} 缺少来源段落: {sorted(set(missing))}")
        classes[cls] = {
            "class": cls,
            "paragraph_prefix": prefix,
            "start_page": min((p.get("page") for p in cls_paragraphs), default=None),
            "end_page": max((p.get("page") for p in cls_paragraphs), default=None),
            "paragraph_count": len(cls_paragraphs),
            "packing_group": cls not in ("1", "2", "5.2", "6.2", "7"),
            "thresholds": thresholds,
            "criteria_paragraph_ids": [str(p.get("id")) for p in cls_paragraphs],
        }
    data = {
        "source": "ADR 2025 Part 2, 2.2.1–2.2.9",
        "version": "ADR 2025",
        "note": "阈值/条件为可审计索引；Class 1/5.2/6.2/7 及试验型类别仍需专门数据或主管机关批准。",
        "classes": classes,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("classes", len(classes), "thresholds", sum(len(v["thresholds"]) for v in classes.values()))
    print("written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
