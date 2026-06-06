# -*- coding: utf-8 -*-
"""
第 13 部分（废弃处置）文本生成器。
基于 H 代码逻辑推导废弃处置方法与注意事项，不依赖 P 代码。
"""

from __future__ import annotations

from typing import Any, Dict, List


class Section13Generator:
    """第十三部分（废弃处置）生成器：基于 H 代码推导危险废物处置与包装处理。"""

    def _disposal_method(self, h_codes: List[str]) -> str:
        """废弃处置方法：有 H2xx/H3xx/H4xx → 危险废物、专业处置；H4xx → 严禁排入下水道/水体；无危害 → 一般工业固体废物。"""
        h_codes = h_codes or []
        h_set = {str(h).strip().upper() for h in h_codes if h}
        has_hazard = any(
            h.startswith("H2") or h.startswith("H3") or h.startswith("H4")
            for h in h_set
        )
        if not has_hazard:
            return "建议根据一般工业固体废物处置。"
        text = "本产品属于危险废物。处置前应参阅国家和地方有关法规（如《国家危险废物名录》）。建议交给有资质的专业公司进行焚烧或化学处理。"
        if any(h.startswith("H4") for h in h_set):
            text += " 切勿将废弃物排入下水道、水体或土壤中。"
        return text

    def _disposal_notes(self) -> str:
        """废弃注意事项：操作人员 PPE、受污染包装处理、空容器返还/回收。"""
        return (
            "操作人员在处置过程中应佩戴相应的个人防护用品（见第8部分）。"
            "受污染的包装容器应按照装有危险物质的废弃物进行处理。若可以清洗，清洗废水也应作为废弃物处理。"
            "建议将空容器返还给供应商或交给合规的回收商。"
        )

    def generate_text(self, h_codes: List[str]) -> Dict[str, str]:
        """
        生成第十三部分完整文本，键与 GUI 四字段对齐。
        h_codes: 混合物 H 代码列表。
        """
        disposal_method = self._disposal_method(h_codes)
        disposal_notes = self._disposal_notes()
        return {
            "废弃处置前应参阅法规": "处置前应参阅国家和地方有关法规（如《国家危险废物名录》）。",
            "废弃物的性质": disposal_method,
            "残余废弃物": disposal_notes,
            "受污染的容器和包装": "受污染的容器和包装应按危险废物处置，或交有资质的回收单位处理。",
        }


def generate_section13_text(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
) -> Dict[str, str]:
    """
    第 13 部分废弃处置主入口：基于 H 代码推导，不写入 P 代码。

    参数：
        ingredients: 成分表（本模块仅用 retrieval_data，保留接口一致）
        retrieval_data: 需含 mixture_h_codes（或 h_codes）

    返回：
        Dict[str, str]，键与 GUI 一致：废弃处置方法、废弃注意事项
    """
    mixture_h = retrieval_data.get("mixture_h_codes") or []
    h_codes = retrieval_data.get("h_codes") or []
    effective_h = mixture_h if mixture_h else h_codes

    gen = Section13Generator()
    return gen.generate_text(effective_h)
