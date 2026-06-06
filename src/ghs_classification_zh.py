# -*- coding: utf-8 -*-
"""CLP/GHS 英文危害类别 → 中文展示名（GB 30000 / 项目 MSDS 习惯）。"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_H_CODE_LINE_RE = re.compile(r"^\s*H\d{3}", re.I)
_PCT_SUFFIX_RE = re.compile(r"\s*\(\s*\d+(?:\.\d+)?\s*%\s*\)\s*$")

# 与 ghs_pictogram_mapper.GHS_PICTOGRAM_MAP、ghs_regulation_engine.HAZARD_SEVERITY 对齐
CLP_EN_TO_ZH: Dict[str, str] = {
  # 物理危害
  "Explosives": "爆炸物",
  "Flam. Liq. 1": "易燃液体 - 类别 1",
  "Flam. Liq. 2": "易燃液体 - 类别 2",
  "Flam. Liq. 3": "易燃液体 - 类别 3",
  "Flam. Liq. 4": "易燃液体 - 类别 4",
  "Flam. Gas 1": "易燃气体 - 类别 1",
  "Flam. Gas 2": "易燃气体 - 类别 2",
  "Flam. Sol. 1": "易燃固体 - 类别 1",
  "Flam. Sol. 2": "易燃固体 - 类别 2",
  "Self-react. A": "自反应物质 - 类型 A",
  "Self-react. B": "自反应物质 - 类型 B",
  "Self-react. C": "自反应物质 - 类型 C",
  "Self-react. D": "自反应物质 - 类型 D",
  "Self-react. E": "自反应物质 - 类型 E",
  "Self-react. F": "自反应物质 - 类型 F",
  "Org. Perox. A": "有机过氧化物 - 类型 A",
  "Org. Perox. B": "有机过氧化物 - 类型 B",
  "Org. Perox. C": "有机过氧化物 - 类型 C",
  "Org. Perox. D": "有机过氧化物 - 类型 D",
  "Org. Perox. E": "有机过氧化物 - 类型 E",
  "Org. Perox. F": "有机过氧化物 - 类型 F",
  "Pyro. Liq. 1": "自燃液体 - 类别 1",
  "Pyro. Sol. 1": "自燃固体 - 类别 1",
  "Oxid. Liq. 1": "氧化性液体 - 类别 1",
  "Oxid. Liq. 2": "氧化性液体 - 类别 2",
  "Oxid. Liq. 3": "氧化性液体 - 类别 3",
  "Oxid. Sol. 1": "氧化性固体 - 类别 1",
  "Oxid. Sol. 2": "氧化性固体 - 类别 2",
  "Oxid. Sol. 3": "氧化性固体 - 类别 3",
  "Oxid. Gas 1": "氧化性气体 - 类别 1",
  "Oxid. Gas 2": "氧化性气体 - 类别 2",
  "Gas under pressure": "加压气体",
  "Comp. Gas A": "压缩气体 - A 类",
  "Comp. Gas A (Pyro.)": "压缩气体 - A 类（自燃性）",
  "Comp. Gas A (Chem. Unstable)": "压缩气体 - A 类（化学不稳定）",
  "Comp. Gas A (Refrigerated)": "压缩气体 - A 类（冷冻液化）",
  "Corr. to metals 1": "金属腐蚀物 - 类别 1",
  # 健康危害
  "Skin Corr. 1": "皮肤腐蚀/刺激 - 类别 1",
  "Skin Corr. 1A": "皮肤腐蚀/刺激 - 类别 1A",
  "Skin Corr. 1B": "皮肤腐蚀/刺激 - 类别 1B",
  "Skin Corr. 1C": "皮肤腐蚀/刺激 - 类别 1C",
  "Skin Corr. 2": "皮肤腐蚀/刺激 - 类别 2",
  "Skin Corr. 3": "皮肤腐蚀/刺激 - 类别 3",
  "Eye Dam. 1": "严重眼损伤/眼刺激 - 类别 1",
  "Eye Dam. 2A": "严重眼损伤/眼刺激 - 类别 2A",
  "Eye Dam. 2B": "严重眼损伤/眼刺激 - 类别 2B",
  "Eye Irrit. 2": "严重眼损伤/眼刺激 - 类别 2",
  "Skin Irrit. 2": "皮肤腐蚀/刺激 - 类别 2",
  "Acute Tox. 1": "急性毒性 - 类别 1",
  "Acute Tox. 2": "急性毒性 - 类别 2",
  "Acute Tox. 3": "急性毒性 - 类别 3",
  "Acute Tox. 4": "急性毒性 - 类别 4",
  "Acute Tox. 5": "急性毒性 - 类别 5",
  "Asp. Tox. 1": "吸入危害 - 类别 1",
  "Skin Sens. 1": "皮肤过敏 - 类别 1",
  "Skin Sens. 1A": "皮肤过敏 - 类别 1A",
  "Skin Sens. 1B": "皮肤过敏 - 类别 1B",
  "STOT SE 1": "特异性靶器官毒性（一次接触）- 类别 1",
  "STOT SE 2": "特异性靶器官毒性（一次接触）- 类别 2",
  "STOT SE 3": "特异性靶器官毒性（一次接触）- 类别 3",
  "STOT RE 1": "特异性靶器官毒性（反复接触）- 类别 1",
  "STOT RE 2": "特异性靶器官毒性（反复接触）- 类别 2",
  "Carc. 1": "致癌性 - 类别 1",
  "Carc. 1A": "致癌性 - 类别 1A",
  "Carc. 1B": "致癌性 - 类别 1B",
  "Carc. 2": "致癌性 - 类别 2",
  "Muta. 1": "致突变性 - 类别 1",
  "Muta. 1A": "致突变性 - 类别 1A",
  "Muta. 1B": "致突变性 - 类别 1B",
  "Muta. 2": "致突变性 - 类别 2",
  "Repr. 1": "生殖毒性 - 类别 1",
  "Repr. 1A": "生殖毒性 - 类别 1A",
  "Repr. 1B": "生殖毒性 - 类别 1B",
  "Repr. 2": "生殖毒性 - 类别 2",
  "Repr. 3": "生殖毒性 - 类别 3",
  "Resp. Sens. 1": "呼吸过敏 - 类别 1",
  "Resp. Sens. 1A": "呼吸过敏 - 类别 1A",
  "Resp. Sens. 1B": "呼吸过敏 - 类别 1B",
  # 环境危害
  "Aquatic Acute 1": "危害水生环境（急性）- 类别 1",
  "Aquatic Acute 2": "危害水生环境（急性）- 类别 2",
  "Aquatic Acute 3": "危害水生环境（急性）- 类别 3",
  "Aquatic Chronic 1": "危害水生环境（慢性）- 类别 1",
  "Aquatic Chronic 2": "危害水生环境（慢性）- 类别 2",
  "Aquatic Chronic 3": "危害水生环境（慢性）- 类别 3",
  "Hazardous to ozone layer": "危害臭氧层",
}

# 归一化查找表（大写键）
_CLP_LOOKUP: Dict[str, str] = {k.upper(): v for k, v in CLP_EN_TO_ZH.items()}

# PubChem / 长句正则 → (中文模板, 捕获组用于类别)
_REGEX_RULES: List[tuple] = [
  (re.compile(r"acute\s+tox(?:icity)?\.?\s*(\d+[A-Za-z]*)", re.I), "急性毒性 - 类别 {0}"),
  (re.compile(r"skin\s+corr(?:osion)?\.?\s*(\d+[A-Za-z]*)", re.I), "皮肤腐蚀/刺激 - 类别 {0}"),
  (re.compile(r"skin\s+irrit?\.?\s*(\d+)", re.I), "皮肤腐蚀/刺激 - 类别 {0}"),
  (re.compile(r"eye\s+dam(?:age)?\.?\s*(\d+[A-Za-z]*)", re.I), "严重眼损伤/眼刺激 - 类别 {0}"),
  (re.compile(r"eye\s+irrit?\.?\s*(\d+)", re.I), "严重眼损伤/眼刺激 - 类别 {0}"),
  (re.compile(r"oxid(?:is|iz)(?:ing|e)\s+(?:solid|liquid|gas)\s*(?:category|cat\.?)?\s*(\d+)", re.I), "氧化性{1} - 类别 {0}"),
  (re.compile(r"oxid\.?\s*(?:liq|sol|gas)\.?\s*(\d+)", re.I), "氧化性{1} - 类别 {0}"),
  (re.compile(r"flammable\s+(?:liquid|gas|solid)\s*(?:category|cat\.?)?\s*(\d+)", re.I), "易燃{1} - 类别 {0}"),
  (re.compile(r"flam\.?\s*(?:liq|gas|sol)\.?\s*(\d+)", re.I), "易燃{1} - 类别 {0}"),
  (re.compile(r"carcinogenicity\s*(?:category|cat\.?)?\s*(\d+[A-Za-z]*)", re.I), "致癌性 - 类别 {0}"),
  (re.compile(r"carc\.?\s*(\d+[A-Za-z]*)", re.I), "致癌性 - 类别 {0}"),
  (re.compile(r"mutagenicity\s*(?:category|cat\.?)?\s*(\d+[A-Za-z]*)", re.I), "致突变性 - 类别 {0}"),
  (re.compile(r"muta\.?\s*(\d+[A-Za-z]*)", re.I), "致突变性 - 类别 {0}"),
  (re.compile(r"reproductive\s+tox(?:icity)?\.?\s*(\d+[A-Za-z]*)", re.I), "生殖毒性 - 类别 {0}"),
  (re.compile(r"repr\.?\s*(\d+[A-Za-z]*)", re.I), "生殖毒性 - 类别 {0}"),
  (re.compile(r"aquatic\s+(?:acute|chronic)\s*(\d+)", re.I), "危害水生环境（{1}）- 类别 {0}"),
  (re.compile(r"reproductive\s+toxicity\s*[-–,]?\s*(?:category|cat\.?)\s*(\d+)", re.I), "生殖毒性 - 类别 {0}"),
  (re.compile(r"asp(?:iration)?\.?\s*tox\.?\s*(\d+)", re.I), "吸入危害 - 类别 {0}"),
  (re.compile(r"stot\s+(?:se|re)\s*(\d+)", re.I), "特异性靶器官毒性 - 类别 {0}"),
  (re.compile(r"resp\.?\s*sens\.?\s*(\d+[A-Za-z]*)", re.I), "呼吸过敏 - 类别 {0}"),
  (re.compile(r"skin\s+sens(?:itization)?\.?\s*(\d+[A-Za-z]*)", re.I), "皮肤过敏 - 类别 {0}"),
  (re.compile(r"explosive", re.I), "爆炸物"),
  (re.compile(r"gas\s+under\s+pressure", re.I), "加压气体"),
  (re.compile(r"corr(?:osion)?\s+to\s+metals", re.I), "金属腐蚀物 - 类别 1"),
  (re.compile(r"hazardous\s+to\s+(?:the\s+)?ozone", re.I), "危害臭氧层"),
]

_OXID_SUBTYPE = {"solid": "固体", "liquid": "液体", "gas": "气体", "sol": "固体", "liq": "液体"}
_FLAM_SUBTYPE = {"liquid": "液体", "gas": "气体", "solid": "固体", "liq": "液体", "gas": "气体", "sol": "固体"}


def _has_cjk(text: str) -> bool:
  return bool(_CJK_RE.search(text or ""))


def _normalize_clp_key(name: str) -> str:
  s = (name or "").strip()
  s = re.sub(r"\s+", " ", s)
  return s.upper()


def _try_regex_translate(text: str) -> Optional[str]:
  t = _preprocess_clp_line(text)
  for pat, tmpl in _REGEX_RULES:
    m = pat.search(t)
    if not m:
      continue
    groups = list(m.groups())
    low = t.lower()
    if "aquatic" in tmpl and "{1}" in tmpl:
      sub = "急性" if "acute" in low else "慢性" if "chronic" in low else ""
      if sub and groups:
        return tmpl.format(groups[0], sub)
    if "{1}" in tmpl and len(groups) >= 1:
      subtype = ""
      for en, zh in _OXID_SUBTYPE.items():
        if en in low:
          subtype = zh
          break
      if not subtype:
        for en, zh in _FLAM_SUBTYPE.items():
          if en in low:
            subtype = zh
            break
      if subtype:
        return tmpl.format(groups[0], subtype)
    if groups:
      return tmpl.format(*groups)
    return tmpl
  return None


def _try_compact_clp(text: str) -> Optional[str]:
  """将 "Acute Tox 3" / "Acute Tox.3" 等变体规范为 CLP 短码再查表。"""
  t = text.strip()
  m = re.match(
    r"^([A-Za-z][A-Za-z.\s]+?)\s*\.?\s*(\d+[A-Za-z]*|[A-F])$",
    t,
    re.I,
  )
  if not m:
    return None
  prefix = re.sub(r"\s+", " ", m.group(1).strip())
  suffix = m.group(2).strip()
  abbr = {
    "ACUTE TOX": "Acute Tox.",
    "SKIN CORR": "Skin Corr.",
    "SKIN IRRIT": "Skin Irrit.",
    "EYE DAM": "Eye Dam.",
    "EYE IRRIT": "Eye Irrit.",
    "OXID SOL": "Oxid. Sol.",
    "OXID LIQ": "Oxid. Liq.",
    "OXID GAS": "Oxid. Gas.",
    "FLAM LIQ": "Flam. Liq.",
    "FLAM GAS": "Flam. Gas.",
    "FLAM SOL": "Flam. Sol.",
    "AQUATIC ACUTE": "Aquatic Acute",
    "AQUATIC CHRONIC": "Aquatic Chronic",
    "CARC": "Carc.",
    "MUTA": "Muta.",
    "REPR": "Repr.",
    "STOT SE": "STOT SE",
    "STOT RE": "STOT RE",
    "ASP TOX": "Asp. Tox.",
    "SKIN SENS": "Skin Sens.",
    "RESP SENS": "Resp. Sens.",
  }
  up = prefix.upper()
  for k, v in abbr.items():
    if up == k or up.startswith(k + " "):
      key = f"{v} {suffix}"
      zh = _CLP_LOOKUP.get(key.upper())
      if zh:
        return zh
  for cand in (f"{prefix} {suffix}", f"{prefix}. {suffix}"):
    zh = _CLP_LOOKUP.get(_normalize_clp_key(cand))
    if zh:
      return zh
  return None


def _preprocess_clp_line(raw: str) -> str:
  s = (raw or "").strip()
  s = _PCT_SUFFIX_RE.sub("", s).strip()
  return s


def _is_ghs_class_candidate(text: str) -> bool:
  """过滤 PubChem 混入的 H 语句长句、毒理学报告标题等非 GHS 分类行。"""
  s = (text or "").strip()
  if not s or len(s) > 120:
    return False
  if _H_CODE_LINE_RE.match(s):
    return False
  if re.search(r"studies?\s+of\s+", s, re.I) or re.search(r"\(CASRN\b", s, re.I):
    return False
  return bool(
    re.search(
      r"(?:Acute\s+Tox|Skin\s+Corr|Eye\s+Dam|Oxid\.|Flam\.|Aquatic|Carc\.|Muta\.|Repr\.|STOT|"
      r"Resp\.\s|Sens\.|Asp\.|Explosive|Gas\s+under|Corr\.|category|cat\.?\s*\d|类别)",
      s,
      re.I,
    )
  )


def translate_ghs_classification(name: str) -> str:
  """
  将单条 GHS/CLP 分类名译为中文；已为中文则原样返回。
  未收录时附带中文占位说明（保留原英文便于核对）。
  """
  raw = _preprocess_clp_line(name)
  if not raw:
    return ""
  if _has_cjk(raw):
    return raw
  if not _is_ghs_class_candidate(raw):
    return ""

  key = _normalize_clp_key(raw)
  if key in _CLP_LOOKUP:
    return _CLP_LOOKUP[key]

  compact = _try_compact_clp(raw)
  if compact:
    return compact

  regex_zh = _try_regex_translate(raw)
  if regex_zh:
    return regex_zh

  return f"{raw} （本地名录未收录该 GHS 分类）"


def format_ghs_classifications_zh(items: List[str], *, separator: str = "\n") -> str:
  """去重保序，逐条译为中文后拼接。"""
  seen: set[str] = set()
  lines: List[str] = []
  for item in items or []:
    s = str(item or "").strip()
    if not s:
      continue
    for part in re.split(r"[;\n；]", s):
      part = part.strip()
      if not part:
        continue
      if not _is_ghs_class_candidate(part):
        continue
      zh = translate_ghs_classification(part)
      if zh and zh not in seen:
        seen.add(zh)
        lines.append(zh)
  return separator.join(lines)
