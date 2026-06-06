# -*- coding: utf-8 -*-
"""
运输法规查表（IATA/IMDG/Labels 等）

说明：本模块使用静态字典实现最小可用的 IATA/IMDG 映射。
后续可逐步扩充表项与 stowage/segregation 规则。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


# IATA 包装说明（示例表，按 UN + PG）
IATA_TABLE: Dict[str, Dict[str, Dict[str, str]]] = {
    "UN 2924": {
        "II": {"PAX": "352", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 2920": {
        "II": {"PAX": "854", "CAO": "856"},
        "III": {"PAX": "856", "CAO": "858"},
    },
    "UN 1993": {
        "I": {"PAX": "353", "CAO": "364"},
        "II": {"PAX": "353", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 1760": {
        "II": {"PAX": "851", "CAO": "855"},
        "III": {"PAX": "853", "CAO": "855"},
    },
    "UN 1992": {
        "II": {"PAX": "353", "CAO": "364"},
        "III": {"PAX": "355", "CAO": "366"},
    },
    "UN 2810": {
        "I": {"PAX": "660", "CAO": "667"},
        "II": {"PAX": "660", "CAO": "667"},
        "III": {"PAX": "663", "CAO": "667"},
    },
}


# IMDG 简化信息（EmS 等）
IMDG_TABLE: Dict[str, Dict[str, str]] = {
    "UN 2924": {"EmS": "F-E, S-C"},
    "UN 2920": {"EmS": "F-E, S-C"},
    "UN 1993": {"EmS": "F-E, S-E"},
    "UN 1760": {"EmS": "F-A, S-B"},
    "UN 1992": {"EmS": "F-E, S-D"},
    "UN 2810": {"EmS": "F-A, S-A"},
}


def labels_from_classes(main_class: str, sub_risk: Optional[str] = None) -> List[str]:
    """根据主类/副危险给出标签名称（简化）。"""
    labels = []
    if main_class == "3" or (main_class or "").startswith("3"):
        labels.append("Flammable Liquid")
    if main_class == "8" or (main_class or "").startswith("8"):
        labels.append("Corrosive")
    if main_class == "6.1" or (main_class or "").startswith("6.1") or "6.1" in (main_class or ""):
        labels.append("Toxic")
    if sub_risk:
        sr = str(sub_risk)
        if "3" in sr and "Flammable Liquid" not in labels:
            labels.append("Flammable Liquid")
        if "8" in sr and "Corrosive" not in labels:
            labels.append("Corrosive")
        if "6.1" in sr and "Toxic" not in labels:
            labels.append("Toxic")
    return labels


def map_regulations(un_no: str, pg: str, main_class: str, sub_risk: str, marine_pollutant: bool) -> Dict[str, Any]:
    """根据 UN/PG 查表并返回 IATA/IMDG/Labels/注意事项等。"""
    un_key = (un_no or "").strip()
    pg_key = (pg or "").strip().upper()

    iata = ""
    try:
        rec = IATA_TABLE.get(un_key, {}).get(pg_key)
        if rec:
            iata = f"PAX: {rec.get('PAX','—')}, CAO: {rec.get('CAO','—')}"
    except Exception:
        iata = ""

    imdg = ""
    try:
        rec = IMDG_TABLE.get(un_key)
        if rec:
            imdg = f"EmS: {rec.get('EmS','—')}"
    except Exception:
        imdg = ""

    labels = labels_from_classes(main_class, sub_risk)

    ehs = "是" if marine_pollutant else "否"

    # 简化 stowage/segregation（可扩展）
    stowage = "远离热源与氧化剂；按法规进行隔离堆装。"
    if marine_pollutant:
        stowage = "海运按海洋污染物要求隔离堆装；避免泄漏入海。"

    return {
        "包装标志": labels,
        "IATA包装说明": iata or "无资料",
        "IMDG信息": imdg or "无资料",
        "环境危害与海洋污染物": ehs,
        "运输注意事项": stowage,
    }

