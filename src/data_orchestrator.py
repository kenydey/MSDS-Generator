# -*- coding: utf-8 -*-
"""
数据编排器：整合所有数据源，按优先级调用
支持超时、重试、自动降级
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass

# 导入数据源模块
try:
    from src.chemical_database import ChemicalDatabase
    _CHEMICAL_DB_AVAILABLE = True
except ImportError:
    ChemicalDatabase = None
    _CHEMICAL_DB_AVAILABLE = False

try:
    from src.pubchem_mcp_client import fetch_pubchem_mcp, pubchem_result_to_dict
    _PUBCHEM_MCP_AVAILABLE = True
except ImportError:
    fetch_pubchem_mcp = pubchem_result_to_dict = None
    _PUBCHEM_MCP_AVAILABLE = False

try:
    from chemicals.identifiers import CAS_from_any
    from chemicals.thermal import Tb, Tm, Tflash
    _CHEMICALS_AVAILABLE = True
except ImportError:
    CAS_from_any = Tb = Tm = Tflash = None
    _CHEMICALS_AVAILABLE = False

try:
    from src.ghs_hp_mapper import map_ghs_to_h_p
except ImportError:
    def map_ghs_to_h_p(ghs_classification_list: List[str]) -> Tuple[List[str], List[str]]:
        return [], []

try:
    from src.hazard_retrieval_cache import get as cache_get, set_ as cache_set
except ImportError:
    cache_get = None
    cache_set = None

try:
    from src.msds_auto_retrieve import _fetch_echa_clp, _looks_like_cas
except ImportError:
    _looks_like_cas = None

try:
    from src.api_keys import get_cas_api_key, get_ctx_api_key, is_offline_mode
    from src.fetchers.cas_auth import CasAuthenticator
    from src.fetchers.epa_ctx import fetch_epa_hazard_by_cas, merge_epa_into_merged
    _CAS_AUTH_AVAILABLE = True
    _EPA_CTX_AVAILABLE = True
except ImportError:
    get_cas_api_key = get_ctx_api_key = is_offline_mode = None
    CasAuthenticator = None
    fetch_epa_hazard_by_cas = merge_epa_into_merged = None
    _CAS_AUTH_AVAILABLE = False
    _EPA_CTX_AVAILABLE = False

if _looks_like_cas is None:
    # 如果导入失败，定义备用函数
    import re
    import urllib.request
    import urllib.error
    import json
    
    def _looks_like_cas(s: str) -> bool:
        return bool(re.match(r"^\d{2,7}-\d{2}-\d$", (s or "").strip()))
    
    def _fetch_echa_clp(cas: str) -> Dict[str, Any]:
        """ECHA CLP API 调用 - 改进版，支持多种数据格式"""
        out: Dict[str, Any] = {
            "ghs_classification": None,
            "ghs_classification_list": [],
            "h_codes": [],
            "p_codes": [],
        }
        if not (cas or "").strip() or not _looks_like_cas(cas):
            return out
        url = f"https://api.echa.europa.eu/v1/clp?casNumber={cas.strip()}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MSDS-Tool/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                content = resp.read().decode("utf-8")
                data = json.loads(content)
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError) as e:
            return out
        if not isinstance(data, dict):
            return out
        
        ghs_list: List[str] = []
        h_list: List[str] = []
        p_list: List[str] = []
        
        # 方法1: 从 entries/results/data/response 数组中提取
        for key in ("entries", "results", "data", "response"):
            arr = data.get(key)
            if isinstance(arr, list) and arr:
                for it in arr:
                    if isinstance(it, dict):
                        # 尝试多种字段名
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
        
        # 方法3: 从嵌套结构中提取
        if not ghs_list and isinstance(data.get("classification"), list):
            ghs_list = [str(x) for x in data["classification"] if x]
        if not h_list and isinstance(data.get("hazardStatement"), list):
            h_list = [str(x) for x in data["hazardStatement"] if x]
        if not p_list and isinstance(data.get("precautionaryStatement"), list):
            p_list = [str(x) for x in data["precautionaryStatement"] if x]
        
        # 清理和标准化
        ghs_list = [str(x).strip() for x in ghs_list if x and str(x).strip()]
        h_list = [str(x).strip() for x in h_list if x and str(x).strip()]
        p_list = [str(x).strip() for x in p_list if x and str(x).strip()]
        
        # 去重
        ghs_list = list(dict.fromkeys(ghs_list))
        h_list = list(dict.fromkeys(h_list))
        p_list = list(dict.fromkeys(p_list))
        
        out["ghs_classification_list"] = ghs_list
        out["ghs_classification"] = "; ".join(ghs_list) if ghs_list else None
        out["h_codes"] = h_list
        out["p_codes"] = p_list
        return out
    
    def _list_val(d: dict, *keys: str) -> List[str]:
        for k in keys:
            v = d.get(k)
            if isinstance(v, str) and v.strip():
                return [v.strip()]
            if isinstance(v, list):
                return [str(x).strip() for x in v if str(x).strip()]
        return []


@dataclass
class DataSourceResult:
    """数据源调用结果"""
    success: bool = False
    data: Dict[str, Any] = None
    source: str = ""
    error: Optional[str] = None
    fields_obtained: List[str] = None
    
    def __post_init__(self):
        if self.data is None:
            self.data = {}
        if self.fields_obtained is None:
            self.fields_obtained = []


def _safe_call_with_timeout(func, timeout: float, *args, **kwargs) -> Optional[Any]:
    """安全调用函数，带超时保护"""
    import signal
    
    def timeout_handler(signum, frame):
        raise TimeoutError(f"Function call timeout after {timeout} seconds")
    
    # Windows 不支持 signal，使用简单调用
    try:
        return func(*args, **kwargs)
    except Exception as e:
        return None


def fetch_pubchem_mcp_with_retry(cas_or_name: str, timeout: float = 10.0, retry: int = 1) -> DataSourceResult:
    """1️⃣ PubChem-MCP-Server（首选，主数据源）"""
    result = DataSourceResult(source="PubChem-MCP-Server")
    
    if not _PUBCHEM_MCP_AVAILABLE or not fetch_pubchem_mcp:
        result.error = "PubChem-MCP-Server不可用"
        return result
    
    for attempt in range(retry + 1):
        try:
            start_time = time.time()
            data = fetch_pubchem_mcp(cas_or_name)
            
            if time.time() - start_time > timeout:
                result.error = f"超时（>{timeout}秒）"
                continue
            
            if data:
                result.success = True
                result.data = pubchem_result_to_dict(data)
                result.data["safety_summary"] = data.safety_summary
                result.data["toxicology_summary"] = data.toxicology_summary
                result.fields_obtained = list(result.data.keys())
                return result
        except Exception as e:
            result.error = str(e)
            if attempt < retry:
                time.sleep(0.5)
    
    return result


def fetch_chemicals_with_retry(cas: str, timeout: float = 5.0, retry: int = 1) -> DataSourceResult:
    """4️⃣ chemicals（兜底，仅当有CAS且缺沸点/熔点时）"""
    result = DataSourceResult(source="chemicals")
    
    if not _CHEMICALS_AVAILABLE or not CAS_from_any or not Tb or not Tm:
        result.error = "chemicals库不可用"
        return result
    
    if not _looks_like_cas(cas):
        result.error = "无效的CAS号格式"
        return result
    
    for attempt in range(retry + 1):
        try:
            start_time = time.time()
            cas_obj = CAS_from_any(cas.strip())
            
            if time.time() - start_time > timeout:
                result.error = f"超时（>{timeout}秒）"
                continue
            
            if not cas_obj:
                result.error = "CAS号无法识别"
                return result
            
            cas_str = str(cas_obj)
            result.success = True
            result.data = {"cas_number": cas}
            
            # 获取沸点
            try:
                tb = Tb(cas_str)
                if tb:
                    result.data["boiling_point"] = round(tb - 273.15, 2)
            except:
                pass
            
            # 获取熔点
            try:
                tm = Tm(cas_str)
                if tm:
                    result.data["melting_point"] = round(tm - 273.15, 2)
            except:
                pass
            
            # 获取闪点
            try:
                if Tflash:
                    tf = Tflash(cas_str)
                    if tf:
                        result.data["flash_point"] = round(tf - 273.15, 2)
            except:
                pass
            
            # 获取密度
            try:
                from thermo.chemical import Chemical as TC
                tc = TC.from_CAS(cas)
                density = getattr(tc, "rhol", None) or getattr(tc, "rho", None)
                if density:
                    result.data["density"] = float(density)
            except:
                pass
            
            result.fields_obtained = [k for k, v in result.data.items() if k != "cas_number" and v is not None]
            return result
            
        except Exception as e:
            result.error = str(e)
            if attempt < retry:
                time.sleep(0.5)
    
    return result


def fetch_echa_clp_with_retry(cas: str, timeout: float = 15.0, retry: int = 1) -> DataSourceResult:
    """5️⃣ ECHA CLP（补充数据源：仅用于补全 GHS/H/P 等缺失字段，不覆盖已有数据，不做危险/非危的最终裁决）"""
    result = DataSourceResult(source="ECHA-CLP")
    
    if not _fetch_echa_clp:
        result.error = "ECHA CLP函数不可用"
        return result
    
    if not _looks_like_cas(cas):
        result.error = "无效的CAS号格式"
        return result
    
    for attempt in range(retry + 1):
        try:
            start_time = time.time()
            echa_data = _fetch_echa_clp(cas.strip())
            
            if time.time() - start_time > timeout:
                result.error = f"超时（>{timeout}秒）"
                continue
            
            result.success = True
            result.data = echa_data
            result.fields_obtained = [k for k, v in echa_data.items() if v]
            return result
            
        except Exception as e:
            result.error = str(e)
            if attempt < retry:
                time.sleep(0.5)
    
    return result


def fetch_local_chemical_db(identifier: str) -> DataSourceResult:
    """0️⃣ 本地危险化学品信息表（第一优先级）"""
    result = DataSourceResult(source="本地危险化学品信息表")
    
    if not _CHEMICAL_DB_AVAILABLE or not ChemicalDatabase:
        result.error = "本地危险化学品信息表不可用"
        return result
    
    try:
        db = ChemicalDatabase()
        chem = db.lookup_chemical(identifier)
        
        if chem:
            result.success = True
            hazard_cat = chem.get("hazard_category", "").strip()
            # 将危险性类别转换为GHS分类列表格式
            ghs_list = []
            if hazard_cat:
                # 按换行/分号/星号拆分；不能按逗号拆“易燃液体,类别 3”这种
                # 类别内部的逗号。
                try:
                    from src.classification.rules import split_classification_text
                    ghs_list = split_classification_text(hazard_cat)
                except Exception:
                    for cat in re.split(r"[;\n；*]", hazard_cat):
                        cat = cat.strip()
                        if cat:
                            ghs_list.append(cat)
            # H/P：优先用化学信息表内已有字段，否则经 GHS_Standard_Map 映射
            h_codes = list(chem.get("h_codes") or []) if isinstance(chem.get("h_codes"), (list, tuple)) else []
            p_codes = list(chem.get("p_codes") or []) if isinstance(chem.get("p_codes"), (list, tuple)) else []
            if (not h_codes or not p_codes) and ghs_list:
                mapped_h, mapped_p = map_ghs_to_h_p(ghs_list)
                if not h_codes:
                    h_codes = mapped_h
                if not p_codes:
                    p_codes = mapped_p
            result.data = {
                "cas_number": chem.get("cas_number"),
                "name": chem.get("english_name"),
                "name_cn": chem.get("chinese_name"),
                "alias": chem.get("alias"),
                "hazard_category": hazard_cat,
                "notes": chem.get("notes"),
                # GHS分类相关字段
                "ghs_classification": hazard_cat,  # 字符串格式
                "ghs_classification_list": ghs_list,  # 列表格式
                "h_codes": h_codes,
                "p_codes": p_codes,
            }
            result.fields_obtained = [k for k, v in result.data.items() if v]
            return result
        else:
            result.error = "未在本地数据库中找到"
    except Exception as e:
        result.error = str(e)
    
    return result


def orchestrate_data_retrieval(
    identifier: str,
    identifier_type: str = "auto",
) -> Dict[str, Any]:
    """
    数据编排器：按优先级调用所有数据源
    
    调用顺序（黄金四角）：
    0. 本地危险化学品信息表（第一优先级）
    1. PubChem-MCP-Server（主数据源，PUG REST + PUG VIEW）
    2. EPA ctx-python（毒理/生态补全）
    3. chemicals（兜底，缺沸点/熔点/闪点时）
    4. ECHA CLP（补充 GHS/H/P）
    
    返回合并后的数据字典
    """
    merged: Dict[str, Any] = {}
    sources_used = []
    id_ = (identifier or "").strip()
    original_id = id_
    cas_for_echa = id_ if _looks_like_cas(id_) else None

    # 持久化缓存：命中且未过期则直接返回
    if cache_get and original_id:
        cached = cache_get(original_id)
        if cached is not None:
            return cached

    # 离线模式：仅查本地危险化学品信息表，不请求在线 API
    offline = is_offline_mode if is_offline_mode else (lambda: False)
    if callable(offline) and offline():
        r0 = fetch_local_chemical_db(id_)
        if r0.success:
            merged.update(r0.data)
            merged["_sources_used"] = [r0.source]
            merged["_cas_number"] = r0.data.get("cas_number") or id_
        else:
            merged["_sources_used"] = []
            merged["_cas_number"] = id_
        merged["_offline_mode"] = True
        return merged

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
    
    # 0️⃣ 本地危险化学品信息表（第一优先级）
    r0 = fetch_local_chemical_db(id_)
    if r0.success:
        merged.update(r0.data)
        sources_used.append(r0.source)
        # 如果本地库提供了 CAS 号，则用于后续 ECHA CLP 查询
        if r0.data.get("cas_number"):
            cas_for_echa = r0.data["cas_number"]
    
    # 1️⃣ PubChem-MCP-Server（主数据源，PUG REST + PUG VIEW）
    r1 = fetch_pubchem_mcp_with_retry(id_, timeout=10.0, retry=1)
    if r1.success:
        for k, v in r1.data.items():
            if v is not None and merged.get(k) is None:
                merged[k] = v
        if r1.source not in sources_used:
            sources_used.append(r1.source)
        if r1.data.get("cas_number") and not cas_for_echa:
            cas_for_echa = r1.data["cas_number"]

    # 2️⃣ EPA ctx-python（毒理/生态补全，仅补 merged 中尚为空的项，LD50/LC50 EPA > PubChem）
    if _EPA_CTX_AVAILABLE and cas_for_echa and get_ctx_api_key and get_ctx_api_key() and fetch_epa_hazard_by_cas and merge_epa_into_merged:
        try:
            epa_data = fetch_epa_hazard_by_cas(cas_for_echa)
            if epa_data and not epa_data.get("_error"):
                merge_epa_into_merged(merged, epa_data)
        except Exception:
            pass
    
    # 3️⃣ chemicals（兜底，Gap Analysis：缺 flash_point 或 boiling_point 时调用，打标 Estimated）
    estimated_fields: List[str] = []
    if cas_for_echa and (
        merged.get("flash_point") is None or merged.get("boiling_point") is None or merged.get("melting_point") is None
    ):
        r4 = fetch_chemicals_with_retry(cas_for_echa, timeout=5.0, retry=1)
        if r4.success:
            for k, v in r4.data.items():
                if k != "cas_number" and v is not None and merged.get(k) is None:
                    merged[k] = v
                    estimated_fields.append(k)
            if r4.source not in sources_used:
                sources_used.append(r4.source)
    if estimated_fields:
        merged["_estimated_fields"] = estimated_fields
        merged["_estimated_source"] = "Estimated (Chemicals Lib)"
    
    # 4️⃣ ECHA CLP（补充 GHS/H/P，不覆盖已有）；本地表已提供 GHS/H 时跳过；依赖 ECHA 补全时略延长超时
    if cas_for_echa and not (r0.success and (merged.get("ghs_classification_list") or merged.get("h_codes"))):
        need_echa = not (merged.get("ghs_classification_list") or merged.get("h_codes"))
        timeout_echa = 18.0 if need_echa else 15.0
        retry_echa = 2 if need_echa else 1
        r5 = fetch_echa_clp_with_retry(cas_for_echa, timeout=timeout_echa, retry=retry_echa)
        if r5.success:
            # ECHA CLP 数据仅补充缺失字段，不覆盖已有数据
            if not merged.get("ghs_classification_list"):
                merged["ghs_classification_list"] = r5.data.get("ghs_classification_list") or []
            if not merged.get("ghs_classification"):
                merged["ghs_classification"] = r5.data.get("ghs_classification")
            if not merged.get("h_codes"):
                merged["h_codes"] = r5.data.get("h_codes") or []
            if not merged.get("p_codes"):
                merged["p_codes"] = r5.data.get("p_codes") or []
            if r5.source not in sources_used:
                sources_used.append(r5.source)
    
    merged["_sources_used"] = sources_used
    merged["_cas_number"] = cas_for_echa or id_

    if cache_set and original_id:
        try:
            cache_set(original_id, merged)
        except Exception:
            pass

    # 速率限制
    time.sleep(0.3)

    return merged
