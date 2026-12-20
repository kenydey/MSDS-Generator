# -*- coding: utf-8 -*-
"""
MSDS 各部分格式化生成模块。
根据成分表、H/P 代码、GHS 分类等生成第二部分、第四～十六部分的格式化文本，
供「自动检索和自动填写」对话框写入 GUI。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from src.generators.section11 import generate_section11_text
except ImportError:
    generate_section11_text = None

try:
    from src.generators.section12 import generate_section12_text
except ImportError:
    generate_section12_text = None

try:
    from src.generators.section5 import generate_section5_text
except ImportError:
    generate_section5_text = None

try:
    from src.generators.section6 import generate_section6_text
except ImportError:
    generate_section6_text = None

try:
    from src.generators.section7 import generate_section7_text
except ImportError:
    generate_section7_text = None

try:
    from src.generators.section13 import generate_section13_text
except ImportError:
    generate_section13_text = None

try:
    from src.auto_fill import (
        format_h_statements,
        format_p_statements,
        format_h_statements_text_only,
        format_p_statements_text_only,
    )
except ImportError:
    def format_h_statements(h_codes: List[str]) -> str:
        return "\n".join(str(x) for x in (h_codes or []))
    def format_p_statements(p_codes: List[str]) -> str:
        return "\n".join(str(x) for x in (p_codes or []))
    def format_h_statements_text_only(h_codes: List[str]) -> str:
        return "\n".join(str(x) for x in (h_codes or []))
    def format_p_statements_text_only(p_codes: List[str]) -> str:
        return "\n".join(str(x) for x in (p_codes or []))


def generate_section2(
    ingredients: List[Dict[str, Any]],
    h_codes: List[str],
    p_codes: List[str],
    ghs_classification: List[str],
    local_hazard_statements: Optional[str] = None,
    local_precaution_statements: Optional[str] = None,
) -> Dict[str, str]:
    """
    生成第二部分 - 危险性概述的格式化文本。
    输入：成分表、H 代码、P 代码、GHS 分类、本地危险性说明/防范说明（可选）。
    输出：与 GUI 第二部分默认字段名对应的 Dict[str, str]。
    """
    ghs_list = list(dict.fromkeys(x.strip() for x in (ghs_classification or []) if x and str(x).strip()))
    h_codes = h_codes or []
    p_codes = p_codes or []

    try:
        from src.ghs_classification_zh import format_ghs_classifications_zh, translate_ghs_classification
        ghs_zh_lines = [
            translate_ghs_classification(c) for c in ghs_list if c
        ]
        ghs_category_text = format_ghs_classifications_zh(ghs_list) or "未分类"
    except ImportError:
        ghs_zh_lines = [str(c).strip() for c in ghs_list if c]
        ghs_category_text = "\n".join(ghs_zh_lines) if ghs_zh_lines else "未分类"

    # 信号词/象形图按类别表和 GB 30000.1-2024 优先权生成；不再用裸 H 编号
    # 或“1A/1B/1C”子串猜测。无法识别的分类保留原文本，不伪造标签要素。
    signal_word = ""
    pictogram_codes: List[str] = []
    try:
        from src.classification.rules import (
            classification_entries_from_component,
            hazard_label_meta,
            merge_signal_words,
            pictogram_precedence,
        )
        entries, _ = classification_entries_from_component(ghs_list, h_codes)
        for e in entries:
            _, pics = hazard_label_meta(e)
            e["pictograms"] = pics
        pictogram_codes = pictogram_precedence(entries)
        signal_word = merge_signal_words(
            hazard_label_meta(e)[0] for e in entries
        )
    except Exception:
        signal_word = ""
    if not signal_word and ghs_zh_lines:
        # 无法识别分类时不做危险词猜测，明确留空。
        signal_word = ""

    # 紧急情况概述：基于 GHS 与成分的简短综述
    if ghs_zh_lines:
        overview = (
            f"本产品/混合物根据 GHS 分类包含：{', '.join(ghs_zh_lines[:5])}"
            f"{' 等' if len(ghs_zh_lines) > 5 else ''}。请参照危险性说明与防范说明采取相应措施。"
        )
    else:
        overview = "根据现有资料编制的危险性概述。请结合成分与使用条件评估风险。"

    if not signal_word:
        signal_word = "无"
    # GHS 象形图
    pictograms = (
        ", ".join(pictogram_codes)
        if pictogram_codes
        else ("无法自动判定，请人工确认" if ghs_zh_lines else "无")
    )

    # 危险性说明（H 代码 + 描述）
    if local_hazard_statements and str(local_hazard_statements).strip():
        hazard_text = str(local_hazard_statements).strip()
    else:
        hazard_text = format_h_statements(h_codes) if h_codes else "无"

    # 防范说明（P 代码分组格式）
    if local_precaution_statements and str(local_precaution_statements).strip():
        precaution_text = str(local_precaution_statements).strip()
    else:
        precaution_text = format_p_statements(p_codes) if p_codes else "无"

    # 分类依据说明
    classification_basis = (
        "；".join(ghs_zh_lines) if ghs_zh_lines else "根据组分与混合物分类法规（如 GB 30000、ECHA CLP）进行分类。"
    )

    # 标签要素：信号词 + 主要 GHS 类别（中文）
    display_lines = [ln for ln in ghs_zh_lines if ln and str(ln).strip()]
    label_elements = (
        f"信号词：{signal_word}\nGHS 危险性类别：{', '.join(display_lines[:8])}"
        if display_lines
        else f"信号词：{signal_word}"
    )

    return {
        "紧急情况概述": overview,
        "GHS危险性类别": ghs_category_text,
        "信号词": signal_word,
        "标签要素": label_elements,
        "GHS象形图": pictograms,
        "危险性说明": hazard_text,
        "防范说明": precaution_text,
        "分类依据说明": classification_basis,
    }


def generate_section4(
    ingredients: List[Dict[str, Any]],
    p_codes: List[str],
    toxicology_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第四部分 - 急救措施。输入：成分表、P代码（应急）、毒理学。"""
    # 非第2部分：仅写入文本说明（去掉 P 代码前缀）
    p_text = format_p_statements_text_only(p_codes) if p_codes else ""
    base = "脱离污染区，移至空气新鲜处。保持呼吸通畅。" if p_text else "根据接触途径采取相应急救措施。"
    return {
        "吸入": base + (" 参照防范说明中的事故响应。" if p_text else ""),
        "皮肤接触": "脱去污染衣着，用肥皂和清水冲洗。污染衣服清洗后再用。" + (" 参见防范说明。" if p_text else ""),
        "眼睛接触": "用流动清水或生理盐水冲洗至少 15 分钟。" + (" 参见防范说明。" if p_text else ""),
        "食入": "若意识清醒可饮水。勿催吐。" + (" 参见防范说明（如 P301+P310）。" if p_text else ""),
        "对保护施救者的忠告": "施救时须佩戴适当防护装备，避免直接接触。受污染衣物须彻底清洗后再用。",
        "对医生的特别提示": "对症支持治疗。如有特异性解毒剂，请遵医嘱使用。",
    }


def generate_section5(
    ingredients: List[Dict[str, Any]],
    physical_chemical: Optional[Dict[str, Any]],
    p_codes: List[str],
) -> Dict[str, str]:
    """第五部分 - 消防措施。输入：成分表、理化、P代码（火灾相关）。"""
    p_text = format_p_statements_text_only(p_codes) if p_codes else ""
    return {
        "灭火方法": "适用：二氧化碳、干粉、砂土。不适用：直流水（若遇水反应）。" + (" " + p_text if p_text else ""),
        "特殊危险性": "受热或燃烧可能产生有害烟雾。密闭容器受热有爆炸风险。",
        "特殊灭火方法": "尽可能将容器移离火场。" + (" " + p_text if p_text else ""),
        "保护消防人员特殊的防护装备": "消防人员须佩戴空气呼吸器、穿防毒服。",
    }


def generate_section6(
    ingredients: List[Dict[str, Any]],
    p_codes: List[str],
    physical_chemical: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第六部分 - 泄漏应急处理。输入：成分表、P代码（泄漏）、理化。"""
    p_text = format_p_statements_text_only(p_codes) if p_codes else ""
    return {
        "个人防护": "穿防毒/防腐蚀服，戴防护手套、护目镜。" + (" 参见防范说明。" if p_text else ""),
        "环境保护措施": "阻断泄漏扩散。防止进入水体、排水系统及土壤。",
        "清理方法": "小量泄漏：用砂土或其他不燃材料吸附。大量泄漏：构筑围堤或挖坑收容，交由有资质的单位处置。" + (" " + p_text if p_text else ""),
    }


def generate_section7(
    ingredients: List[Dict[str, Any]],
    p_codes: List[str],
    physical_chemical: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第七部分 - 操作处置与储存。输入：成分表、P代码（操作与储存）、理化。"""
    p_text = format_p_statements_text_only(p_codes) if p_codes else ""
    return {
        "操作注意事项": "密闭操作，加强通风。远离火种、热源。" + (" " + p_text if p_text else ""),
        "储存条件": "储存于阴凉、通风库房。与氧化剂、食用化学品等分开存放。",
        "储存注意事项": "保持容器密封。远离火种、热源。" + (" " + p_text if p_text else ""),
    }


# 呼吸系统防护相关 P 代码（吸入、通风、呼吸防护）
_P_CODES_RESPIRATORY = frozenset({
    "P260", "P261", "P271", "P284", "P304", "P340", "P304+P340", "P342", "P342+P311",
    "P403", "P403+P233", "P405",
})

# 特殊条件下的特殊防护措施（密闭空间、通风、存放）
_P_CODES_SPECIAL_CONDITIONS = frozenset({
    "P304+P340", "P403+P233", "P405", "P403", "P410", "P411",
})


def _filter_p_codes_for_section8_field(p_codes: List[str], field_name: str) -> List[str]:
    """按第八部分字段筛选对应的 P 代码。"""
    if not p_codes:
        return []
    if field_name == "呼吸系统防护":
        target = _P_CODES_RESPIRATORY
    elif field_name == "特殊条件下的特殊防护措施":
        target = _P_CODES_SPECIAL_CONDITIONS
    else:
        return []
    result = []
    for code in p_codes:
        norm = (str(code) or "").strip().upper().replace(" ", "")
        if not norm:
            continue
        if norm in target:
            result.append(code)
            continue
        parts = norm.replace("+", " ").split()
        for part in parts:
            if part in target:
                result.append(code)
                break
    return result


def generate_section8(
    ingredients: List[Dict[str, Any]],
    oel: Optional[Dict[str, Any]] = None,
    biological_limit: Optional[str] = None,
    monitoring: Optional[str] = None,
    p_codes: Optional[List[str]] = None,
    exposure_controls: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """第八部分 - 接触控制和个体防护。输入：职业接触限值、生物限值、监测方法、P代码（个体防护）。"""
    oel_str = "见 GBZ 2.1 或 ACGIH。暂无数据时以工程控制与个体防护为主。" if not oel else str(oel)
    p_list = p_codes or []
    resp_p = _filter_p_codes_for_section8_field(p_list, "呼吸系统防护")
    special_p = _filter_p_codes_for_section8_field(p_list, "特殊条件下的特殊防护措施")
    resp_text = format_p_statements_text_only(resp_p) if resp_p else ""
    special_text = format_p_statements_text_only(special_p) if special_p else ""
    out = {
        "工程控制": "生产过程密闭，局部排风。提供安全淋浴和洗眼设备。",
        "职业接触限值": oel_str,
        "个体防护设备": "防毒面具、防护眼镜、防护服、防护手套等。参见下方分类。",
        "呼吸系统防护": "空气中浓度超标时佩戴防毒面具。" + (" " + resp_text if resp_text else ""),
        "眼睛防护": "戴化学安全防护眼镜。",
        "手防护": "戴橡胶/防化学品手套。",
        "皮肤和身体防护": "穿防毒物渗透工作服。",
        "特殊条件下的特殊防护措施": "高浓度或密闭空间作业须使用自给式呼吸器。" + (" " + special_text if special_text else ""),
    }
    if exposure_controls:
        out.update({k: v for k, v in exposure_controls.items() if v})
    return out


def generate_section10(
    ingredients: List[Dict[str, Any]],
    physical_chemical: Optional[Dict[str, Any]] = None,
    reactivity_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十部分 - 稳定性和反应性。输入：成分表、理化、反应性数据。"""
    return {
        "稳定性": "在正常储存与使用条件下稳定。",
        "危险反应": "未见与常见物料发生危险反应的报道。",
        "应避免的条件": "高温、明火、强氧化剂。",
        "不相容的物质": "强氧化剂、强酸、强碱等。",
        "危险的分解产物": "受热或燃烧可能产生：一氧化碳、二氧化碳、氮氧化物等有毒气体。",
    }


def _format_oel_rows(oel_rows: List[Dict[str, Any]]) -> str:
    """生成第 8 部分 5 列 OEL 文本：组分、CAS、限值、类型、备注。"""
    lines: List[str] = []
    try:
        from src.oel_service import oel_row_has_value
    except Exception:
        def oel_row_has_value(row: Any) -> bool:
            limit = str((row or {}).get("限值") or "").strip()
            return bool(limit) and limit not in {"无资料", "无资料。", "暂无数据", "无数据", "未填写", "—", "-", "/"}
    for r in oel_rows or []:
        if not isinstance(r, dict):
            continue
        # 没有实际限值的占位行不得写入第8部分 OEL 表；否则自动填写会把全部配方
        # 成分都以“无资料”填成 OEL 行。
        if not oel_row_has_value(r):
            continue
        try:
            from src.oel_notes import format_oel_note
            note = format_oel_note(r)
        except Exception:
            note_parts = [
                str(r.get("标准来源") or ""),
                str(r.get("区域") or ""),
                str(r.get("标准版本") or ""),
                str(r.get("临界效应") or ""),
                str(r.get("备注") or ""),
            ]
            note = " | ".join(x for x in note_parts if x)
        cols = [
            str(r.get("组分名称") or ""), str(r.get("CAS No.") or ""),
            str(r.get("限值") or ""), str(r.get("类型") or ""), note,
        ]
        lines.append("\t".join(c.replace("\t", " ").replace("\n", " ") for c in cols))
    return "\n".join(lines)


def _format_exposure_rows(rows: List[Dict[str, Any]], data_type: str) -> str:
    """把 DNEL/PNEC 行转成第 11/12 部分的文本，保留来源和单位。"""
    lines: List[str] = []
    for r in rows or []:
        if not isinstance(r, dict) or str(r.get("数据类型") or "") != data_type:
            continue
        value = str(r.get("数值") or "").strip()
        unit = str(r.get("单位") or "").strip()
        endpoint = str(r.get("终点") or "").strip()
        source = str(r.get("来源") or "").strip()
        cols = [
            str(r.get("组分名称") or ""), str(r.get("CAS No.") or ""),
            endpoint, f"{value} {unit}".strip(), source,
        ]
        lines.append("\t".join(c.replace("\t", " ").replace("\n", " ") for c in cols))
    return "\n".join(lines) if lines else "无资料。"


def generate_section11(
    ingredients: List[Dict[str, Any]],
    toxicology_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十一部分 - 毒理学信息。输入：成分表、毒理学数据。"""
    tox = toxicology_data or {}
    out11: Dict[str, str] = {
        "急性毒性": tox.get("急性毒性") or "参见 GHS 分类及危险性说明。",
        "皮肤刺激": tox.get("皮肤刺激") or "参见 GHS 分类。",
        "眼睛刺激": tox.get("眼睛刺激") or "参见 GHS 分类。",
        "致敏性": tox.get("致敏性") or "根据成分与 GHS 分类评估。",
        "致癌性": tox.get("致癌性") or "根据成分与 GHS 分类评估。",
        "生殖毒性": tox.get("生殖毒性") or "无资料。",
        "特异性靶器官系统毒性一次接触": tox.get("特异性靶器官系统毒性一次接触") or "无资料。",
        "特异性靶器官系统毒性反复接触": tox.get("特异性靶器官系统毒性反复接触") or "无资料。",
        "吸入危害": tox.get("吸入危害") or "无资料。",
    }
    if tox.get("急性毒性-经口 (ATE mix)"):
        out11["急性毒性-经口 (ATE mix)"] = tox["急性毒性-经口 (ATE mix)"]
    return out11


def generate_section12(
    ingredients: List[Dict[str, Any]],
    ecotoxicity_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十二部分 - 生态学信息。输入：成分表、生态毒性数据。"""
    eco = ecotoxicity_data or {}
    return {
        "生态毒性": eco.get("生态毒性") or "根据成分与 GHS 分类评估。",
        "持久性和降解性": eco.get("持久性和降解性") or "根据成分评估。",
        "生物累积性": eco.get("生物累积性") or "根据成分评估。",
    }


def generate_section13(
    ingredients: List[Dict[str, Any]],
    p_codes: Optional[List[str]] = None,
    regulatory: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十三部分 - 废弃处置。输入：成分表、P代码（废弃）、法规信息。"""
    p_text = format_p_statements_text_only(p_codes or []) if p_codes else ""
    disposal_method = "交由有资质的危险废物处置单位处理。" + (" " + p_text if p_text else "")
    disposal_notes = "遵守国家和地方固体废物、危险废物管理法规。包装物按同类产品处置。"
    return {
        "废弃处置前应参阅法规": "处置前应参阅国家和地方有关法规（如《国家危险废物名录》）。",
        "废弃物的性质": disposal_method,
        "残余废弃物": disposal_notes,
        "受污染的容器和包装": "受污染的容器和包装应按危险废物处置，或交有资质的回收单位处理。",
    }


def generate_section14(
    ingredients: List[Dict[str, Any]],
    transport_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十四部分 - 运输信息（GB/T 16483 附录 A.15）。"""
    t = transport_data or {}

    def _get(*keys: str, default: str = "") -> str:
        for k in keys:
            v = t.get(k)
            if v:
                return str(v)
        return default

    return {
        "联合国危险货物编号(UN号)": _get("联合国危险货物编号(UN号)", "UN编号", default="见联合国危险货物编号。"),
        "联合国运输名称": _get("联合国运输名称", "运输名称", default="见联合国危险货物编号及运输名称。"),
        "联合国危险性分类": _get("联合国危险性分类", "运输危险类别", "运输分类", default="见联合国危险性分类。"),
        "包装类别": _get("包装类别", "包装组", default="见包装类别。"),
        "包装标志": _get("包装标志", default="见联合国危险货物运输标志。"),
        "包装方法": _get("包装方法", default="无资料。"),
        "海洋污染物(是/否)": _get("海洋污染物(是/否)", "环境危害与海洋污染物", default="无资料。"),
        "IATA包装说明": _get("IATA包装说明", default="无资料。"),
        "IMDG信息": _get("IMDG信息", default="无资料。"),
        "ADR信息": _get("ADR信息", default=""),
        "运输注意事项": "运输时严禁与氧化剂、食用化学品等混装。防曝晒、雨淋。",
    }


def generate_section15(
    ingredients: List[Dict[str, Any]],
    regulatory_list: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """第十五部分 - 法规信息。输入：成分表、法规清单。"""
    default_reg = (
        "本 SDS 依据 GB 30000 系列、GB/T 16483、GB/T 17519、GB 15258 等现行标准编制。"
        "具体危险化学品目录、职业病危害因素目录、REACH 等其他法规的适用性，应结合产品用途和成分另行核实；"
        "自动生成结果不能替代法规符合性审查。"
    )
    return {
        "适用法规": default_reg,
    }


def generate_section16(
    version_info: Optional[Dict[str, Any]] = None,
    references: Optional[str] = None,
    disclaimer_template: Optional[str] = None,
) -> Dict[str, str]:
    """第十六部分 - 其他信息。输入：版本信息、参考文献、免责声明模板。"""
    default_disclaimer = (
        "此安全技术说明书资料是依据我们的现有知识和经验编写，并且仅适用于所指定的产品，除非特别指明，对于本产品与其他物质的混合物等情况不适用。"
        "此安全技术说明书只为那些受过适当训练的该产品的使用人员提供产品使用安全方面的资料。此安全技术说明书的使用者，在特殊条件下必须对该安全技术说明书的适用性作出独立判断。"
        "在特殊的使用场合下，由于使用此安全技术说明书所导致的伤害，此安全技术说明书的编写者将不负任何责任。采取必要的措施以符合适用法规的要求始终是使用者的责任。"
    )
    abbreviations = "TWA-时间加权平均容许浓度；STEL-短时间接触容许浓度；LD50-半数致死剂量；LC50-半数致死浓度；CAS-化学文摘社编号。"
    return {
        "免责声明": disclaimer_template or default_disclaimer,
        "参考文献": references or "无",
        "编写和修订信息": "本 SDS 根据 GB/T 16483 编制，修订信息见版本号与修订日期。",
        "缩略语和首字母缩写": abbreviations,
    }


def generate_full_msds_from_ingredients(
    ingredients: List[Dict[str, Any]],
    retrieval_data: Dict[str, Any],
    options: Optional[Dict[str, Any]] = None,
) -> Dict[int, Dict[str, str]]:
    """
    根据成分表与检索结果，生成第二部分、第四～十六部分的格式化内容。
    返回 { section_num: { "字段名": "值", ... } }，便于 GUI 按 _fill_field_by_label 写入。
    """
    options = options or {}
    assessment = retrieval_data.get("assessment")
    if assessment is not None:
        # 统一评估结果优先；覆盖所有旧的混合结论，避免继续回退到成分并集。
        try:
            from src.classification.service import assessment_to_legacy, label_to_section2
            legacy = assessment_to_legacy(assessment)
            merged = dict(retrieval_data)
            for key, value in legacy.items():
                if key == "oel_rows" and not value:
                    continue
                if key == "transport_info" and not value:
                    continue
                merged[key] = value
            retrieval_data = merged
        except Exception:
            # 统一评估适配失败时保留原数据，但下面的第 2 部分仍尽量使用 assessment。
            pass
    h_codes = retrieval_data.get("h_codes") or []
    p_codes = retrieval_data.get("p_codes") or []
    mixture_h_codes = retrieval_data.get("mixture_h_codes") or []
    mixture_p_codes = retrieval_data.get("mixture_p_codes") or []
    # 有统一评估时，混合物 H/P 即使为空也代表“无结论”，不得回退到成分并集。
    if assessment is not None:
        try:
            effective_h = list(assessment.label.h_codes)
            effective_p = list(assessment.label.p_codes)
        except Exception:
            effective_h = mixture_h_codes if mixture_h_codes else h_codes
            effective_p = mixture_p_codes if mixture_p_codes else p_codes
    else:
        effective_h = mixture_h_codes if mixture_h_codes else h_codes
        effective_p = mixture_p_codes if mixture_p_codes else p_codes
    ghs_classification = retrieval_data.get("ghs_classification") or []
    per_ingredient_data = retrieval_data.get("per_ingredient_data") or []

    # 从 per_ingredient_data 合并理化、毒理学等
    physical_chemical: Dict[str, Any] = {}
    toxicology_data: Dict[str, Any] = {}
    transport_data: Dict[str, Any] = {}
    for item in per_ingredient_data:
        raw = item.get("raw") or {}
        for k in ["boiling_point", "melting_point", "density", "flash_point", "autoignition_temp", "vapor_pressure"]:
            if k not in physical_chemical and raw.get(k) is not None:
                physical_chemical[k] = raw.get(k)
        for k in ["toxicology_summary", "ld50_oral", "lc50_inhalation"]:
            if k not in toxicology_data and raw.get(k):
                toxicology_data[k] = raw.get(k)
        if raw.get("un_number") and "联合国危险货物编号(UN号)" not in transport_data:
            transport_data["联合国危险货物编号(UN号)"] = str(raw.get("un_number", ""))
        if raw.get("transport_class"):
            transport_data["联合国危险性分类"] = transport_data.get("联合国危险性分类") or str(raw.get("transport_class", ""))
        if raw.get("packing_group"):
            transport_data["包装类别"] = transport_data.get("包装类别") or str(raw.get("packing_group", ""))
    if toxicology_data.get("ld50_oral") or toxicology_data.get("lc50_inhalation"):
        toxicology_data["急性毒性"] = f"经口 LD50: {toxicology_data.get('ld50_oral') or '—'}; 吸入 LC50: {toxicology_data.get('lc50_inhalation') or '—'}"

    # 优先使用加合法得到的 tox_detail / eco_detail 填充第 11、12 部分
    tox_detail = retrieval_data.get("tox_detail") or {}
    eco_detail = retrieval_data.get("eco_detail") or {}
    if tox_detail:
        lines = []
        for route, label in [("oral", "经口"), ("dermal", "经皮"), ("inhalation", "吸入")]:
            d = tox_detail.get(route)
            if not d:
                continue
            ate = d.get("ate_mix")
            ld50 = d.get("ld50_mix")
            cl = d.get("classification") or "未分类"
            if route == "inhalation":
                lines.append(f"{label} LC50: {ld50:.2f} mg/L (ATE mix={ate:.4f})，{cl}")
            else:
                lines.append(f"{label} LD50: {ld50:.2f} mg/kg (ATE mix={ate:.4f})，{cl}")
        if lines:
            toxicology_data["急性毒性"] = "\n".join(lines)
        oral_d = tox_detail.get("oral")
        if oral_d and oral_d.get("summary_text"):
            toxicology_data["急性毒性-经口 (ATE mix)"] = oral_d["summary_text"]
    ecotoxicity_data: Optional[Dict[str, Any]] = None
    if eco_detail:
        ac = eco_detail.get("aquatic_chronic")
        if ac and ac.get("summary_text"):
            ecotoxicity_data = {"生态毒性": ac["summary_text"]}
        elif ac and ac.get("classification"):
            ecotoxicity_data = {"生态毒性": f"水生环境慢性危害分类（加合法）：{ac['classification']}。"}

    out: Dict[int, Dict[str, str]] = {}
    out[2] = generate_section2(ingredients, effective_h, effective_p, ghs_classification)
    if retrieval_data.get("ghs_classification_text"):
        ghs_txt = str(retrieval_data["ghs_classification_text"])
        try:
            from src.ghs_classification_zh import format_ghs_classifications_zh
            if ghs_classification and not any("\u4e00" <= c <= "\u9fff" for c in ghs_txt):
                out[2]["GHS危险性类别"] = format_ghs_classifications_zh(ghs_classification)
            else:
                out[2]["GHS危险性类别"] = ghs_txt
        except ImportError:
            out[2]["GHS危险性类别"] = ghs_txt
    if retrieval_data.get("ghs_pictogram_codes"):
        out[2]["GHS象形图"] = ", ".join(str(c) for c in retrieval_data["ghs_pictogram_codes"])
    if assessment is not None:
        # 第 2 部分整体由统一 LabelSet 生成，覆盖上面的分类文本/信号词启发式。
        try:
            from src.classification.service import label_to_section2
            out[2] = label_to_section2(assessment, ingredients)
        except Exception:
            pass
    out[4] = generate_section4(ingredients, effective_p, toxicology_data)
    if generate_section5_text:
        try:
            out[5] = generate_section5_text(ingredients, retrieval_data)
        except Exception:
            out[5] = generate_section5(ingredients, physical_chemical, effective_p)
    else:
        out[5] = generate_section5(ingredients, physical_chemical, effective_p)
    if generate_section6_text:
        try:
            out[6] = generate_section6_text(ingredients, retrieval_data)
        except Exception:
            out[6] = generate_section6(ingredients, effective_p, physical_chemical)
    else:
        out[6] = generate_section6(ingredients, effective_p, physical_chemical)
    if generate_section7_text:
        try:
            out[7] = generate_section7_text(ingredients, retrieval_data)
        except Exception:
            out[7] = generate_section7(ingredients, effective_p, physical_chemical)
    else:
        out[7] = generate_section7(ingredients, effective_p, physical_chemical)
    controls = None
    if assessment is not None:
        try:
            from src.exposure_controls import recommend_exposure_controls
            controls = recommend_exposure_controls(assessment)
        except Exception:
            controls = None
    out[8] = generate_section8(ingredients, None, None, None, effective_p, exposure_controls=controls)
    oel_rows = retrieval_data.get("oel_rows") or []
    if "oel_rows" in retrieval_data:
        # 检索结果中包含 oel_rows 时，仅以有效限值行覆盖；没有有效行时置空，
        # 让填写逻辑清空旧行而不是把通用提示当作 OEL 行。
        out[8]["职业接触限值"] = _format_oel_rows(oel_rows)
    out[10] = generate_section10(ingredients, physical_chemical, None)
    if generate_section11_text:
        try:
            out[11] = generate_section11_text(ingredients, retrieval_data)
        except Exception:
            out[11] = generate_section11(ingredients, toxicology_data)
    else:
        out[11] = generate_section11(ingredients, toxicology_data)
    if generate_section12_text:
        try:
            out[12] = generate_section12_text(ingredients, retrieval_data)
        except Exception:
            out[12] = generate_section12(ingredients, ecotoxicity_data)
    else:
        out[12] = generate_section12(ingredients, ecotoxicity_data)
    exposure_rows = retrieval_data.get("exposure_rows") or []
    out[11]["DNEL"] = _format_exposure_rows(exposure_rows, "DNEL")
    out[12]["PNEC"] = _format_exposure_rows(exposure_rows, "PNEC")
    if generate_section13_text:
        try:
            out[13] = generate_section13_text(ingredients, retrieval_data)
        except Exception:
            out[13] = generate_section13(ingredients, effective_p, None)
    else:
        out[13] = generate_section13(ingredients, effective_p, None)
    out[14] = generate_section14(ingredients, transport_data)
    transport_info = retrieval_data.get("transport_info") or {}
    if transport_info and isinstance(transport_info, dict):
        # 覆盖/补全第十四部分字段（与 GB/T 16483 附录 A.15 对齐）
        out[14]["联合国危险货物编号(UN号)"] = str(
            transport_info.get("联合国危险货物编号(UN号)") or transport_info.get("UN编号") or ""
        )
        out[14]["联合国运输名称"] = str(
            transport_info.get("联合国运输名称") or transport_info.get("运输名称") or ""
        )
        out[14]["联合国危险性分类"] = str(
            transport_info.get("联合国危险性分类")
            or transport_info.get("运输危险类别")
            or transport_info.get("运输分类")
            or ""
        )
        out[14]["包装类别"] = str(
            transport_info.get("包装类别") or transport_info.get("包装组") or ""
        )
        labels = transport_info.get("包装标志") or []
        if isinstance(labels, (list, tuple)):
            out[14]["包装标志"] = ", ".join(str(x) for x in labels if x)
        else:
            out[14]["包装标志"] = str(labels or "")
        if transport_info.get("包装方法") is not None:
            out[14]["包装方法"] = str(transport_info.get("包装方法") or "")
        out[14]["IATA包装说明"] = str(transport_info.get("IATA包装说明") or "")
        out[14]["IMDG信息"] = str(transport_info.get("IMDG信息") or "")
        out[14]["ADR信息"] = str(transport_info.get("ADR信息") or "")
        out[14]["海洋污染物(是/否)"] = str(
            transport_info.get("海洋污染物(是/否)")
            or transport_info.get("环境危害与海洋污染物")
            or ""
        )
        out[14]["运输注意事项"] = str(transport_info.get("运输注意事项") or "")
        status = str(transport_info.get("状态") or "")
        if status:
            label = {
                "confirmed": "已由混合物实测/完整数据确认",
                "provisional": "暂定/需人工核对",
                "not_determinable": "数据不足，无法判定",
                "not_regulated": "不适用（非危险货物）",
                "requires_input": "待补充混合物试验数据",
            }.get(status, status)
            out[14]["运输注意事项"] = (out[14]["运输注意事项"] + f"\n运输分类状态：{label}").strip()
        missing_inputs = transport_info.get("缺失试验数据") or []
        if missing_inputs:
            out[14]["运输注意事项"] += "\n缺失试验数据：" + "、".join(str(x) for x in missing_inputs)
        assumptions = transport_info.get("假设") or []
        if assumptions:
            out[14]["运输注意事项"] += "\n" + "\n".join(f"假设/限制：{x}" for x in assumptions)
    out[15] = generate_section15(ingredients, None)
    out[16] = generate_section16(options.get("version_info"), options.get("references"), options.get("disclaimer_template"))
    return out
