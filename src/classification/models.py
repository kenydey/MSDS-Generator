# -*- coding: utf-8 -*-
"""统一混合物分类的数据模型。

设计原则：
- 分类结果只由本模块的 MixtureAssessment 承载，旧接口只做适配；
- 每个危险结论都保留规则依据、输入贡献和置信度，便于审计；
- 数据不足与“未分类”严格区分：缺失保存在 warnings/unresolved 中。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ComponentProfile:
    """规范化后的一个配方成分。"""

    index: int = 0
    chinese_name: str = ""
    english_name: str = ""
    cas: str = ""
    mass_percent: Optional[float] = None
    physical_state: str = ""
    classifications: List[str] = field(default_factory=list)
    class_entries: List[Dict[str, Any]] = field(default_factory=list)
    h_codes: List[str] = field(default_factory=list)
    # 实测急性毒性：每项结构为
    # {"route": "oral"|"dermal"|"inhalation", "value": float|None,
    #  "unit": "mg/kg"|"mg/L"|"ppmV", "form": "gas"|"vapor"|"dust_mist",
    #  "duration_h": float|None, "source": str, "estimated": bool}
    acute_endpoints: List[Dict[str, Any]] = field(default_factory=list)
    # 生态数据：{"acute": int|None, "chronic": int|None, "m_factor": float|None,
    #            "source": str}
    eco_data: Dict[str, Any] = field(default_factory=dict)
    m_factor: Optional[float] = None
    # 数据来源/缺失说明
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HazardResult:
    """一个危险种类/类别/途径的结果。"""

    hazard_key: str = ""
    hazard_class: str = ""          # 如 "Acute Tox. 4" / "Skin Corr. 1"
    category: str = ""              # 如 "4" / "1B"
    route: str = ""                # oral / dermal / inhalation / ""
    form: str = ""                  # gas / vapor / dust_mist / ""
    h_codes: List[str] = field(default_factory=list)
    signal_word: str = ""           # "危险" / "警告" / ""（无）
    pictograms: List[str] = field(default_factory=list)
    p_codes: List[str] = field(default_factory=list)
    basis: List[str] = field(default_factory=list)
    contributions: List[Dict[str, Any]] = field(default_factory=list)
    confidence: str = "derived"     # observed / derived / estimated / insufficient
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LabelSet:
    """SDS 第 2 部分和 GHS 标签共用的标签要素。"""

    classifications: List[str] = field(default_factory=list)
    classification_texts: List[str] = field(default_factory=list)
    h_codes: List[str] = field(default_factory=list)
    h_statements: str = ""
    p_codes: List[str] = field(default_factory=list)
    p_statements: str = ""
    signal_word: str = ""
    pictograms: List[str] = field(default_factory=list)
    label_elements: str = ""
    text_source: str = ""
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MixtureAssessment:
    """混合物评估的唯一结果对象。"""

    profile_id: str = "CN_GB30000"
    rules_version: str = "2026.1"
    components: List[ComponentProfile] = field(default_factory=list)
    hazards: List[HazardResult] = field(default_factory=list)
    label: LabelSet = field(default_factory=LabelSet)
    # 便于 UI/第 11 部分读取的汇总
    acute_toxicity: Dict[str, Any] = field(default_factory=dict)
    ecotoxicity: Dict[str, Any] = field(default_factory=dict)
    oel_rows: List[Dict[str, str]] = field(default_factory=list)
    transport: Dict[str, Any] = field(default_factory=dict)
    # 传入的混合物实测/试验物性；保留原始输入，便于审核时追溯。
    physical_properties: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    unresolved: List[str] = field(default_factory=list)
    input_valid: bool = True
    concentration_sum: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def hazard_results(self, hazard_key: str) -> List[HazardResult]:
        return [h for h in self.hazards if h.hazard_key == hazard_key]

    @property
    def classification_list(self) -> List[str]:
        return list(self.label.classifications)

    @property
    def signal_word(self) -> str:
        return self.label.signal_word
