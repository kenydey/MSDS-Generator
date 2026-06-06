# -*- coding: utf-8 -*-
"""
第 6 部分（泄漏应急处理）文本生成器。
基于物理状态（液/固）与 H 代码逻辑推导个人防护、环境保护措施、清理方法，不依赖 P 代码。
"""

from __future__ import annotations

from typing import Any, Dict, List


class Section6Generator:
    """第六部分（泄漏应急处理）生成器：基于 physical_state 与 H 代码推导，不写入 P 代码。"""

    def _personal_precautions(self, h_codes: List[str]) -> str:
        """作业人员防护措施：易燃 → 消除点火源、防爆通风；毒性/腐蚀 → 避免接触、佩戴 PPE；否则通用。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        if any(h.startswith("H22") for h in h_set):
            return "消除所有点火源。根据蒸气扩散的影响区域划定警戒区。使用防爆型通风设备。"
        if any(h.startswith("H3") for h in h_set) or "H314" in h_set:
            return "避免接触皮肤和眼睛。避免吸入蒸气/粉尘。佩戴全套个人防护装备（参考第8部分）。"
        return "确保充分的通风。撤离无关人员至安全区。"

    def _env_precautions(self, h_codes: List[str]) -> str:
        """环境保护措施：环境危害 (H4xx) → 防止流入下水道、通知环保部门；否则构筑围堤收容。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        if any(h.startswith("H4") for h in h_set):
            return "切断泄漏源。防止流入下水道、排洪沟等限制性空间。若液体流入下水道或因火灾污染水体，通知相关环保部门。"
        return "如果大量泄漏，构建围堤进行收容。"

    def _cleanup_methods(self, physical_state: str, h_codes: List[str]) -> str:
        """收容与清理方法：液体 → 吸收/密闭容器；固体 → 铲子收集、避免扬尘；易燃 → 无火花工具。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        is_flammable = any(h.startswith("H22") for h in h_set)
        state = (physical_state or "Liquid").strip()

        if state.lower() == "solid":
            if is_flammable:
                return "使用无火花工具收集。使用洁净的铲子收集于干燥、密闭的容器中。避免扬尘。污染区需用大量水冲洗（在收容废弃物后）。"
            return "使用洁净的铲子收集于干燥、密闭的容器中。避免扬尘。污染区需用大量水冲洗（在收容废弃物后）。"

        # Liquid（默认）或 Gas/Aerosol 按液体处理
        if is_flammable:
            return "使用无火花工具和防爆设备。用活性炭或其他惰性材料吸收。收集于密闭容器中作废弃处理。污染区需用大量水冲洗（在收容废弃物后）。"
        return "用沙土、蛭石或其他惰性材料吸收。收集于密闭容器中作废弃处理。污染区需用大量水冲洗（在收容废弃物后）。"

    def generate_text(self, physical_state: str, h_codes: List[str]) -> Dict[str, str]:
        """
        生成第六部分完整文本（个人防护、环境保护措施、清理方法）。
        physical_state: "Liquid" | "Solid" | "Gas" | "Aerosol"，默认在调用方用 "Liquid" 兜底。
        h_codes: 混合物 H 代码列表。
        """
        return {
            "个人防护": self._personal_precautions(h_codes),
            "环境保护措施": self._env_precautions(h_codes),
            "清理方法": self._cleanup_methods(physical_state, h_codes),
        }


def generate_section6_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 6 部分泄漏应急处理主入口：基于物理状态与 H 代码推导，不写入 P 代码。

    参数：
        ingredients: 成分表（本模块仅用 retrieval_data，保留接口一致）
        retrieval_data: 需含 mixture_h_codes（或 h_codes）、可选 physical_state（默认 "Liquid"）

    返回：
        Dict[str, str]，键与 GUI 一致：个人防护、环境保护措施、清理方法
    """
    mixture_h = retrieval_data.get("mixture_h_codes") or []
    h_codes = retrieval_data.get("h_codes") or []
    effective_h = mixture_h if mixture_h else h_codes
    physical_state = retrieval_data.get("physical_state") or "Liquid"

    gen = Section6Generator()
    return gen.generate_text(physical_state, effective_h)
