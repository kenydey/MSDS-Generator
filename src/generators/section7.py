# -*- coding: utf-8 -*-
"""
第 7 部分（操作处置与储存）文本生成器。
基于 H 代码与物理状态逻辑推导操作注意事项、储存条件、储存注意事项，不依赖 P 代码；P264/P270 仅在此处出现。
"""

from __future__ import annotations

from typing import Any, Dict, List


class Section7Generator:
    """第七部分（操作处置与储存）生成器：基于 H 代码与 physical_state 推导，不堆砌 P 代码。"""

    def _handling(self, h_codes: List[str], physical_state: str) -> str:
        """安全操作注意事项：易燃 → 防爆通风、防静电；腐蚀/毒性 → 避免接触、轻装轻卸；固体 → 避免粉尘；通用 → 作业后清洗、禁止吸烟进食。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        parts = []

        if any(h.startswith("H22") for h in h_set):
            parts.append(
                "操作人员必须经过专门培训。密闭操作，全面通风。使用防爆型的通风系统和设备。采取防静电措施，容器和传输设备需接地。禁止明火。"
            )
        if any(h.startswith("H3") for h in h_set) or "H314" in h_set:
            parts.append(
                "避免接触眼睛、皮肤和衣物。避免吸入蒸气或雾。搬运时要轻装轻卸，防止包装及容器损坏。"
            )
        if (physical_state or "").strip().lower() == "solid":
            parts.append("避免产生粉尘。")
        # 通用卫生（P264/P270 的正确归宿）
        parts.append("作业后彻底清洗全身。工作现场禁止吸烟、进食和饮水。")

        return " ".join(parts)

    def _storage_condition(self, h_codes: List[str]) -> str:
        """储存条件：易燃 → 阴凉通风、远离火源、库温；氧化性 → 与还原剂分开；腐蚀 → 密封耐腐蚀；通用 → 配备消防与泄漏应急设备。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        if any(h.startswith("H22") for h in h_set):
            return "储存于阴凉、通风的库房。远离火种、热源。库温不宜超过 30℃。保持容器密封。"
        if any(h.startswith("H27") for h in h_set):
            return "应与还原剂、易（可）燃物分开存放，切忌混储。保持容器密封。"
        if "H314" in h_set or any(h.startswith("H3") for h in h_set):
            return "保持容器密封。储存于耐腐蚀的容器中（如有内衬）。"
        return "储存于阴凉、通风的库房。保持容器密封。配备相应品种和数量的消防器材及泄漏应急处理设备。"

    def _storage_notes(self, h_codes: List[str]) -> str:
        """储存注意事项：与储存条件衔接，补充通用注意事项。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        if any(h.startswith("H22") for h in h_set):
            return "远离火种、热源。库温不宜超过 30℃。应与氧化剂、食用化学品分开存放，切忌混储。"
        if any(h.startswith("H27") for h in h_set):
            return "应与还原剂、易（可）燃物、食用化学品分开存放，切忌混储。"
        return "保持容器密封。远离火种、热源。配备相应品种和数量的消防器材及泄漏应急处理设备。"

    def generate_text(
        self,
        h_codes: List[str],
        physical_state: str,
    ) -> Dict[str, str]:
        """
        生成第七部分完整文本（操作注意事项、储存条件、储存注意事项）。
        h_codes: 混合物 H 代码列表。
        physical_state: "Liquid" | "Solid" | "Gas" | "Aerosol"。
        """
        return {
            "操作注意事项": self._handling(h_codes, physical_state),
            "储存条件": self._storage_condition(h_codes),
            "储存注意事项": self._storage_notes(h_codes),
        }


def generate_section7_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 7 部分操作处置与储存主入口：基于 H 代码与物理状态推导，不堆砌 P 代码。

    参数：
        ingredients: 成分表（本模块仅用 retrieval_data，保留接口一致）
        retrieval_data: 需含 mixture_h_codes（或 h_codes）、可选 physical_state（默认 "Liquid"）

    返回：
        Dict[str, str]，键与 GUI 一致：操作注意事项、储存条件、储存注意事项
    """
    mixture_h = retrieval_data.get("mixture_h_codes") or []
    h_codes = retrieval_data.get("h_codes") or []
    effective_h = mixture_h if mixture_h else h_codes
    physical_state = retrieval_data.get("physical_state") or "Liquid"

    gen = Section7Generator()
    return gen.generate_text(effective_h, physical_state)
