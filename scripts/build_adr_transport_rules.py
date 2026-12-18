# -*- coding: utf-8 -*-
"""生成 ADR 2025 Part 2 的统一运输规则表达式。

规则覆盖 Class 1–9 的可用条件；Class 1/5.2/6.2/7 在缺少专门数据时
显式返回 not_determinable，而不是猜测 UN。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_transport_rules.json"

RULES: List[Dict[str, Any]] = []


def add(rule_id: str, hazard_class: str, when: Dict[str, Any], *, pg: str = "",
        un: str = "", psn: str = "", status: str = "provisional",
        source: str = "", basis: str = "", inputs: List[str] = None,
        assumptions: List[str] = None, requires: List[str] = None) -> None:
    RULES.append({
        "rule_id": rule_id,
        "hazard_class": hazard_class,
        "when": when,
        "then": {"hazard_class": hazard_class, "pg": pg, "un": un, "psn": psn},
        "status": status,
        "source": source,
        "basis": basis,
        "inputs": inputs or [],
        "assumptions": assumptions or [],
        "requires": requires or [],
    })


def leaf(field: str, op: str, value: Any = None) -> Dict[str, Any]:
    d: Dict[str, Any] = {"field": field, "op": op}
    if op not in ("exists", "missing", "truthy"):
        d["value"] = value
    return d


def any_of(*items: Dict[str, Any]) -> Dict[str, Any]:
    return {"any": list(items)}


def all_of(*items: Dict[str, Any]) -> Dict[str, Any]:
    return {"all": list(items)}


# Class 1
add("ADR-2025-2.2.1", "1", leaf("explosive_division", "exists"), status="not_determinable",
    source="ADR 2025 2.2.1.1.1", basis="存在爆炸品项别数据，需试验系列和主管机关确认",
    inputs=["explosive_division"], assumptions=["Class 1 不能仅凭普通理化数据自动确定 UN/配装组"],
    requires=["explosive_division"])
# Class 2
add("ADR-2025-2.2.2-aerosol", "2", leaf("aerosol_category", "exists"), un="UN 1950",
    psn="AEROSOLS", status="provisional", source="ADR 2025 2.2.2.1.6",
    basis="存在气溶胶试验/分类数据", inputs=["aerosol_category"],
    requires=["aerosol_category"])
add("ADR-2025-2.2.2-gas", "2", leaf("gas_group", "exists"), status="not_determinable",
    source="ADR 2025 2.2.2.1.5", basis="存在气体组别数据，需确认 2.1/2.2/2.3 与具体条目",
    inputs=["gas_group"], requires=["gas_group"])
# Class 3
add("ADR-2025-2.2.3-PG-I", "3",
    all_of(leaf("flash_point_c", "le", 60), leaf("initial_boiling_point_c", "le", 35)),
    pg="I", source="ADR 2025 2.2.3.1.3", basis="初沸点 <=35℃",
    inputs=["flash_point_c", "initial_boiling_point_c"],
    requires=["flash_point_c", "initial_boiling_point_c"])
add("ADR-2025-2.2.3-PG-II", "3",
    all_of(leaf("flash_point_c", "lt", 23), leaf("initial_boiling_point_c", "gt", 35)),
    pg="II", source="ADR 2025 2.2.3.1.3", basis="闪点 <23℃ 且初沸点 >35℃",
    inputs=["flash_point_c", "initial_boiling_point_c"],
    requires=["flash_point_c", "initial_boiling_point_c"])
add("ADR-2025-2.2.3-PG-III", "3",
    all_of(leaf("flash_point_c", "ge", 23), leaf("flash_point_c", "le", 60),
           leaf("initial_boiling_point_c", "gt", 35)),
    pg="III", source="ADR 2025 2.2.3.1.3", basis="闪点 23-60℃ 且初沸点 >35℃",
    inputs=["flash_point_c", "initial_boiling_point_c"],
    requires=["flash_point_c", "initial_boiling_point_c"])
add("ADR-2025-2.2.3-PG-II-missing-bp", "3",
    all_of(leaf("flash_point_c", "lt", 23), leaf("initial_boiling_point_c", "missing")),
    pg="II", source="ADR 2025 2.2.3.1.3", basis="闪点 <23℃ 但初沸点缺失，暂按 PG II",
    inputs=["flash_point_c"], assumptions=["初始沸点缺失，Class 3 PG I/II 无法区分"],
    requires=["flash_point_c"])
# Class 4.1
add("ADR-2025-2.2.41", "4.1", leaf("flammable_solid_category", "in", ["1", "2"]),
    pg="II", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="易燃固体试验类别 1/2", inputs=["flammable_solid_category"],
    requires=["flammable_solid_category"])
add("ADR-2025-2.2.41-3", "4.1", leaf("flammable_solid_category", "eq", "3"),
    pg="III", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="易燃固体试验类别 3", inputs=["flammable_solid_category"],
    requires=["flammable_solid_category"])
# Class 4.2
add("ADR-2025-2.2.42-I", "4.2", leaf("pyrophoric", "truthy"), pg="I",
    status="provisional", source="ADR 2025 2.2.42.1.8", basis="自燃物质",
    inputs=["pyrophoric"], requires=["pyrophoric"])
add("ADR-2025-2.2.42-II", "4.2", leaf("self_heating_category", "in", ["1", "2"]),
    pg="II", status="provisional", source="ADR 2025 2.2.42.1.8",
    basis="自热试验类别 1/2", inputs=["self_heating_category"],
    requires=["self_heating_category"])
add("ADR-2025-2.2.42-III", "4.2", leaf("self_heating_category", "eq", "3"),
    pg="III", status="provisional", source="ADR 2025 2.2.42.1.8",
    basis="自热试验类别 3", inputs=["self_heating_category"],
    requires=["self_heating_category"])
# Class 4.3
add("ADR-2025-2.2.43-I", "4.3", leaf("water_reactive_category", "in", ["1"]),
    pg="I", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水反应试验类别 1", inputs=["water_reactive_category"],
    requires=["water_reactive_category"])
add("ADR-2025-2.2.43-II", "4.3", leaf("water_reactive_category", "in", ["2"]),
    pg="II", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水反应试验类别 2", inputs=["water_reactive_category"],
    requires=["water_reactive_category"])
add("ADR-2025-2.2.43-III", "4.3", leaf("water_reactive_category", "in", ["3"]),
    pg="III", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水反应试验类别 3", inputs=["water_reactive_category"],
    requires=["water_reactive_category"])
# Class 5.1
add("ADR-2025-2.2.51-solid-II", "5.1",
    all_of(leaf("oxidizing_category", "in", ["1", "2"]),
           {"not": leaf("oxidizing_form", "in", ["liquid", "液体", "L"])}),
    pg="II", un="UN 1479", psn="OXIDIZING SOLID, N.O.S.", status="provisional",
    source="ADR 2025 2.2.51.1.8", basis="氧化性固体试验类别 1/2",
    inputs=["oxidizing_category", "oxidizing_form"], requires=["oxidizing_category"])
add("ADR-2025-2.2.51-solid-III", "5.1",
    all_of(leaf("oxidizing_category", "eq", "3"),
           {"not": leaf("oxidizing_form", "in", ["liquid", "液体", "L"])}),
    pg="III", un="UN 1479", psn="OXIDIZING SOLID, N.O.S.", status="provisional",
    source="ADR 2025 2.2.51.1.8", basis="氧化性固体试验类别 3",
    inputs=["oxidizing_category", "oxidizing_form"], requires=["oxidizing_category"])
add("ADR-2025-2.2.51-liquid-II", "5.1",
    all_of(leaf("oxidizing_category", "in", ["1", "2"]),
           leaf("oxidizing_form", "in", ["liquid", "液体", "L"])),
    pg="II", un="UN 3139", psn="OXIDIZING LIQUID, N.O.S.", status="provisional",
    source="ADR 2025 2.2.51.1.10", basis="氧化性液体试验类别 1/2",
    inputs=["oxidizing_category", "oxidizing_form"], requires=["oxidizing_category"])
add("ADR-2025-2.2.51-liquid-III", "5.1",
    all_of(leaf("oxidizing_category", "eq", "3"),
           leaf("oxidizing_form", "in", ["liquid", "液体", "L"])),
    pg="III", un="UN 3139", psn="OXIDIZING LIQUID, N.O.S.", status="provisional",
    source="ADR 2025 2.2.51.1.10", basis="氧化性液体试验类别 3",
    inputs=["oxidizing_category", "oxidizing_form"], requires=["oxidizing_category"])
# Class 5.2
add("ADR-2025-2.2.52", "5.2", leaf("organic_peroxide_category", "exists"),
    status="not_determinable", source="ADR 2025 2.2.52.1.4",
    basis="存在有机过氧化物数据，需 SADT/控制温度/配方确认",
    inputs=["organic_peroxide_category"], requires=["organic_peroxide_category"],
    assumptions=["Class 5.2 需要有机过氧化物类型、SADT、控制温度和应急温度"])
# Class 6.1
for pg, oral_cond, dermal_cond, dust_cond, vapor_cond in [
    ("I", ("le", 5), ("le", 50), ("le", 0.2), ("le", 1000)),
    ("II", ("gt", 5), ("gt", 50), ("gt", 0.2), ("gt", 1000)),
    ("III", ("gt", 50), ("gt", 200), ("gt", 2), ("gt", 3000)),
]:
    conditions = []
    for field, (op, value) in [
        ("oral_ld50_mg_kg", oral_cond),
        ("dermal_ld50_mg_kg", dermal_cond),
        ("inhalation_dust_mist_lc50_mg_l", dust_cond),
        ("inhalation_vapor_lc50_ppmv", vapor_cond),
    ]:
        if pg == "II":
            upper = {"oral_ld50_mg_kg": 50, "dermal_ld50_mg_kg": 200,
                     "inhalation_dust_mist_lc50_mg_l": 2,
                     "inhalation_vapor_lc50_ppmv": 3000}[field]
            conditions.append(all_of(leaf(field, "gt", value), leaf(field, "le", upper)))
        elif pg == "III":
            upper = {"oral_ld50_mg_kg": 300, "dermal_ld50_mg_kg": 1000,
                     "inhalation_dust_mist_lc50_mg_l": 4,
                     "inhalation_vapor_lc50_ppmv": 5000}[field]
            conditions.append(all_of(leaf(field, "gt", value), leaf(field, "le", upper)))
        else:
            conditions.append(leaf(field, op, value))
    add(f"ADR-2025-2.2.61-PG-{pg}", "6.1", any_of(*conditions), pg=pg,
        source="ADR 2025 2.2.61.1.7 / 2.2.61.1.8", basis=f"急性毒性阈值 {pg}",
        inputs=["oral_ld50_mg_kg", "dermal_ld50_mg_kg",
                "inhalation_dust_mist_lc50_mg_l", "inhalation_vapor_lc50_ppmv"],
        requires=["oral_ld50_mg_kg", "dermal_ld50_mg_kg",
                  "inhalation_dust_mist_lc50_mg_l", "inhalation_vapor_lc50_ppmv"])
# Class 6.2
add("ADR-2025-2.2.62", "6.2", leaf("infectious_category", "exists"),
    status="not_determinable", source="ADR 2025 2.2.62.1.1",
    basis="存在感染性物质分类数据", inputs=["infectious_category"],
    requires=["infectious_category"],
    assumptions=["Class 6.2 需要 Category A/B、病原体和培养物信息"])
# Class 7
add("ADR-2025-2.2.7", "7", leaf("radionuclide_activity", "exists"),
    status="not_determinable", source="ADR 2025 2.2.7.1.1",
    basis="存在放射性核素/活度数据", inputs=["radionuclide_activity"],
    requires=["radionuclide_activity"],
    assumptions=["Class 7 需要核素、活度、包装类型和运输指数"])
# Class 8
for cat, pg in (("1A", "I"), ("1B", "II"), ("1C", "III")):
    add(f"ADR-2025-2.2.8-{cat}", "8", leaf("skin_corr_category", "eq", cat),
        pg=pg, source="ADR 2025 2.2.8.1.5.3", basis=f"皮肤腐蚀分类 {cat}",
        inputs=["skin_corr_category"], requires=["skin_corr_category"])
# Class 9
add("ADR-2025-2.2.9", "9", any_of(leaf("aquatic_acute", "truthy"),
                                      leaf("aquatic_chronic", "truthy")),
    pg="III", status="provisional", source="ADR 2025 2.2.9.1.10",
    basis="存在水生环境危害", inputs=["aquatic_acute", "aquatic_chronic"],
    requires=["aquatic_acute", "aquatic_chronic"])


def main() -> int:
    payload = {
        "source": "ADR 2025 Part 2 2.2.1–2.2.9",
        "version": "ADR 2025",
        "note": "规则表达式用于候选生成；Class 1/5.2/6.2/7 需专门数据，仍为 not_determinable。",
        "rules": RULES,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rules", len(RULES), "written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
