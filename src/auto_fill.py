# -*- coding: utf-8 -*-
"""数据自动填写：优先使用 orchestrate_data_retrieval（黄金四角：本地→PubChem PUG→EPA→chemicals→ECHA CLP），否则回退 ChemicalDataRetriever + GHSAutoClassifier"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

_log = logging.getLogger(__name__)

# 优先使用数据编排器（包含本地数据库优先逻辑）
USE_DATA_ORCHESTRATOR = True
try:
    from src.data_orchestrator import orchestrate_data_retrieval
    USE_DATA_ORCHESTRATOR = True
except ImportError:
    orchestrate_data_retrieval = None
    USE_DATA_ORCHESTRATOR = False

# 优先使用新自动检索模块（黄金四角：本地→PubChem PUG→EPA→chemicals→ECHA CLP）
USE_MSDS_AUTO_RETRIEVE = False
try:
    from src.msds_auto_retrieve import retrieve_for_msds, retrieve_batch_for_msds, FIELD_MAPPING
    USE_MSDS_AUTO_RETRIEVE = True
except ImportError:
    retrieve_for_msds = retrieve_batch_for_msds = None
    FIELD_MAPPING = {}

DATA_FETCH_AVAILABLE = False
try:
    from src.chemical_data_retriever import ChemicalDataRetriever, ChemicalData, get_retriever
    from src.ghs_auto_classifier import GHSAutoClassifier, GHSClassification, format_classification_for_msds
    DATA_FETCH_AVAILABLE = True
except ImportError:
    ChemicalDataRetriever = ChemicalData = get_retriever = None
    GHSAutoClassifier = GHSClassification = format_classification_for_msds = None

try:
    from src.ghs_text_renderer import get_default_renderer
except ImportError:
    get_default_renderer = None

# 双引擎：Refinery + core_engine（RuleBasedEngine / CalcEngineAdapter），可选启用
USE_CORE_ENGINE = True
try:
    from src.core_engine import run_core_engine, generate_transport_info_from_core
    _CORE_ENGINE_AVAILABLE = True
except ImportError:
    run_core_engine = generate_transport_info_from_core = None
    _CORE_ENGINE_AVAILABLE = False

try:
    from src.ghs_classifier import H_CODE_DESCRIPTIONS, P_CODE_DESCRIPTIONS
except ImportError:
    H_CODE_DESCRIPTIONS = {}
    P_CODE_DESCRIPTIONS = {}


_HP_PREFIX_RE = re.compile(r"^(?:[HP]\d{3,4}(?:\s*\+\s*[HP]\d{3,4})*)\s+")

# 从 PubChem 长句等文本中只提取可映射的 H/P/EUH 编号（保留 H360Fd 等大小写）
_RE_H_TOKEN = re.compile(r"(?:EUH|H)\d{3,4}[A-Za-z]*", re.IGNORECASE)
_RE_P_TOKEN = re.compile(
    r"P\d{3}(?:\s*\+\s*P\d{3})*(?:\s*\[\s*\+\s*P\d{3}\s*\])?",
    re.IGNORECASE,
)


def _normalize_extracted_h_token(token: str) -> str:
    """提取后的 H/EUH 片段归一化为组合代码（保留 H360Fd 等小写后缀）。"""
    parts = [p.strip() for p in re.split(r"\s*\+\s*", (token or "").strip()) if p.strip()]
    out: List[str] = []
    for part in parts:
        if any(c.islower() for c in part):
            out.append(part)
        else:
            out.append(part.upper())
    return "+".join(out)


def _normalize_extracted_p_token(token: str) -> str:
    """提取后的 P 片段归一化（P301 + P310 → P301+P310，保留可选方括号组合）。"""
    s = (token or "").strip()
    if not s:
        return ""
    s = re.sub(r"\s*\+\s*", "+", s)
    s = re.sub(r"\s+", "", s)
    parts = [p.strip() for p in s.split("+") if p.strip()]
    return "+".join(p.upper() if not any(c.islower() for c in p) else p for p in parts)


def extract_hp_codes_only(items: List[str], kind: str = "both") -> List[str]:
    """
    从混合列表（可能含 PubChem 英文整句）中只提取 H/P/EUH 编号，去重保序。
    kind: "H" | "P" | "both"
    """
    want_h = kind in ("H", "both")
    want_p = kind in ("P", "both")
    seen: set[str] = set()
    out: List[str] = []
    for item in items or []:
        s = str(item or "").strip()
        if not s:
            continue
        if want_p:
            for m in _RE_P_TOKEN.finditer(s):
                code = _normalize_extracted_p_token(m.group(0))
                if code and code not in seen:
                    seen.add(code)
                    out.append(code)
        if want_h:
            for m in _RE_H_TOKEN.finditer(s):
                code = _normalize_extracted_h_token(m.group(0))
                if code and code not in seen:
                    seen.add(code)
                    out.append(code)
    return out


def _normalize_hp_code(raw: Any) -> str:
    """归一化 H/P 代码：统一大写、去除多余空格、P301 + P310 → P301+P310。"""
    s = (str(raw) if raw is not None else "").strip()
    if not s:
        return ""
    s = s.upper()
    parts = [p.strip() for p in s.split("+") if p.strip()]
    return "+".join(parts)


def _strip_code_prefix(block: str) -> str:
    """将多行 'P260 xxx'/'H302 xxx' 变为仅文本 'xxx'（保留原有换行）。"""
    if not block:
        return ""
    out_lines: List[str] = []
    for line in str(block).splitlines():
        t = (line or "").strip()
        if not t:
            continue
        out_lines.append(_HP_PREFIX_RE.sub("", t).strip())
    return "\n".join(out_lines)


def format_h_statements(h_codes: List[str]) -> str:
    """
    格式化H代码为"代码 描述"格式，用于填入危险性说明
    
    示例：
    H290 可能腐蚀金属。
    H302 吞咽有害。
    H314 造成严重皮肤灼伤和眼损伤。
    """
    if not h_codes:
        return ""

    h_codes = extract_hp_codes_only(list(h_codes), kind="H")
    if not h_codes:
        return ""

    # 优先使用 GHSTextRenderer（hpstatements 数据库）
    if get_default_renderer:
        try:
            renderer = get_default_renderer()
            norm_codes = [renderer._normalize_code(x) for x in h_codes]
            norm_codes = [x for x in norm_codes if x]
            texts = renderer.render_statement(norm_codes, lang="ZH")
            lines = []
            for code, txt in zip(norm_codes, texts):
                t = (txt or "").strip()
                if not t:
                    continue
                lines.append(f"{code} {t}")
            return "\n".join(lines)
        except Exception as e:
            _log.warning("GHSTextRenderer 失败，回退到 ghs_classifier: %s", e)

    # 回退到 ghs_classifier 的「代码 + 描述」格式
    lines = []
    for h in h_codes:
        h_str = str(h).strip().upper()
        if not h_str:
            continue
        if "+" in h_str:
            h_str = "+".join(p.strip() for p in h_str.split("+") if p.strip())
        desc = H_CODE_DESCRIPTIONS.get(h_str, "")
        lines.append(f"{h_str} {desc}" if desc else h_str)
    return "\n".join(lines) if lines else ""


def _extract_h_number(code: str) -> int:
    """
    提取H代码的数字部分用于排序。
    例如：H224 -> 224, H300 -> 300
    """
    code = str(code).strip().upper()
    if not code.startswith("H"):
        return 9999  # 无效代码排在最后
    # 提取H代码的数字部分
    match = re.match(r"H(\d+)", code)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return 9999
    return 9999


def _extract_p_number(code: str) -> int:
    """
    提取P代码的数字部分用于排序。
    例如：P264 -> 264, P301+P310 -> 301
    """
    code = str(code).strip().upper()
    if not code.startswith("P"):
        return 9999  # 无效代码排在最后
    # 提取第一个P代码的数字部分
    match = re.match(r"P(\d+)", code)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return 9999
    return 9999


def _categorize_p_code(code: str) -> str:
    """
    返回P代码的类别。
    
    :param code: P代码（如 "P264", "P301+P310"）
    :return: 类别名称（'general', 'prevention', 'response', 'storage', 'disposal'）
    """
    code = str(code).strip().upper()
    if not code.startswith("P"):
        return "prevention"  # 默认归类为预防措施
    
    # 提取第一个P代码的数字部分（组合代码取第一个）
    match = re.match(r"P(\d+)", code)
    if not match:
        return "prevention"
    
    try:
        num = int(match.group(1))
        # 根据百位数字分类
        if 100 <= num < 200:
            return "general"  # P1XX: 一般预防措施
        elif 200 <= num < 300:
            return "prevention"  # P2XX: 预防措施
        elif 300 <= num < 400:
            return "response"  # P3XX: 事故响应
        elif 400 <= num < 500:
            return "storage"  # P4XX: 安全储存
        elif 500 <= num < 600:
            return "disposal"  # P5XX: 废弃处置
        else:
            return "prevention"  # 默认归类为预防措施
    except ValueError:
        return "prevention"


def format_p_statements(p_codes: List[str]) -> str:
    """
    格式化P代码为分组格式，用于填入防范说明
    
    格式：
    一般预防措施
    P1XX ...
    
    预防措施
    P264 作业后彻底清洗……。
    P270 使用本产品时不要进食、饮水或吸烟。
    
    事故响应
    P301+P310 如误吞咽：立即呼叫解毒中心/医生/……。
    
    安全储存
    P405 存放处须加锁。
    
    废弃处置
    P501 按地方/国家有关规定处置内装物/容器……。
    """
    if not p_codes:
        return ""

    p_codes = extract_hp_codes_only(list(p_codes), kind="P")
    if not p_codes:
        return ""

    # 类别名称映射
    category_names = {
        "general": "一般预防措施",
        "prevention": "预防措施",
        "response": "事故响应",
        "storage": "安全储存",
        "disposal": "废弃处置",
    }
    
    # 类别顺序
    category_order = ["general", "prevention", "response", "storage", "disposal"]

    # 分类P代码
    categorized: Dict[str, List[Tuple[str, str]]] = {
        cat: [] for cat in category_order
    }

    # 优先使用 GHSTextRenderer（hpstatements 数据库）
    if get_default_renderer:
        try:
            renderer = get_default_renderer()
            norm_codes = [renderer._normalize_code(x) for x in p_codes]
            norm_codes = [x for x in norm_codes if x]
            texts = renderer.render_statement(norm_codes, lang="ZH")
            
            for code, txt in zip(norm_codes, texts):
                t = (txt or "").strip()
                if not t:
                    continue
                category = _categorize_p_code(code)
                categorized[category].append((code, t))
        except Exception as e:
            _log.warning("GHSTextRenderer 失败，回退到 ghs_classifier: %s", e)
            # 回退到 ghs_classifier
            for p in p_codes:
                p_str = str(p).strip().upper()
                if not p_str:
                    continue
                if "+" in p_str:
                    p_str = "+".join(part.strip() for part in p_str.split("+") if part.strip())
                desc = P_CODE_DESCRIPTIONS.get(p_str, "")
                if desc:
                    category = _categorize_p_code(p_str)
                    categorized[category].append((p_str, desc))
    else:
        # 回退到 ghs_classifier 的「代码 + 描述」格式
        for p in p_codes:
            p_str = str(p).strip().upper()
            if not p_str:
                continue
            if "+" in p_str:
                p_str = "+".join(part.strip() for part in p_str.split("+") if part.strip())
            desc = P_CODE_DESCRIPTIONS.get(p_str, "")
            if desc:
                category = _categorize_p_code(p_str)
                categorized[category].append((p_str, desc))

    # 构建输出
    result_lines = []
    # 添加"防范说明："标题（如果用户要求）
    # 注意：这里不添加标题，让调用者根据需要添加，以保持函数的通用性
    
    for cat in category_order:
        codes_in_cat = categorized[cat]
        if not codes_in_cat:
            continue
        
        # 按数字排序
        codes_in_cat.sort(key=lambda x: _extract_p_number(x[0]))
        
        # 添加类别标题
        result_lines.append(category_names[cat])
        
        # 添加该类别下的所有代码
        for code, text in codes_in_cat:
            result_lines.append(f"{code} {text}")
        
        # 类别之间添加空行（最后一个类别不加）
        if cat != category_order[-1] and any(categorized[c] for c in category_order[category_order.index(cat) + 1:]):
            result_lines.append("")
    
    return "\n".join(result_lines) if result_lines else ""


def format_h_codes_sorted(h_codes: List[str]) -> str:
    """
    格式化H代码列表，仅显示代码，按数字从小到大排序。
    
    示例：
    H224
    H300
    H314
    """
    if not h_codes:
        return ""
    
    # 去重并规范化
    normalized = []
    seen = set()
    for code in h_codes:
        code_str = str(code).strip().upper()
        if not code_str:
            continue
        # 处理组合代码（如 H300+H310），只取第一个
        if "+" in code_str:
            code_str = code_str.split("+")[0].strip()
        if code_str.startswith("H") and code_str not in seen:
            seen.add(code_str)
            normalized.append(code_str)
    
    # 按数字排序
    normalized.sort(key=_extract_h_number)
    
    return "\n".join(normalized) if normalized else ""


def format_h_statements_text_only(h_codes: List[str]) -> str:
    """仅输出 H 语句文本，不包含 H 代码编号。"""
    if not h_codes:
        return ""
    h_codes = extract_hp_codes_only(list(h_codes), kind="H")
    if not h_codes:
        return ""
    if get_default_renderer:
        try:
            renderer = get_default_renderer()
            norm_codes = [renderer._normalize_code(x) for x in h_codes]
            norm_codes = [x for x in norm_codes if x]
            return "\n".join(s for s in (renderer.render_statement(norm_codes, lang="ZH") or []) if str(s).strip())
        except Exception:
            pass
    return _strip_code_prefix(format_h_statements(h_codes))


def format_p_statements_text_only(p_codes: List[str]) -> str:
    """仅输出 P 语句文本，不包含 P 代码编号。"""
    if not p_codes:
        return ""
    p_codes = extract_hp_codes_only(list(p_codes), kind="P")
    if not p_codes:
        return ""
    if get_default_renderer:
        try:
            renderer = get_default_renderer()
            norm_codes = [renderer._normalize_code(x) for x in p_codes]
            norm_codes = [x for x in norm_codes if x]
            return "\n".join(s for s in (renderer.render_statement(norm_codes, lang="ZH") or []) if str(s).strip())
        except Exception:
            pass
    return _strip_code_prefix(format_p_statements(p_codes))

def fetch_and_fill_msds_data(
    identifier: str,
    identifier_type: str = "auto",
    retriever: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    根据化学名称或 CAS 号检索数据，返回用于填写 MSDS 的字典。
    优先级（黄金四角）：
    0. 本地危险化学品信息表 1. PubChem PUG 2. EPA ctx-python 3. chemicals（兜底） 4. ECHA CLP
    """
    result: Dict[str, Any] = {
        "section1": {},
        "section2": {},
        "section9": {},
        "section11": {},
        "section14": {},
        # 供上层（如自动检索窗口、msds_section_generators）直接使用的聚合字段
        "h_codes": [],
        "p_codes": [],
        "ghs_classification": None,
        "chemical_data": None,
    }

    id_ = (identifier or "").strip()
    if not id_:
        return result

    # 最优选：使用数据编排器（包含本地数据库优先逻辑）
    if USE_DATA_ORCHESTRATOR and orchestrate_data_retrieval:
        try:
            data = orchestrate_data_retrieval(id_, identifier_type=identifier_type)
            
            # 转换数据格式为MSDS填写格式
            # Section 1: 产品标识
            result["section1"] = {
                "CAS号": data.get("cas_number") or id_,
                "分子式": data.get("molecular_formula") or "",
                "分子量": str(data.get("molecular_weight")) if data.get("molecular_weight") else "",
            }
            
            # Section 2: GHS分类（可选经 Refinery + core_engine 双引擎）
            ghs_list = data.get("ghs_classification_list") or []
            h_codes = data.get("h_codes") or []
            p_codes = data.get("p_codes") or []
            signal_word = "警告"
            if USE_CORE_ENGINE and _CORE_ENGINE_AVAILABLE and run_core_engine:
                try:
                    core_result = run_core_engine(
                        ingredients=[{"cas_number": id_, "concentration": "100"}],
                        per_ingredient_merged=[data],
                        use_calc_engine=False,
                        use_rule_engine=True,
                    )
                    if core_result.get("ghs_classification_list") is not None:
                        ghs_list = core_result.get("ghs_classification_list") or ghs_list
                    if core_result.get("h_codes") is not None:
                        h_codes = core_result.get("h_codes") or h_codes
                    if core_result.get("p_codes") is not None:
                        p_codes = core_result.get("p_codes") or p_codes
                    if core_result.get("signal_word"):
                        signal_word = core_result["signal_word"]
                except Exception:
                    pass
            hazard_cat = data.get("hazard_category") or ""
            if hazard_cat and not ghs_list:
                ghs_list = [cat.strip() for cat in re.split(r"[;,]", hazard_cat.replace("；", ";").replace("，", ",")) if cat.strip()]
            result["h_codes"] = list(h_codes)
            result["p_codes"] = list(p_codes)
            result["ghs_classification"] = list(ghs_list)
            h_statements_formatted = format_h_statements(h_codes)
            p_statements_formatted = format_p_statements(p_codes)
            try:
                from src.ghs_classification_zh import format_ghs_classifications_zh
                ghs_category_zh = format_ghs_classifications_zh(ghs_list) if ghs_list else (hazard_cat or "")
            except ImportError:
                ghs_category_zh = "; ".join(ghs_list) if ghs_list else hazard_cat or ""
            result["section2"] = {
                "GHS危险性类别": ghs_category_zh,
                "信号词": signal_word if signal_word else ("危险" if any("1" in str(c) or "Acute Tox. 1" in str(c) or "Acute Tox. 2" in str(c) for c in ghs_list) else "警告"),
                "危险性说明": h_statements_formatted,
                "防范说明": p_statements_formatted,
                "分类依据说明": ghs_category_zh,
                "GHS象形图": "",
            }
            try:
                from src.classification import assess_mixture, assessment_to_legacy, label_to_section2
                single_ing = [{
                    "chinese_name": data.get("chinese_name") or "",
                    "english_name": data.get("english_name") or "",
                    "cas_number": data.get("cas_number") or id_,
                    "concentration": "100",
                }]
                pure_props = {}
                if data.get("flash_point") is not None:
                    pure_props["flash_point_c"] = data.get("flash_point")
                if data.get("boiling_point") is not None:
                    pure_props["initial_boiling_point_c"] = data.get("boiling_point")
                assessment = assess_mixture(single_ing, [{"raw": data}], mixture_properties=pure_props or None)
                legacy = assessment_to_legacy(assessment)
                result["h_codes"] = list(assessment.label.h_codes)
                result["p_codes"] = list(assessment.label.p_codes)
                result["ghs_classification"] = list(assessment.label.classifications)
                result["ghs_pictogram_codes"] = list(assessment.label.pictograms)
                result["mixture_h_codes"] = list(assessment.label.h_codes)
                result["mixture_p_codes"] = list(assessment.label.p_codes)
                result["assessment"] = assessment
                result["section2"] = label_to_section2(assessment, single_ing)
                result["tox_detail"] = legacy.get("tox_detail") or {}
                result["eco_detail"] = legacy.get("eco_detail") or {}
                h_codes = list(assessment.label.h_codes)
                p_codes = list(assessment.label.p_codes)
            except Exception:
                pass
            
            # Section 9: 理化性质
            result["section9"] = {
                "沸点": f"{data.get('boiling_point')} ℃" if data.get("boiling_point") is not None else "",
                "熔点": f"{data.get('melting_point')} ℃" if data.get("melting_point") is not None else "",
                "闪点": f"{data.get('flash_point')} ℃" if data.get("flash_point") is not None else "",
                "密度": f"{data.get('density')} g/cm³" if data.get("density") is not None else "",
                "分子量": str(data.get("molecular_weight")) if data.get("molecular_weight") is not None else "",
                "分子式": data.get("molecular_formula") or "",
                "自燃温度": f"{data.get('autoignition_temp')} ℃" if data.get("autoignition_temp") else "",
                "蒸气压": str(data.get("vapor_pressure")) if data.get("vapor_pressure") else "",
                "蒸汽密度": str(data.get("vapor_density")) if data.get("vapor_density") else "",
            }
            
            # Section 11: 毒理学信息
            tox_info = []
            if data.get("toxicology_summary"):
                tox_info.append(data["toxicology_summary"])
            if data.get("safety_summary"):
                tox_info.append(data["safety_summary"])
            if h_codes:
                tox_info.append(f"H代码: {', '.join(str(h) for h in h_codes)}")
            result["section11"] = {
                "毒性信息": "\n".join(tox_info) if tox_info else "",
            }
            
            # Section 14: 运输信息（可选经 transport_engine）
            result["section14"] = {
                "运输分类": "",
                "CAS号": data.get("cas_number") or id_,
            }
            if USE_CORE_ENGINE and _CORE_ENGINE_AVAILABLE and generate_transport_info_from_core:
                try:
                    trans_result = generate_transport_info_from_core(
                        ingredients=[{"cas_number": id_, "concentration": "100"}],
                        per_ingredient_data=[{"raw": data, "section2": result.get("section2")}],
                        final_ghs_list=ghs_list,
                        final_h_codes=h_codes,
                    )
                    if isinstance(trans_result, dict) and trans_result:
                        for k, v in trans_result.items():
                            if k.startswith("_") or v is None:
                                continue
                            result["section14"][k] = v
                        # 兼容：用 UN编号/运输危险类别 等拼成「运输分类」若 GUI 仅填该字段
                        if not result["section14"].get("运输分类") and (trans_result.get("UN编号") or trans_result.get("运输危险类别")):
                            parts = []
                            if trans_result.get("UN编号"):
                                parts.append(f"UN编号：{trans_result['UN编号']}")
                            if trans_result.get("运输危险类别"):
                                parts.append(f"运输危险类别：{trans_result['运输危险类别']}")
                            if trans_result.get("包装类别"):
                                parts.append(f"包装类别：{trans_result['包装类别']}")
                            result["section14"]["运输分类"] = "\n".join(parts)
                except Exception:
                    pass
            # 纯物质也用统一运输服务；保留原有 UN 字段的兼容名称。
            assessment_for_transport = result.get("assessment")
            if assessment_for_transport is not None:
                try:
                    from src.transport_service import build_transport_info
                    t = build_transport_info(
                        assessment_for_transport,
                        single_ing,
                        [{"raw": data}],
                        mixture_properties=pure_props,
                        preferred_un=str(data.get("un_number") or ""),
                    )
                    result["transport_info"] = t
                    for k, v in t.items():
                        if k.startswith("_") or v is None:
                            continue
                        result["section14"][k] = v
                    if not result["section14"].get("运输分类"):
                        parts = []
                        if t.get("UN编号"):
                            parts.append(f"UN编号：{t['UN编号']}")
                        if t.get("运输危险类别"):
                            parts.append(f"运输危险类别：{t['运输危险类别']}")
                        if t.get("包装类别"):
                            parts.append(f"包装类别：{t['包装类别']}")
                        result["section14"]["运输分类"] = "\n".join(parts)
                except Exception:
                    pass

            return result
        except Exception as e:
            result["_error"] = str(e)
            # 继续尝试其他方法作为回退

    # 优先新自动检索模块
    if USE_MSDS_AUTO_RETRIEVE and retrieve_for_msds:
        try:
            r = retrieve_for_msds(id_, identifier_type=identifier_type, use_cache=True)
            result["section1"] = r.get("section1") or {}
            result["section2"] = r.get("section2") or {}
            result["section9"] = r.get("section9") or {}
            result["section11"] = r.get("section11") or {}
            result["section14"] = r.get("section14") or {}
            if r.get("_error"):
                result["_error"] = r["_error"]
            return result
        except Exception as e:
            result["_error"] = str(e)
            # 继续尝试旧逻辑作为回退

    # 回退：ChemicalDataRetriever + GHSAutoClassifier
    if not DATA_FETCH_AVAILABLE:
        return result

    try:
        r = retriever or (get_retriever() if get_retriever else None)
        if not r:
            return result
        data = r.retrieve(id_, identifier_type=identifier_type, use_cache=True)
        result["chemical_data"] = data
        dd = data.to_dict()

        classifier = GHSAutoClassifier()
        cl = classifier.classify(dd)
        result["ghs_classification"] = cl

        msds2 = format_classification_for_msds(cl)
        
        # 如果format_classification_for_msds已经格式化了H/P代码，直接使用
        # 否则重新格式化
        h_statements_raw = cl.h_statements if hasattr(cl, 'h_statements') else []
        p_statements_raw = cl.p_statements if hasattr(cl, 'p_statements') else []
        
        h_statements_formatted = msds2.get("危险性说明", "")
        if not h_statements_formatted and h_statements_raw:
            h_statements_formatted = format_h_statements(h_statements_raw)
        
        p_statements_formatted = msds2.get("防范说明", "")
        if not p_statements_formatted and p_statements_raw:
            p_statements_formatted = format_p_statements(p_statements_raw)
        
        result["section2"] = {
            "GHS危险性类别": msds2.get("GHS危险性类别", ""),
            "信号词": msds2.get("信号词", "警告"),
            "危险性说明": h_statements_formatted,
            "防范说明": p_statements_formatted,
            "分类依据说明": msds2.get("分类依据说明", ""),
            "GHS象形图": msds2.get("GHS象形图", ""),
        }
        try:
            from src.classification import assess_mixture, assessment_to_legacy, label_to_section2
            single_ing = [{
                "chinese_name": getattr(data, "chinese_name", "") or "",
                "english_name": getattr(data, "english_name", "") or "",
                "cas_number": getattr(data, "cas_number", "") or id_,
                "concentration": "100",
            }]
            fallback_props = {}
            if getattr(data, "flash_point", None) is not None:
                fallback_props["flash_point_c"] = data.flash_point
            if getattr(data, "boiling_point", None) is not None:
                fallback_props["initial_boiling_point_c"] = data.boiling_point
            assessment = assess_mixture(single_ing, [{"raw": dd}], mixture_properties=fallback_props or None)
            legacy = assessment_to_legacy(assessment)
            result["ghs_classification"] = list(assessment.label.classifications)
            result["h_codes"] = list(assessment.label.h_codes)
            result["p_codes"] = list(assessment.label.p_codes)
            result["ghs_pictogram_codes"] = list(assessment.label.pictograms)
            result["assessment"] = assessment
            result["section2"] = label_to_section2(assessment, single_ing)
            result["tox_detail"] = legacy.get("tox_detail") or {}
            result["eco_detail"] = legacy.get("eco_detail") or {}
        except Exception:
            pass

        result["section9"] = {
            "沸点": f"{data.boiling_point} ℃" if data.boiling_point is not None else "",
            "熔点": f"{data.melting_point} ℃" if data.melting_point is not None else "",
            "闪点": f"{data.flash_point} ℃" if data.flash_point is not None else "",
            "密度": f"{data.density} g/cm³" if data.density is not None else "",
            "分子量": str(data.molecular_weight) if data.molecular_weight is not None else "",
            "分子式": data.molecular_formula or "",
            "自燃温度": f"{data.autoignition_temp} ℃" if data.autoignition_temp else "",
            "蒸气压": str(data.vapor_pressure) if data.vapor_pressure else "",
            "蒸汽密度": str(data.vapor_density) if data.vapor_density else "",
        }

        tox = []
        if data.ld50_oral:
            tox.append(f"急性毒性（经口）：{data.ld50_oral}")
        if data.ld50_dermal:
            tox.append(f"急性毒性（经皮）：{data.ld50_dermal}")
        if data.lc50_inhalation:
            tox.append(f"急性毒性（吸入）：{data.lc50_inhalation}")
        if data.skin_irritation:
            tox.append(f"皮肤刺激：{data.skin_irritation}")
        if data.eye_irritation:
            tox.append(f"眼睛刺激：{data.eye_irritation}")
        for cat in cl.hazard_categories:
            if "急性毒性" in cat or "皮肤" in cat or "眼" in cat or "致癌" in cat:
                tox.append(cat)
        result["section11"] = {"毒性信息": "\n".join(tox) if tox else ""}

        trans = []
        if data.un_number:
            trans.append(f"UN编号：{data.un_number}")
        if data.transport_hazard_class:
            trans.append(f"运输危险性类别：{data.transport_hazard_class}")
        if data.packing_group:
            trans.append(f"包装组：{data.packing_group}")
        if not trans and cl.h_statements:
            if any("H224" in h or "H225" in h or "H226" in h for h in cl.h_statements):
                trans.append("运输分类：易燃液体")
            if any("H300" in h or "H301" in h for h in cl.h_statements):
                trans.append("运输分类：毒性物质")
        result["section14"] = {
            "运输分类": "\n".join(trans) if trans else "",
            "CAS号": data.cas_number or id_,
        }

    except Exception as e:
        result["_error"] = str(e)

    return result


def fetch_batch_msds_data(
    identifiers: List[str],
    identifier_type: str = "auto",
    retriever: Optional[Any] = None,
    progress_callback: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """批量检索并生成 MSDS 填写数据。优先 msds_auto_retrieve，否则旧逻辑。"""
    if USE_MSDS_AUTO_RETRIEVE and retrieve_batch_for_msds:
        return retrieve_batch_for_msds(identifiers, progress_callback=progress_callback)
    if not DATA_FETCH_AVAILABLE:
        return []
    r = retriever or (get_retriever() if get_retriever else None)
    results: List[Dict[str, Any]] = []
    n = len(identifiers)
    for i, id_ in enumerate(identifiers):
        data = fetch_and_fill_msds_data(id_, identifier_type=identifier_type, retriever=r)
        results.append(data)
        if progress_callback and n > 0:
            progress_callback(i + 1, n, id_)
    return results


def fill_section2_section14_from_core_engine(
    ingredients: List[Dict[str, Any]],
    per_ingredient_merged: List[Dict[str, Any]],
    use_calc_engine: bool = True,
) -> Dict[str, Any]:
    """
    混合物：经 Refinery + core_engine 得到 GHS 分类与 H/P，并生成 section2、section14 填写数据。
    供 GUI 在有多成分且已有每成分 merged 时调用。
    返回：section2, section14, h_codes, p_codes, ghs_classification_list。
    """
    out = {"section2": {}, "section14": {}, "h_codes": [], "p_codes": [], "ghs_classification_list": []}
    if not USE_CORE_ENGINE or not _CORE_ENGINE_AVAILABLE or not run_core_engine:
        return out
    if not ingredients or len(per_ingredient_merged) != len(ingredients):
        return out
    try:
        core_result = run_core_engine(
            ingredients=ingredients,
            per_ingredient_merged=per_ingredient_merged,
            use_calc_engine=use_calc_engine,
            use_rule_engine=True,
            prefer_calc_for_mixture=True,
        )
        ghs_list = core_result.get("ghs_classification_list") or []
        h_codes = core_result.get("h_codes") or []
        p_codes = core_result.get("p_codes") or []
        signal_word = core_result.get("signal_word") or "警告"
        out["h_codes"] = h_codes
        out["p_codes"] = p_codes
        out["ghs_classification_list"] = ghs_list
        try:
            from src.ghs_classification_zh import format_ghs_classifications_zh
            ghs_category_zh = format_ghs_classifications_zh(ghs_list) if ghs_list else ""
        except ImportError:
            ghs_category_zh = "; ".join(ghs_list) if ghs_list else ""
        out["section2"] = {
            "GHS危险性类别": ghs_category_zh,
            "信号词": signal_word,
            "危险性说明": format_h_statements(h_codes),
            "防范说明": format_p_statements(p_codes),
            "分类依据说明": ghs_category_zh,
            "GHS象形图": "",
        }
        if generate_transport_info_from_core:
            try:
                trans = generate_transport_info_from_core(
                    ingredients=ingredients,
                    per_ingredient_data=[{"raw": m, "section2": out["section2"]} for m in per_ingredient_merged],
                    final_ghs_list=ghs_list,
                    final_h_codes=h_codes,
                )
                out["section14"] = {"CAS号": "; ".join(str((ing.get("cas_number") or ing.get("cas") or "").strip()) for ing in ingredients)}
                if isinstance(trans, dict) and trans:
                    for k, v in trans.items():
                        if k.startswith("_") or v is None:
                            continue
                        out["section14"][k] = v
                    parts = []
                    if trans.get("UN编号"):
                        parts.append(f"UN编号：{trans['UN编号']}")
                    if trans.get("运输危险类别"):
                        parts.append(f"运输危险类别：{trans['运输危险类别']}")
                    if trans.get("包装类别"):
                        parts.append(f"包装类别：{trans['包装类别']}")
                    if parts:
                        out["section14"]["运输分类"] = "\n".join(parts)
            except Exception:
                out["section14"] = {"运输分类": "", "CAS号": ""}
        else:
            out["section14"] = {"运输分类": "", "CAS号": ""}
    except Exception:
        pass
    return out
