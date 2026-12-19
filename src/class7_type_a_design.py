# -*- coding: utf-8 -*-
"""ADR 6.4.7 / 6.4.15 Type A 包件设计试验条件的可审计检查。

试验阈值：水喷 5 cm/h 至少 1 h；自由跌落 1.2 m；堆码 24 h，载荷取
5 倍最大包件重量或 13 kPa × 垂直投影面积的较大者；贯穿试验使用
6 kg、3.2 cm 直径半球端钢棒从 1 m 落下。接受条件：内容物不泄漏/不扩散，
外表面剂量率不超过试验前的 120%。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _check(name: str, value: Any, passed: Optional[bool], basis: str) -> Dict[str, Any]:
    return {"name": name, "value": value, "passed": passed, "basis": basis}


def type_a_design_test_assessment(
    water_spray_passed: Optional[bool] = None,
    drop_height_m: Optional[float] = None,
    drop_passed: Optional[bool] = None,
    stacking_duration_h: Optional[float] = None,
    stacking_load_pa: Optional[float] = None,
    package_mass_kg: Optional[float] = None,
    vertically_projected_area_m2: Optional[float] = None,
    penetration_bar_mass_kg: Optional[float] = None,
    penetration_bar_diameter_cm: Optional[float] = None,
    penetration_drop_height_m: Optional[float] = None,
    penetration_passed: Optional[bool] = None,
    leakage_passed: Optional[bool] = None,
    radiation_increase_percent: Optional[float] = None,
) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    checks.append(_check("water_spray", water_spray_passed, water_spray_passed,
                         "5 cm/h 至少 1 h 水喷试验"))
    if drop_height_m is not None:
        checks.append(_check("drop_height_m", drop_height_m, float(drop_height_m) >= 1.2,
                             "自由跌落高度 >= 1.2 m"))
    else:
        checks.append(_check("drop_height_m", None, None, "缺少自由跌落高度"))
    checks.append(_check("drop_passed", drop_passed, drop_passed,
                         "自由跌落试验后无泄漏/扩散且屏蔽完整"))
    if package_mass_kg is not None and vertically_projected_area_m2 not in (None, 0):
        required = max(5.0 * float(package_mass_kg) * 9.81 / float(vertically_projected_area_m2), 13000.0)
    else:
        required = None
    if stacking_load_pa is not None and required is not None:
        checks.append(_check("stacking_load_pa", stacking_load_pa, float(stacking_load_pa) >= required,
                             f"堆码载荷 >= {required:.1f} Pa（max(5×最大重量, 13 kPa)）"))
    else:
        checks.append(_check("stacking_load_pa", stacking_load_pa, None, "缺少堆码载荷或包件质量/投影面积"))
    if stacking_duration_h is not None:
        checks.append(_check("stacking_duration_h", stacking_duration_h, float(stacking_duration_h) >= 24,
                             "堆码持续时间 >= 24 h"))
    else:
        checks.append(_check("stacking_duration_h", None, None, "缺少堆码时间"))
    if penetration_bar_mass_kg is not None:
        checks.append(_check("penetration_bar_mass_kg", penetration_bar_mass_kg, float(penetration_bar_mass_kg) >= 6.0,
                             "贯穿钢棒质量 >= 6 kg"))
    if penetration_bar_diameter_cm is not None:
        checks.append(_check("penetration_bar_diameter_cm", penetration_bar_diameter_cm,
                             float(penetration_bar_diameter_cm) >= 3.2, "贯穿钢棒直径 >= 3.2 cm"))
    if penetration_drop_height_m is not None:
        checks.append(_check("penetration_drop_height_m", penetration_drop_height_m,
                             float(penetration_drop_height_m) >= 1.0, "贯穿钢棒落下高度 >= 1 m"))
    checks.append(_check("penetration_passed", penetration_passed, penetration_passed,
                         "贯穿试验后无泄漏/扩散"))
    checks.append(_check("leakage_passed", leakage_passed, leakage_passed,
                         "所有试验后内容物无损失或扩散"))
    if radiation_increase_percent is not None:
        checks.append(_check("radiation_increase_percent", radiation_increase_percent,
                             float(radiation_increase_percent) <= 20.0,
                             "外表面最大剂量率增加 <= 20%"))
    else:
        checks.append(_check("radiation_increase_percent", None, None, "缺少试验前后剂量率"))
    failed = [c for c in checks if c["passed"] is False]
    unknown = [c for c in checks if c["passed"] is None]
    status = "failed" if failed else ("not_determinable" if unknown else "passed")
    return {"status": status, "checks": checks,
            "basis": "ADR 6.4.7 Type A 包件 / 6.4.15 正常运输条件试验"}


__all__ = ["type_a_design_test_assessment"]
