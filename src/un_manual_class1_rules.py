# -*- coding: utf-8 -*-
"""UN Manual Rev.8 Class 1 试验判据执行器与试验系列汇总。

判据数值来源于 UN Manual Part I, Rev.8；每条结果保留 Manual 段落号。
本模块只执行已能从 Manual 判据文本确定的阈值；缺少观测值时返回
not_determinable，不静默推定为 "+" 或 "-"。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from src.un_manual_class1 import criteria_for, test_type

Result = Dict[str, Any]


def _pos(basis: str, **extra: Any) -> Result:
    return {"result": "+", "status": "positive", "basis": basis, **extra}


def _neg(basis: str, **extra: Any) -> Result:
    return {"result": "-", "status": "negative", "basis": basis, **extra}


def _unknown(basis: str, **extra: Any) -> Result:
    return {"result": "", "status": "not_determinable", "basis": basis, **extra}


def _bool(obs: Dict[str, Any], *keys: str) -> Optional[bool]:
    for key in keys:
        if key not in obs or obs.get(key) is None:
            continue
        value = obs.get(key)
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("+", "positive", "yes", "true", "1", "是"):
            return True
        if text in ("-", "negative", "no", "false", "0", "否"):
            return False
    return None


def _num(obs: Dict[str, Any], *keys: str) -> Optional[float]:
    for key in keys:
        value = obs.get(key)
        if value is None or value == "":
            continue
        try:
            return float(str(value).replace("°C", "").replace("mm", "").replace("MPa/ms", "").strip())
        except (TypeError, ValueError):
            continue
    return None


def _any_bool(obs: Dict[str, Any], *keys: str) -> Optional[bool]:
    values = [_bool(obs, key) for key in keys]
    if any(v is True for v in values):
        return True
    if all(v is False for v in values):
        return False
    return None


def _state(obs: Dict[str, Any]) -> str:
    text = str(obs.get("state") or obs.get("phase") or "").strip().lower()
    if "liquid" in text or "液" in text:
        return "liquid"
    if "solid" in text or "固" in text:
        return "solid"
    return ""


def _gap(obs: Dict[str, Any]) -> Result:
    tube = _bool(obs, "tube_completely_fragmented", "tube_fragmented_completely")
    hole = _bool(obs, "witness_plate_hole", "witness_plate_holed")
    if tube is True or hole is True:
        return _pos("管体完全碎裂或见证板被击穿")
    if tube is False and hole is False:
        return _neg("管体未完全碎裂且见证板未击穿")
    return _unknown("缺少 gap test 碎裂/击穿观测")


def _koenen(threshold: float):
    def fn(obs: Dict[str, Any]) -> Result:
        value = _num(obs, "limiting_diameter_mm", "limiting_diameter")
        if value is None:
            return _unknown("缺少 limiting diameter（mm）")
        if value >= threshold:
            return _pos(f"limiting diameter >= {threshold:g} mm")
        return _neg(f"limiting diameter < {threshold:g} mm")
    return fn


def _time_pressure_1(obs: Dict[str, Any]) -> Result:
    pressure = _num(obs, "max_pressure_kpa", "maximum_pressure_kpa")
    if pressure is None:
        return _unknown("缺少最大表压（kPa）")
    if pressure >= 2070:
        return _pos("最大表压 >= 2070 kPa")
    return _neg("最大表压 < 2070 kPa")


def _time_pressure_2(obs: Dict[str, Any]) -> Result:
    pressure = _num(obs, "max_pressure_kpa", "maximum_pressure_kpa")
    time_ms = _num(obs, "pressure_rise_time_ms", "rise_time_ms", "time_690_to_2070_ms")
    if pressure is not None and pressure < 2070:
        return _neg("未达到 2070 kPa")
    if time_ms is None:
        return _unknown("缺少 690→2070 kPa 压力上升时间（ms）")
    if time_ms < 30:
        return _pos("压力上升时间 < 30 ms")
    return _neg("压力上升时间 >= 30 ms 或未达到 2070 kPa")


def _internal_ignition(obs: Dict[str, Any]) -> Result:
    v = _any_bool(obs, "pipe_fragmented", "end_cap_fragmented", "at_least_one_end_cap_fragmented")
    if v is True:
        return _pos("管体或至少一个端盖碎裂为至少两块")
    if v is False:
        return _neg("管体或端盖仅裂开/变形，未碎裂为至少两块")
    return _unknown("缺少管体/端盖碎裂观测")


def _impact_boe(obs: Dict[str, Any]) -> Result:
    state = _state(obs)
    if not state:
        return _unknown("缺少固体/液体状态，不能选择 BOE 阳性阈值")
    pos = _num(obs, "positive_trials", "positive_count")
    trials = _num(obs, "trials", "trial_count")
    if pos is None:
        return _unknown("缺少 positive_trials")
    threshold = 1 if state == "liquid" else 5
    if pos >= threshold:
        return _pos(f"{state} positive_trials={pos:g} >= {threshold}")
    if trials is not None and trials >= threshold:
        return _neg(f"{state} positive_trials={pos:g}/{trials:g} < {threshold}")
    return _unknown("阳性次数不足且试验总次数未完成，不能判定阴性")


def _rotter(obs: Dict[str, Any]) -> Result:
    state = _state(obs)
    if not state:
        return _unknown("缺少固体/液体状态，不能选择 Rotter 判据")
    if state == "liquid":
        h = _num(obs, "median_drop_height_cm", "median_height_cm", "h50")
        if h is None:
            return _unknown("缺少液体 median drop height（cm）")
        return _pos("液体 median height < 14.0 cm") if h < 14.0 else _neg("液体 median height >= 14.0 cm")
    foi = _num(obs, "f_of_i", "figure_of_insensitiveness")
    if foi is None:
        return _unknown("缺少固体 F of I")
    if foi <= 80:
        if _bool(obs, "sct_95_confidence_not_more_sensitive") is True:
            return _neg("SCT 95% 置信下不比 RDX 更敏感")
        return _pos("固体 F of I <= 80")
    return _neg("固体 F of I > 80")


def _bam_fallhammer(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "lowest_impact_energy_j", "lowest_energy_j")
    if value is None:
        return _unknown("缺少 lowest impact energy（J）")
    return _pos("lowest impact energy <= 2 J") if value <= 2 else _neg("lowest impact energy > 2 J")


def _fallhammer_30kg(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "limiting_drop_height_m", "lowest_drop_height_m")
    if value is None:
        return _unknown("缺少 limiting drop height（m）")
    return _pos("limiting drop height < 0.75 m") if value < 0.75 else _neg("limiting drop height >= 0.75 m")


def _modified12(obs: Dict[str, Any]) -> Result:
    state = _state(obs)
    if not state:
        return _unknown("缺少固体/液体状态，不能选择 Modified 12 判据")
    h50 = _num(obs, "h50", "median_drop_height", "h50_cm")
    ref = _num(obs, "reference_h50", "reference_h50_cm")
    if h50 is None or ref is None:
        return _unknown("缺少 H50 或 reference H50")
    if state == "liquid":
        return _pos("液体 H50 < isopropyl nitrate reference") if h50 < ref else _neg("液体 H50 >= reference")
    return _pos("固体 H50 <= dry RDX reference") if h50 <= ref else _neg("固体 H50 > dry RDX reference")


def _impact_sensitivity(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "lowest_positive_height_mm", "lowest_height_mm")
    if value is None:
        return _unknown("缺少 lowest positive height（mm）")
    return _pos("lowest positive height < 100 mm") if value < 100 else _neg("lowest positive height >= 100 mm")


def _mbom(obs: Dict[str, Any]) -> Result:
    pos = _num(obs, "positive_trials", "positive_count")
    if pos is None:
        return _unknown("缺少 positive_trials")
    return _pos("至少 1/6 次试验出现反应") if pos >= 1 else _neg("6 次试验均无反应")


def _friction_bam(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "lowest_friction_load_n", "lowest_load_n")
    if value is None:
        return _unknown("缺少 lowest friction load（N）")
    return _pos("lowest friction load < 80 N") if value < 80 else _neg("lowest friction load >= 80 N")


def _rotary_friction(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "f_of_f", "figure_of_friction")
    if value is None:
        return _unknown("缺少 F of F")
    if value <= 3.0:
        if _bool(obs, "sct_95_confidence_not_more_sensitive") is True:
            return _neg("SCT 95% 置信下不比 RDX 更敏感")
        return _pos("F of F <= 3.0")
    return _neg("F of F > 3.0")


def _friction_sensitivity(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "lower_impact_friction_limit_mpa", "lower_friction_limit_mpa")
    if value is None:
        return _unknown("缺少 lower impact friction sensitivity limit（MPa）")
    return _pos("lower friction limit < 200 MPa") if value < 200 else _neg("lower friction limit >= 200 MPa")


def _abl(obs: Dict[str, Any]) -> Result:
    load = _num(obs, "lowest_friction_load_n", "lowest_load_n")
    speed = _num(obs, "velocity_m_s", "speed_m_s")
    if load is None or speed is None:
        return _unknown("缺少 lowest friction load / velocity")
    limit = 250.0 if abs(speed - 2.4) < 0.05 else (445.0 if abs(speed - 1.2) < 0.05 else None)
    if limit is None:
        return _unknown("ABL 速度不是 2.4 m/s 或 1.2 m/s")
    return _pos(f"lowest friction load <= {limit:g} N") if load <= limit else _neg(f"lowest friction load > {limit:g} N")


def _thermal_3c1(obs: Dict[str, Any]) -> Result:
    if _bool(obs, "ignition_or_explosion", "explosion_or_ignition") is True:
        return _pos("发生点火或爆炸")
    rise = _num(obs, "temperature_rise_c", "self_heating_c")
    if rise is not None:
        if rise >= 3:
            return _pos("自热温升 >= 3 °C")
        if _bool(obs, "no_changes") is True:
            return _neg("无变化")
        return _unknown("自热温升 < 3 °C，需追加试验/评估")
    if _bool(obs, "ignition_or_explosion", "explosion_or_ignition") is False and _bool(obs, "no_changes") is True:
        return _neg("无点火/爆炸且无变化")
    return _unknown("缺少点火/爆炸或温升观测")


def _thermal_3c2(obs: Dict[str, Any]) -> Result:
    rise = _num(obs, "temperature_rise_c", "self_heating_c")
    if rise is None:
        return _unknown("缺少 temperature rise（°C）")
    return _pos("温升 > 1.5 °C") if rise > 1.5 else _neg("温升 <= 1.5 °C")


def _small_burn(obs: Dict[str, Any]) -> Result:
    v = _bool(obs, "explosion_observed", "explodes")
    if v is True:
        return _pos("任一试验样品发生爆炸")
    if v is False:
        return _neg("未发生爆炸")
    return _unknown("缺少燃烧试验爆炸观测")


def _thermal_4a(obs: Dict[str, Any]) -> Result:
    keys = ("explodes", "ignites", "temperature_rise_gt_3", "outer_casing_damaged", "dangerous_exudation")
    v = _any_bool(obs, *keys)
    if v is True:
        return _pos("发生爆炸/点火/温升>3°C/外壳损坏/危险渗出之一")
    if v is False:
        return _neg("无外部效应且温升不超过 3°C")
    # 允许直接传 temperature_rise_c
    rise = _num(obs, "temperature_rise_c")
    if rise is not None:
        return _pos("温升 > 3 °C") if rise > 3 else _neg("温升 <= 3 °C")
    return _unknown("缺少 4(a) 外部效应观测")


def _steel_drop(obs: Dict[str, Any]) -> Result:
    det = _bool(obs, "detonation_after_drop", "detonates")
    if det is True:
        return _pos("5 m 或更低落下后发生爆轰")
    if det is False:
        local = _bool(obs, "local_reaction_without_detonation")
        if local is True:
            return _neg("5 m 落下后仅局部反应、无爆轰", warnings=["不得使用金属包装，除非证明安全"])
        return _neg("5 m 落下后无反应")
    return _unknown("缺少落下后爆轰/反应观测")


def _drop12(obs: Dict[str, Any]) -> Result:
    v = _bool(obs, "fire_or_explosion", "fire_or_explosion_from_impact")
    if v is True:
        return _pos("冲击导致火灾或爆炸")
    if v is False:
        return _neg("三次落下均无火灾或爆炸")
    return _unknown("缺少 fire/explosion 观测")


def _witness_or_lead(obs: Dict[str, Any]) -> Result:
    witness = _bool(obs, "witness_plate_torn_or_penetrated", "witness_plate_torn", "witness_plate_penetrated")
    compression = _num(obs, "lead_cylinder_compression_mm")
    if witness is True or (compression is not None and compression >= 3.2):
        return _pos("见证板撕裂/穿透或铅柱压缩 >= 3.2 mm")
    if witness is False and (compression is None or compression < 3.2):
        return _neg("见证板未撕裂/穿透且铅柱压缩 < 3.2 mm")
    return _unknown("缺少见证板/铅柱观测")


def _average_blast(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "average_air_blast_overpressure_kpa", "average_air_blast_kpa", "overpressure_kpa")
    if value is None:
        return _unknown("缺少 average air blast overpressure（kPa）")
    return _pos("平均最大超压 >= 27 kPa") if value >= 27 else _neg("平均最大超压 < 27 kPa")


def _dpdt(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "average_max_dp_dt_mpa_per_ms", "max_dp_dt_mpa_per_ms", "dpdt_mpa_per_ms")
    if value is None:
        return _unknown("缺少 (dp/dt)max（MPa/ms）")
    return _pos("平均 (dp/dt)max > 15 MPa/ms") if value > 15 else _neg("平均 (dp/dt)max <= 15 MPa/ms")


def _response_more_than_burning(obs: Dict[str, Any]) -> Result:
    v = _bool(obs, "response_more_severe_than_burning")
    if v is True:
        return _pos("响应等级比燃烧更严重")
    if v is False:
        return _neg("响应等级不高于燃烧")
    return _unknown("缺少响应等级")


def _gmo_8a(obs: Dict[str, Any]) -> Result:
    rise = _num(obs, "temperature_rise_c", "max_temperature_excess_c")
    if rise is None:
        return _unknown("缺少样品相对试验箱温升（°C）")
    return _pos("7 天内温升 >= 6 °C") if rise >= 6 else _neg("7 天内温升 < 6 °C")


def _gmo_8c(obs: Dict[str, Any]) -> Result:
    negatives = _num(obs, "negative_results", "negative_count")
    tests = _num(obs, "tests", "test_count")
    if negatives is None:
        return _unknown("缺少 negative_results")
    if negatives >= 3:
        return _neg("最多 5 次试验内取得 3 个阴性结果")
    if tests is not None and tests >= 5:
        return _pos("5 次试验内未取得 3 个阴性结果")
    return _unknown("尚未完成最多 5 次试验")


def _vented(obs: Dict[str, Any]) -> Result:
    if _bool(obs, "valid") is False:
        return _unknown("试验有效性条件未满足")
    v = _bool(obs, "explosion_or_fragmentation", "pipe_explosion", "pipe_fragmentation")
    if v is True:
        return _pos("发生爆炸或管体碎裂")
    if v is False:
        return _neg("未发生爆炸或管体碎裂")
    return _unknown("缺少 vented pipe 观测")


def _mbp(obs: Dict[str, Any]) -> Result:
    value = _num(obs, "mbp_mpa", "minimum_burning_pressure_mpa", "mbp")
    if value is None:
        return _unknown("缺少 MBP（MPa）")
    return _pos("MBP < 5.6 MPa") if value < 5.6 else _neg("MBP >= 5.6 MPa")


def _bool_test(*keys: str, basis: str, positive_if: bool = True):
    def fn(obs: Dict[str, Any]) -> Result:
        v = _bool(obs, *keys)
        if v is None:
            return _unknown(f"缺少 {keys[0]} 观测")
        if v is positive_if:
            return _pos(basis)
        return _neg(basis.replace("发生", "未发生").replace("是", "不是"))
    return fn


def _mass_explosion(obs: Dict[str, Any]) -> Result:
    v = _bool(obs, "mass_explosion", "mass_explosion_observed")
    if v is True:
        return _pos("6(a) 质量爆炸")
    if v is False:
        return _neg("6(a) 无质量爆炸")
    return _unknown("缺少 6(a) 质量爆炸观测")


def _stack(obs: Dict[str, Any]) -> Result:
    v = _bool(obs, "more_than_one_package_explodes", "propagation_between_packages")
    if v is True:
        return _pos("多包件几乎同时爆炸")
    if v is False:
        return _neg("未发生多包件近乎同时爆炸")
    return _unknown("缺少 6(b) 堆垛爆炸观测")


def _bonfire(obs: Dict[str, Any]) -> Result:
    flags = {
        "1.1": _bool(obs, "mass_explosion"),
        "1.2": _bool(obs, "dangerous_projection", "dangerous_projections"),
        "1.3": _any_bool(obs, "radiant_heat", "violent_burning"),
    }
    for division, value in flags.items():
        if value is True:
            return _pos(f"6(c) 判据指向 Division {division}", division=division)
    if all(v is False for v in flags.values()):
        return _neg("6(c) 无质量爆炸/危险抛射/辐射热/剧烈燃烧", division="1.4")
    return _unknown("缺少 6(c) 外部火灾结果")


def _lowest_friction_load(obs: Dict[str, Any]) -> Result:
    return _abl(obs)


def _impact_lowest(obs: Dict[str, Any]) -> Result:
    return _impact_sensitivity(obs)


EVALUATORS: Dict[str, Callable[[Dict[str, Any]], Result]] = {
    "1(A)": _gap, "2(A)": _gap,
    "1(B)": _koenen(1.0), "2(B)": _koenen(2.0),
    "1(C)(I)": _time_pressure_1, "2(C)(I)": _time_pressure_2,
    "1(C)(II)": _internal_ignition, "2(C)(II)": _internal_ignition,
    "3(A)(I)": _impact_boe,
    "3(A)(II)": _bam_fallhammer,
    "3(A)(III)": _rotter,
    "3(A)(IV)": _fallhammer_30kg,
    "3(A)(V)": _modified12,
    "3(A)(VI)": _impact_sensitivity,
    "3(A)(VII)": _mbom,
    "3(B)(I)": _friction_bam,
    "3(B)(II)": _rotary_friction,
    "3(B)(III)": _friction_sensitivity,
    "3(B)(IV)": _abl,
    "3(C)(I)": _thermal_3c1, "3(C)(II)": _thermal_3c2,
    "3(D)": _small_burn,
    "4(A)": _thermal_4a,
    "4(B)(I)": _steel_drop, "4(B)(II)": _drop12,
    "5(A)": _witness_or_lead,
    "5(B)(I)": _bool_test("detonation_any_trial", basis="任一试验发生爆轰"),
    "5(B)(II)": _bool_test("witness_plate_hole", "hole_punched", basis="见证板被击穿"),
    "5(B)(III)": _bool_test("tube_fragmentation", "tube_fragmented", basis="管体碎裂"),
    "5(C)": _bool_test("explodes", "explosion_observed", basis="外部火灾试验中发生爆炸"),
    "6(A)": _mass_explosion, "6(B)": _stack,
    "6(C)": _bonfire,
    "6(D)": _bool_test("hazardous_effect_outside_package", basis="包件外出现危险效应"),
    "7(A)": _witness_or_lead,
    "7(B)": _bool_test("hole_punched", "witness_plate_hole", basis="见证板被击穿", positive_if=True),
    "7(C)(I)": _average_blast, "7(C)(II)": _dpdt,
    "7(D)(I)": _bool_test("explosion_or_detonation", basis="任一试验发生爆炸或爆轰"),
    "7(D)(II)": _dpdt,
    "7(E)": _bool_test("detonation_or_fragments_over_15m", "detonation_or_violent_reaction", basis="爆轰或抛射超过 15 m"),
    "7(F)": _bool_test("detonation_or_violent_reaction", "detonation", basis="爆轰或剧烈反应"),
    "7(G)": _response_more_than_burning, "7(H)": _response_more_than_burning,
    "7(J)": _response_more_than_burning, "7(L)": _response_more_than_burning,
    "7(K)": _bool_test("detonation_propagated_donor_to_acceptor", "propagation", basis="堆垛中爆轰传播"),
    "8(A)": _gmo_8a, "8(B)": _bool_test("hole_punched", "witness_plate_hole", basis="见证板被击穿"),
    "8(C)": _gmo_8c, "8(D)(I)": _vented, "8(D)(II)": _vented, "8(E)": _mbp,
}


def evaluate_test(code: str, observations: Optional[Dict[str, Any]] = None) -> Result:
    row = test_type(code)
    if not row:
        return {"code": str(code), "status": "not_found", "result": "", "basis": "未知 Class 1 试验代码"}
    canonical = str(row.get("code") or code)
    obs = observations if isinstance(observations, dict) else {}
    fn = EVALUATORS.get(canonical)
    if fn is None:
        out: Result = _unknown("该试验尚无自动化判据")
    else:
        out = fn(obs)
    out.update({
        "code": canonical, "series": str(row.get("test_series") or ""),
        "name": row.get("name") or "", "paragraph": row.get("paragraph") or "",
        "criteria_paragraphs": [c.get("id") for c in criteria_for(canonical)],
    })
    return out


def _sign(result: Any) -> str:
    if isinstance(result, dict):
        return str(result.get("result") or "")
    return str(result or "")


def _group_sign(results: Dict[str, Any], codes: List[str]) -> str:
    values = [_sign(results.get(code)) for code in codes if code in results]
    if "+" in values:
        return "+"
    if values and all(v == "-" for v in values):
        return "-"
    return ""


def evaluate_series(series: int, results: Dict[str, Any]) -> Dict[str, Any]:
    """由逐试验 +/- 结果回答 Manual 系列问题；缺少任一必要组时返回 None。"""
    values = results if isinstance(results, dict) else {}
    series = int(series)
    if series == 1:
        groups = {
            "1(a)": _group_sign(values, ["1(A)"]),
            "1(b)": _group_sign(values, ["1(B)"]),
            "1(c)": _group_sign(values, ["1(C)(I)", "1(C)(II)"]),
        }
        if "+" in groups.values():
            return {"series": 1, "status": "determined", "explosive": True, "groups": groups}
        if all(v == "-" for v in groups.values()):
            return {"series": 1, "status": "determined", "explosive": False, "groups": groups}
        return {"series": 1, "status": "not_determinable", "explosive": None, "groups": groups}
    if series == 2:
        groups = {
            "2(a)": _group_sign(values, ["2(A)"]),
            "2(b)": _group_sign(values, ["2(B)"]),
            "2(c)": _group_sign(values, ["2(C)(I)", "2(C)(II)"]),
        }
        if "+" in groups.values():
            return {"series": 2, "status": "determined", "sensitive": True, "groups": groups}
        if all(v == "-" for v in groups.values()):
            return {"series": 2, "status": "determined", "sensitive": False, "groups": groups}
        return {"series": 2, "status": "not_determinable", "sensitive": None, "groups": groups}
    if series == 3:
        thermal = _group_sign(values, ["3(C)(I)", "3(C)(II)"])
        sens_groups = {
            "3(a)": _group_sign(values, [k for k in values if k.startswith("3(A)")]),
            "3(b)": _group_sign(values, [k for k in values if k.startswith("3(B)")]),
            "3(d)": _group_sign(values, ["3(D)"]),
        }
        stable = False if thermal == "+" else (True if thermal == "-" else None)
        too_sensitive = True if "+" in sens_groups.values() else (False if all(v == "-" for v in sens_groups.values()) else None)
        return {"series": 3, "status": "determined" if stable is not None and too_sensitive is not None else "not_determinable",
                "thermally_stable": stable, "too_sensitive": too_sensitive,
                "thermal_result": thermal, "groups": sens_groups}
    if series == 4:
        groups = {
            "4(a)": _group_sign(values, ["4(A)"]),
            "4(b)": _group_sign(values, ["4(B)(I)", "4(B)(II)"]),
        }
        if "+" in groups.values():
            return {"series": 4, "status": "determined", "too_dangerous": True, "groups": groups}
        if all(v == "-" for v in groups.values()):
            return {"series": 4, "status": "determined", "too_dangerous": False, "groups": groups}
        return {"series": 4, "status": "not_determinable", "too_dangerous": None, "groups": groups}
    if series == 5:
        groups = {
            "5(a)": _group_sign(values, ["5(A)"]),
            "5(b)": _group_sign(values, ["5(B)(I)", "5(B)(II)", "5(B)(III)"]),
            "5(c)": _group_sign(values, ["5(C)"]),
        }
        if "+" in groups.values():
            return {"series": 5, "status": "determined", "division_1_5": False, "groups": groups}
        if all(v == "-" for v in groups.values()):
            return {"series": 5, "status": "determined", "division_1_5": True, "groups": groups}
        return {"series": 5, "status": "not_determinable", "division_1_5": None, "groups": groups}
    if series == 6:
        # 6(a)/6(b) 的质量爆炸/传播优先；6(c) 的 + 结果通过 division 字段给出。
        if _group_sign(values, ["6(A)"]) == "+" or _group_sign(values, ["6(B)"]) == "+":
            return {"series": 6, "status": "determined", "division": "1.1"}
        c = values.get("6(C)")
        if isinstance(c, dict) and c.get("division"):
            return {"series": 6, "status": "determined", "division": str(c["division"])}
        if _group_sign(values, ["6(A)"]) == "-" and _group_sign(values, ["6(B)"]) == "-":
            return {"series": 6, "status": "not_determinable", "division": None,
                    "basis": "需继续 6(c)/6(d) 判定"}
        return {"series": 6, "status": "not_determinable", "division": None}
    if series == 7:
        eis_groups = {
            "7(a-f)": _group_sign(values, [k for k in values if k.startswith("7(A)") or k.startswith("7(B)") or k.startswith("7(C)") or k.startswith("7(D)") or k.startswith("7(E)") or k.startswith("7(F)")]),
        }
        article_groups = {
            "7(g)": _group_sign(values, ["7(G)"]), "7(h)": _group_sign(values, ["7(H)"]),
            "7(j)": _group_sign(values, ["7(J)"]), "7(k)": _group_sign(values, ["7(K)"]),
            "7(l)": _group_sign(values, ["7(L)"]),
        }
        eis = False if "+" in eis_groups.values() else (True if all(v == "-" for v in eis_groups.values()) else None)
        if "+" in article_groups.values():
            division_1_6 = False
        elif all(v == "-" for v in article_groups.values()) and eis is True:
            division_1_6 = True
        else:
            division_1_6 = None
        return {"series": 7, "status": "determined" if division_1_6 is not None else "not_determinable",
                "eis": eis, "division_1_6": division_1_6, "groups": article_groups}
    if series == 8:
        groups = {
            "8(a)": _group_sign(values, ["8(A)"]),
            "8(b)": _group_sign(values, ["8(B)"]),
            "8(c)": _group_sign(values, ["8(C)"]),
            "8(e)": _group_sign(values, ["8(E)"]),
        }
        if "+" in groups.values():
            return {"series": 8, "status": "determined", "ane_passed": False, "groups": groups}
        if all(v == "-" for v in groups.values()):
            return {"series": 8, "status": "determined", "ane_passed": True, "groups": groups}
        return {"series": 8, "status": "not_determinable", "ane_passed": None, "groups": groups}
    return {"series": series, "status": "not_determinable", "basis": "未知系列"}


def classify_from_test_results(results: Dict[str, Any], compatibility_group: str = "") -> Dict[str, Any]:
    """汇总逐试验结果并调用高层 Class 1 判定。"""
    from src.adr_class1 import classify_from_tests
    s1 = evaluate_series(1, results)
    s2 = evaluate_series(2, results)
    s3 = evaluate_series(3, results)
    s4 = evaluate_series(4, results)
    s5 = evaluate_series(5, results)
    s6 = evaluate_series(6, results)
    s7 = evaluate_series(7, results)
    s8 = evaluate_series(8, results)
    data: Dict[str, Any] = {
        "series1_explosive": s1.get("explosive"),
        "series2_sensitive": s2.get("sensitive"),
        "series3_thermally_stable": s3.get("thermally_stable"),
        "series3_too_sensitive": s3.get("too_sensitive"),
        "series4_too_dangerous": s4.get("too_dangerous"),
        "series5_division_1_5": s5.get("division_1_5"),
        "series6_division": s6.get("division"),
        "series7_division_1_6": s7.get("division_1_6"),
        "series8_ane_passed": s8.get("ane_passed"),
        "compatibility_group": compatibility_group,
    }
    out = classify_from_tests(data)
    out["series_results"] = {str(k): v for k, v in {
        "1": s1, "2": s2, "3": s3, "4": s4, "5": s5, "6": s6, "7": s7, "8": s8,
    }.items()}
    out["inputs"] = data
    return out


def summary_text() -> str:
    total = len(__import__("src.un_manual_class1", fromlist=["test_types"]).test_types())
    return "\n".join([
        "UN Manual Rev.8 Class 1 判据执行器",
        f"试验类型：{total}",
        f"已绑定执行器：{len(EVALUATORS)}",
        "未提供观测值 -> not_determinable",
    ])


__all__ = ["evaluate_test", "evaluate_series", "classify_from_test_results", "EVALUATORS", "summary_text"]
