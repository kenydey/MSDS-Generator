# -*- coding: utf-8 -*-
"""职业接触限值列表（第 8 部分）服务。

OEL 是“组分级”限值，不存在把各组分 OEL 加权成一个数值的标准公式。
本服务只负责列出混合物组分的限值，并明确来源、类型、临界效应和标识。

优先级：
1. 中国 GBZ 2.1-2019（含修改单）优先；
2. 中国无标准的组分，可列出 EH40/ACGIH/OSHA 等国外限值，但必须标明来源；
3. 无任何来源时写“无资料”，不把外国限值写成中国标准。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
import re


_OEL_EMPTY_VALUES = {
    "", "无资料", "无资料。", "暂无数据", "无数据", "未填写",
    "—", "-", "/", "n/a", "na", "none", "未见",
}


def oel_row_has_value(row: Any) -> bool:
    """OEL 行是否有有效限值；用于第8部分自动填写时过滤占位行。"""
    if not isinstance(row, dict):
        return False
    limit = str(row.get("限值") or "").strip()
    return bool(limit) and limit.lower() not in _OEL_EMPTY_VALUES


def _normalize_name(row: Dict[str, Any], component_name: str) -> Dict[str, Any]:
    out = dict(row)
    out.setdefault("组分名称", component_name or "")
    return out


def _region_for_source(source: str) -> str:
    s = (source or "").upper()
    if "GBZ" in s or "CHINA" in s:
        return "中国"
    if "EH40" in s:
        return "英国"
    if "ACGIH" in s or "OSHA" in s or "NIOSH" in s:
        return "美国"
    if "EU" in s or "EUROPEAN" in s:
        return "欧盟"
    if "PUBCHEM" in s or "国外" in s:
        return "国际/国外"
    return ""


def _version_for_source(source: str) -> str:
    s = source or ""
    for token in ("GBZ 2.1-2019", "EH40", "ACGIH", "OSHA", "NIOSH"):
        if token in s.upper() or token in s:
            return token
    return ""


def build_oel_rows(
    ingredients: Sequence[Dict[str, Any]],
    prefetched: Optional[Sequence[Dict[str, Any]]] = None,
    *,
    use_pubchem: bool = True,
    include_all_sources: bool = True,
    region: Optional[str] = None,
    source: Optional[str] = None,
) -> List[Dict[str, str]]:
    """按配方顺序生成组分 OEL 行。

    include_all_sources=True 时，同一组分同时列出 GBZ 与 EH40 等已取得来源，
    但仍保持“一行一个来源、不计算混合物加权 OEL”；没有本地标准时才回退
    PubChem。可通过设置该参数为 False 恢复旧的单一优先来源行为。
    """
    rows: List[Dict[str, str]] = []
    for i, ing in enumerate(ingredients or []):
        ing = ing or {}
        cas = str(ing.get("cas_number") or ing.get("cas") or "").strip()
        cn_name = str(ing.get("chinese_name") or "").strip()
        en_name = str(ing.get("english_name") or "").strip()
        name = (cn_name or en_name).strip()
        # 供机构表名称匹配使用中英文别名；显示仍使用 name。
        match_name = " ".join(x for x in (cn_name, en_name) if x).strip() or name
        slot = prefetched[i] if prefetched and i < len(prefetched) else {}
        gbz_rows = list((slot or {}).get("gbz_rows") or [])
        eh40_rows = list((slot or {}).get("eh40_rows") or [])

        chosen: List[Dict[str, Any]] = []
        if include_all_sources:
            chosen = list(gbz_rows) + list(eh40_rows)
        elif gbz_rows:
            chosen = gbz_rows
        elif eh40_rows:
            chosen = eh40_rows
        if not chosen and use_pubchem and (cas or name):
            try:
                from src.oel_pubchem_fetcher import fetch_pubchem_oel
                chosen = fetch_pubchem_oel(cas or name, name) or []
            except Exception:
                chosen = []
        # 本地公开/用户提供的跨标准补充数据：OSHA/NIOSH/ACGIH/EH40/EU。
        def _row_key(row: Dict[str, Any]) -> tuple:
            # 同一限值身份由来源/版本/类型/限值构成；备注不能把相同限值变成多行。
            # 仅 OSHA Annotated PELs 额外区分 Z-1/Z-2/Z-3 原始表。
            src = str(row.get("标准来源") or "").strip().upper()
            ver = str(row.get("标准版本") or "").strip().upper()
            typ = str(row.get("类型") or "").strip().upper()
            limit = str(row.get("限值") or "").strip().upper()
            table = ""
            if "OSHA ANNOTATED PELS" in ver:
                m = re.search(r"Z-\d+", str(row.get("备注") or "").upper())
                table = m.group(0) if m else ""
            return (src, ver, typ, limit, table)

        known_keys = {_row_key(r) for r in chosen if isinstance(r, dict)}
        modules = ("oel_crosswalk", "oel_supplied", "acgih_library", "oel_osha_store")
        if not include_all_sources and chosen:
            modules = ()
        for module_name in modules:
            try:
                mod = __import__(f"src.{module_name}", fromlist=["rows_for_component"])
                incoming = mod.rows_for_component(cas, match_name)
                if not include_all_sources and chosen:
                    break
                if not include_all_sources and not incoming:
                    continue
                if not include_all_sources:
                    # 单个模块也可能返回多个来源；只取该模块首个来源。
                    first_src = str((incoming[0] or {}).get("标准来源") or "").strip().upper()
                    incoming = [r for r in incoming
                                if str((r or {}).get("标准来源") or "").strip().upper() == first_src]
                for cr in incoming:
                    key = _row_key(cr)
                    if key not in known_keys:
                        chosen.append(cr)
                        known_keys.add(key)
                if not include_all_sources and chosen:
                    break
            except Exception:
                pass

        if not chosen:
            rows.append({
                "组分名称": name or cas,
                "CAS No.": cas,
                "标准来源": "",
                "区域": region or "",
                "标准版本": "",
                "类型": "",
                "限值": "无资料",
                "临界效应": "",
                "备注": "",
            })
            continue

        if region:
            try:
                from src.oel_conflicts import sort_rows as sort_oel_rows
                chosen = sort_oel_rows(chosen, region)
            except Exception:
                pass
        for row in chosen:
            r = dict(row)
            r = _normalize_name(r, name)
            # 旧数据库行可能没有显式“标准来源”；不要在 UI 中把 EH40 当 GB。
            row_source = str(r.get("标准来源") or "").strip()
            remark = str(r.get("备注") or "").strip()
            if not row_source:
                row_source = remark if remark and ("GBZ" in remark.upper() or "EH40" in remark.upper() or "ACGIH" in remark.upper() or "OSHA" in remark.upper() or "NIOSH" in remark.upper()) else ""
            if "EH40" in row_source.upper() and "GB" in row_source.upper():
                row_source = "EH40 (UK)"
            if "GBZ" in row_source.upper() and "2.1" not in row_source:
                row_source = "GBZ 2.1-2019"
            if "EH40" in remark.upper() and not row_source:
                row_source = "EH40 (UK)"
            if not row_source and remark:
                row_source = f"PubChem/国外限值（{remark}）"
            elif not row_source:
                row_source = "PubChem/国外限值"
            r["标准来源"] = row_source
            r["区域"] = _region_for_source(row_source)
            r["标准版本"] = str(r.get("标准版本") or _version_for_source(row_source))
            if region and r["区域"] and r["区域"] != region:
                continue
            if source:
                src_u = row_source.upper()
                want_u = str(source).upper()
                if want_u == "GBZ 2.1-2019":
                    if "GBZ" not in src_u:
                        continue
                elif want_u == "EH40":
                    if "EH40" not in src_u:
                        continue
                elif want_u == "OSHA PEL":
                    if "OSHA PEL" not in src_u or "CAL" in src_u:
                        continue
                elif want_u not in src_u:
                    continue
            r["类型"] = str(r.get("类型") or "")
            r["限值"] = str(r.get("限值") or "")
            r["临界效应"] = str(r.get("临界效应") or "")
            try:
                from src.oel_notes import clean_oel_remark
                r["备注"] = clean_oel_remark(remark, r)
            except Exception:
                r["备注"] = remark
            rows.append(r)
    return rows


__all__ = ["build_oel_rows"]
