# -*- coding: utf-8 -*-
"""
运输信息生成器统一入口（Transport Engine）

对外函数：
    generate_transport_info(ingredients, per_ingredient_data) -> Dict[str, Any]

输出（中文 key，便于 GUI 展示与第14部分回填）：
- UN编号
- 运输名称（PSN + 技术名称）
- 运输危险类别（Class/Sub-risk）
- 包装类别（PG）
- 包装标志（Labels）
- IATA包装说明
- IMDG信息
- 环境危害与海洋污染物（是/否）
- 运输注意事项（Stowage & Segregation）
"""

from __future__ import annotations

from typing import Any, Dict, List

from src.transport_classifier import TransportClassifier
from src.transport_data_fetcher import TransportDataFetcher
from src.transport_regulations_mapper import map_regulations


def _parse_mass_percent_from_ingredient(ing: Dict[str, Any]) -> float:
    s = str((ing or {}).get("concentration") or "").replace("%", "").strip()
    if not s:
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0


def _extract_h_codes_from_raw_or_section2(raw: Dict[str, Any], sec2: Dict[str, Any]) -> List[str]:
    codes: List[str] = []
    for c in (raw.get("h_codes") or []):
        if c and str(c).strip():
            codes.append(str(c).strip().upper())
    # 兜底：从 section2 文本中抓 Hxxx
    import re

    h_src = (sec2.get("H代码") or sec2.get("危险性说明") or "")
    if not h_src and sec2:
        h_src = " ".join(str(v) for v in sec2.values() if isinstance(v, str))
    for x in re.findall(r"\bH\d{3,4}\b", str(h_src), flags=re.IGNORECASE):
        codes.append(x.upper())
    # 去重保序
    out = []
    seen = set()
    for c in codes:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def generate_transport_info(
    ingredients: List[Dict[str, Any]],
    per_ingredient_data: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    主入口：将成分表 + 检索得到的 per_ingredient_data 组合成运输分类输入，生成 transport_info。
    """
    fetcher = TransportDataFetcher()
    comps: List[Dict[str, Any]] = []
    for i, ing in enumerate(ingredients or []):
        pid = per_ingredient_data[i] if i < len(per_ingredient_data or []) else {}
        raw = (pid.get("raw") or {}) if isinstance(pid, dict) else {}
        sec2 = (pid.get("section2") or {}) if isinstance(pid, dict) else {}
        cas = (ing.get("cas_number") or "").strip()
        name_cn = (ing.get("chinese_name") or "").strip()
        name_en = (ing.get("english_name") or "").strip()
        identifier = cas or name_en or name_cn
        enriched_raw = fetcher.enrich_component(identifier, raw)
        mp = _parse_mass_percent_from_ingredient(ing)
        h_codes = _extract_h_codes_from_raw_or_section2(raw, sec2)
        comps.append(
            {
                "name_cn": name_cn,
                "name_en": name_en,
                "cas": cas,
                "mass_percent": mp,
                "h_codes": h_codes,
                "flash_point_c": enriched_raw.get("flash_point_c"),
                "boiling_point_c": enriched_raw.get("boiling_point_c"),
                "ld50_oral_mgkg": enriched_raw.get("ld50_oral_mgkg"),
            }
        )

    # 若未提供浓度，则等权分配（与混合物 H/P 的等权兜底一致）
    total_pct = sum((c.get("mass_percent") or 0) for c in comps)
    if comps and total_pct == 0:
        n = len(comps)
        for c in comps:
            c["mass_percent"] = 100.0 / n

    classifier = TransportClassifier()
    core = classifier.classify(comps)

    regs = map_regulations(
        un_no=core.un_no,
        pg=core.pg,
        main_class=core.main_class.split(" ")[0] if core.main_class else "",
        sub_risk=core.sub_risk,
        marine_pollutant=core.marine_pollutant,
    )

    # 输出合并（中文 key）
    out: Dict[str, Any] = {
        "UN编号": core.un_no or "无资料",
        "运输名称": core.psn or "无资料",
        "运输危险类别": core.main_class or "无资料",
        "包装类别": core.pg or "无资料",
        "包装标志": regs.get("包装标志") or [],
        "IATA包装说明": regs.get("IATA包装说明") or "无资料",
        "IMDG信息": regs.get("IMDG信息") or "无资料",
        "环境危害与海洋污染物": regs.get("环境危害与海洋污染物") or "无资料",
        "运输注意事项": regs.get("运输注意事项") or "无资料",
        "_detail": core.detail or {},
    }
    return out

