# -*- coding: utf-8 -*-
"""
MSDS 自动检索模块：黄金四角架构。本地 → PubChem PUG → EPA ctx-python → chemicals（兜底）→ ECHA CLP。
成分表列：["化学名称", "CAS号", "含量(%)"]。
"""

from __future__ import annotations

import copy
import logging
import os
import re
import time
import urllib.request
import urllib.error
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

_log = logging.getLogger(__name__)

# 导入 PubChem-MCP-Server 客户端
try:
    from src.pubchem_mcp_client import fetch_pubchem_mcp, pubchem_result_to_dict
    _PUBCHEM_MCP_AVAILABLE = True
except ImportError:
    fetch_pubchem_mcp = pubchem_result_to_dict = None
    _PUBCHEM_MCP_AVAILABLE = False

# 字段映射配置表（必须实现）
FIELD_MAPPING = {
    "chemical_name": {"section": 3, "field": "成分名称"},
    "cas_number": {"section": 3, "field": "CAS号"},
    "molecular_formula": {"section": 3, "field": "分子式"},
    "molecular_weight": {"section": 3, "field": "分子量"},
    "density": {"section": 9, "field": "密度(g/cm³)"},
    "boiling_point": {"section": 9, "field": "沸点(°C)"},
    "melting_point": {"section": 9, "field": "熔点(°C)"},
    "flash_point": {"section": 9, "field": "闪点(°C)"},
    "autoignition_temp": {"section": 9, "field": "自燃温度(°C)"},
    "vapor_pressure": {"section": 9, "field": "蒸气压(kPa)"},
    "ghs_classification": {"section": 2, "field": "GHS分类"},
    "h_codes": {"section": 2, "field": "H代码"},
    "p_codes": {"section": 2, "field": "P代码"},
    "ld50_oral": {"section": 11, "field": "急性经口LD50(mg/kg)"},
    "lc50_inhalation": {"section": 11, "field": "急性吸入LC50(mg/L)"},
    "toxicology_summary": {"section": 11, "field": "毒理学摘要"},
    "safety_summary": {"section": 1, "field": "安全操作建议"},
    "un_number": {"section": 14, "field": "UN编号"},
    "packing_group": {"section": 14, "field": "包装类别"},
    "transport_class": {"section": 14, "field": "运输危险类别"},
}

_CHEMICALS_AVAILABLE = False

try:
    from chemicals.identifiers import CAS_from_any
    from chemicals.thermal import Tb, Tm, Tflash
    _CHEMICALS_AVAILABLE = True
except ImportError:
    CAS_from_any = Tb = Tm = None
    Tflash = None

# CAS Common Chemistry（Layer 1 身份门卫）
try:
    from src.api_keys import get_cas_api_key
    from src.fetchers.cas_auth import CasAuthenticator
    _CAS_AUTH_AVAILABLE = True
except ImportError:
    get_cas_api_key = None
    CasAuthenticator = None
    _CAS_AUTH_AVAILABLE = False

# EPA ctx-python（Layer 2 毒理/生态）、离线模式
try:
    from src.api_keys import get_ctx_api_key, is_offline_mode
    from src.fetchers.epa_ctx import fetch_epa_hazard_by_cas, merge_epa_into_merged
    _EPA_CTX_AVAILABLE = True
except ImportError:
    get_ctx_api_key = is_offline_mode = None
    fetch_epa_hazard_by_cas = merge_epa_into_merged = None
    _EPA_CTX_AVAILABLE = False


def _k2c(k: Optional[float]) -> Optional[float]:
    if k is None or not isinstance(k, (int, float)):
        return None
    return round(k - 273.15, 2)


def _fmt(v: Any) -> str:
    if v is None or (isinstance(v, float) and (v != v)):
        return "资料缺失"
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v) if v else "无数据可用"
    s = str(v).strip()
    return s if s else "无数据可用"


@dataclass
class RetrievalResult:
    raw: Dict[str, Any] = field(default_factory=dict)
    source: str = ""

    def get(self, key: str) -> Any:
        return self.raw.get(key)

    def to_section_dicts(self) -> Dict[str, Dict[str, Any]]:
        """按 FIELD_MAPPING 转为 section1/2/9/11/14 的字段字典，便于 GUI 填写。"""
        out: Dict[str, Dict[str, Any]] = {
            "section1": {},
            "section2": {},
            "section9": {},
            "section11": {},
            "section14": {},
        }
        section_keys = {1: "section1", 2: "section2", 9: "section9", 11: "section11", 14: "section14"}
        for meta_key, meta in FIELD_MAPPING.items():
            sec = meta["section"]
            fld = meta["field"]
            if sec not in section_keys:
                continue
            sk = section_keys[sec]
            v = self.raw.get(meta_key)
            if v is None and meta_key == "ghs_classification":
                v = self.raw.get("ghs_classification_list")
            if v is None:
                continue
            if isinstance(v, (list, tuple)):
                v = "; ".join(str(x) for x in v) if v else None
            if v is not None and (not isinstance(v, str) or v.strip()):
                out[sk][fld] = _fmt(v) if not isinstance(v, str) else v.strip()
        return out


def _fetch_pubchem_mcp_source(cas_or_name: str) -> Optional[RetrievalResult]:
    """首选：PubChem-MCP-Server（主数据源）。分子式、分子量、GHS分类、H代码、P代码、沸点、熔点、密度、毒理学摘要、安全操作建议。"""
    if not _PUBCHEM_MCP_AVAILABLE or not fetch_pubchem_mcp or not (cas_or_name or "").strip():
        return None
    try:
        result = fetch_pubchem_mcp(cas_or_name.strip())
        if not result:
            return None
        
        # 转换为标准格式
        raw = pubchem_result_to_dict(result)
        raw["safety_summary"] = result.safety_summary
        raw["toxicology_summary"] = result.toxicology_summary
        
        return RetrievalResult(raw=raw, source="PubChem-MCP-Server")
    except Exception:
        return None


def _safe_str(v: Any) -> Optional[str]:
    if v is None or (isinstance(v, float) and (v != v)):
        return None
    s = str(v).strip()
    return s if s else None


def _safe_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _is_num(v: Any) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _looks_like_cas(s: str) -> bool:
    import re
    return bool(re.match(r"^\d{2,7}-\d{2}-\d$", (s or "").strip()))


def _fetch_chemicals(cas: str) -> Optional[RetrievalResult]:
    """兜底：chemicals (ChEDL)。密度、沸点、熔点、闪点。"""
    if not _CHEMICALS_AVAILABLE or not CAS_from_any or not Tb or not Tm or not (cas or "").strip() or not _looks_like_cas(cas):
        return None
    try:
        cas = cas.strip()
        cas_obj = CAS_from_any(cas)
        if not cas_obj:
            return None
        cas_str = str(cas_obj)
        raw: Dict[str, Any] = {"cas_number": cas}
        tb = Tm_val = tf_val = None
        try:
            tb = Tb(cas_str)
        except Exception:
            pass
        try:
            Tm_val = Tm(cas_str)
        except Exception:
            pass
        try:
            tf_val = Tflash(cas_str) if Tflash else None
        except Exception:
            pass
        raw["boiling_point"] = _k2c(tb) if tb is not None else None
        raw["melting_point"] = _k2c(Tm_val) if Tm_val is not None else None
        raw["flash_point"] = _k2c(tf_val) if tf_val is not None else None
        try:
            from thermo.chemical import Chemical as TC
            tc = TC.from_CAS(cas)
            raw["density"] = _safe_float(getattr(tc, "rhol", None) or getattr(tc, "rho", None))
        except Exception:
            raw["density"] = None
        return RetrievalResult(raw=raw, source="chemicals")
    except Exception:
        return None


def _fetch_echa_clp(cas: str) -> Dict[str, Any]:
    """
    ECHA CLP 补全（过渡方案）：请求 ``api.echa.europa.eu/v1/clp``。
    该 URL 非稳定公开规范，常 404/503；失败时仅写 _fetch_http_error，不抛异常。
    主要 hazard 数据应依赖 PubChem PUG View（已递归解析 Section）。
    """
    out: Dict[str, Any] = {
        "ghs_classification": None,
        "ghs_classification_list": [],
        "h_codes": [],
        "p_codes": [],
        "_fetch_http_error": None,
    }
    if not (cas or "").strip() or not _looks_like_cas(cas):
        return out
    url = f"https://api.echa.europa.eu/v1/clp?casNumber={cas.strip()}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MSDS-Tool/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        out["_fetch_http_error"] = f"HTTP {e.code}: {e.reason}"
        return out
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        out["_fetch_http_error"] = f"{type(e).__name__}: {e}"
        return out
    if not isinstance(data, dict):
        return out
    ghs_list: List[str] = []
    h_list: List[str] = []
    p_list: List[str] = []
    # 方法1: 从 entries/results/data/response 数组中提取，尝试多种字段名
    for key in ("entries", "results", "data", "response"):
        arr = data.get(key)
        if isinstance(arr, list) and arr:
            for it in arr:
                if isinstance(it, dict):
                    ghs_list.extend(_list_val(it, "classification", "clpClassification", "hazardClass", "ghsClassification", "ghs"))
                    h_list.extend(_list_val(it, "hazardStatement", "hStatements", "hCodes", "hCodesList", "hazardStatements"))
                    p_list.extend(_list_val(it, "precautionaryStatement", "pStatements", "pCodes", "pCodesList", "precautionaryStatements"))
    # 方法2: 直接从顶层获取
    if not ghs_list:
        ghs_list.extend(_list_val(data, "classification", "clpClassification", "hazardClass", "ghsClassification"))
    if not h_list:
        h_list.extend(_list_val(data, "hazardStatement", "hStatements", "hCodes", "hazardStatements"))
    if not p_list:
        p_list.extend(_list_val(data, "precautionaryStatement", "pStatements", "pCodes", "precautionaryStatements"))
    # 方法3: 从嵌套列表字段获取
    if not ghs_list and isinstance(data.get("classification"), list):
        ghs_list = [str(x).strip() for x in data["classification"] if x and str(x).strip()]
    if not h_list and isinstance(data.get("hazardStatement"), list):
        h_list = [str(x).strip() for x in data["hazardStatement"] if x and str(x).strip()]
    if not p_list and isinstance(data.get("precautionaryStatement"), list):
        p_list = [str(x).strip() for x in data["precautionaryStatement"] if x and str(x).strip()]
    # 方法4: 兜底——从整段 JSON 文本中用正则提取 Hxxx、Pxxx（ECHA 有时把句子放在任意键下）
    if not h_list or not p_list:
        text = json.dumps(data, ensure_ascii=False)
        if not h_list:
            h_list = list(dict.fromkeys(re.findall(r"\bH\d{3,4}\b", text, flags=re.IGNORECASE)))
            h_list = [x.upper() for x in h_list]
        if not p_list:
            p_list = list(dict.fromkeys(re.findall(r"\bP\d{3}\b", text, flags=re.IGNORECASE)))
            p_list = [x.upper() for x in p_list]
    # 清理、去重
    ghs_list = list(dict.fromkeys(x for x in ghs_list if x and str(x).strip()))
    h_list = list(dict.fromkeys(x for x in h_list if x and str(x).strip()))
    p_list = list(dict.fromkeys(x for x in p_list if x and str(x).strip()))
    out["ghs_classification_list"] = ghs_list
    out["ghs_classification"] = "; ".join(ghs_list) if ghs_list else None
    out["h_codes"] = h_list
    out["p_codes"] = p_list
    return out


def _should_persist_retrieval_cache(out: Dict[str, Any]) -> bool:
    """无 hazard 相关字段时不持久化，避免一次失败/空解析被缓存 7 天。"""
    raw = out.get("raw") or {}
    if raw.get("h_codes"):
        return True
    if raw.get("p_codes"):
        return True
    glist = raw.get("ghs_classification_list")
    if isinstance(glist, list) and any(str(x).strip() for x in glist):
        return True
    gc = raw.get("ghs_classification")
    if isinstance(gc, str) and gc.strip():
        return True
    return False


def _list_val(d: Dict[str, Any], *keys: str) -> List[str]:
    """按多个候选键名从字典中提取字符串值列表（取第一个有内容的键）。"""
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return [v.strip()]
        if isinstance(v, list):
            vals = [str(x).strip() for x in v if str(x).strip()]
            if vals:
                return vals
    return []


def _merged_has_hp(merged: Dict[str, Any]) -> bool:
    h = merged.get("h_codes") or []
    p = merged.get("p_codes") or []
    return bool(h) and bool(p)


def _always_fetch_echa() -> bool:
    v = (os.environ.get("MSDS_ALWAYS_ECHA") or "").strip().lower()
    return v in ("1", "true", "yes", "on")


def _is_msds_retrieve_result_payload(d: Dict[str, Any]) -> bool:
    """区分 retrieve_for_msds 完整返回值与 data_orchestrator 写入的扁平 merged（后者缺 raw/section2 结构）。"""
    return (
        isinstance(d.get("raw"), dict)
        and "section2" in d
        and isinstance(d.get("section2"), dict)
    )


def _result_dict_from_merged(merged: Dict[str, Any], source: str) -> Dict[str, Any]:
    """由 merged 化学字段字典组装与 retrieve_for_msds 一致的返回结构（供正常出口与缓存扁平项包装）。"""
    res_obj = RetrievalResult(raw=merged, source=source or "")
    section_dicts = res_obj.to_section_dicts()
    return {
        "section1": section_dicts["section1"],
        "section2": section_dicts["section2"],
        "section9": section_dicts["section9"],
        "section11": section_dicts["section11"],
        "section14": section_dicts["section14"],
        "raw": merged,
        "source": source or "",
        "_error": None,
        "_needs_review": not (merged.get("h_codes") or merged.get("p_codes")),
    }


def retrieve_for_msds(
    identifier: str,
    identifier_type: str = "auto",
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    统一检索管线（黄金四角）：本地 → PubChem PUG → EPA → chemicals（兜底）→ ECHA CLP。
    返回 { section2, section9, section11, section14, raw, source, _needs_review }，可直接用于 _auto_fill_section_data。
    """
    result: Dict[str, Any] = {
        "section1": {},
        "section2": {},
        "section9": {},
        "section11": {},
        "section14": {},
        "raw": {},
        "source": "",
        "_error": None,
        "_needs_review": False,
    }
    id_ = (identifier or "").strip()
    if not id_:
        return result

    if use_cache:
        try:
            from src import hazard_retrieval_cache as _hrc
            cached = _hrc.get(id_)
            if cached and isinstance(cached, dict):
                cached = copy.deepcopy(cached)
                if _is_msds_retrieve_result_payload(cached):
                    return cached
                src = ""
                su = cached.get("_sources_used")
                if isinstance(su, list) and su:
                    src = str(su[0] or "").strip()
                if not src:
                    src = "缓存"
                return _result_dict_from_merged(cached, src)
        except Exception:
            pass

    cas_for_echa = id_ if _looks_like_cas(id_) else None
    merged: Dict[str, Any] = {}
    had_external_network = False

    # 离线模式：仅查本地危险化学品信息表
    offline_fn = is_offline_mode if is_offline_mode else (lambda: False)
    if callable(offline_fn) and offline_fn():
        try:
            from src.data_orchestrator import fetch_local_chemical_db
            r0 = fetch_local_chemical_db(id_)
            if r0.success and r0.data:
                merged.update(r0.data)
                if r0.data.get("cas_number"):
                    cas_for_echa = r0.data["cas_number"]
                if r0.source:
                    result["source"] = r0.source
        except Exception:
            pass
        merged["_offline_mode"] = True
        return _result_dict_from_merged(merged, result.get("source") or "")

    # Layer 1：CAS Common Chemistry 标准化（若配置了 API Key）
    if _CAS_AUTH_AVAILABLE and CasAuthenticator and get_cas_api_key and get_cas_api_key():
        try:
            auth = CasAuthenticator()
            v = auth.validate_and_search(id_)
            if v.get("available") and v.get("standard_cas"):
                id_ = v["standard_cas"]
                cas_for_echa = id_
                if v.get("inchi_key"):
                    merged["inchi_key"] = v["inchi_key"]
        except Exception:
            pass

    # 0) 本地危险化学品信息表（第一优先级，不覆盖已有）
    try:
        from src.data_orchestrator import fetch_local_chemical_db
        r0 = fetch_local_chemical_db(id_)
        if r0.success and r0.data:
            merged.update(r0.data)
            if r0.data.get("cas_number"):
                cas_for_echa = r0.data["cas_number"]
            if r0.source:
                result["source"] = r0.source
    except Exception:
        pass

    skip_remote = _merged_has_hp(merged) and not _always_fetch_echa()

    if not skip_remote:
        # 1. PubChem-MCP-Server（ECHA 优先解析），只补 merged 中缺失字段
        r1 = _fetch_pubchem_mcp_source(id_)
        if r1:
            had_external_network = True
            for k, v in r1.raw.items():
                if v is not None and merged.get(k) is None:
                    merged[k] = v
            if not result["source"]:
                result["source"] = r1.source
            if r1.raw.get("cas_number") and not cas_for_echa:
                cas_for_echa = r1.raw["cas_number"]

        # 2. EPA ctx-python（毒理/生态补全，仅补 merged 中尚为空的项）
        if _EPA_CTX_AVAILABLE and cas_for_echa and get_ctx_api_key and get_ctx_api_key() and fetch_epa_hazard_by_cas and merge_epa_into_merged:
            try:
                epa_data = fetch_epa_hazard_by_cas(cas_for_echa)
                if epa_data and not epa_data.get("_error"):
                    had_external_network = True
                    merge_epa_into_merged(merged, epa_data)
            except Exception:
                pass

        # 3. chemicals 兜底（Gap Analysis：缺沸点/熔点/闪点时，打标 Estimated）
        estimated_fields: List[str] = []
        if cas_for_echa and (
            merged.get("flash_point") is None
            or merged.get("boiling_point") is None
            or merged.get("melting_point") is None
        ):
            r4 = _fetch_chemicals(cas_for_echa)
            if r4:
                had_external_network = True
                for k, v in r4.raw.items():
                    if v is not None and merged.get(k) is None:
                        merged[k] = v
                        estimated_fields.append(k)
                if not result["source"]:
                    result["source"] = r4.source
        if estimated_fields:
            merged["_estimated_fields"] = estimated_fields
            merged["_estimated_source"] = "Estimated (Chemicals Lib)"

        # 4. ECHA CLP（仅补全缺失的 GHS/H/P，不覆盖已有值）
        if cas_for_echa:
            echa = _fetch_echa_clp(cas_for_echa)
            had_external_network = True
            err = echa.get("_fetch_http_error")
            if err:
                merged["_echa_clp_fetch_error"] = str(err)
            if not merged.get("ghs_classification_list") and echa.get("ghs_classification_list"):
                merged["ghs_classification"] = echa.get("ghs_classification")
                merged["ghs_classification_list"] = echa.get("ghs_classification_list", [])
            if not merged.get("h_codes") and echa.get("h_codes"):
                merged["h_codes"] = echa.get("h_codes", [])
            if not merged.get("p_codes") and echa.get("p_codes"):
                merged["p_codes"] = echa.get("p_codes", [])

    out = _result_dict_from_merged(merged, result.get("source") or "")
    if result.get("_error") is not None:
        out["_error"] = result["_error"]

    if had_external_network:
        time.sleep(0.12)

    if use_cache:
        try:
            from src import hazard_retrieval_cache as _hrc
            if _should_persist_retrieval_cache(out):
                _hrc.set_(id_, copy.deepcopy(out))
        except Exception:
            _log.debug("hazard_retrieval_cache.set_ 失败", exc_info=True)

    return out


def retrieve_batch_for_msds(
    identifiers: List[str],
    progress_callback: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """批量检索。identifiers 为 CAS 或名称列表。"""
    out: List[Dict[str, Any]] = []
    n = len(identifiers)
    for i, id_ in enumerate(identifiers):
        r = retrieve_for_msds(id_, identifier_type="auto", use_cache=True)
        out.append(r)
        if progress_callback and n:
            progress_callback(i + 1, n, id_)
    return out
