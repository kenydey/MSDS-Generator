# -*- coding: utf-8 -*-
"""
GHS 分类名称 → 象形图代码映射与优先权逻辑（UN GHS / GB 30000.1）
用于第二部分「GHS危险性类别」「GHS象形图」的生成与展示。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# GHS 分类名称 → 象形图代码 (GHS01–GHS09)
# 与 ghs_regulation_engine.HAZARD_SEVERITY 及 _classify_mixture 使用的字符串一致
# ---------------------------------------------------------------------------
GHS_PICTOGRAM_MAP: Dict[str, str] = {
    # 物理危害
    "Explosives": "GHS01",
    "Flam. Liq. 1": "GHS02",
    "Flam. Liq. 2": "GHS02",
    "Flam. Liq. 3": "GHS02",
    # Flam. Liq. 4 在 GHS 中不使用象形图（不再错误映射到 GHS02）。
    "Flam. Gas 1": "GHS02",
    "Flam. Gas 2": "GHS02",
    "Flam. Sol. 1": "GHS02",
    "Flam. Sol. 2": "GHS02",
    "Self-react. A": "GHS02",
    "Self-react. B": "GHS02",
    "Self-react. C": "GHS02",
    "Self-react. D": "GHS02",
    "Self-react. E": "GHS02",
    "Self-react. F": "GHS02",
    "Org. Perox. A": "GHS02",
    "Org. Perox. B": "GHS02",
    "Org. Perox. C": "GHS02",
    "Org. Perox. D": "GHS02",
    "Org. Perox. E": "GHS02",
    "Org. Perox. F": "GHS02",
    "Pyro. Liq. 1": "GHS02",
    "Pyro. Sol. 1": "GHS02",
    "Oxid. Liq. 1": "GHS03",
    "Oxid. Liq. 2": "GHS03",
    "Oxid. Liq. 3": "GHS03",
    "Oxid. Sol. 1": "GHS03",
    "Oxid. Sol. 2": "GHS03",
    "Oxid. Sol. 3": "GHS03",
    "Oxid. Gas 1": "GHS03",
    "Oxid. Gas 2": "GHS03",
    "Gas under pressure": "GHS04",
    "Comp. Gas A": "GHS04",
    "Comp. Gas A (Pyro.)": "GHS04",
    "Comp. Gas A (Chem. Unstable)": "GHS04",
    "Comp. Gas A (Refrigerated)": "GHS04",
    "Corr. to metals 1": "GHS05",
    # 健康危害：腐蚀 GHS05
    "Skin Corr. 1": "GHS05",
    "Skin Corr. 1A": "GHS05",
    "Skin Corr. 1B": "GHS05",
    "Skin Corr. 1C": "GHS05",
    "Eye Dam. 1": "GHS05",
    # 急性毒性 GHS06
    "Acute Tox. 1": "GHS06",
    "Acute Tox. 2": "GHS06",
    "Acute Tox. 3": "GHS06",
    "Acute Tox. 4": "GHS07",
    "Asp. Tox. 1": "GHS08",
    # 刺激/轻症 GHS07
    "Skin Irrit. 2": "GHS07",
    "Eye Irrit. 2": "GHS07",
    "Skin Sens. 1": "GHS07",
    "Skin Sens. 1A": "GHS07",
    "Skin Sens. 1B": "GHS07",
    "STOT SE 3": "GHS07",
    # 健康危害 GHS08（致癌、致突变、生殖、STOT-RE、呼吸致敏等）
    "Carc. 1": "GHS08",
    "Carc. 1A": "GHS08",
    "Carc. 1B": "GHS08",
    "Carc. 2": "GHS08",
    "Muta. 1": "GHS08",
    "Muta. 1A": "GHS08",
    "Muta. 1B": "GHS08",
    "Muta. 2": "GHS08",
    "Repr. 1": "GHS08",
    "Repr. 1A": "GHS08",
    "Repr. 1B": "GHS08",
    "Repr. 2": "GHS08",
    "STOT SE 1": "GHS08",
    "STOT SE 2": "GHS08",
    "STOT RE 1": "GHS08",
    "STOT RE 2": "GHS08",
    "Resp. Sens. 1": "GHS08",
    "Resp. Sens. 1A": "GHS08",
    "Resp. Sens. 1B": "GHS08",
    # 环境 GHS09
    "Aquatic Acute 1": "GHS09",
    "Aquatic Acute 2": "GHS09",
    "Aquatic Acute 3": "GHS09",
    "Aquatic Chronic 1": "GHS09",
    "Aquatic Chronic 2": "GHS09",
    "Aquatic Chronic 3": "GHS09",
    "Hazardous to ozone layer": "GHS09",
}

# 用于优先权判断：哪些分类属于「由 GHS07 覆盖的刺激/轻症」，在出现 GHS06/GHS05 时可被压下
_CLASSIFICATIONS_FOR_GHS07: set = {
    "Skin Irrit. 2", "Eye Irrit. 2", "Acute Tox. 5",
    "Skin Sens. 1", "Skin Sens. 1A", "Skin Sens. 1B",
    "STOT SE 3", "STOT SE 2", "STOT SE 1",
}

# 皮肤/眼腐蚀：若存在则可不显示对应刺激的 GHS07
_CLASSIFICATIONS_FOR_GHS05_CORR: set = {
    "Skin Corr. 1", "Skin Corr. 1A", "Skin Corr. 1B", "Skin Corr. 1C",
    "Eye Dam. 1",
}

# 急性毒性（骷髅）：若存在则可不显示同途径/轻症对应的 GHS07
_CLASSIFICATIONS_FOR_GHS06: set = {
    "Acute Tox. 1", "Acute Tox. 2", "Acute Tox. 3", "Acute Tox. 4",
    "Asp. Tox. 1",
}

# 中文 GHS 分类关键词 → 象形图代码 fallback 映射（用于数据源返回中文时）
# 注意：长关键词优先，故按长度降序排列的 tuple list
_ZH_KEYWORD_TO_PICTOGRAM: List[tuple] = [
    ("爆炸物", "GHS01"), ("爆炸", "GHS01"),
    ("易燃", "GHS02"), ("氧化", "GHS03"), ("加压气体", "GHS04"), ("压力", "GHS04"),
    ("皮肤腐蚀", "GHS05"), ("眼损伤", "GHS05"), ("金属腐蚀", "GHS05"), ("腐蚀", "GHS05"),
    ("吸入危害", "GHS08"), ("急性毒性", "GHS06"),
    ("皮肤刺激", "GHS07"), ("眼刺激", "GHS07"), ("皮肤致敏", "GHS07"), ("刺激", "GHS07"), ("致敏", "GHS07"),
    ("呼吸致敏", "GHS08"), ("致癌", "GHS08"), ("致突变", "GHS08"), ("生殖毒性", "GHS08"), ("靶器官", "GHS08"),
    ("水生", "GHS09"), ("臭氧", "GHS09"),
]


def _class_to_pictogram(name: str) -> Optional[str]:
    """根据分类名称返回象形图代码，支持英文精确匹配和中文关键词 fallback。"""
    name = (name or "").strip()
    if not name:
        return None
    pic = GHS_PICTOGRAM_MAP.get(name)
    if pic:
        return pic
    # Fallback: 中文关键词匹配（急性毒性类别5、皮肤刺激等归 GHS07）
    if "急性毒性" in name and ("类别 5" in name or "类别5" in name):
        return "GHS07"
    if "急性毒性" in name and ("类别 4" in name or "类别4" in name):
        return "GHS07"
    if ("靶器官" in name or "一次接触" in name) and ("类别 3" in name or "类别3" in name):
        return "GHS07"
    if "皮肤刺激" in name or "眼刺激" in name or "皮肤致敏" in name:
        return "GHS07"
    for kw, code in _ZH_KEYWORD_TO_PICTOGRAM:
        if kw in name:
            return code
    return None


def resolve_pictograms(classifications: List[str]) -> List[str]:
    """
    根据分类名称列表得到象形图代码列表，并应用 GB 30000.1-2024 5.1.4.2
    条的危险符号先后顺序。

    优先使用统一分类解析器识别类别、途径和类别；无法识别的文本保留
    旧的关键词 fallback，且不参与有来源的优先权判断。
    """
    if not classifications:
        return []
    try:
        from src.classification.rules import (
            hazard_label_meta,
            parse_classification_entry,
            pictogram_precedence,
        )
        findings = []
        for c in classifications:
            parsed = parse_classification_entry(c)
            for entry in parsed:
                _, pics = hazard_label_meta(entry)
                entry["pictograms"] = pics
                findings.append(entry)
        if findings:
            return pictogram_precedence(findings)
    except Exception:
        pass

    # 兼容旧调用：未知类别仍用旧的精确/关键词映射，但不掩盖已识别类别。
    seen: List[str] = []
    for c in classifications:
        name = (c or "").strip()
        if not name:
            continue
        pic = _class_to_pictogram(name)
        if pic and pic not in seen:
            seen.append(pic)
    return seen


def get_section2_ghs_data(
    classifications: List[str],
    pictogram_folder: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    根据分类名称列表生成第二部分所需的 GHS 数据。
    返回:
        ghs_classification_text: 换行分隔的分类名称，用于「GHS危险性类别」
        pictogram_codes: resolve_pictograms 的结果
        pictogram_paths: 在 pictogram_folder 下按代码生成的文件路径列表
    """
    classifications = [str(c).strip() for c in (classifications or []) if c and str(c).strip()]
    codes = resolve_pictograms(classifications)
    try:
        from src.ghs_classification_zh import format_ghs_classifications_zh
        text = format_ghs_classifications_zh(classifications)
    except ImportError:
        text = "\n".join(classifications) if classifications else ""
    if pictogram_folder is None:
        pictogram_folder = Path(__file__).resolve().parent.parent / "pictograms"
    pictogram_folder = Path(pictogram_folder)
    paths = []
    try:
        # 对 MSDS / 自动检索统一使用 PNG，避免 SVG 导出错误
        from src.ghs_pictogram_paths import get_pictogram_png_path
        for code in codes:
            p = get_pictogram_png_path(pictogram_folder, code)
            if p is not None:
                paths.append(str(p))
    except ImportError:
        for code in codes:
            p = pictogram_folder / f"{code}.png"
            if p.exists():
                paths.append(str(p))
    return {
        "ghs_classification_text": text,
        "pictogram_codes": codes,
        "pictogram_paths": paths,
    }
