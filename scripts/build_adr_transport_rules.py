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




# Class 2 aerosol groups and gas groups (more detailed than the simple gas gate).
add("ADR-2025-2.2.2-aerosol-group", "2", leaf("aerosol_group", "exists"),
    un="UN 1950", psn="AEROSOLS", status="provisional",
    source="ADR 2025 2.2.2.1.6", basis="气溶胶组别数据",
    inputs=["aerosol_group"], requires=["aerosol_group"])
add("ADR-2025-2.2.2-gas-group", "2", leaf("gas_group", "in", ["A", "O", "F", "T", "TF", "TC", "TO", "TFC", "TOC"]),
    status="provisional", source="ADR 2025 2.2.2.1.5",
    basis="气体组别 A/O/F/T/TF/TC/TO/TFC/TOC",
    inputs=["gas_group"], requires=["gas_group"])

# Class 4.1 detailed burning/metal powder/friction rules.
add("ADR-2025-2.2.41-burning-II", "4.1",
    all_of(leaf("burning_time_s", "lt", 45), leaf("flame_passes_wetted_zone", "truthy")),
    pg="II", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="燃烧时间 <45 s/100 mm 且火焰越过湿润区",
    inputs=["burning_time_s", "flame_passes_wetted_zone"],
    requires=["burning_time_s", "flame_passes_wetted_zone"])
add("ADR-2025-2.2.41-burning-III", "4.1",
    all_of(leaf("burning_time_s", "lt", 45), leaf("wetted_zone_stops_flame_min", "ge", 4)),
    pg="III", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="燃烧时间 <45 s/100 mm 且湿润区阻止火焰至少 4 min",
    inputs=["burning_time_s", "wetted_zone_stops_flame_min"],
    requires=["burning_time_s", "wetted_zone_stops_flame_min"])
add("ADR-2025-2.2.41-metal-II", "4.1",
    leaf("metal_powder_spread_time_min", "le", 5),
    pg="II", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="金属粉末反应在 5 min 内扩展到全长",
    inputs=["metal_powder_spread_time_min"], requires=["metal_powder_spread_time_min"])
add("ADR-2025-2.2.41-metal-III", "4.1",
    leaf("metal_powder_spread_time_min", "gt", 5),
    pg="III", status="provisional", source="ADR 2025 2.2.41.1.8",
    basis="金属粉末反应超过 5 min 扩展到全长",
    inputs=["metal_powder_spread_time_min"], requires=["metal_powder_spread_time_min"])
add("ADR-2025-2.2.41-friction", "4.1", leaf("friction_ignition", "truthy"),
    status="not_determinable", source="ADR 2025 2.2.41.1.8",
    basis="存在摩擦点火信息；需按类似条目或特殊规定类比",
    inputs=["friction_ignition"], requires=["friction_ignition"],
    assumptions=["摩擦点火不能仅凭单一试验自动分配 UN/PG"])

# Class 4.2 volume/temperature details.
add("ADR-2025-2.2.42-I-pyrophoric", "4.2", leaf("pyrophoric", "truthy"),
    pg="I", status="provisional", source="ADR 2025 2.2.42.1.8",
    basis="自燃物质", inputs=["pyrophoric"], requires=["pyrophoric"])
add("ADR-2025-2.2.42-II-2.5cm", "4.2",
    all_of(leaf("self_heating_2_5cm", "truthy"),
           {"not": leaf("self_heating_450l_ignition_c", "gt", 50)}),
    pg="II", status="provisional", source="ADR 2025 2.2.42.1.8",
    basis="2.5 cm 立方体 140℃ 试验自燃/超过 200℃",
    inputs=["self_heating_2_5cm", "self_heating_450l_ignition_c"],
    requires=["self_heating_2_5cm"])
add("ADR-2025-2.2.42-III-10cm", "4.2",
    all_of(leaf("self_heating_10cm", "truthy"),
           {"not": leaf("self_heating_2_5cm", "truthy")}),
    pg="III", status="provisional", source="ADR 2025 2.2.42.1.8",
    basis="2.5 cm 未发生但 10 cm 立方体 140℃ 试验自燃/超过 200℃",
    inputs=["self_heating_10cm", "self_heating_2_5cm"],
    requires=["self_heating_10cm"])

# Class 4.3 numeric gas-evolution rules.
add("ADR-2025-2.2.43-I-rate", "4.3", leaf("water_reactive_gas_rate_l_kg_min", "ge", 10),
    pg="I", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水易燃气体释放速率 >=10 L/kg/min",
    inputs=["water_reactive_gas_rate_l_kg_min"], requires=["water_reactive_gas_rate_l_kg_min"])
add("ADR-2025-2.2.43-II-rate", "4.3", leaf("water_reactive_gas_rate_l_kg_h", "ge", 20),
    pg="II", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水易燃气体最大释放速率 >=20 L/kg/h",
    inputs=["water_reactive_gas_rate_l_kg_h"], requires=["water_reactive_gas_rate_l_kg_h"])
add("ADR-2025-2.2.43-III-rate", "4.3", leaf("water_reactive_gas_rate_l_kg_h", "gt", 1),
    pg="III", status="provisional", source="ADR 2025 2.2.43.1.8",
    basis="遇水易燃气体最大释放速率 >1 L/kg/h",
    inputs=["water_reactive_gas_rate_l_kg_h"], requires=["water_reactive_gas_rate_l_kg_h"])

# Class 5.1 test method comparison results.
add("ADR-2025-2.2.51-test-solid", "5.1", leaf("oxidizing_solid_test_pg", "in", ["I", "II", "III"]),
    pg="", status="provisional", source="ADR 2025 2.2.51.1.8",
    basis="O.1/O.3 试验与标准混合物比较结果",
    inputs=["oxidizing_solid_test_pg"], requires=["oxidizing_solid_test_pg"],
    assumptions=["最终 PG 需由 O.1/O.3 与标准燃烧时间/速率比较确定"])
add("ADR-2025-2.2.51-test-liquid", "5.1", leaf("oxidizing_liquid_test_pg", "in", ["I", "II", "III"]),
    pg="", status="provisional", source="ADR 2025 2.2.51.1.10",
    basis="O.2 试验与标准压力上升时间比较结果",
    inputs=["oxidizing_liquid_test_pg"], requires=["oxidizing_liquid_test_pg"],
    assumptions=["最终 PG 需由 O.2 与标准压力上升时间比较确定"])

# Class 5.2 type/SADT fields.
add("ADR-2025-2.2.52-type", "5.2", leaf("organic_peroxide_type", "exists"),
    status="not_determinable", source="ADR 2025 2.2.52.1.6",
    basis="有机过氧化物类型 A-G（已分类配方见 2.2.52.4）",
    inputs=["organic_peroxide_type"], requires=["organic_peroxide_type"],
    assumptions=["还需 SADT、控制温度、应急温度；不能仅凭类型自动确定 UN"])
add("ADR-2025-2.2.52-sadt", "5.2", leaf("sadt_c", "exists"),
    status="not_determinable", source="ADR 2025 2.2.52.1.7",
    basis="存在 SADT；需按 7.1.7.3.6 推导控制/应急温度并匹配 UN 3101-3120",
    inputs=["sadt_c"], requires=["sadt_c"])

# Class 6.1 vapor V/LC50 criteria (additional to LC50 threshold rules).
add("ADR-2025-2.2.61-vapor-I", "6.1",
    all_of(leaf("inhalation_vapor_lc50_ppmv", "le", 1000),
           leaf("vapor_saturated_concentration_ppmv", "ge", 10)),
    pg="I", status="provisional", source="ADR 2025 2.2.61.1.8",
    basis="V/LC50 符合 PG I 蒸气判据",
    inputs=["inhalation_vapor_lc50_ppmv", "vapor_saturated_concentration_ppmv"],
    requires=["inhalation_vapor_lc50_ppmv", "vapor_saturated_concentration_ppmv"])
add("ADR-2025-2.2.61-vapor-II", "6.1",
    all_of(leaf("inhalation_vapor_lc50_ppmv", "le", 3000),
           leaf("vapor_saturated_concentration_ppmv", "ge", 1)),
    pg="II", status="provisional", source="ADR 2025 2.2.61.1.8",
    basis="V/LC50 符合 PG II 蒸气判据",
    inputs=["inhalation_vapor_lc50_ppmv", "vapor_saturated_concentration_ppmv"],
    requires=["inhalation_vapor_lc50_ppmv", "vapor_saturated_concentration_ppmv"])

# Class 6.2 Category A/B host routing.
add("ADR-2025-2.2.62-catA-human", "6.2",
    all_of(leaf("infectious_category", "eq", "A"), leaf("infectious_host", "eq", "human")),
    un="UN 2814", psn="INFECTIOUS SUBSTANCE, AFFECTING HUMANS",
    status="not_determinable", source="ADR 2025 2.2.62.1.4.1",
    basis="Category A 感染人类", inputs=["infectious_category", "infectious_host"],
    requires=["infectious_category", "infectious_host"])
add("ADR-2025-2.2.62-catA-animal", "6.2",
    all_of(leaf("infectious_category", "eq", "A"), leaf("infectious_host", "eq", "animal")),
    un="UN 2900", psn="INFECTIOUS SUBSTANCE, AFFECTING ANIMALS ONLY",
    status="not_determinable", source="ADR 2025 2.2.62.1.4.1",
    basis="Category A 仅感染动物", inputs=["infectious_category", "infectious_host"],
    requires=["infectious_category", "infectious_host"])
add("ADR-2025-2.2.62-catB", "6.2", leaf("infectious_category", "eq", "B"),
    un="UN 3373", psn="BIOLOGICAL SUBSTANCE, CATEGORY B",
    status="not_determinable", source="ADR 2025 2.2.62.1.4.2",
    basis="Category B", inputs=["infectious_category"], requires=["infectious_category"])

add("ADR-2025-2.2.62-3549", "6.2", leaf("infectious_medical_waste", "truthy"),
    un="UN 3549", psn="MEDICAL WASTE, CATEGORY A, AFFECTING HUMANS, solid or animal only",
    status="not_determinable", source="ADR 2025 2.2.62.1.4",
    basis="Category A 医疗废物", inputs=["infectious_medical_waste"],
    requires=["infectious_medical_waste"],
    assumptions=["UN 3549 的固/液和 human/animal 子条目仍需按 ADR 2.2.62 确认"])

# Class 7 activity/package/transport-index fields.
add("ADR-2025-2.2.7-radionuclide", "7", leaf("radionuclide", "exists"),
    status="not_determinable", source="ADR 2025 2.2.7.2.2.1",
    basis="存在核素/活度信息", inputs=["radionuclide"], requires=["radionuclide"],
    assumptions=["还需 A1/A2、活度、包装类型、运输指数和易裂变信息"])
add("ADR-2025-2.2.7-transport-index", "7", leaf("transport_index", "exists"),
    status="not_determinable", source="ADR 2025 2.2.7.1.1",
    basis="存在运输指数", inputs=["transport_index"], requires=["transport_index"])

# Class 8 mixture calculation/bridging input gate.
add("ADR-2025-2.2.8-mixture-sum", "8",
    leaf("corrosive_ingredients_pct", "exists"),
    status="not_determinable", source="ADR 2025 2.2.8.1.6.3",
    basis="存在腐蚀性成分浓度/搭桥数据；需按 Figure 2.2.8.1.6.3 逐级计算",
    inputs=["corrosive_ingredients_pct"], requires=["corrosive_ingredients_pct"],
    assumptions=["混合物分层/架桥/1%/5% 步骤尚未固化，不能只凭单一浓度自动给出 PG"])

# Class 9 aquatic mixture sum gate.
add("ADR-2025-2.2.9-mixture", "9",
    any_of(leaf("aquatic_acute_sum", "exists"), leaf("aquatic_chronic_sum", "exists")),
    pg="III", status="provisional", source="ADR 2025 2.2.9.1.10.4",
    basis="存在水生环境混合物加和/浓度数据",
    inputs=["aquatic_acute_sum", "aquatic_chronic_sum"],
    requires=["aquatic_acute_sum", "aquatic_chronic_sum"])

# Class 9 miscellaneous M1-M11 group entry.
add("ADR-2025-2.2.9-misc", "9", all_of(leaf("class9_group", "exists"),
                                      leaf("class9_pg", "missing")),
    pg="III", status="provisional", source="ADR 2025 2.2.9.3",
    basis="Class 9 杂项组 M1-M11（Table A 无明确 PG）", inputs=["class9_group"],
    requires=["class9_group"], assumptions=["具体 UN 仍需按 Table A 和 2.2.9.3 匹配"])
add("ADR-2025-2.2.9-misc-II", "9", all_of(leaf("class9_group", "exists"),
                                         leaf("class9_pg", "eq", "II")),
    pg="II", status="provisional", source="ADR 2025 Table A / 2.2.9.1.15",
    basis="Class 9 杂项组，Table A 指定 PG II", inputs=["class9_group", "class9_pg"],
    requires=["class9_group", "class9_pg"])
add("ADR-2025-2.2.9-misc-III", "9", all_of(leaf("class9_group", "exists"),
                                          leaf("class9_pg", "eq", "III")),
    pg="III", status="provisional", source="ADR 2025 Table A / 2.2.9.1.15",
    basis="Class 9 杂项组，Table A 指定 PG III", inputs=["class9_group", "class9_pg"],
    requires=["class9_group", "class9_pg"])

# Class 9 2.2.9.1.7 battery entries (2.2.9.1.7.1 / 1.7.2).
for chem, label in (("lithium_metal", "锂金属"), ("lithium_ion", "锂离子"), ("sodium_ion", "钠离子")):
    for config, un_value, psn in {
        "lithium_metal": [
            ("standalone", "3090", "LITHIUM METAL BATTERIES"),
            ("contained_in_equipment", "3091", "LITHIUM METAL BATTERIES CONTAINED IN EQUIPMENT"),
            ("packed_with_equipment", "3091", "LITHIUM METAL BATTERIES PACKED WITH EQUIPMENT"),
            ("installed_in_cargo_transport_unit", "3536", "LITHIUM BATTERIES INSTALLED IN CARGO TRANSPORT UNIT"),
        ],
        "lithium_ion": [
            ("standalone", "3480", "LITHIUM ION BATTERIES"),
            ("contained_in_equipment", "3481", "LITHIUM ION BATTERIES CONTAINED IN EQUIPMENT"),
            ("packed_with_equipment", "3481", "LITHIUM ION BATTERIES PACKED WITH EQUIPMENT"),
            ("installed_in_cargo_transport_unit", "3536", "LITHIUM BATTERIES INSTALLED IN CARGO TRANSPORT UNIT"),
        ],
        "sodium_ion": [
            ("standalone", "3551", "SODIUM ION BATTERIES"),
            ("contained_in_equipment", "3552", "SODIUM ION BATTERIES CONTAINED IN EQUIPMENT"),
            ("packed_with_equipment", "3552", "SODIUM ION BATTERIES PACKED WITH EQUIPMENT"),
        ],
    }.get(chem, []):
        add(f"ADR-2025-2.2.9.7-{chem}-{config}", "9",
            all_of(leaf("battery_chemistry", "eq", chem),
                   leaf("battery_configuration", "eq", config),
                   leaf("battery_38_3_passed", "truthy")),
            un=f"UN {un_value}", psn=psn, status="provisional",
            source="ADR 2025 2.2.9.1.7", basis=f"{label}电池：{config}",
            inputs=["battery_chemistry", "battery_configuration", "battery_38_3_passed"],
            requires=["battery_chemistry", "battery_configuration", "battery_38_3_passed"])
# Class 9 2.2.9.1.11 GMO
add("ADR-2025-2.2.9.11-gmo", "9", leaf("is_gmo", "truthy"),
    un="UN 3245", psn="GENETICALLY MODIFIED MICROORGANISMS or GENETICALLY MODIFIED ORGANISMS",
    status="provisional", source="ADR 2025 2.2.9.1.11",
    basis="转基因微生物/生物，需核对非感染性和冷藏变体",
    inputs=["is_gmo"], requires=["is_gmo"])
# Class 9 2.2.9.1.12 is deleted; no rule generated.
# Class 9 2.2.9.1.14 other miscellaneous
add("ADR-2025-2.2.9.14-other", "9", leaf("class9_description", "exists"),
    status="not_determinable", source="ADR 2025 2.2.9.1.14",
    basis="Class 9 其他杂项描述", inputs=["class9_description"],
    requires=["class9_description"],
    assumptions=["仍需 Table A 精确条目和特别规定确认"])

# Class 1 test series gate.
add("ADR-2025-2.2.1-test-series", "1", leaf("explosive_test_series", "exists"),
    status="not_determinable", source="ADR 2025 2.2.1.1.3",
    basis="存在试验系列 1-8 数据", inputs=["explosive_test_series"],
    requires=["explosive_test_series"],
    assumptions=["仍需项别、配装组、主管机关批准和具体 UN 条目"])




# Class 8 weighted mixture calculation (if input provides ingredient data).
add("ADR-2025-2.2.8-mixture-I", "8", leaf("class8_mixture_pg", "eq", "I"),
    pg="I", status="provisional", source="ADR 2025 2.2.8.1.6.3",
    basis="不同 PG 腐蚀性成分加权浓度达到 PG I", inputs=["class8_mixture_pg"],
    requires=["class8_mixture_pg"])
add("ADR-2025-2.2.8-mixture-II", "8", leaf("class8_mixture_pg", "eq", "II"),
    pg="II", status="provisional", source="ADR 2025 2.2.8.1.6.3",
    basis="不同 PG 腐蚀性成分加权浓度达到 PG II", inputs=["class8_mixture_pg"],
    requires=["class8_mixture_pg"])
add("ADR-2025-2.2.8-mixture-III", "8", leaf("class8_mixture_pg", "eq", "III"),
    pg="III", status="provisional", source="ADR 2025 2.2.8.1.6.3",
    basis="不同 PG 腐蚀性成分加权浓度达到 PG III", inputs=["class8_mixture_pg"],
    requires=["class8_mixture_pg"])

# Class 9 aquatic mixture category (if input provides sums/M-factor).
for category in ("Acute 1", "Chronic 1", "Chronic 2"):
    add(f"ADR-2025-2.2.9-{category.replace(' ', '-')}", "9",
        leaf("aquatic_mixture_category", "eq", category),
        pg="III", status="provisional", source="ADR 2025 2.2.9.1.10.4",
        basis=f"水生环境混合物加和分类 {category}",
        inputs=["aquatic_mixture_category"], requires=["aquatic_mixture_category"],
        assumptions=["Class 9 PG 仍需按 2.2.9.1.15 确认"])

# Class 1 classification code gate.
add("ADR-2025-2.2.1-code", "1", leaf("explosive_classification_code", "exists"),
    status="not_determinable", source="ADR 2025 2.2.1.1.4 / 2.2.1.1.5 / 2.2.1.1.6",
    basis="存在 Class 1 分类代码（项别+配装组）",
    inputs=["explosive_classification_code"], requires=["explosive_classification_code"],
    assumptions=["试验系列 1–8 结果、项别、配装组和具体 UN 仍需主管机关/Manual of Tests 确认"])

# Class 5.2 organic peroxide name lookup gate.
add("ADR-2025-2.2.52-un", "5.2", leaf("organic_peroxide_un", "exists"),
    status="not_determinable", source="ADR 2025 2.2.52.4",
    basis="有机过氧化物名称已匹配 UN 3101-3120",
    inputs=["organic_peroxide_un", "organic_peroxide_type"],
    requires=["organic_peroxide_un"],
    assumptions=["仍需浓度、稀释剂、水/惰性固体、包装方法和温度控制条件确认"])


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
