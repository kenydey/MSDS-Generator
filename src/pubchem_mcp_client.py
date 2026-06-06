# -*- coding: utf-8 -*-
"""
PubChem-MCP-Server 集成模块（直接调用 PubChem REST API）
提供类似 MCP Server 的功能，但直接在 Python 中实现，无需外部 MCP Server
"""

from __future__ import annotations

import json
import time
import urllib.request
import urllib.error
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

_PUBCHEM_BASE_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
_PUBCHEM_TIMEOUT = 10  # MCP 超时设置：10秒


@dataclass
class PubChemResult:
    """PubChem 检索结果"""
    cid: Optional[int] = None
    cas_number: Optional[str] = None
    molecular_formula: Optional[str] = None
    molecular_weight: Optional[float] = None
    iupac_name: Optional[str] = None
    canonical_smiles: Optional[str] = None
    density: Optional[float] = None
    boiling_point: Optional[float] = None  # ℃
    melting_point: Optional[float] = None  # ℃
    flash_point: Optional[float] = None  # ℃
    autoignition_temp: Optional[float] = None  # ℃
    vapor_pressure: Optional[float] = None  # kPa
    ghs_classification: List[str] = field(default_factory=list)
    hazard_statements: List[str] = field(default_factory=list)
    precautionary_statements: List[str] = field(default_factory=list)
    safety_summary: Optional[str] = None
    toxicology_summary: Optional[str] = None
    source: str = "PubChem-MCP"


def _safe_float(v: Any) -> Optional[float]:
    """安全转换为浮点数"""
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _safe_str(v: Any) -> Optional[str]:
    """安全转换为字符串"""
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


def _looks_like_cas(s: str) -> bool:
    """判断是否为 CAS 号格式"""
    import re
    return bool(re.match(r"^\d{2,7}-\d{2}-\d$", (s or "").strip()))


def _fetch_json(url: str, timeout: int = _PUBCHEM_TIMEOUT) -> Optional[Dict[str, Any]]:
    """获取 JSON 数据"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MSDS-Tool/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content = resp.read().decode("utf-8")
            return json.loads(content)
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError, TimeoutError) as e:
        return None


def _get_cid_from_identifier(identifier: str) -> Optional[int]:
    """通过 CAS 号或名称获取 PubChem CID"""
    if not identifier or not identifier.strip():
        return None
    
    identifier = identifier.strip()
    
    # 尝试 CAS 号
    if _looks_like_cas(identifier):
        url = f"{_PUBCHEM_BASE_URL}/compound/name/{urllib.parse.quote(identifier)}/cids/JSON"
        data = _fetch_json(url)
        if data and "IdentifierList" in data and "CID" in data["IdentifierList"]:
            cids = data["IdentifierList"]["CID"]
            if cids:
                return int(cids[0])
    
    # 尝试名称
    url = f"{_PUBCHEM_BASE_URL}/compound/name/{urllib.parse.quote(identifier)}/cids/JSON"
    data = _fetch_json(url)
    if data and "IdentifierList" in data and "CID" in data["IdentifierList"]:
        cids = data["IdentifierList"]["CID"]
        if cids:
            return int(cids[0])
    
    return None


def _get_properties_from_cid(cid: int) -> Optional[Dict[str, Any]]:
    """通过 CID 获取属性"""
    props = [
        "MolecularFormula", "MolecularWeight", "IUPACName", "CanonicalSMILES",
        "Density", "BoilingPoint", "MeltingPoint", "FlashPoint",
        "AutoignitionTemperature", "VaporPressure", "CAS"
    ]
    props_str = ",".join(props)
    url = f"{_PUBCHEM_BASE_URL}/compound/cid/{cid}/property/{props_str}/JSON"
    return _fetch_json(url)


def _node_has_echa_ref(obj: Any) -> bool:
    """递归检查节点中是否含有 ECHA 或 European Chemicals Agency 的引用（不区分大小写）"""
    if isinstance(obj, str):
        s = obj.lower()
        return "echa" in s or "european chemicals agency" in s
    if isinstance(obj, dict):
        return any(_node_has_echa_ref(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_node_has_echa_ref(v) for v in obj)
    return False


def _extract_ghs_h_p_from_info(info: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """从单个 Information 节点提取 classification / h_statements / p_statements"""
    cl, hh, pp = [], [], []
    value = info.get("Value", {})
    if isinstance(value, dict):
        swm_list = value.get("StringWithMarkup", [])
        if not isinstance(swm_list, list):
            swm_list = [swm_list] if swm_list else []
        for swm in swm_list:
            if not isinstance(swm, dict):
                continue
            text = (swm.get("String") or "").strip()
            if not text:
                continue
            if any(x in text for x in ["Acute Tox", "Skin Corr", "Eye Dam", "Carc", "Muta", "Repr", "Skin Sens", "STOT", "Aquatic", "Flam", "Expl", "Press", "Corr"]):
                for part in text.split(";"):
                    part = part.strip()
                    if part and any(x in part for x in ["Acute Tox", "Skin Corr", "Eye Dam", "Carc", "Muta", "Repr", "Skin Sens", "STOT", "Aquatic", "Flam", "Expl", "Press", "Corr"]):
                        cl.append(part)
            elif text.startswith("H") and len(text) >= 2:
                rest = text[1:]
                if rest and (rest[0].isdigit() or rest.startswith("+")):
                    hh.append(text)
            elif text.startswith("P") and len(text) >= 2:
                rest = text[1:]
                if rest and (rest[0].isdigit() or rest.startswith("+")):
                    pp.append(text)
    name = info.get("Name", "")
    if name and isinstance(name, str) and any(x in name for x in ["Acute Tox", "Skin Corr", "Eye Dam", "Carc", "Muta", "Repr", "Skin Sens", "STOT", "Aquatic"]):
        cl.append(name.strip())
    return cl, hh, pp


_GHS_HEADING_FRAGMENTS = ("Safety", "Hazard", "GHS", "Classification")


def _heading_is_ghs_related(heading: str) -> bool:
    h = (heading or "").strip()
    return any(k in h for k in _GHS_HEADING_FRAGMENTS)


def _normalize_section_list(section: Any) -> List[dict]:
    if not section:
        return []
    if isinstance(section, dict):
        return [section]
    if isinstance(section, list):
        return [x for x in section if isinstance(x, dict)]
    return []


def _normalize_information_list(information: Any) -> List[dict]:
    if not information:
        return []
    if isinstance(information, dict):
        return [information]
    if isinstance(information, list):
        return [x for x in information if isinstance(x, dict)]
    return []


def _accumulate_ghs_from_info(
    info: dict,
    acc: Dict[str, List[str]],
    *,
    require_echa: bool,
) -> None:
    """将单个 Information 节点的 GHS/H/P 并入累加器。"""
    if require_echa and not _node_has_echa_ref(info):
        return
    cl, hh, pp = _extract_ghs_h_p_from_info(info)
    acc["classification"].extend(cl)
    acc["h_statements"].extend(hh)
    acc["p_statements"].extend(pp)


def _walk_pubchem_sections(
    sections: Any,
    acc: Dict[str, List[str]],
    *,
    require_echa: bool,
) -> None:
    """深度优先遍历 PUG View 的 Section 树；在标题含 Safety/GHS 等节点上解析 Information。"""
    for sec in _normalize_section_list(sections):
        heading = (sec.get("TOCHeading") or "").strip()
        if _heading_is_ghs_related(heading):
            for info in _normalize_information_list(sec.get("Information")):
                _accumulate_ghs_from_info(info, acc, require_echa=require_echa)
        nested = sec.get("Section")
        if nested:
            _walk_pubchem_sections(nested, acc, require_echa=require_echa)


def _finalize_ghs_accumulator(acc: Dict[str, List[str]]) -> Dict[str, List[str]]:
    out = {
        "classification": [c.strip() for c in acc["classification"] if c and str(c).strip()],
        "h_statements": [h.strip() for h in acc["h_statements"] if h and str(h).strip()],
        "p_statements": [p.strip() for p in acc["p_statements"] if p and str(p).strip()],
    }
    out["classification"] = list(dict.fromkeys(out["classification"]))
    out["h_statements"] = list(dict.fromkeys(out["h_statements"]))
    out["p_statements"] = list(dict.fromkeys(out["p_statements"]))
    return out


def _get_ghs_from_pug_record(record: dict, *, prefer_echa: bool) -> Optional[Dict[str, Any]]:
    """
    从已加载的 PUG View Record 提取 GHS。prefer_echa=True 时先只合并含 ECHA 引用的 Information，为空再全量。
    prefer_echa=False 时直接全量遍历（等同原 _get_ghs_from_cid 的主路径）。
    """
    sections = record.get("Section", [])
    if prefer_echa:
        acc_e: Dict[str, List[str]] = {
            "classification": [],
            "h_statements": [],
            "p_statements": [],
        }
        _walk_pubchem_sections(sections, acc_e, require_echa=True)
        if acc_e["classification"] or acc_e["h_statements"] or acc_e["p_statements"]:
            fin = _finalize_ghs_accumulator(acc_e)
            if any(fin.values()):
                return fin
    acc_f: Dict[str, List[str]] = {
        "classification": [],
        "h_statements": [],
        "p_statements": [],
    }
    _walk_pubchem_sections(sections, acc_f, require_echa=False)
    fin = _finalize_ghs_accumulator(acc_f)
    return fin if any(fin.values()) else None


def _datasheets_ghs_fallback(cid: int) -> Optional[Dict[str, Any]]:
    """PUG View 无 GHS 时尝试旧 datasheets JSON。"""
    ghs_data: Dict[str, List[str]] = {
        "classification": [],
        "h_statements": [],
        "p_statements": [],
    }
    url2 = f"{_PUBCHEM_BASE_URL}/compound/cid/{cid}/datasheets/JSON"
    data2 = _fetch_json(url2, timeout=10)

    if data2 and "InformationList" in data2:
        info_list = data2.get("InformationList", {}).get("Information", [])
        if not isinstance(info_list, list):
            info_list = [info_list] if info_list else []

        for info in info_list:
            if not isinstance(info, dict):
                continue

            if "GHSClassification" in info:
                ghs_list = info["GHSClassification"]
                if isinstance(ghs_list, list):
                    ghs_data["classification"].extend([str(x) for x in ghs_list if x])
                elif isinstance(ghs_list, str):
                    ghs_data["classification"].append(ghs_list)

            if "HazardStatement" in info:
                h_list = info["HazardStatement"]
                if isinstance(h_list, list):
                    ghs_data["h_statements"].extend([str(x) for x in h_list if x])
                elif isinstance(h_list, str):
                    ghs_data["h_statements"].append(h_list)

            if "PrecautionaryStatement" in info:
                p_list = info["PrecautionaryStatement"]
                if isinstance(p_list, list):
                    ghs_data["p_statements"].extend([str(x) for x in p_list if x])
                elif isinstance(p_list, str):
                    ghs_data["p_statements"].append(p_list)

    ghs_data["classification"] = [c.strip() for c in ghs_data["classification"] if c and c.strip()]
    ghs_data["h_statements"] = [h.strip() for h in ghs_data["h_statements"] if h and h.strip()]
    ghs_data["p_statements"] = [p.strip() for p in ghs_data["p_statements"] if p and p.strip()]
    ghs_data["classification"] = list(dict.fromkeys(ghs_data["classification"]))
    ghs_data["h_statements"] = list(dict.fromkeys(ghs_data["h_statements"]))
    ghs_data["p_statements"] = list(dict.fromkeys(ghs_data["p_statements"]))

    return ghs_data if any(ghs_data.values()) else None


def _get_ghs_from_cid_echa_priority(cid: int) -> Optional[Dict[str, Any]]:
    """
    PUG View：递归整棵树；优先合并含 ECHA 引用的 Information，同一 Record 再全量；
    仍无则 datasheets 兜底。
    """
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound/{cid}/JSON/"
    data1 = _fetch_json(url, timeout=15)
    if data1 and "Record" in data1:
        res = _get_ghs_from_pug_record(data1["Record"], prefer_echa=True)
        if res:
            return res
    return _datasheets_ghs_fallback(cid)


def _get_ghs_from_cid(cid: int) -> Optional[Dict[str, Any]]:
    """全量递归 PUG View（无 ECHA 优先），再 datasheets。"""
    url1 = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/compound/{cid}/JSON/"
    data1 = _fetch_json(url1, timeout=15)
    if data1 and "Record" in data1:
        res = _get_ghs_from_pug_record(data1["Record"], prefer_echa=False)
        if res:
            return res
    return _datasheets_ghs_fallback(cid)


def _get_safety_summary_from_cid(cid: int) -> Optional[str]:
    """通过 CID 获取安全摘要"""
    url = f"{_PUBCHEM_BASE_URL}/compound/cid/{cid}/description/JSON"
    data = _fetch_json(url)
    if not data or "InformationList" not in data:
        return None
    
    descriptions = []
    for info in data.get("InformationList", {}).get("Information", []):
        desc = info.get("Description", "")
        if desc and ("safety" in desc.lower() or "hazard" in desc.lower() or "toxic" in desc.lower()):
            descriptions.append(desc)
    
    return "\n\n".join(descriptions[:3]) if descriptions else None


def fetch_pubchem_mcp(cas_or_name: str) -> Optional[PubChemResult]:
    """
    首选：PubChem-MCP-Server（直接调用 PubChem REST API）
    获取：分子式、分子量、GHS分类、H代码、P代码、沸点、熔点、密度、毒理学摘要、安全操作建议
    """
    if not cas_or_name or not cas_or_name.strip():
        return None
    
    try:
        # 1. 获取 CID
        cid = _get_cid_from_identifier(cas_or_name.strip())
        if not cid:
            return None
        
        result = PubChemResult(cid=cid)
        
        # 2. 获取基础属性
        props_data = _get_properties_from_cid(cid)
        if props_data and "PropertyTable" in props_data and "Properties" in props_data["PropertyTable"]:
            props = props_data["PropertyTable"]["Properties"][0]
            
            result.cas_number = _safe_str(props.get("CAS"))
            result.molecular_formula = _safe_str(props.get("MolecularFormula"))
            result.molecular_weight = _safe_float(props.get("MolecularWeight"))
            result.iupac_name = _safe_str(props.get("IUPACName"))
            result.canonical_smiles = _safe_str(props.get("CanonicalSMILES"))
            
            # 温度转换（PubChem 可能返回 K 或 ℃）
            bp = props.get("BoilingPoint")
            if bp is not None:
                bp_val = _safe_float(bp)
                if bp_val and bp_val > 200:  # 可能是开尔文
                    bp_val = bp_val - 273.15
                result.boiling_point = bp_val
            
            mp = props.get("MeltingPoint")
            if mp is not None:
                mp_val = _safe_float(mp)
                if mp_val and mp_val > 200:  # 可能是开尔文
                    mp_val = mp_val - 273.15
                result.melting_point = mp_val
            
            result.flash_point = _safe_float(props.get("FlashPoint"))
            result.autoignition_temp = _safe_float(props.get("AutoignitionTemperature"))
            result.vapor_pressure = _safe_float(props.get("VaporPressure"))
            result.density = _safe_float(props.get("Density"))
        
        # 3. 获取 GHS 分类（优先 ECHA 来源节点）
        ghs_data = _get_ghs_from_cid_echa_priority(cid)
        if ghs_data:
            result.ghs_classification = ghs_data.get("classification", [])
            result.hazard_statements = ghs_data.get("h_statements", [])
            result.precautionary_statements = ghs_data.get("p_statements", [])
        
        # 4. 获取安全摘要
        result.safety_summary = _get_safety_summary_from_cid(cid)
        
        # 速率限制
        time.sleep(0.3)
        
        return result
        
    except Exception as e:
        return None


def pubchem_result_to_dict(result: PubChemResult) -> Dict[str, Any]:
    """将 PubChemResult 转换为标准字典格式"""
    h_raw = list(result.hazard_statements or [])
    p_raw = list(result.precautionary_statements or [])
    try:
        from src.auto_fill import extract_hp_codes_only
        h_codes = extract_hp_codes_only(h_raw, kind="H")
        p_codes = extract_hp_codes_only(p_raw, kind="P")
    except ImportError:
        h_codes, p_codes = h_raw, p_raw
    return {
        "cas_number": result.cas_number,
        "molecular_formula": result.molecular_formula,
        "molecular_weight": result.molecular_weight,
        "density": result.density,
        "boiling_point": result.boiling_point,
        "melting_point": result.melting_point,
        "flash_point": result.flash_point,
        "autoignition_temp": result.autoignition_temp,
        "vapor_pressure": result.vapor_pressure,
        "ghs_classification": result.ghs_classification,
        "ghs_classification_list": result.ghs_classification,
        "h_codes": h_codes,
        "p_codes": p_codes,
        "safety_summary": result.safety_summary,
        "toxicology_summary": result.toxicology_summary,
        "iupac_name": result.iupac_name,
        "canonical_smiles": result.canonical_smiles,
    }
