# -*- coding: utf-8 -*-
"""GHS 自动分类：基于物化性质与 LD50 等判定 GHS 分类，生成 H/P 声明及推理依据"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .ghs_classifier import H_CODE_DESCRIPTIONS, P_CODE_DESCRIPTIONS


@dataclass
class GHSClassification:
    """GHS 分类结果"""
    h_statements: List[str] = field(default_factory=list)
    p_statements: List[str] = field(default_factory=list)
    signal_word: str = "警告"
    hazard_categories: List[str] = field(default_factory=list)
    pictograms: List[str] = field(default_factory=list)  # 象形图代码，如 GHS02, GHS06
    rationale: List[str] = field(default_factory=list)   # 分类依据 / 推理过程

    def to_dict(self) -> Dict[str, Any]:
        return {
            "h_statements": self.h_statements,
            "p_statements": self.p_statements,
            "signal_word": self.signal_word,
            "hazard_categories": self.hazard_categories,
            "pictograms": self.pictograms,
            "rationale": self.rationale,
        }


# H 代码 → GHS 象形图（简化映射；与 ghs_pictogram_mapper 的类别映射保持一致）
H_TO_PICTOGRAM: Dict[str, str] = {
    "H200": "GHS01", "H201": "GHS01", "H202": "GHS01", "H203": "GHS01", "H204": "GHS01", "H205": "GHS01",
    "H220": "GHS02", "H221": "GHS02", "H222": "GHS02", "H223": "GHS02",
    "H224": "GHS02", "H225": "GHS02", "H226": "GHS02", "H227": "GHS02",
    "H228": "GHS02", "H229": "GHS02", "H230": "GHS02", "H231": "GHS02",
    "H240": "GHS02", "H241": "GHS02", "H242": "GHS02",
    "H250": "GHS02", "H251": "GHS02", "H252": "GHS02",
    "H260": "GHS02", "H261": "GHS02",
    "H270": "GHS03", "H271": "GHS03", "H272": "GHS03",
    "H280": "GHS04", "H281": "GHS04",
    "H290": "GHS05", "H314": "GHS05", "H318": "GHS05",
    "H300": "GHS06", "H301": "GHS06", "H310": "GHS06", "H311": "GHS06",
    "H330": "GHS06", "H331": "GHS06",
    "H302": "GHS07", "H312": "GHS07", "H332": "GHS07",
    "H315": "GHS07", "H319": "GHS07", "H317": "GHS07",
    "H335": "GHS07", "H336": "GHS07",
    "H304": "GHS08", "H334": "GHS08",
    "H340": "GHS08", "H341": "GHS08", "H350": "GHS08", "H351": "GHS08",
    "H360": "GHS08", "H361": "GHS08", "H370": "GHS08", "H371": "GHS08",
    "H372": "GHS08", "H373": "GHS08",
    "H400": "GHS09", "H401": "GHS09", "H402": "GHS09",
    "H410": "GHS09", "H411": "GHS09", "H412": "GHS09",
}


def _ld50_to_category_oral(ld50_mg_kg: Optional[float]) -> Optional[int]:
    """LD50 口服 (mg/kg) → 急性毒性类别 (1–5)。"""
    if ld50_mg_kg is None or ld50_mg_kg <= 0:
        return None
    if ld50_mg_kg <= 5:
        return 1
    if ld50_mg_kg <= 50:
        return 2
    if ld50_mg_kg <= 300:
        return 3
    if ld50_mg_kg <= 2000:
        return 4
    if ld50_mg_kg <= 5000:
        return 5
    return None


def _parse_ld50(s: Optional[str]) -> Optional[float]:
    """从 'LD50 1234 mg/kg' 等字符串解析数值 (mg/kg)。"""
    if not s or not isinstance(s, str):
        return None
    s = s.strip()
    # 数字 + 可选单位 mg/kg, mg kg-1 等
    m = re.search(r"(\d+\.?\d*)\s*(?:mg/kg|mg\s*kg[-_]?1|mg\.kg)", s, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+\.?\d*)", s)
    if m:
        return float(m.group(1))
    return None


class GHSAutoClassifier:
    """
    基于化学品物化性质与毒理学数据自动判定 GHS 分类。
    实现：易燃液体、急性毒性(LD50)、皮肤腐蚀/刺激、眼睛刺激。
    """

    def __init__(self) -> None:
        pass

    def classify(self, data: Dict[str, Any]) -> GHSClassification:
        """
        输入 data 可包含：
        - boiling_point, flash_point (℃)
        - ghs_classification (列表，来自 PubChem 等)
        - ld50_oral, ld50_dermal, lc50_inhalation (字符串，如 "1234 mg/kg")
        - skin_irritation, eye_irritation
        """
        out = GHSClassification()
        fp = data.get("flash_point")
        bp = data.get("boiling_point")
        ghs_raw = data.get("ghs_classification") or []
        ld50_oral_s = data.get("ld50_oral")
        ld50_dermal_s = data.get("ld50_dermal")
        skin_s = data.get("skin_irritation")
        eye_s = data.get("eye_irritation")

        # 1. 易燃液体
        self._classify_flammable_liquid(fp, bp, out)

        # 2. 急性毒性（LD50）
        ld50_oral = _parse_ld50(ld50_oral_s) if isinstance(ld50_oral_s, str) else ld50_oral_s
        ld50_dermal = _parse_ld50(ld50_dermal_s) if isinstance(ld50_dermal_s, str) else ld50_dermal_s
        self._classify_acute_toxicity(ld50_oral, ld50_dermal, ghs_raw, out)

        # 3. 皮肤腐蚀/刺激
        self._classify_skin(skin_s, ghs_raw, out)

        # 4. 眼睛刺激
        self._classify_eye(eye_s, ghs_raw, out)

        # 5. 从 GHS 原始分类中补充（致癌、致敏等）
        self._classify_from_ghs_raw(ghs_raw, out)

        # 去重并生成象形图列表
        out.h_statements = list(dict.fromkeys(out.h_statements))
        out.p_statements = list(dict.fromkeys(out.p_statements))
        out.hazard_categories = list(dict.fromkeys(out.hazard_categories))
        for h in out.h_statements:
            pic = H_TO_PICTOGRAM.get(h)
            if pic and pic not in out.pictograms:
                out.pictograms.append(pic)
        out.pictograms = list(dict.fromkeys(out.pictograms))

        return out

    def _classify_flammable_liquid(
        self,
        flash_point: Optional[float],
        boiling_point: Optional[float],
        out: GHSClassification,
    ) -> None:
        """GHS 易燃液体：Cat 1–4。"""
        if flash_point is None:
            return
        try:
            fp = float(flash_point)
        except (TypeError, ValueError):
            return
        bp_val: Optional[float] = None
        if boiling_point is not None:
            try:
                bp_val = float(boiling_point)
            except (TypeError, ValueError):
                pass

        if fp < 23:
            if bp_val is not None and bp_val <= 35:
                out.h_statements.append("H224")
                out.p_statements.extend(["P210", "P233", "P240", "P241", "P242", "P243"])
                out.hazard_categories.append("易燃液体 - 类别 1")
                out.signal_word = "危险"
                out.rationale.append(
                    f"闪点 {fp} ℃ < 23 ℃ 且沸点 {bp_val} ℃ ≤ 35 ℃ → GHS 易燃液体类别 1 (H224)。"
                )
            else:
                out.h_statements.append("H225")
                out.p_statements.extend(["P210", "P233", "P240", "P241", "P242"])
                out.hazard_categories.append("易燃液体 - 类别 2")
                out.signal_word = "危险"
                out.rationale.append(
                    f"闪点 {fp} ℃ < 23 ℃ 且沸点 {bp_val or '—'} ℃ > 35 ℃ → GHS 易燃液体类别 2 (H225)。"
                )
        elif 23 <= fp <= 60:
            out.h_statements.append("H226")
            out.p_statements.extend(["P210", "P233"])
            out.hazard_categories.append("易燃液体 - 类别 3")
            out.rationale.append(f"闪点 {fp} ℃ 在 23–60 ℃ 之间 → GHS 易燃液体类别 3 (H226)。")
        elif 60 < fp <= 93:
            out.hazard_categories.append("可燃液体 - 类别 4")
            out.rationale.append(f"闪点 {fp} ℃ 在 60–93 ℃ 之间 → GHS 可燃液体类别 4。")

    def _classify_acute_toxicity(
        self,
        ld50_oral: Optional[float],
        ld50_dermal: Optional[float],
        ghs_raw: List[Any],
        out: GHSClassification,
    ) -> None:
        """急性毒性：优先 LD50，其次从 GHS 原始分类解析。"""
        cat = None
        if ld50_oral is not None:
            cat = _ld50_to_category_oral(ld50_oral)
            if cat == 1:
                out.h_statements.append("H300")
                out.p_statements.extend(["P264", "P270", "P301+P310"])
                out.hazard_categories.append("急性毒性 - 类别 1（经口）")
                out.signal_word = "危险"
                out.rationale.append(f"经口 LD50 {ld50_oral} mg/kg ≤ 5 → 急性毒性类别 1（经口）。")
            elif cat == 2:
                out.h_statements.append("H300")
                out.p_statements.extend(["P264", "P270", "P301+P310"])
                out.hazard_categories.append("急性毒性 - 类别 2（经口）")
                out.signal_word = "危险"
                out.rationale.append(f"经口 LD50 {ld50_oral} mg/kg 在 5–50 之间 → 急性毒性类别 2（经口）。")
            elif cat == 3:
                out.h_statements.append("H301")
                out.p_statements.extend(["P264", "P270", "P301+P312", "P330"])
                out.hazard_categories.append("急性毒性 - 类别 3（经口）")
                out.signal_word = "危险"
                out.rationale.append(f"经口 LD50 {ld50_oral} mg/kg 在 50–300 之间 → 急性毒性类别 3（经口）。")
            elif cat == 4:
                out.h_statements.append("H302")
                out.p_statements.extend(["P264", "P270", "P301+P312", "P330"])
                out.hazard_categories.append("急性毒性 - 类别 4（经口）")
                out.rationale.append(f"经口 LD50 {ld50_oral} mg/kg 在 300–2000 之间 → 急性毒性类别 4（经口）。")
            elif cat == 5:
                out.h_statements.append("H303")
                out.p_statements.extend(["P264", "P270", "P301+P312"])
                out.hazard_categories.append("急性毒性 - 类别 5（经口）")
                out.rationale.append(f"经口 LD50 {ld50_oral} mg/kg 在 2000–5000 之间 → 急性毒性类别 5（经口）。")

        if cat is None:
            for g in ghs_raw:
                gs = str(g)
                gl = gs.lower()
                if "acute tox" not in gl and "acutetox" not in gl:
                    continue
                if "oral" in gl or "经口" in gs or "吞咽" in gs:
                    route = "oral"
                elif "dermal" in gl or "经皮" in gs:
                    route = "dermal"
                elif "inhal" in gl or "吸入" in gs:
                    route = "inhalation"
                else:
                    # 没有途径时不能把同一类别同时推导为经口/经皮/吸入。
                    out.rationale.append("源分类缺少急性毒性接触途径，未生成 H 代码。")
                    continue
                # 仅推导该途径对应的 H；未知类别不猜测。
                import re as _re
                m = _re.search(r"(?:category|cat\.?)\s*(\d)", gl)
                if not m:
                    m = _re.search(r"类别\s*(\d)", gs)
                if not m:
                    m = _re.search(r"acute\s*tox\.?\s*(\d)", gl)
                if not m:
                    continue
                c = m.group(1)
                hmap = {
                    "oral": {"1": "H300", "2": "H300", "3": "H301", "4": "H302", "5": "H303"},
                    "dermal": {"1": "H310", "2": "H310", "3": "H311", "4": "H312", "5": "H313"},
                    "inhalation": {"1": "H330", "2": "H330", "3": "H331", "4": "H332", "5": "H333"},
                }
                h = hmap[route].get(c)
                if not h:
                    continue
                out.h_statements.append(h)
                out.p_statements.extend(["P264", "P270", "P301+P310" if c in ("1", "2") else "P301+P312"])
                route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
                out.hazard_categories.append(f"急性毒性 - 类别 {c}（{route_label}）")
                out.signal_word = "危险" if c in ("1", "2", "3") else out.signal_word
                out.rationale.append(f"从 GHS 分类解析：急性毒性类别 {c}（{route_label}）。")
                break

    def _classify_skin(
        self,
        skin_irritation: Optional[str],
        ghs_raw: List[Any],
        out: GHSClassification,
    ) -> None:
        """皮肤腐蚀/刺激。"""
        for g in ghs_raw:
            gs = str(g).upper()
            if "SKIN CORR" in gs or "SKINCORR" in gs:
                if "CATEGORY 1" in gs or "CAT 1" in gs:
                    out.h_statements.append("H314")
                    out.p_statements.extend(
                        ["P260", "P264", "P280", "P301+P330+P331", "P303+P361+P353",
                         "P304+P340", "P305+P351+P338", "P310"]
                    )
                    out.hazard_categories.append("皮肤腐蚀/刺激 - 类别 1")
                    out.signal_word = "危险"
                    out.rationale.append("从 GHS 分类解析：皮肤腐蚀类别 1 (H314)。")
                    return
            if "SKIN IRR" in gs or "SKINIRR" in gs:
                out.h_statements.append("H315")
                out.p_statements.extend(["P264", "P280", "P302+P352", "P332+P313"])
                out.hazard_categories.append("皮肤腐蚀/刺激 - 类别 2")
                out.rationale.append("从 GHS 分类解析：皮肤刺激类别 2 (H315)。")
                return
        if skin_irritation:
            text = str(skin_irritation)
            if "腐蚀" in text:
                out.h_statements.append("H314")
                out.p_statements.extend(
                    ["P260", "P264", "P280", "P301+P330+P331", "P303+P361+P353",
                     "P304+P340", "P305+P351+P338", "P310"]
                )
                out.hazard_categories.append("皮肤腐蚀/刺激 - 类别 1")
                out.signal_word = "危险"
                out.rationale.append("依据皮肤刺激性描述：皮肤腐蚀 (H314)。")
            elif "刺激" in text:
                out.h_statements.append("H315")
                out.p_statements.extend(["P264", "P280", "P302+P352", "P332+P313"])
                out.hazard_categories.append("皮肤腐蚀/刺激 - 类别 2")
                out.rationale.append("依据皮肤刺激性描述：皮肤刺激 (H315)。")

    def _classify_eye(
        self,
        eye_irritation: Optional[str],
        ghs_raw: List[Any],
        out: GHSClassification,
    ) -> None:
        """眼睛损伤/刺激。"""
        for g in ghs_raw:
            gs = str(g).upper()
            if "EYE DAM" in gs or "EYEDAM" in gs:
                out.h_statements.append("H318")
                out.p_statements.extend(["P280", "P305+P351+P338", "P310"])
                out.hazard_categories.append("严重眼损伤/眼刺激 - 类别 1")
                out.signal_word = "危险"
                out.rationale.append("从 GHS 分类解析：严重眼损伤类别 1 (H318)。")
                return
            if "EYE IRR" in gs or "EYEIRR" in gs:
                out.h_statements.append("H319")
                out.p_statements.extend(["P264", "P280", "P305+P351+P338", "P337+P313"])
                out.hazard_categories.append("严重眼损伤/眼刺激 - 类别 2")
                out.rationale.append("从 GHS 分类解析：眼刺激类别 2 (H319)。")
                return
        if eye_irritation:
            text = str(eye_irritation)
            if "严重" in text or "损伤" in text:
                out.h_statements.append("H318")
                out.p_statements.extend(["P280", "P305+P351+P338", "P310"])
                out.hazard_categories.append("严重眼损伤/眼刺激 - 类别 1")
                out.signal_word = "危险"
                out.rationale.append("依据眼刺激性描述：严重眼损伤 (H318)。")
            elif "刺激" in text:
                out.h_statements.append("H319")
                out.p_statements.extend(["P264", "P280", "P305+P351+P338", "P337+P313"])
                out.hazard_categories.append("严重眼损伤/眼刺激 - 类别 2")
                out.rationale.append("依据眼刺激性描述：眼刺激 (H319)。")

    def _classify_from_ghs_raw(self, ghs_raw: List[Any], out: GHSClassification) -> None:
        """从 GHS 原始分类补充致癌、致敏等。"""
        for g in ghs_raw:
            gs = str(g).upper()
            if "CARC" in gs:
                if "CATEGORY 1" in gs or "CAT 1" in gs:
                    out.h_statements.append("H350")
                    out.p_statements.extend(["P201", "P202", "P280", "P308+P313", "P405", "P501"])
                    out.hazard_categories.append("致癌性 - 类别 1A")
                    out.signal_word = "危险"
                    out.rationale.append("从 GHS 分类解析：致癌性类别 1A (H350)。")
                elif "CATEGORY 2" in gs or "CAT 2" in gs:
                    out.h_statements.append("H351")
                    out.p_statements.extend(["P201", "P280", "P308+P313"])
                    out.hazard_categories.append("致癌性 - 类别 2")
                    out.rationale.append("从 GHS 分类解析：致癌性类别 2 (H351)。")
                break


def format_classification_for_msds(cl: GHSClassification) -> Dict[str, str]:
    """将 GHSClassification 转为 MSDS 各字段用的字符串字典。"""
    return {
        "GHS危险性类别": ", ".join(cl.hazard_categories),
        "信号词": cl.signal_word,
        "危险性说明": "\n".join(
            f"{h}: {H_CODE_DESCRIPTIONS.get(h, '')}" for h in cl.h_statements
        ),
        "防范说明": "\n".join(
            f"{p}: {P_CODE_DESCRIPTIONS.get(p, '')}" for p in cl.p_statements
        ),
        "分类依据说明": "\n".join(cl.rationale) if cl.rationale else "",
        "GHS象形图": ", ".join(cl.pictograms),
    }
