# -*- coding: utf-8 -*-
"""化学数据检索：从 chemicals 和 PubChem 获取物化性质"""

from __future__ import annotations

from typing import Any, Dict

CHEMICALS_AVAILABLE = False
CAS_from_any = None
Tb = None
Tm = None
Tflash = None

try:
    from chemicals.identifiers import CAS_from_any
    from chemicals.thermal import Tb, Tm, Tflash
    CHEMICALS_AVAILABLE = True
except ImportError:
    try:
        from chemicals import CAS_from_any, Tb, Tm, Tflash
        CHEMICALS_AVAILABLE = True
    except ImportError:
        try:
            # 尝试其他可能的导入方式
            import chemicals
            if hasattr(chemicals, 'CAS_from_any'):
                CAS_from_any = chemicals.CAS_from_any
            if hasattr(chemicals, 'Tb'):
                Tb = chemicals.Tb
            if hasattr(chemicals, 'Tm'):
                Tm = chemicals.Tm
            if hasattr(chemicals, 'Tflash'):
                Tflash = chemicals.Tflash
            if CAS_from_any and Tb and Tm and Tflash:
                CHEMICALS_AVAILABLE = True
        except Exception:
            CHEMICALS_AVAILABLE = False

# PubChem 数据由 orchestrate_data_retrieval / pubchem_mcp_client 提供，不再依赖 pubchempy


def kelvin_to_celsius(k: float | None) -> float | None:
    """开尔文转摄氏度"""
    if k is None:
        return None
    return k - 273.15


def fetch_chemical_data(cas_number: str) -> Dict[str, Any]:
    """
    化学数据检索：仅用 chemicals 库（黄金四角：PubChem 由 orchestrate_data_retrieval 提供）。
    返回：沸点、熔点、闪点、密度、分子量等。
    """
    result: Dict[str, Any] = {
        "cas_number": cas_number,
        "boiling_point": None,  # 沸点 (℃)
        "melting_point": None,  # 熔点 (℃)
        "flash_point": None,    # 闪点 (℃)
        "density": None,         # 密度 (g/cm³)
        "molecular_weight": None,  # 分子量
        "ghs_classification": [],   # GHS 分类列表
        "source": "none",
    }

    if not cas_number or not cas_number.strip():
        return result

    cas = cas_number.strip()

    # 优先使用 chemicals 库
    if CHEMICALS_AVAILABLE and CAS_from_any and Tb and Tm and Tflash:
        try:
            # 获取 CAS 字符串（CAS_from_any 可能返回 CAS 字符串或对象）
            cas_obj = CAS_from_any(cas)
            if cas_obj:
                cas_str = str(cas_obj) if cas_obj else cas
                
                # 沸点 (K -> ℃)
                try:
                    tb_k = Tb(cas_str)
                    if tb_k is not None and isinstance(tb_k, (int, float)) and tb_k > 0:
                        result["boiling_point"] = round(kelvin_to_celsius(float(tb_k)), 2)
                except (TypeError, ValueError, AttributeError, Exception):
                    pass

                # 熔点 (K -> ℃)
                try:
                    tm_k = Tm(cas_str)
                    if tm_k is not None and isinstance(tm_k, (int, float)):
                        result["melting_point"] = round(kelvin_to_celsius(float(tm_k)), 2)
                except (TypeError, ValueError, AttributeError, Exception):
                    pass

                # 闪点 (K -> ℃)
                try:
                    tflash_k = Tflash(cas_str)
                    if tflash_k is not None and isinstance(tflash_k, (int, float)) and tflash_k > 0:
                        result["flash_point"] = round(kelvin_to_celsius(float(tflash_k)), 2)
                except (TypeError, ValueError, AttributeError, Exception):
                    pass

                if any([result["boiling_point"], result["melting_point"], result["flash_point"]]):
                    result["source"] = "chemicals"
        except (TypeError, ValueError, AttributeError, Exception):
            # chemicals 库可能不支持该 CAS 号或格式不正确
            pass

    return result
