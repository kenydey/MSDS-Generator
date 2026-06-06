# -*- coding: utf-8 -*-
"""
CAS Common Chemistry API 适配器（Layer 1 身份门卫）。
将用户输入的 CAS/名称标准化为官方 CAS 与 InChIKey，供后续 PubChem/EPA/ECHA 使用。
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List

# 进程内内存缓存：validate_and_search 结果，key=query，value=结果副本，最多 512 条
_CAS_VALIDATE_CACHE: Dict[str, Dict[str, Any]] = {}
_CAS_CACHE_MAX = 512

try:
    import requests
    _REQUESTS_AVAILABLE = True
except ImportError:
    _REQUESTS_AVAILABLE = False

try:
    from src.api_keys import get_cas_api_key
except ImportError:
    get_cas_api_key = lambda: None

_BASE_URL = "https://commonchemistry.cas.org/api"
_CAS_PATTERN = re.compile(r"^\d{2,7}-\d{2}-\d$")


def _looks_like_cas(s: str) -> bool:
    """判断字符串是否形似 CAS 号（数字-数字-数字）。"""
    return bool(s and _CAS_PATTERN.match((s or "").strip()))


class CasAuthenticator:
    """
    CAS Common Chemistry API 客户端。
    提供 search、detail、validate_and_search，用于校验与标准化 CAS/名称。
    """

    def __init__(self, api_key: str | None = None):
        key = (api_key or "").strip() or (get_cas_api_key() if get_cas_api_key else None)
        self._api_key = key or None
        self._headers = {
            "Content-Type": "application/json",
        }
        if self._api_key:
            self._headers["X-Api-Key"] = self._api_key
        self._timeout = 15

    def search(self, query: str) -> List[Dict[str, Any]]:
        """
        搜索：GET /search?q={query}。
        返回命中列表，每项可含 cas_rn、name、uri 等。
        """
        if not _REQUESTS_AVAILABLE:
            return []
        q = (query or "").strip()
        if not q:
            return []
        try:
            r = requests.get(
                f"{_BASE_URL}/search",
                params={"q": q},
                headers=self._headers,
                timeout=self._timeout,
            )
            r.raise_for_status()
            data = r.json()
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                # 部分 API 返回 { "count": n, "results": [...] }
                results = data.get("results") or data.get("hits") or data.get("data")
                if isinstance(results, list):
                    return results
            return []
        except requests.exceptions.Timeout:
            return []
        except requests.exceptions.RequestException:
            return []
        except (ValueError, TypeError):
            return []

    def detail(self, cas_rn: str) -> Dict[str, Any] | None:
        """
        详情：GET /detail?cas_rn={cas}。
        返回 SMILES、InChI、Molecular Mass 等详情；无结果返回 None。
        """
        if not _REQUESTS_AVAILABLE:
            return None
        cas = (cas_rn or "").strip()
        if not cas or not _looks_like_cas(cas):
            return None
        try:
            r = requests.get(
                f"{_BASE_URL}/detail",
                params={"cas_rn": cas},
                headers=self._headers,
                timeout=self._timeout,
            )
            r.raise_for_status()
            data = r.json()
            return data if isinstance(data, dict) else None
        except requests.exceptions.Timeout:
            return None
        except requests.exceptions.RequestException:
            return None
        except (ValueError, TypeError):
            return None

    def validate_and_search(self, query: str) -> Dict[str, Any]:
        """
        校验并搜索：若 API 可用则对 query 做标准化，返回标准 CAS/名称/InChIKey 或建议列表。
        返回结构：
          - available: bool，API 是否可用
          - reason: 当 available=False 时为 "api_key_not_configured" | "network_error" | "rate_limit" 等
          - standard_cas: str | None
          - standard_name: str | None
          - inchi_key: str | None
          - suggestions: list[dict]，纠错建议（如「您是否要找：CAS xxx, 名称」）
          - error: str | None，详细错误信息
        """
        q = (query or "").strip()
        # 内存缓存：同一 query 返回副本，避免调用方修改缓存
        if q and q in _CAS_VALIDATE_CACHE:
            return copy.deepcopy(_CAS_VALIDATE_CACHE[q])
        out: Dict[str, Any] = {
            "available": False,
            "reason": None,
            "standard_cas": None,
            "standard_name": None,
            "inchi_key": None,
            "suggestions": [],
            "error": None,
        }
        if not self._api_key:
            out["reason"] = "api_key_not_configured"
            return out
        if not _REQUESTS_AVAILABLE:
            out["reason"] = "network_error"
            out["error"] = "requests 未安装"
            return out
        if not q:
            out["available"] = True
            return out
        # 轻量测试：先发一次请求检测网络/配额
        try:
            if _looks_like_cas(q):
                test = self.detail(q)
                if test:
                    out["available"] = True
                    out["standard_cas"] = test.get("casRn") or test.get("cas_rn") or q
                    out["standard_name"] = test.get("name") or test.get("title") or test.get("chemicalName")
                    out["inchi_key"] = test.get("inchiKey") or test.get("inchi_key") or test.get("inchi_key_std")
                    if q and len(_CAS_VALIDATE_CACHE) >= _CAS_CACHE_MAX:
                        _CAS_VALIDATE_CACHE.pop(next(iter(_CAS_VALIDATE_CACHE)))
                    _CAS_VALIDATE_CACHE[q] = copy.deepcopy(out)
                    return out
                # CAS 格式但 detail 无结果，再试 search 拿建议
            resp = requests.get(
                f"{_BASE_URL}/search",
                params={"q": q},
                headers=self._headers,
                timeout=self._timeout,
            )
            if resp.status_code == 429:
                out["reason"] = "rate_limit"
                out["error"] = "API 限流"
                return out
            if resp.status_code >= 500:
                out["reason"] = "network_error"
                out["error"] = f"服务端错误 {resp.status_code}"
                return out
            resp.raise_for_status()
            data = resp.json()
            hits = []
            if isinstance(data, list):
                hits = data
            elif isinstance(data, dict):
                hits = data.get("results") or data.get("hits") or data.get("data") or []
            out["available"] = True
            if not hits:
                return out
            first = hits[0] if isinstance(hits[0], dict) else {}
            out["standard_cas"] = first.get("casRn") or first.get("cas_rn") or first.get("cas")
            out["standard_name"] = first.get("name") or first.get("title") or first.get("chemicalName")
            out["inchi_key"] = first.get("inchiKey") or first.get("inchi_key")
            # 若无 standard_cas 可从 detail 再取
            if out["standard_cas"]:
                det = self.detail(out["standard_cas"])
                if det and not out["inchi_key"]:
                    out["inchi_key"] = det.get("inchiKey") or det.get("inchi_key")
            # 建议列表：供 GUI 纠错提示
            for item in hits[1:11]:
                if isinstance(item, dict):
                    cas_rn = item.get("casRn") or item.get("cas_rn") or item.get("cas")
                    name = item.get("name") or item.get("title") or item.get("chemicalName")
                    if cas_rn or name:
                        out["suggestions"].append({"cas": cas_rn, "name": name})
            if q and out.get("available"):
                if len(_CAS_VALIDATE_CACHE) >= _CAS_CACHE_MAX:
                    _CAS_VALIDATE_CACHE.pop(next(iter(_CAS_VALIDATE_CACHE)))
                _CAS_VALIDATE_CACHE[q] = copy.deepcopy(out)
            return out
        except requests.exceptions.Timeout:
            out["reason"] = "network_error"
            out["error"] = "请求超时"
            return out
        except requests.exceptions.HTTPError as e:
            out["reason"] = "network_error"
            out["error"] = str(e)
            if e.response is not None and e.response.status_code == 429:
                out["reason"] = "rate_limit"
            return out
        except Exception as e:
            out["reason"] = "network_error"
            out["error"] = str(e)
            return out
