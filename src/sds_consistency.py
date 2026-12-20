# -*- coding: utf-8 -*-
"""SDS 跨章节一致性检查。

当前自动检索会以统一 MixtureAssessment 生成第 2/8/11/12/14 部分，
但用户仍可手工修改表单、或只重新生成其中一部分。本模块负责在导出前
检查这些章节与当前评估快照是否一致。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from src.classification.rules import extract_h_codes, extract_p_codes


@dataclass
class ConsistencyIssue:
    severity: str  # error / warn / info
    section: str
    field: str
    code: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "severity": self.severity, "section": self.section,
            "field": self.field, "code": self.code, "message": self.message,
        }


@dataclass
class ConsistencyReport:
    issues: List[ConsistencyIssue] = field(default_factory=list)

    @property
    def errors(self) -> List[ConsistencyIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> List[ConsistencyIssue]:
        return [i for i in self.issues if i.severity == "warn"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def summary_text(self) -> str:
        if not self.issues:
            return "未发现跨章节一致性问题。"
        label = {"error": "错误", "warn": "警告", "info": "提示"}
        return "\n".join(
            f"[{label.get(i.severity, i.severity)}] {i.section}/{i.field} ({i.code}): {i.message}"
            for i in self.issues
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings],
            "issues": [i.to_dict() for i in self.issues],
        }


def _section_map(form_data: Dict[str, Any], key: str) -> Dict[str, str]:
    items = ((form_data or {}).get("sections") or {}).get(key) or []
    out: Dict[str, str] = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("label"):
            out[str(item.get("label"))] = str(item.get("value") or "")
    return out


_NO_DATA_VALUES = {"无资料", "无资料。", "无资料.", "暂无数据", "暂无数据。", "无数据", "未填写", "—", "-", "/", "n/a", "na", "none"}


def _has_effective_text(value: Any) -> bool:
    s = str(value or "").strip()
    if not s or s.lower() in _NO_DATA_VALUES:
        return False
    return True


def _values(m: Dict[str, str], *keys: str) -> str:
    for k in keys:
        if str(m.get(k) or "").strip():
            return str(m.get(k) or "").strip()
    return ""


def _norm_text(s: Any) -> str:
    return re.sub(r"[\s，,。．.;；、:：()（）\[\]【】\-_/\\]+", "", str(s or "").upper())


def _norm_code_set(codes: Iterable[str]) -> set:
    return {str(c).upper().replace(" ", "") for c in codes or [] if str(c).strip()}


def _section_codes(text: str, kind: str) -> List[str]:
    if kind == "H":
        return extract_h_codes(text)
    return extract_p_codes(text)


def _section_percent_sum(ingredients: Iterable[Dict[str, Any]]) -> float:
    total = 0.0
    for ing in ingredients or []:
        raw = ing.get("concentration") or ing.get("mass_percent") or ing.get("percent") or ""
        s = str(raw).strip().replace("%", "")
        try:
            total += float(s)
        except (TypeError, ValueError):
            pass
    return total


def build_consistency_report(
    form_data: Dict[str, Any],
    assessment: Any,
    ingredients: Optional[List[Dict[str, Any]]] = None,
) -> ConsistencyReport:
    """检查表单与统一评估之间的跨章节矛盾。"""
    report = ConsistencyReport()
    if assessment is None:
        report.issues.append(ConsistencyIssue(
            "error", "审核", "评估", "missing-assessment", "当前没有可用的统一评估快照，无法做跨章节一致性校验",
        ))
        return report

    def add(sev: str, section: str, field: str, code: str, message: str) -> None:
        report.issues.append(ConsistencyIssue(sev, section, field, code, message))

    s2 = _section_map(form_data, "section2")
    s8 = _section_map(form_data, "section8")
    s11 = _section_map(form_data, "section11")
    s12 = _section_map(form_data, "section12")
    s14 = _section_map(form_data, "section14")

    # ---- 第 2 部分：GHS 分类、信号词、H/P ----
    label = assessment.label
    h_text = _values(s2, "H语句", "危险性说明")
    p_text = _values(s2, "P代码", "防范说明")
    form_h = _section_codes(h_text, "H")
    form_p = _section_codes(p_text, "P")
    exp_h = _section_codes(" ".join(label.h_codes or []), "H")
    exp_p = _section_codes(" ".join(label.p_codes or []), "P")
    if exp_h:
        if not h_text:
            add("error", "第2节", "危险性说明", "h-missing", "评估生成了 H 代码，但第 2 部分未填写 H/危险性说明")
        else:
            miss = [x for x in exp_h if x not in form_h]
            extra = [x for x in form_h if x not in exp_h]
            if miss:
                add("error", "第2节", "危险性说明", "h-missing", "缺少评估 H 代码：" + "、".join(miss))
            if extra:
                add("warn", "第2节", "危险性说明", "h-extra", "第 2 部分存在评估未生成的 H 代码：" + "、".join(extra))
    if exp_p:
        if not p_text:
            add("warn", "第2节", "防范说明", "p-missing", "评估生成了 P 代码，但第 2 部分未填写 P/防范说明")
        else:
            miss = [x for x in exp_p if x not in form_p]
            extra = [x for x in form_p if x not in exp_p]
            if miss:
                add("warn", "第2节", "防范说明", "p-missing", "缺少评估 P 代码：" + "、".join(miss))
            if extra:
                add("info", "第2节", "防范说明", "p-extra", "第 2 部分存在评估未生成的 P 代码：" + "、".join(extra))

    expected_signal = str(label.signal_word or "").strip()
    form_signal = _values(s2, "信号词")
    if expected_signal and not form_signal:
        add("warn", "第2节", "信号词", "signal-missing", f"评估信号词为“{expected_signal}”，第 2 部分未填写")
    elif expected_signal and form_signal and _norm_text(expected_signal) != _norm_text(form_signal):
        add("error", "第2节", "信号词", "signal-mismatch",
            f"信号词不一致：表单“{form_signal}”，评估“{expected_signal}”")

    # 分类文本：只做保守的 token 级检查，避免中英文标点差异造成误报。
    cls_texts = getattr(label, "classification_texts", "") or ""
    if isinstance(cls_texts, (list, tuple)):
        expected_cls = "; ".join(str(x) for x in cls_texts if str(x).strip())
    else:
        expected_cls = str(cls_texts).strip()
    if not expected_cls:
        expected_cls = "; ".join(label.classifications or [])
    form_cls = _values(s2, "GHS危险性类别", "危险性类别")
    if expected_cls and not form_cls:
        add("warn", "第2节", "GHS危险性类别", "classification-missing", "评估有 GHS 分类，但第 2 部分未填写 GHS 危险性类别")
    elif expected_cls and form_cls and _norm_text(expected_cls) != _norm_text(form_cls):
        add("info", "第2节", "GHS危险性类别", "classification-review",
            "第 2 部分分类文本与评估文本不完全一致，请核对是否为等价表述")

    # ---- 第 3 部分：成分清单 ----
    ings = ingredients if ingredients is not None else form_data.get("ingredients") or []
    comps = list(getattr(assessment, "components", []) or [])
    if comps and ings:
        form_cas = {str(i.get("cas_number") or i.get("cas") or "").strip() for i in ings if isinstance(i, dict)}
        form_cas.discard("")
        comp_cas = {str(c.cas or "").strip() for c in comps}
        comp_cas.discard("")
        if form_cas and comp_cas and form_cas != comp_cas:
            missing = sorted(comp_cas - form_cas)
            extra = sorted(form_cas - comp_cas)
            if missing:
                add("error", "第3节", "成分CAS", "cas-missing", "第 3 部分缺少评估成分：" + "、".join(missing))
            if extra:
                add("warn", "第3节", "成分CAS", "cas-extra", "第 3 部分存在评估未包含的成分：" + "、".join(extra))
        ing_sum = _section_percent_sum(ings)
        if ing_sum > 0 and getattr(assessment, "concentration_sum", 0):
            if abs(ing_sum - float(assessment.concentration_sum)) > 0.5:
                add("warn", "第3节", "浓度", "percent-mismatch",
                    f"成分百分比合计约 {ing_sum:.2f}%，评估快照为 {assessment.concentration_sum:.2f}%")
    elif comps and not ings:
        add("warn", "第3节", "成分", "ingredients-missing", "评估存在成分，但当前表单没有成分表数据")

    # ---- 第 8 部分：OEL ----
    oel_rows = list(getattr(assessment, "oel_rows", []) or [])
    oel_text = _values(s8, "职业接触限值")
    if oel_rows and not _has_effective_text(oel_text):
        add("warn", "第8节", "职业接触限值", "oel-missing", "评估生成了 OEL 行，但第 8 部分未填写职业接触限值")
    elif oel_rows and _has_effective_text(oel_text):
        form_oel_cas = set()
        for line in oel_text.splitlines():
            parts = [p.strip() for p in line.split("\t")]
            if len(parts) >= 2 and parts[1]:
                form_oel_cas.add(parts[1])
        expected_cas = {str(r.get("CAS No.") or r.get("cas") or "").strip() for r in oel_rows}
        expected_cas.discard("")
        if expected_cas and not expected_cas.issubset(form_oel_cas):
            add("warn", "第8节", "职业接触限值", "oel-cas-missing",
                "第 8 部分 OEL 缺少评估组分的 CAS：" + "、".join(sorted(expected_cas - form_oel_cas)))

    # ---- 第 11/12 部分：DNEL / PNEC 是否写入 ----
    exposure_rows = list(getattr(assessment, "exposure_rows", []) or [])
    dnel_rows = [r for r in exposure_rows if isinstance(r, dict) and str(r.get("数据类型") or "") == "DNEL"]
    pnec_rows = [r for r in exposure_rows if isinstance(r, dict) and str(r.get("数据类型") or "") == "PNEC"]
    if dnel_rows and not _has_effective_text(_values(s11, "DNEL", "其他毒理学信息")):
        add("warn", "第11节", "DNEL", "dnel-missing", "评估生成了 DNEL 行，但第 11 部分未填写 DNEL")
    if pnec_rows and not _has_effective_text(_values(s12, "PNEC")):
        add("warn", "第12节", "PNEC", "pnec-missing", "评估生成了 PNEC 行，但第 12 部分未填写 PNEC")

    # ---- 第 11/12 部分：关键危害文本是否存在 ----
    hazards = list(getattr(assessment, "hazards", []) or [])
    keys = {str(h.hazard_key or "") for h in hazards}
    if any(k in keys for k in ("acute", "skin_corr", "skin_irrit", "eye_dam", "eye_irrit")) and not _values(s11, "急性毒性", "皮肤刺激或腐蚀", "眼睛刺激或腐蚀"):
        add("warn", "第11节", "毒理学信息", "tox-missing", "评估存在急性/皮肤/眼危害，但第 11 部分相关毒理字段为空")
    if any(k in keys for k in ("aquatic_acute", "aquatic_chronic")) and not _values(s12, "生态毒性"):
        add("warn", "第12节", "生态毒性", "eco-missing", "评估存在水生环境危害，但第 12 部分生态毒性为空")

    # ---- 第 14 部分：UN/Class/PG ----
    transport = getattr(assessment, "transport", {}) or {}
    expected_un = re.sub(r"\D", "", str(transport.get("UN编号") or transport.get("UN No.") or ""))
    form_un = re.sub(r"\D", "", _values(s14, "联合国危险货物编号(UN号)", "UN编号"))
    if expected_un:
        if not form_un:
            add("warn", "第14节", "UN编号", "un-missing", f"评估运输结果为 UN {expected_un}，第 14 部分未填写")
        elif form_un != expected_un:
            add("error", "第14节", "UN编号", "un-mismatch",
                f"UN 编号不一致：表单 {form_un}，评估 {expected_un}")
    expected_pg = str(transport.get("包装类别") or "").strip().upper()
    form_pg = _values(s14, "包装类别").strip().upper()
    if expected_pg and form_pg and expected_pg != form_pg:
        add("error", "第14节", "包装类别", "pg-mismatch",
            f"包装类别不一致：表单 {form_pg}，评估 {expected_pg}")
    expected_class = str(transport.get("运输危险类别") or "").strip()
    form_class = _values(s14, "联合国危险性分类", "运输危险类别").strip()
    if expected_class and form_class:
        exp_main = re.split(r"[（(\s]", expected_class)[0]
        if exp_main and exp_main not in form_class:
            add("warn", "第14节", "联合国危险性分类", "class-mismatch",
                f"运输危险性分类可能不一致：表单 {form_class}，评估 {expected_class}")
    transport_status = str(transport.get("状态") or "")
    if transport_status == "requires_input":
        missing = "、".join(str(x) for x in (transport.get("缺失试验数据") or []))
        add("error", "第14节", "运输状态", "transport-input-missing",
            "缺少混合物试验数据，需补充后重新计算" + (f"：{missing}" if missing else ""))
    elif transport_status in ("provisional", "not_determinable"):
        add("warn", "第14节", "运输状态", "transport-provisional",
            "评估运输状态为暂定/无法判定，第 14 部分不应作为已确认运输文件")

    return report


__all__ = ["ConsistencyIssue", "ConsistencyReport", "build_consistency_report"]
