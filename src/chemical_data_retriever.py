# -*- coding: utf-8 -*-
"""化学数据检索模块：集成 chemicals、thermo、ChemSpiPy（黄金四角：PubChem 由 orchestrate_data_retrieval 提供）"""

from __future__ import annotations

import time
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# 数据源优先级：1 chemicals, 2 thermo, 3 chemspipy（黄金四角：PubChem 由 orchestrate_data_retrieval 提供）
_CHEMICALS_AVAILABLE = False
_THERMO_AVAILABLE = False
_CHEMSPIPY_AVAILABLE = False

try:
    from chemicals.identifiers import CAS_from_any
    from chemicals.thermal import Tb, Tm, Tflash
    _CHEMICALS_AVAILABLE = True
except ImportError:
    CAS_from_any = Tb = Tm = Tflash = None

try:
    from thermo.chemical import Chemical as ThermoChemical
    _THERMO_AVAILABLE = True
except ImportError:
    ThermoChemical = None

try:
    from chemspipy import ChemSpider
    _CHEMSPIPY_AVAILABLE = True
except ImportError:
    ChemSpider = None


def _k2c(k: Optional[float]) -> Optional[float]:
    """开尔文转摄氏度"""
    if k is None or not isinstance(k, (int, float)):
        return None
    return round(k - 273.15, 2)


@dataclass
class ChemicalData:
    """化学数据结果"""
    identifier: str = ""
    cas_number: Optional[str] = None
    name_cn: Optional[str] = None
    name_en: Optional[str] = None
    molecular_formula: Optional[str] = None
    molecular_weight: Optional[float] = None
    density: Optional[float] = None
    boiling_point: Optional[float] = None  # ℃
    melting_point: Optional[float] = None
    flash_point: Optional[float] = None
    autoignition_temp: Optional[float] = None
    vapor_pressure: Optional[float] = None
    vapor_density: Optional[float] = None
    ghs_classification: List[str] = field(default_factory=list)
    h_codes: List[str] = field(default_factory=list)
    p_codes: List[str] = field(default_factory=list)
    hazard_categories: List[str] = field(default_factory=list)
    ld50_oral: Optional[str] = None
    ld50_dermal: Optional[str] = None
    lc50_inhalation: Optional[str] = None
    skin_irritation: Optional[str] = None
    eye_irritation: Optional[str] = None
    un_number: Optional[str] = None
    packing_group: Optional[str] = None
    transport_hazard_class: Optional[str] = None
    sources_used: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "cas_number": self.cas_number,
            "name_cn": self.name_cn,
            "name_en": self.name_en,
            "molecular_formula": self.molecular_formula,
            "molecular_weight": self.molecular_weight,
            "density": self.density,
            "boiling_point": self.boiling_point,
            "melting_point": self.melting_point,
            "flash_point": self.flash_point,
            "autoignition_temp": self.autoignition_temp,
            "vapor_pressure": self.vapor_pressure,
            "vapor_density": self.vapor_density,
            "ghs_classification": self.ghs_classification,
            "h_codes": self.h_codes,
            "p_codes": self.p_codes,
            "hazard_categories": self.hazard_categories,
            "ld50_oral": self.ld50_oral,
            "ld50_dermal": self.ld50_dermal,
            "lc50_inhalation": self.lc50_inhalation,
            "skin_irritation": self.skin_irritation,
            "eye_irritation": self.eye_irritation,
            "un_number": self.un_number,
            "packing_group": self.packing_group,
            "transport_hazard_class": self.transport_hazard_class,
            "source": ",".join(self.sources_used) if self.sources_used else "none",
        }
        return d


class ChemicalDataRetriever:
    """
    综合化学数据检索器：优先 chemicals → thermo → ChemSpider（黄金四角：PubChem 由 orchestrate_data_retrieval 提供）。
    支持缓存、速率限制、批量处理。
    """

    def __init__(
        self,
        chemspider_api_key: Optional[str] = None,
        cache_ttl_seconds: int = 86400,  # 24h
        rate_limit_seconds: float = 1.0,
    ):
        self.chemspider_api_key = chemspider_api_key
        self.cache_ttl = cache_ttl_seconds
        self.rate_limit = rate_limit_seconds
        self._cache: Dict[str, Tuple[ChemicalData, float]] = {}
        self._lock = threading.Lock()
        self._last_api_call = 0.0

    def get_priority_strategy(self, identifier: str) -> List[str]:
        """
        返回数据源优先级列表：
        1. chemicals（本地，快速）
        2. thermo（ChEDL 物性计算）
        3. ChemSpider（备用，需 API 密钥）
        """
        strategy = ["chemicals", "thermo"]
        if _CHEMSPIPY_AVAILABLE and self.chemspider_api_key:
            strategy.append("chemspipy")
        return strategy

    def _rate_limit_wait(self) -> None:
        elapsed = time.time() - self._last_api_call
        if elapsed < self.rate_limit:
            time.sleep(self.rate_limit - elapsed)
        self._last_api_call = time.time()

    def _get_cached(self, key: str) -> Optional[ChemicalData]:
        with self._lock:
            if key not in self._cache:
                return None
            data, ts = self._cache[key]
            if time.time() - ts > self.cache_ttl:
                del self._cache[key]
                return None
            return data

    def _set_cached(self, key: str, data: ChemicalData) -> None:
        with self._lock:
            self._cache[key] = (data, time.time())

    def _normalize_cas(self, s: Optional[str]) -> Optional[str]:
        if not s or not isinstance(s, str):
            return None
        return s.strip() or None

    def _fetch_chemicals(self, cas: str, out: ChemicalData) -> bool:
        """chemicals 库：沸点、熔点、闪点"""
        if not _CHEMICALS_AVAILABLE or not CAS_from_any or not Tb or not Tm or not Tflash:
            return False
        try:
            cas_obj = CAS_from_any(cas)
            if not cas_obj:
                return False
            cas_str = str(cas_obj)
            updated = False
            try:
                tb = Tb(cas_str)
                if tb is not None and isinstance(tb, (int, float)) and tb > 0:
                    out.boiling_point = _k2c(float(tb))
                    updated = True
            except Exception:
                pass
            try:
                tm = Tm(cas_str)
                if tm is not None and isinstance(tm, (int, float)):
                    out.melting_point = _k2c(float(tm))
                    updated = True
            except Exception:
                pass
            try:
                tf = Tflash(cas_str)
                if tf is not None and isinstance(tf, (int, float)) and tf > 0:
                    out.flash_point = _k2c(float(tf))
                    updated = True
            except Exception:
                pass
            if updated:
                out.sources_used.append("chemicals")
            return updated
        except Exception:
            return False

    def _fetch_thermo(self, cas: str, out: ChemicalData) -> bool:
        """thermo 库：密度、沸点、熔点、分子量等"""
        if not _THERMO_AVAILABLE or not ThermoChemical:
            return False
        try:
            self._rate_limit_wait()
            c = ThermoChemical(CAS=cas)
            updated = False
            if c.Tb and (out.boiling_point is None):
                out.boiling_point = _k2c(float(c.Tb))
                updated = True
            if c.Tm and (out.melting_point is None):
                out.melting_point = _k2c(float(c.Tm))
                updated = True
            if c.MW and (out.molecular_weight is None):
                out.molecular_weight = round(float(c.MW), 2)
                updated = True
            rho_val = getattr(c, "rhol", None) or getattr(c, "rho", None)
            if rho_val and (out.density is None):
                try:
                    v = float(rho_val)
                    if v > 0:
                        out.density = round(v / 1000.0, 4)  # kg/m³ -> g/cm³
                        updated = True
                except (TypeError, ValueError):
                    pass
            if hasattr(c, "VaporPressure") and c.VaporPressure:
                try:
                    vp = c.VaporPressure(298.15)
                    if vp and out.vapor_pressure is None:
                        out.vapor_pressure = round(float(vp), 4)
                        updated = True
                except Exception:
                    pass
            if updated:
                out.sources_used.append("thermo")
            return updated
        except Exception:
            return False

    def _fetch_chemspider(self, identifier: str, out: ChemicalData) -> bool:
        """ChemSpider：备用数据源，需 API key"""
        if not _CHEMSPIPY_AVAILABLE or not self.chemspider_api_key or not ChemSpider:
            return False
        try:
            self._rate_limit_wait()
            cs = ChemSpider(self.chemspider_api_key)
            results = cs.search(identifier)
            if not results:
                return False
            c = results[0]
            updated = False
            if hasattr(c, "molecular_formula") and c.molecular_formula and (out.molecular_formula is None):
                out.molecular_formula = str(c.molecular_formula)
                updated = True
            if hasattr(c, "molecular_weight") and c.molecular_weight and (out.molecular_weight is None):
                out.molecular_weight = round(float(c.molecular_weight), 2)
                updated = True
            if hasattr(c, "common_name") and c.common_name and (out.name_en is None):
                out.name_en = str(c.common_name)
                updated = True
            if updated:
                out.sources_used.append("chemspipy")
            return updated
        except Exception:
            return False

    def retrieve(
        self,
        identifier: str,
        identifier_type: str = "auto",
        use_cache: bool = True,
    ) -> ChemicalData:
        """
        通过化学名称、CAS 号等综合检索。
        identifier_type: 'auto' | 'cas' | 'name'
        """
        key = f"{identifier_type}:{identifier.strip().lower()}"
        if use_cache:
            cached = self._get_cached(key)
            if cached is not None:
                return cached

        out = ChemicalData(identifier=identifier.strip())
        cas = self._normalize_cas(identifier) if identifier_type in ("auto", "cas") else None
        if not cas and identifier_type == "cas":
            return out
        if identifier_type == "auto" and identifier.replace("-", "").replace(" ", "").isdigit():
            cas = self._normalize_cas(identifier)
        if cas:
            out.cas_number = cas

        strategy = self.get_priority_strategy(identifier)
        query = cas or identifier.strip()

        for src in strategy:
            try:
                if src == "chemicals" and query:
                    self._fetch_chemicals(query, out)
                elif src == "thermo" and query:
                    self._fetch_thermo(query, out)
                elif src == "chemspipy":
                    self._fetch_chemspider(query, out)
            except Exception:
                continue

        if use_cache and (out.boiling_point or out.molecular_weight or out.ghs_classification):
            self._set_cached(key, out)
        return out

    def retrieve_batch(
        self,
        identifiers: List[str],
        identifier_type: str = "auto",
        use_cache: bool = True,
        progress_callback: Optional[Any] = None,
    ) -> List[ChemicalData]:
        """批量检索，支持进度回调"""
        results: List[ChemicalData] = []
        n = len(identifiers)
        for i, id_ in enumerate(identifiers):
            try:
                data = self.retrieve(id_, identifier_type=identifier_type, use_cache=use_cache)
                results.append(data)
            except Exception:
                results.append(ChemicalData(identifier=id_))
            if progress_callback and n > 0:
                progress_callback(i + 1, n, id_)
        return results

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()


# 单例，供 auto_fill 等模块使用
_default_retriever: Optional[ChemicalDataRetriever] = None


def get_retriever(chemspider_api_key: Optional[str] = None) -> ChemicalDataRetriever:
    global _default_retriever
    if _default_retriever is None:
        _default_retriever = ChemicalDataRetriever(chemspider_api_key=chemspider_api_key)
    return _default_retriever
