# -*- coding: utf-8 -*-
"""
PubChem 职业接触限值（OEL）拉取与解析（Tier3 补全）
CAS→CID 后拉取 Occupational Exposure Limits，解析为标准化 OEL 行列表。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

_PUBCHEM_PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
_PUBCHEM_VIEW = "https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound"
_TIMEOUT = 10

# 优先保留的资料来源关键词（不区分大小写）
_OEL_SOURCE_KEYS = ("china", "gbz", "osha", "niosh", "eu", "acgih")

# 限值正则：数字 + 可选空格 + mg/m³ 或 ppm（支持 [ppm] / [mg/m³] 或 纯 ppm/mg/m³）
_RE_LIMIT_MG = re.compile(r"(\d+(?:\.\d+)?)\s*\[?\s*mg/m³\s*\]?", re.I)
_RE_LIMIT_PPM = re.compile(r"(\d+(?:\.\d+)?)\s*\[?\s*ppm\s*\]?", re.I)

# 类型关键词 -> 标准类型
_TYPE_MAP = {
    "twa": "TWA",
    "stel": "STEL",
    "pel": "PEL",
    "mak": "MAK",
    "pc-twa": "PC-TWA",
    "pc-stel": "PC-STEL",
}


def _fetch_json(url: str, timeout: int = _TIMEOUT) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MSDS-Tool/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError, TimeoutError):
        return None


def _get_cid_from_cas_or_name(identifier: str) -> Optional[int]:
    """通过 CAS 或名称解析 PubChem CID。"""
    if not (identifier or identifier.strip()):
        return None
    identifier = identifier.strip()
    url = f"{_PUBCHEM_PUG}/compound/name/{urllib.parse.quote(identifier)}/cids/JSON"
    data = _fetch_json(url)
    if not data:
        return None
    cids = (data or {}).get("IdentifierList", {}).get("CID")
    if cids:
        try:
            return int(cids[0])
        except (TypeError, ValueError):
            pass
    return None


def _citation_has_preferred_source(ref_list: Any) -> bool:
    """检查 Reference/ExtendedReference 中是否含 China/GBZ/OSHA/NIOSH/EU/ACGIH。"""
    if not ref_list:
        return False
    if isinstance(ref_list, dict):
        ref_list = [ref_list]
    if not isinstance(ref_list, list):
        return False
    text = ""
    for r in ref_list:
        if isinstance(r, dict):
            text += " " + (r.get("Citation") or r.get("SourceName") or "")
        elif isinstance(r, str):
            text += " " + r
    text = (text or "").lower()
    return any(k in text for k in _OEL_SOURCE_KEYS)


def _extract_limit_and_type(text: str) -> List[tuple]:
    """从一段文本中提取 (限值字符串, 类型) 的列表。如 ('500 ppm','TWA')。"""
    if not text or not isinstance(text, str):
        return []
    out = []
    low = text.lower()
    # 类型
    found_type = ""
    for k, v in _TYPE_MAP.items():
        if k in low:
            found_type = v
            break
    # 限值
    for m in _RE_LIMIT_MG.finditer(text):
        out.append((f"{m.group(1)} mg/m³", found_type or ""))
    for m in _RE_LIMIT_PPM.finditer(text):
        out.append((f"{m.group(1)} ppm", found_type or ""))
    if not out and (found_type or "twa" in low or "stel" in low or "pel" in low or "mak" in low):
        # 仅有类型、无数值时可记一条“无具体限值”
        out.append(("", found_type))
    return out


def _collect_oel_from_information(
    info_list: List[Dict],
    component_name: str,
    cas: str,
) -> List[Dict[str, str]]:
    """从 Information 列表解析出 OEL 行。"""
    rows: List[Dict[str, str]] = []
    for info in info_list or []:
        if not isinstance(info, dict):
            continue
        name = (info.get("Name") or "")
        ref_list = info.get("Reference") or info.get("ExtendedReference") or []
        prefer = _citation_has_preferred_source(ref_list)
        # 取 Value 中的字符串
        value = info.get("Value") or {}
        swm = value.get("StringWithMarkup") if isinstance(value, dict) else []
        if not isinstance(swm, list):
            swm = [swm] if swm else []
        for sw in swm:
            if not isinstance(sw, dict):
                continue
            s = (sw.get("String") or "").strip()
            if not s:
                continue
            for limit_str, type_str in _extract_limit_and_type(s):
                if not limit_str and not type_str:
                    continue
                # 类型可从 Name 补充，如 "Maximum Allowable Concentration (MAK)" -> MAK
                if not type_str and name:
                    nl = name.lower()
                    for k, v in _TYPE_MAP.items():
                        if k in nl:
                            type_str = v
                            break
                rows.append({
                    "组分名称": (component_name or "").strip(),
                    "CAS No.": (cas or "").strip(),
                    "限值": limit_str or "—",
                    "类型": type_str,
                    "备注": "PubChem" if not prefer else _source_label(ref_list),
                })
    return rows


def _source_label(ref_list: Any) -> str:
    """从 Reference 中取一个简短来源标签。"""
    if not ref_list:
        return "PubChem"
    if isinstance(ref_list, dict):
        ref_list = [ref_list]
    for r in ref_list if isinstance(ref_list, list) else []:
        if not isinstance(r, dict):
            continue
        c = (r.get("Citation") or r.get("SourceName") or "").strip()
        if not c:
            continue
        c_low = c.lower()
        if "acgih" in c_low:
            return "ACGIH"
        if "osha" in c_low:
            return "OSHA"
        if "niosh" in c_low:
            return "NIOSH"
        if "eu" in c_low or "european" in c_low:
            return "EU"
        if "china" in c_low or "gbz" in c_low:
            return "China/GBZ"
    return "PubChem"


def _walk_sections_for_oel(
    sections: Any,
    component_name: str,
    cas: str,
    acc: List[Dict[str, str]],
) -> None:
    """递归遍历 Section，查找 OEL 相关信息并填入 acc。"""
    if not sections:
        return
    if isinstance(sections, dict):
        sections = [sections]
    if not isinstance(sections, list):
        return
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        heading = (sec.get("TOCHeading") or "").lower()
        # 职业接触限值、暴露限值、Exposure Control 等相关标题下取 Information
        if "occupational" in heading or ("exposure" in heading) or ("limit" in heading):
            infos = sec.get("Information") or []
            if isinstance(infos, dict):
                infos = [infos]
            acc.extend(_collect_oel_from_information(infos, component_name, cas))
        # 继续递归子 Section
        _walk_sections_for_oel(sec.get("Section"), component_name, cas, acc)


def fetch_pubchem_oel(cas: str, component_name: str = "") -> List[Dict[str, str]]:
    """
    按 CAS（或名称）从 PubChem 拉取职业接触限值，返回标准化 OEL 行列表。
    失败或解析不到时返回 []，不抛异常。
    返回每项键：组分名称、CAS No.、限值、类型、备注。
    """
    out: List[Dict[str, str]] = []
    try:
        cid = _get_cid_from_cas_or_name(cas)
        if not cid:
            return out
        url = f"{_PUBCHEM_VIEW}/{cid}/JSON?heading=Occupational+Exposure+Limits"
        data = _fetch_json(url, timeout=12)
        if not data or "Record" not in data:
            return out
        record = data.get("Record", {})
        sections = record.get("Section") or []
        _walk_sections_for_oel(sections, component_name or "", (cas or "").strip(), out)
        # 若 Occupational+Exposure+Limits 下无数据，尝试整页再扫一层“Exposure”相关
        if not out:
            for sec in sections if isinstance(sections, list) else []:
                if not isinstance(sec, dict):
                    continue
                for sub in (sec.get("Section") or []):
                    if not isinstance(sub, dict):
                        continue
                    h = (sub.get("TOCHeading") or "").lower()
                    if "exposure" in h or "limit" in h:
                        infos = sub.get("Information") or []
                        if isinstance(infos, dict):
                            infos = [infos]
                        out.extend(_collect_oel_from_information(infos, component_name or "", (cas or "").strip()))
    except Exception:
        pass
    return out
