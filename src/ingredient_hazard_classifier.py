# -*- coding: utf-8 -*-
"""
成分危险判定模块
基于 GHS/CLP 分类、H 语句、cut-off 值等判定成分是否为危险成分
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set
import re

# 导入本地化学品数据库
try:
    from src.chemical_database import ChemicalDatabase
    _CHEMICAL_DB_AVAILABLE = True
except ImportError:
    ChemicalDatabase = None
    _CHEMICAL_DB_AVAILABLE = False

# 已知危险化学品CAS号列表（fallback，当API失败时使用）
KNOWN_HAZARDOUS_CAS = {
    # 强腐蚀性物质
    "1310-73-2",  # 氢氧化钠 Sodium hydroxide
    "7664-93-9",  # 硫酸 Sulfuric acid
    "7647-01-0",  # 盐酸 Hydrochloric acid
    "7697-37-2",  # 硝酸 Nitric acid
    "7664-38-2",  # 磷酸 Phosphoric acid
    # 有毒物质
    "107-21-1",   # 乙二醇 Ethylene glycol
    "64-17-5",    # 乙醇 Ethanol
    "67-64-1",    # 丙酮 Acetone
    "108-88-3",   # 甲苯 Toluene
    "71-43-2",    # 苯 Benzene
    # 易燃物质
    "109-65-9",   # 1-溴丁烷 1-Bromobutane
    "75-09-2",    # 二氯甲烷 Dichloromethane
    # 更多常见危险化学品...
}


@dataclass
class IngredientHazardStatus:
    """成分危险状态"""
    cas: Optional[str] = None
    name: Optional[str] = None
    name_cn: Optional[str] = None
    is_hazardous: bool = False
    classification: List[str] = None
    h_statements: List[str] = None
    p_statements: List[str] = None
    mass_percent: float = 0.0
    reason: str = ""  # 判定原因
    
    def __post_init__(self):
        if self.classification is None:
            self.classification = []
        if self.h_statements is None:
            self.h_statements = []
        if self.p_statements is None:
            self.p_statements = []


# GHS cut-off 值（浓度阈值，超过此值需披露）
GHS_CUTOFF_LIMITS = {
    "Acute Tox. 1": 0.1,
    "Acute Tox. 2": 0.1,
    "Acute Tox. 3": 1.0,
    "Acute Tox. 4": 1.0,
    "Skin Corr. 1": 1.0,
    "Skin Corr. 1A": 1.0,
    "Skin Corr. 1B": 1.0,
    "Skin Corr. 1C": 1.0,
    "Eye Dam. 1": 1.0,
    "Carc. 1": 0.1,
    "Carc. 1A": 0.1,
    "Carc. 1B": 0.1,
    "Carc. 2": 0.1,
    "Muta. 1": 0.1,
    "Muta. 1A": 0.1,
    "Muta. 1B": 0.1,
    "Muta. 2": 0.1,
    "Repr. 1": 0.1,
    "Repr. 1A": 0.1,
    "Repr. 1B": 0.1,
    "Repr. 2": 0.1,
    "Skin Sens. 1": 0.1,
    "Skin Sens. 1A": 0.1,
    "Skin Sens. 1B": 0.1,
    "STOT RE 1": 1.0,
    "STOT RE 2": 1.0,
    "STOT SE 3": 1.0,
    "Aquatic Acute 1": 0.1,
    "Aquatic Chronic 1": 0.1,
    "Aquatic Chronic 2": 0.1,
    "Aquatic Chronic 3": 1.0,
}

# 法规强制披露物质（即使浓度很低也必须披露）
MANDATORY_DISCLOSURE_CATEGORIES = [
    "Carc. 1", "Carc. 1A", "Carc. 1B",
    "Muta. 1", "Muta. 1A", "Muta. 1B",
    "Repr. 1", "Repr. 1A", "Repr. 1B",
    "Acute Tox. 1", "Acute Tox. 2",
]


def _has_ghs_classification(classification: List[str] | Dict[str, bool]) -> bool:
    """检查是否存在 GHS 分类"""
    if isinstance(classification, dict):
        return any(v for v in classification.values() if v)
    if isinstance(classification, list):
        # 检查列表是否非空，且包含有效分类
        return len([c for c in classification if c and str(c).strip()]) > 0
    return False


def _has_h_statements(h_statements: List[str]) -> bool:
    """检查是否存在 H 语句"""
    if not h_statements:
        return False
    # 检查是否有有效的H代码（格式：H后跟数字，如H302, H314等）
    valid_h = [h for h in h_statements if h and str(h).strip() and (str(h).strip().startswith("H") or str(h).strip().startswith("h"))]
    return len(valid_h) > 0


def _meets_cutoff_limit(classification: List[str] | Dict[str, bool], mass_percent: float) -> bool:
    """检查是否满足 cut-off 限制"""
    if mass_percent <= 0:
        return False
    
    classifications = []
    if isinstance(classification, dict):
        classifications = [k for k, v in classification.items() if v]
    elif isinstance(classification, list):
        classifications = classification
    
    for ghs_class in classifications:
        # 检查是否有对应的 cut-off 值
        cutoff = GHS_CUTOFF_LIMITS.get(ghs_class)
        if cutoff is not None and mass_percent >= cutoff:
            return True
        
        # 检查是否为强制披露类别
        if any(cat in ghs_class for cat in MANDATORY_DISCLOSURE_CATEGORIES):
            return True
    
    return False


def _is_mandatory_disclosure(classification: List[str] | Dict[str, bool]) -> bool:
    """检查是否为法规强制披露物质"""
    classifications = []
    if isinstance(classification, dict):
        classifications = [k for k, v in classification.items() if v]
    elif isinstance(classification, list):
        classifications = classification
    
    for ghs_class in classifications:
        if any(cat in ghs_class for cat in MANDATORY_DISCLOSURE_CATEGORIES):
            return True
    
    return False


def _parse_ld50_from_raw(v: Any) -> Optional[float]:
    """从 raw 中的 LD50/LC50 字符串或数值提取数值，如 '2600 mg/kg' -> 2600"""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    m = re.search(r"[\d.]+", s)
    if m:
        try:
            return float(m.group())
        except ValueError:
            pass
    return None


def _has_physical_hazard_from_raw(raw_data: Optional[Dict[str, Any]], classification: List[str]) -> bool:
    """GHS 物理危害：闪点<60°C 或 氧化剂/自反应物质"""
    if raw_data:
        fp = raw_data.get("flash_point")
        if fp is not None:
            try:
                fp_val = float(fp)
                if fp_val < 60:
                    return True
            except (TypeError, ValueError):
                pass
    for ghs_class in classification:
        c = str(ghs_class).upper()
        if any(k in c for k in ["OXID", "SELF-REACT", "SELFREACT", "有机过氧化物", "氧化"]):
            return True
    return False


def _has_health_hazard_from_raw(raw_data: Optional[Dict[str, Any]], h_statements: List[str]) -> bool:
    """GHS 健康危害：LD50->ATE<2000(H300-H302)、皮肤/眼睛腐蚀(H314/H318)、CMR(H340/H350/H360)"""
    cmr_h = {"H340", "H350", "H360", "H350i", "H360D", "H360F", "H360FD", "H360Df", "H360Fd"}
    skin_eye_h = {"H314", "H318"}
    acute_h = {"H300", "H301", "H302"}
    h_set = {str(h).strip().upper() for h in (h_statements or []) if h}
    if h_set & cmr_h:
        return True
    if h_set & skin_eye_h:
        return True
    if h_set & acute_h:
        return True
    if raw_data:
        for key in ("ld50_oral", "ld50_dermal"):
            v = raw_data.get(key)
            ld50 = _parse_ld50_from_raw(v)
            if ld50 is not None and ld50 <= 2000:
                return True
        v = raw_data.get("lc50_inhalation")
        lc50 = _parse_ld50_from_raw(v)
        if lc50 is not None and lc50 <= 20:  # 吸入 LC50 mg/L 阈值
            return True
    return False


def _has_env_hazard_from_raw(raw_data: Optional[Dict[str, Any]], classification: List[str]) -> bool:
    """GHS 环境危害：LC50/EC50 < 100 mg/L (H400-H413)"""
    for ghs_class in classification:
        c = str(ghs_class).upper()
        if "AQUATIC" in c or "水生" in c:
            return True
    if raw_data:
        for key in ("fish", "daphnia", "algae"):
            arr = raw_data.get(key)
            if isinstance(arr, list):
                for rec in arr:
                    if isinstance(rec, dict):
                        val = rec.get("value") or rec.get("Value")
                        n = _parse_ld50_from_raw(val)
                        if n is not None and n < 100:
                            return True
    return False


def determine_ingredient_hazard_status(
    cas: Optional[str],
    name: Optional[str],
    name_cn: Optional[str],
    mass_percent: float,
    ghs_classification: List[str] | Dict[str, bool] | None = None,
    h_statements: List[str] | None = None,
    p_statements: List[str] | None = None,
    echa_clp_data: Optional[Dict[str, Any]] = None,
    raw_data: Optional[Dict[str, Any]] = None,
    offline_mode: bool = False,
) -> IngredientHazardStatus:
    """
    判定成分是否为危险成分
    
    优先级（严格执行）：
    0. 最优选：本地危险化学品信息表（命中则直接判定为危险并返回，不再依赖 ECHA）
    1. 在 CLP / GHS 中存在分类（健康 / 理化 / 环境）
    2. 存在任何 H 语句（不论类别）
    3. 属于 GHS cut-off 以上的混合物危险贡献成分
    4. 属于法规强制披露物质（CLP / GB）
    
    ECHA 作用与位置：仅作补充/佐证，用于在「尚无 GHS/H/P 数据」时补全；不覆盖已有字段，不做危险/非危的最终裁决。
    
    非危险成分：
    - 无 GHS 分类、无 H 语句、不参与混合物加合法判定
    """
    status = IngredientHazardStatus(
        cas=cas,
        name=name,
        name_cn=name_cn,
        mass_percent=mass_percent,
    )
    
    # 0️⃣ 最优选：检查本地危险化学品信息表
    if _CHEMICAL_DB_AVAILABLE and ChemicalDatabase:
        try:
            db = ChemicalDatabase()
            identifier = cas or name or name_cn
            if identifier:
                chem = db.lookup_chemical(str(identifier).strip())
                if chem:
                    # 在本地数据库中找到，直接判定为危险化学品
                    status.is_hazardous = True
                    status.reason = "在本地危险化学品信息表中"
                    # 如果本地数据库有危险性类别，可以提取GHS分类
                    hazard_cat = chem.get("hazard_category", "")
                    if hazard_cat:
                        status.classification = [hazard_cat] if hazard_cat else []
                    return status
        except Exception:
            # 如果查询失败，继续使用其他数据源
            pass
    
    # 处理分类数据
    if ghs_classification is None:
        ghs_classification = []
    
    # ECHA 作用位置与优先级：仅作补充/佐证，不做危险/非危的最终裁决；本地库命中则已在上方直接判定并返回
    if echa_clp_data:
        # 仅当 GHS/H/P 尚无数据时用 ECHA 补全，不覆盖已有可靠字段
        if not ghs_classification:
            echa_classification = echa_clp_data.get("ghs_classification_list", [])
            if echa_classification:
                ghs_classification = echa_classification
        if not h_statements:
            echa_h = echa_clp_data.get("h_codes", [])
            if echa_h:
                h_statements = echa_h
        if not p_statements:
            echa_p = echa_clp_data.get("p_codes", [])
            if echa_p:
                p_statements = echa_p
    
    # 标准化分类格式
    if isinstance(ghs_classification, dict):
        status.classification = [k for k, v in ghs_classification.items() if v]
    elif isinstance(ghs_classification, list):
        status.classification = [str(c) for c in ghs_classification if c]
    else:
        status.classification = []
    
    # 标准化 H/P 语句
    status.h_statements = [str(h) for h in (h_statements or []) if h and str(h).strip()]
    status.p_statements = [str(p) for p in (p_statements or []) if p and str(p).strip()]
    
    # 判定逻辑
    reasons = []
    
    # Fallback: 如果CAS号在已知危险化学品列表中，且没有明确的反向证据，判定为危险
    if cas and cas.strip() in KNOWN_HAZARDOUS_CAS:
        if not status.classification and not status.h_statements:
            # 只有在完全没有数据时才使用fallback
            status.is_hazardous = True
            reasons.append("CAS号在已知危险化学品列表中")
    
    # 条件1：存在 GHS/CLP 分类
    if _has_ghs_classification(status.classification):
        status.is_hazardous = True
        reasons.append("存在GHS/CLP分类")
    
    # 条件2：存在 H 语句
    if _has_h_statements(status.h_statements):
        status.is_hazardous = True
        reasons.append("存在H语句")
    
    # 条件3：满足 cut-off 限制
    if _meets_cutoff_limit(status.classification, mass_percent):
        status.is_hazardous = True
        reasons.append(f"浓度({mass_percent}%)超过GHS cut-off限制")
    
    # 条件4：法规强制披露
    if _is_mandatory_disclosure(status.classification):
        status.is_hazardous = True
        reasons.append("属于法规强制披露物质")
    
    # 条件5：GHS 物理危害（闪点<60°C 或 氧化剂/自反应物质）
    if _has_physical_hazard_from_raw(raw_data, status.classification):
        status.is_hazardous = True
        reasons.append("GHS物理危害(闪点<60°C或氧化剂等)")
    
    # 条件6：GHS 健康危害（LD50<=2000、皮肤/眼睛腐蚀、CMR）
    if _has_health_hazard_from_raw(raw_data, status.h_statements):
        status.is_hazardous = True
        reasons.append("GHS健康危害(LD50/ATE或皮肤腐蚀/CMR)")
    
    # 条件7：GHS 环境危害（LC50/EC50<100 或 Aquatic 分类）
    if _has_env_hazard_from_raw(raw_data, status.classification):
        status.is_hazardous = True
        reasons.append("GHS环境危害(Aquatic)")
    
    status.reason = "; ".join(reasons) if reasons else ("因离线模式，仅基于本地名录判定，未进行在线毒理库检索" if offline_mode else "无危险分类")
    
    return status


def classify_ingredients_batch(
    ingredients: List[Dict[str, Any]],
    echa_clp_data_map: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, List[IngredientHazardStatus]]:
    """
    批量判定成分危险状态
    
    输入：
        ingredients: 成分列表，每个元素包含 cas, name, name_cn, mass_percent, 
                     ghs_classification, h_statements, p_statements
        echa_clp_data_map: CAS -> ECHA CLP 数据的映射
    
    输出：
        {
            "hazardous": [IngredientHazardStatus, ...],
            "non_hazardous": [IngredientHazardStatus, ...]
        }
    """
    hazardous = []
    non_hazardous = []
    
    echa_map = echa_clp_data_map or {}
    
    def _safe_mass(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
        s = str(v).strip().replace("%", "").strip()
        if not s:
            return 0.0
        try:
            return float(s)
        except (TypeError, ValueError):
            return 0.0

    for ing in ingredients:
        cas = ing.get("cas")
        name = ing.get("name") or ing.get("name_en")
        name_cn = ing.get("name_cn")
        mass_percent = _safe_mass(ing.get("mass_percent"))
        ghs_classification = ing.get("ghs_classification")
        h_statements = ing.get("h_statements", [])
        p_statements = ing.get("p_statements", [])
        
        echa_data = echa_map.get(cas) if cas else None
        
        status = determine_ingredient_hazard_status(
            cas=cas,
            name=name,
            name_cn=name_cn,
            mass_percent=mass_percent,
            ghs_classification=ghs_classification,
            h_statements=h_statements,
            p_statements=p_statements,
            echa_clp_data=echa_data,
        )
        
        if status.is_hazardous:
            hazardous.append(status)
        else:
            non_hazardous.append(status)
    
    return {
        "hazardous": hazardous,
        "non_hazardous": non_hazardous,
    }
