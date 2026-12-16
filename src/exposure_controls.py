# -*- coding: utf-8 -*-
"""基于统一评估的危害驱动暴露控制建议。

仅生成保守的工程控制/个体防护提示，不替代现场职业卫生评估。
"""

from __future__ import annotations

from typing import Any, Dict, Set


def recommend_exposure_controls(assessment: Any) -> Dict[str, str]:
    hazards = list(getattr(assessment, "hazards", []) or [])
    keys: Set[str] = {str(h.hazard_key or "") for h in hazards}
    flammable = "class3" in keys or "flam_solid" in keys or "flam_gas" in keys
    corrosive = "skin_corr" in keys or "eye_dam" in keys
    toxic_inhalation = "acute" in keys or "asp" in keys or "resp_sens" in keys
    dust = "dust" in keys or "stot_se" in keys or "stot_re" in keys

    engineering = "生产过程密闭，局部排风。"
    if flammable:
        engineering += "使用防爆通风/电气设备，远离火种、热源。"
    if dust:
        engineering += "产生粉尘时设置局部除尘。"
    if corrosive:
        engineering += "设置紧急洗眼器和安全淋浴。"
    if toxic_inhalation or "acute" in keys:
        engineering += "存在吸入暴露时优先采用密闭/局部排风。"

    respiratory = "一般作业时不需要特殊呼吸防护；浓度超过职业接触限值时佩戴合适的呼吸防护用品。"
    if toxic_inhalation:
        respiratory = "存在吸入毒性/致敏或吸入危害时，优先密闭/局部排风；浓度超标或应急时使用经认证的呼吸防护用品。"
    if dust:
        respiratory += " 粉尘作业时使用防尘口罩。"
    if flammable:
        respiratory += " 火灾/泄漏应急时使用自给式呼吸器。"

    eye = "佩戴化学安全防护眼镜。"
    if corrosive:
        eye = "佩戴化学安全护目镜，必要时使用全面罩；设置洗眼器。"
    hand = "佩戴耐化学品手套。"
    if corrosive:
        hand = "佩戴与物料相容的耐腐蚀手套，定期检查完整性。"
    skin = "穿普通工作服。"
    if corrosive:
        skin = "穿防化学品渗透的防护服；避免皮肤接触。"
    if flammable:
        skin += " 使用防静电工作服和鞋。"
    special = "高浓度或密闭空间作业须使用自给式呼吸器并由监护人确认。"
    return {
        "工程控制": engineering,
        "呼吸系统防护": respiratory,
        "眼睛防护": eye,
        "手防护": hand,
        "皮肤和身体防护": skin,
        "特殊条件下的特殊防护措施": special,
    }


__all__ = ["recommend_exposure_controls"]
