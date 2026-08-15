# -*- coding: utf-8 -*-
"""
毒理学相关数据模型：供第 11 部分（毒理学信息）详细输出使用。
包含 ToxRecord（单条毒理数值记录）与 Ingredient（毒理学用扩展成分）。
GHSHazardInput：兼容 CAS/检索层与 hazard_calculator 的输入模型，供双引擎与 Refinery 使用。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple, Union


@dataclass
class ToxRecord:
    """
    毒理单条记录（如 LD50/LC50）。
    - value: 数值字符串，可含比较符或范围，如 ">2000"、"2600"、"> 2,000"
    - unit: 单位，如 "mg/kg"、"mg/L"
    - species: 物种，默认 "大鼠"
    """

    value: str
    unit: str = "mg/kg"
    species: str = "大鼠"

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> Optional["ToxRecord"]:
        """从字典构建 ToxRecord；d 可包含 value、unit、species 键。"""
        if not d or not isinstance(d, dict):
            return None
        value = d.get("value")
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return cls(
            value=str(value).strip(),
            unit=str(d.get("unit") or "mg/kg").strip() or "mg/kg",
            species=str(d.get("species") or "大鼠").strip() or "大鼠",
        )

    def to_line(self, endpoint: str = "LD50") -> str:
        """格式化为单行：LD50/LC50: {value} {unit}，物种：{species}"""
        return f"{endpoint}: {self.value} {self.unit}，物种：{self.species}"


# ---------------------------------------------------------------------------
# 第 12 部分（生态学信息）实测数据结构
# ---------------------------------------------------------------------------


@dataclass
class EcoTestRecord:
    """
    单条生态测试记录（鱼/水蚤/藻类）。
    - endpoint: 端点，如 LC50、EC50、ErC50、NOEC、LOEC
    - value: 数值字符串，如 "3 - 3.25"、"> 100"
    - unit: 单位，默认 "mg/L"
    - duration: 接触时间，如 "96h"、"48 h"
    - species: 物种，如 "蓝鳃太阳鱼"、"水蚤"、"绿藻"
    - method: 测试方法，如 "OECD Test Guideline 202"，可为空
    """

    endpoint: str
    value: str
    unit: str = "mg/L"
    duration: str = ""
    species: str = ""
    method: str = ""

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> Optional["EcoTestRecord"]:
        """从字典构建 EcoTestRecord。"""
        if not d or not isinstance(d, dict):
            return None
        value = d.get("value")
        endpoint = d.get("endpoint") or "LC50"
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return cls(
            endpoint=str(endpoint).strip() or "LC50",
            value=str(value).strip(),
            unit=str(d.get("unit") or "mg/L").strip() or "mg/L",
            duration=str(d.get("duration") or "").strip(),
            species=str(d.get("species") or "").strip(),
            method=str(d.get("method") or "").strip(),
        )

    def to_line(self) -> str:
        """格式化为单行：{endpoint}: {value} {unit}, 接触时间：{duration}, 物种：{species}[, 方法：{method}]"""
        base = f"{self.endpoint}: {self.value} {self.unit}，接触时间：{self.duration}，物种：{self.species}"
        if (self.method or "").strip():
            base += f"，方法：{self.method}"
        return base


@dataclass
class EcoDataDetailed:
    """
    成分级生态详细数据（第 12 部分用）。
    - fish / daphnia / algae: 鱼、水蚤、藻类测试记录列表
    - persistence: 持久性和降解性描述，如 ">70% 快速降解"
    - bioaccum: 生物累积性描述，如 "不易累积"
    - mobility: 土壤迁移性描述
    """

    fish: List[EcoTestRecord] = field(default_factory=list)
    daphnia: List[EcoTestRecord] = field(default_factory=list)
    algae: List[EcoTestRecord] = field(default_factory=list)
    persistence: str = "无资料"
    bioaccum: str = "无资料"
    mobility: str = "无资料"

    @classmethod
    def from_dict(cls, d: Optional[Dict[str, Any]]) -> "EcoDataDetailed":
        """从字典构建 EcoDataDetailed；fish/daphnia/algae 为 list of dict。"""
        if not d or not isinstance(d, dict):
            return cls()
        out = cls()
        for key, attr in [("fish", "fish"), ("daphnia", "daphnia"), ("algae", "algae")]:
            val = d.get(key)
            if isinstance(val, list) and val:
                lst = []
                for item in val:
                    rec = EcoTestRecord.from_dict(item if isinstance(item, dict) else {"value": item})
                    if rec:
                        lst.append(rec)
                setattr(out, attr, lst)
        out.persistence = str(d.get("persistence") or "无资料").strip() or "无资料"
        out.bioaccum = str(d.get("bioaccum") or "无资料").strip() or "无资料"
        out.mobility = str(d.get("mobility") or "无资料").strip() or "无资料"
        return out

    def has_any_data(self) -> bool:
        """是否含有任意实测数据。"""
        return bool(self.fish or self.daphnia or self.algae) or (
            self.persistence != "无资料" or self.bioaccum != "无资料" or self.mobility != "无资料"
        )


# ---------------------------------------------------------------------------
# 混合物物理状态（供第 6/7 部分泄漏与操作推导用，由 retrieval_data 传递）
# ---------------------------------------------------------------------------
@dataclass
class MixturePhysicalContext:
    """
    混合物物理状态与挥发性，用于第 6/7 部分逻辑推导。
    实际数据从 retrieval_data["physical_state"]、retrieval_data["is_volatile"] 读取，此类仅作类型/文档用。
    """
    physical_state: str = "Liquid"  # "Solid" | "Liquid" | "Gas" | "Aerosol"
    is_volatile: bool = False


# ---------------------------------------------------------------------------
# GHS 危害输入（双引擎 / Refinery / hazard_calculator 适配）
# ---------------------------------------------------------------------------

# GHS 分类字符串 → hazard_calculator 子类代码（如 "1", "1A"）
_GHS_CLASS_TO_CATEGORY = {
    "Acute Tox. 1": "1", "Acute Tox. 2": "2", "Acute Tox. 3": "3", "Acute Tox. 4": "4", "Acute Tox. 5": "5",
    "Skin Corr. 1": "1", "Skin Corr. 1A": "1A", "Skin Corr. 1B": "1B", "Skin Corr. 1C": "1C", "Skin Corr. 2": "2", "Skin Corr. 3": "3",
    "Eye Dam. 1": "1", "Eye Irrit. 2": "2", "Eye Dam. 2A": "2A", "Eye Dam. 2B": "2B",
    "Carc. 1": "1", "Carc. 1A": "1A", "Carc. 1B": "1B", "Carc. 2": "2",
    "Muta. 1": "1", "Muta. 1A": "1A", "Muta. 1B": "1B", "Muta. 2": "2",
    "Repr. 1": "1", "Repr. 1A": "1A", "Repr. 1B": "1B", "Repr. 2": "2",
    "Skin Sens. 1": "1", "Skin Sens. 1A": "1A", "Skin Sens. 1B": "1B",
    "STOT SE 1": "1", "STOT SE 2": "2", "STOT SE 3": "3",
    "STOT RE 1": "1", "STOT RE 2": "2",
    "Asp. Tox. 1": "1",
    "Resp. Sens. 1": "1", "Resp. Sens. 1A": "1A", "Resp. Sens. 1B": "1B",
}
_NUMERIC_RE = re.compile(r"[\d.]+")


def _parse_ld50_from_str(s: Optional[str]) -> Optional[float]:
    """从 '2600 mg/kg'、'>2000' 等字符串中提取首个数值；无法解析返回 None。"""
    if s is None or not isinstance(s, str) or not s.strip():
        return None
    m = _NUMERIC_RE.search(s.strip())
    if m:
        try:
            return float(m.group())
        except ValueError:
            pass
    return None


@dataclass
class GHSHazardInput:
    """
    兼容多数据源（CAS/检索层 merged）与 hazard_calculator 的 GHS 危害输入模型。
    字段与 hazard_calculator GHSIngredient 一致，供 Refinery 输出与 CalcEngineAdapter 使用。
    可选 inchi_key、standard_name 供检索层标识用。
    """
    cas: str = ""
    name: str = ""
    inchi_key: str = ""
    standard_name: str = ""
    oral_ld50: Optional[Union[Decimal, float]] = None
    dermal_ld50: Optional[Union[Decimal, float]] = None
    gases_ld50: Optional[Union[Decimal, float]] = None
    vapors_ld50: Optional[Union[Decimal, float]] = None
    dusts_mists_ld50: Optional[Union[Decimal, float]] = None
    acute_hazard_oral: str = ""
    acute_hazard_dermal: str = ""
    acute_hazard_gases: str = ""
    acute_hazard_vapors: str = ""
    acute_hazard_dusts_mists: str = ""
    skin_corrosion_hazard: str = ""
    eye_damage_hazard: str = ""
    germ_cell_mutagenicity_hazard: str = ""
    carcinogenicity_hazard: str = ""
    reproductive_hazard: str = ""
    skin_sensitization_hazard: str = ""
    tost_single_hazard: str = ""
    tost_repeat_hazard: str = ""
    respiratory_hazard: str = ""
    aspiration_hazard: str = ""

    @classmethod
    def from_merged(
        cls,
        cas: str,
        weight: Union[float, Decimal, str, None] = None,
        merged: Optional[Dict[str, Any]] = None,
    ) -> "GHSHazardInput":
        """
        从 merged（data_orchestrator/msds_auto_retrieve 输出）构造 GHSHazardInput。
        只补缺失：从 ld50_oral/ld50_dermal/lc50_inhalation、detailed_*、ghs_classification_list 提取
        并映射到 hazard_calculator 所需字段。weight 可选，供配方比例用。
        """
        merged = merged or {}
        cas = (cas or "").strip()
        name = str(merged.get("standard_name") or merged.get("name") or merged.get("english_name") or "").strip()
        inchi_key = str(merged.get("inchi_key") or "").strip()
        standard_name = str(merged.get("standard_name") or merged.get("name") or "").strip()

        _key_to_detail = {"ld50_oral": "detailed_oral", "ld50_dermal": "detailed_dermal", "lc50_inhalation": "detailed_inhalation"}

        def _ld50(key: str) -> Optional[float]:
            v = merged.get(key)
            if v is not None:
                if isinstance(v, (int, float)):
                    return float(v)
                n = _parse_ld50_from_str(str(v))
                if n is not None:
                    return n
            detail_key = _key_to_detail.get(key)
            if detail_key:
                arr = merged.get(detail_key)
                if isinstance(arr, list) and arr and isinstance(arr[0], dict) and arr[0].get("value"):
                    return _parse_ld50_from_str(str(arr[0].get("value", "")))
            return None

        oral = _ld50("ld50_oral")
        dermal = _ld50("ld50_dermal")
        inh = _ld50("lc50_inhalation")
        gases_ld50 = inh
        vapors_ld50 = inh
        dusts_mists_ld50 = inh

        ghs_list = merged.get("ghs_classification_list") or merged.get("ghs_classification")
        if isinstance(ghs_list, str):
            ghs_list = [ghs_list] if ghs_list.strip() else []
        if not isinstance(ghs_list, list):
            ghs_list = []
        ghs_set = {str(x).strip() for x in ghs_list if x}

        def _cat(prefix: str) -> str:
            for g in ghs_set:
                if g.startswith(prefix):
                    return _GHS_CLASS_TO_CATEGORY.get(g, g.replace(prefix, "").strip() or "")
            return ""

        # 急性毒性：按暴露途径分别提取，避免把「经口」分类错误复制到经皮/吸入。
        def _acute_cat(route_markers: Tuple[str, ...]) -> str:
            for g in ghs_set:
                if not g.startswith("Acute Tox."):
                    continue
                lower = g.lower()
                if any(m in lower for m in route_markers):
                    return _GHS_CLASS_TO_CATEGORY.get(g, g.replace("Acute Tox.", "").strip() or "")
            return ""

        acute_oral = _acute_cat(("oral", "经口", "吞咽"))
        acute_dermal = _acute_cat(("dermal", "经皮", "皮肤"))
        acute_inh = _acute_cat(("inhalation", "吸入", "inhal"))
        # 无途径标记的 "Acute Tox." 视为经口（多数来源默认）。
        if not acute_oral and not acute_dermal and not acute_inh:
            acute_oral = _cat("Acute Tox.")
        acute_gases = acute_inh
        acute_vapors = acute_inh
        acute_dusts = acute_inh
        skin_corr = _cat("Skin Corr.")
        eye_dam = _cat("Eye Dam.") or _cat("Eye Irrit.")
        carc = _cat("Carc.")
        muta = _cat("Muta.")
        repr_ = _cat("Repr.")
        skin_sens = _cat("Skin Sens.")
        stot_se = _cat("STOT SE")
        stot_re = _cat("STOT RE")
        asp = _cat("Asp. Tox.")
        resp = _cat("Resp. Sens.")

        return cls(
            cas=cas,
            name=name or cas,
            inchi_key=inchi_key,
            standard_name=standard_name or name,
            oral_ld50=Decimal(str(oral)) if oral is not None else None,
            dermal_ld50=Decimal(str(dermal)) if dermal is not None else None,
            gases_ld50=Decimal(str(gases_ld50)) if gases_ld50 is not None else None,
            vapors_ld50=Decimal(str(vapors_ld50)) if vapors_ld50 is not None else None,
            dusts_mists_ld50=Decimal(str(dusts_mists_ld50)) if dusts_mists_ld50 is not None else None,
            acute_hazard_oral=acute_oral,
            acute_hazard_dermal=acute_dermal,
            acute_hazard_gases=acute_gases,
            acute_hazard_vapors=acute_vapors,
            acute_hazard_dusts_mists=acute_dusts,
            skin_corrosion_hazard=skin_corr,
            eye_damage_hazard=eye_dam,
            germ_cell_mutagenicity_hazard=muta,
            carcinogenicity_hazard=carc,
            reproductive_hazard=repr_,
            skin_sensitization_hazard=skin_sens,
            tost_single_hazard=stot_se,
            tost_repeat_hazard=stot_re,
            respiratory_hazard=resp,
            aspiration_hazard=asp,
        )

    def to_ghs_classification_list(self) -> List[str]:
        """从各 hazard 字段生成本项目 GHS 分类字符串列表（与 ghs_regulation_engine 命名一致）。"""
        from src.ghs_calc_adapter import HAZARD_DICT_TO_GHS_CLASS
        out: List[str] = []
        seen: set = set()
        for (key, val), ghs_class in HAZARD_DICT_TO_GHS_CLASS.items():
            v = getattr(self, key, None)
            if v is None:
                continue
            v = (str(v).strip() if v else "").strip()
            if not v or v.upper() == "NO":
                continue
            if v == val and ghs_class not in seen:
                seen.add(ghs_class)
                out.append(ghs_class)
        return out

    def to_ghs_ingredient(self) -> Any:
        """返回 hazard_calculator 可用的 GHSIngredient 实例（延迟导入避免循环依赖）。"""
        from hazard_calculator.models import GHSIngredient
        return GHSIngredient(
            cas=self.cas,
            name=self.name,
            oral_ld50=self.oral_ld50,
            dermal_ld50=self.dermal_ld50,
            gases_ld50=self.gases_ld50,
            vapors_ld50=self.vapors_ld50,
            dusts_mists_ld50=self.dusts_mists_ld50,
            acute_hazard_oral=self.acute_hazard_oral,
            acute_hazard_dermal=self.acute_hazard_dermal,
            acute_hazard_gases=self.acute_hazard_gases,
            acute_hazard_vapors=self.acute_hazard_vapors,
            acute_hazard_dusts_mists=self.acute_hazard_dusts_mists,
            skin_corrosion_hazard=self.skin_corrosion_hazard,
            eye_damage_hazard=self.eye_damage_hazard,
            germ_cell_mutagenicity_hazard=self.germ_cell_mutagenicity_hazard,
            carcinogenicity_hazard=self.carcinogenicity_hazard,
            reproductive_hazard=self.reproductive_hazard,
            skin_sensitization_hazard=self.skin_sensitization_hazard,
            tost_single_hazard=self.tost_single_hazard,
            tost_repeat_hazard=self.tost_repeat_hazard,
            respiratory_hazard=self.respiratory_hazard,
            aspiration_hazard=self.aspiration_hazard,
        )


@dataclass
class Ingredient:
    """
    毒理学用扩展成分：在成分表 dict（chinese_name, english_name, cas_number, concentration）
    基础上扩展毒理元数据，用于第 11 部分按成分详细输出。
    含化学式 formula，供第 5 部分（消防措施）推导燃烧产物用。
    """

    chinese_name: str = ""
    english_name: str = ""
    cas_number: str = ""
    concentration: str = ""

    # 化学式，如 "H3PO4"、"C2H6O"，用于第 5 部分推导燃烧产物
    formula: str = ""

    # 按途径的详细毒理记录（支持多条，如不同物种）
    detailed_oral: List[ToxRecord] = field(default_factory=list)
    detailed_dermal: List[ToxRecord] = field(default_factory=list)
    detailed_inhalation: List[ToxRecord] = field(default_factory=list)

    # 致突变/致癌描述（支持 Mock 或手动输入的长文本）
    mutagenicity_desc: str = "无资料"
    carcinogenicity_desc: str = "无资料"

    # 第 12 部分生态学详细数据（鱼/水蚤/藻类实测、持久性、生物累积性、土壤迁移性）
    eco_detail: Optional[EcoDataDetailed] = None

    # 是否具有环境危害（基于 H400/H410/H411），供第 6/13 部分推导用
    is_environmentally_hazardous: bool = False

    def display_name(self) -> str:
        """成分显示名：优先中文名，否则英文名，否则 CAS 号。"""
        if (self.chinese_name or "").strip():
            return self.chinese_name.strip()
        if (self.english_name or "").strip():
            return self.english_name.strip()
        return (self.cas_number or "").strip() or "—"

    def has_element(self, element_symbol: str) -> bool:
        """
        判断化学式中是否含有指定元素（按化学式元素符号解析，避免 N 误匹配 Na 等）。
        element_symbol 如 "N"、"P"、"Cl"（大小写不敏感）。
        """
        import re
        sym = (element_symbol or "").strip()
        f = (self.formula or "").strip()
        if not sym or not f:
            return False
        symbols = set(re.findall(r"[A-Z][a-z]?", f))
        norm = sym[0].upper() + (sym[1:].lower() if len(sym) > 1 else "")
        return norm in symbols

    @classmethod
    def from_ingredient_dict(
        cls,
        ing_dict: Dict[str, Any],
        raw: Optional[Dict[str, Any]] = None,
    ) -> "Ingredient":
        """
        从现有成分 dict 与检索 raw 构建 Ingredient。
        - 若 ing_dict 或 raw 中已有 detailed_oral / detailed_dermal / detailed_inhalation（list of dict），
          则转为 List[ToxRecord]；
        - 否则用 raw 的 ld50_oral、ld50_dermal、lc50_inhalation（字符串）构造单条 ToxRecord（单位/物种默认），
          实现向后兼容；
        - mutagenicity_desc / carcinogenicity_desc 优先从 ing_dict 或 raw 的同名键读取，若无则 "无资料"。
        """
        ing = ing_dict or {}
        r = raw or {}

        def _get(key: str, default: Any = None) -> Any:
            return ing.get(key, r.get(key, default))

        def _parse_detail_list(key: str) -> List[ToxRecord]:
            """从 ing_dict 或 raw 中读取 detailed_* 列表并转为 List[ToxRecord]。"""
            for src in (ing, r):
                val = src.get(key)
                if isinstance(val, list) and val:
                    out = []
                    for item in val:
                        rec = ToxRecord.from_dict(item if isinstance(item, dict) else {"value": item})
                        if rec:
                            out.append(rec)
                    if out:
                        return out
            return []

        def _fallback_single(raw_key: str, unit: str, endpoint: str = "LD50") -> List[ToxRecord]:
            """用 raw 的 ld50_oral 等单值构造一条 ToxRecord。"""
            val = r.get(raw_key)
            if val is None or (isinstance(val, str) and not val.strip()):
                return []
            return [ToxRecord(value=str(val).strip(), unit=unit, species="大鼠")]

        detailed_oral = _parse_detail_list("detailed_oral")
        if not detailed_oral:
            detailed_oral = _fallback_single("ld50_oral", "mg/kg")

        detailed_dermal = _parse_detail_list("detailed_dermal")
        if not detailed_dermal:
            detailed_dermal = _fallback_single("ld50_dermal", "mg/kg")

        detailed_inhalation = _parse_detail_list("detailed_inhalation")
        if not detailed_inhalation:
            detailed_inhalation = _fallback_single("lc50_inhalation", "mg/L")

        mut_desc = _get("mutagenicity_desc")
        if mut_desc is None or (isinstance(mut_desc, str) and not mut_desc.strip()):
            mut_desc = "无资料"
        else:
            mut_desc = str(mut_desc).strip()

        carc_desc = _get("carcinogenicity_desc")
        if carc_desc is None or (isinstance(carc_desc, str) and not carc_desc.strip()):
            carc_desc = "无资料"
        else:
            carc_desc = str(carc_desc).strip()

        eco_detail = None
        for src in (ing, r):
            ed = src.get("eco_detail")
            if isinstance(ed, dict) and ed:
                eco_detail = EcoDataDetailed.from_dict(ed)
                break
            if isinstance(ed, EcoDataDetailed):
                eco_detail = ed
                break

        formula_val = _get("molecular_formula") or _get("formula") or _get("分子式")
        formula_str = str(formula_val).strip() if formula_val else ""

        # 环境危害：从 ing_dict 或 raw 的 h_codes 判断是否含 H400/H410/H411
        is_env = False
        for src in (ing, r):
            h_list = src.get("h_codes")
            if isinstance(h_list, list) and h_list:
                h_set = {str(x).strip().upper() for x in h_list if x}
                if h_set & {"H400", "H410", "H411"}:
                    is_env = True
                    break

        return cls(
            chinese_name=str(ing.get("chinese_name") or "").strip(),
            english_name=str(ing.get("english_name") or ing.get("name") or "").strip(),
            cas_number=str(ing.get("cas_number") or "").strip(),
            concentration=str(ing.get("concentration") or "").strip(),
            formula=formula_str,
            detailed_oral=detailed_oral,
            detailed_dermal=detailed_dermal,
            detailed_inhalation=detailed_inhalation,
            mutagenicity_desc=mut_desc,
            carcinogenicity_desc=carc_desc,
            eco_detail=eco_detail,
            is_environmentally_hazardous=is_env,
        )
