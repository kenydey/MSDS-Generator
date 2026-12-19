# -*- coding: utf-8 -*-
"""本地标准数据表质量检查。

所有检查只读 chemical_database 下的 JSON，不修改数据，不访问网络。
用于升级、导入或打包前的常规回归。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "chemical_database"


def _load(name: str) -> Any:
    path = DB / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def validate_gb12268() -> Dict[str, Any]:
    data = _load("gb12268_2025.json") or {}
    rows = data.get("rows") or []
    entries = data.get("entries") or {}
    un_set = {str(r.get("un") or "") for r in rows if isinstance(r, dict)}
    un_set.discard("")
    groups: Dict[tuple, int] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        key = (str(r.get("un") or ""), str(r.get("pg") or "").upper())
        groups[key] = groups.get(key, 0) + 1
    same_pg_variants = sum(1 for n in groups.values() if n > 1)
    issues: List[str] = []
    if not rows:
        issues.append("GB12268 rows 为空")
    if len(un_set) < 2000:
        issues.append(f"GB12268 唯一 UN 数量异常：{len(un_set)}")
    if not entries:
        issues.append("GB12268 entries 兼容视图为空")
    for r in rows[:]:
        if not isinstance(r, dict):
            issues.append("GB12268 存在非对象行")
            break
        if not r.get("un") or not r.get("name_cn"):
            issues.append(f"GB12268 存在缺少 UN/中文名的行：{r.get('un')}")
            break
        if not r.get("class"):
            issues.append(f"GB12268 UN {r.get('un')} 缺少类别")
            break
    return {
        "source": "gb12268_2025.json",
        "rows": len(rows),
        "unique_un": len(un_set),
        "entries": len(entries),
        "same_pg_variant_groups": same_pg_variants,
        "issues": issues,
        "ok": not issues,
    }


def validate_gb6944() -> Dict[str, Any]:
    data = _load("gb6944_2025.json") or {}
    prec = data.get("precedence") or {}
    matrix = prec.get("matrix") or {}
    rows = matrix.get("rows") or []
    cols = matrix.get("columns") or []
    issues: List[str] = []
    if not prec.get("table_html"):
        issues.append("GB6944 缺少 precedence.table_html")
    if not rows or not cols:
        issues.append("GB6944 precedence.matrix 缺少行/列")
    else:
        if len(cols) != 15:
            issues.append(f"GB6944 precedence 列数异常：{len(cols)}")
        for r in rows:
            if len(r.get("values") or []) != len(cols):
                issues.append(f"GB6944 precedence 行 {r.get('class')}/{r.get('pg')} 列数不匹配")
                break
    return {
        "source": "gb6944_2025.json",
        "precedence_rows": len(rows),
        "precedence_cols": len(cols),
        "html_present": bool(prec.get("table_html")),
        "issues": issues,
        "ok": not issues,
    }


def validate_hp_texts() -> Dict[str, Any]:
    h = _load("hazard_statements.json") or {}
    p = _load("precaution_statements.json") or {}
    hs = h.get("statements") if isinstance(h, dict) else []
    ps = p.get("statements") if isinstance(p, dict) else []
    issues: List[str] = []
    if not hs:
        issues.append("hazard_statements.json 缺少 statements")
    if not ps:
        issues.append("precaution_statements.json 缺少 statements")
    return {
        "source": "hazard_statements/precaution_statements",
        "h_count": len(hs or []),
        "p_count": len(ps or []),
        "issues": issues,
        "ok": not issues,
    }


def validate_oel() -> Dict[str, Any]:
    issues: List[str] = []
    counts: Dict[str, int] = {}
    for name in ("oel_gbz2_2019.json", "oel_eh40.json"):
        data = _load(name)
        rows = []
        if isinstance(data, dict):
            rows = data.get("rows") or data.get("records") or data.get("items") or data.get("data") or []
        elif isinstance(data, list):
            rows = data
        counts[name] = len(rows or [])
        if not rows:
            issues.append(f"{name} 为空或格式无法识别")
    return {"source": "oel_gbz2_2019/oel_eh40", "counts": counts, "issues": issues, "ok": not issues}


def validate_transport_modes() -> Dict[str, Any]:
    """检查可选的外部运输方式规则表。缺少授权表不算错误。"""
    from src.transport_modal_data import load_mode_table
    counts: Dict[str, str] = {}
    for mode in ("road", "rail", "sea", "air", "adr"):
        table = load_mode_table(mode)
        counts[mode] = f"{table.get('status')}/{len(table.get('rows') or [])} rows"
    return {
        "source": "chemical_database/transport_modes/*.json",
        "modes": counts,
        "issues": [],
        "ok": True,
    }


def validate_oel_crosswalk() -> Dict[str, Any]:
    import json
    path = DB / "oel_crosswalk_2026.json"
    if not path.exists():
        return {"source": "oel_crosswalk_2026.json", "rows": 0, "issues": ["缺少公开 OEL 交叉数据集"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "oel_crosswalk_2026.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not data.get("license"):
        issues.append("缺少 license 字段")
    if not data.get("dataset_doi"):
        issues.append("缺少 dataset_doi")
    if not rows:
        issues.append("rows 为空")
    for r in rows:
        if not isinstance(r, dict) or not r.get("CAS No.") and not r.get("组分名称"):
            issues.append("存在缺少 CAS/名称的行")
            break
    return {"source": "oel_crosswalk_2026.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_oel_supplied() -> Dict[str, Any]:
    import json
    path = DB / "oel_supplied_2026.json"
    if not path.exists():
        return {"source": "oel_supplied_2026.json", "rows": 0, "issues": ["缺少用户 OEL 对照数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "oel_supplied_2026.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    for r in rows:
        if not isinstance(r, dict):
            issues.append("存在非对象行")
            break
        if not (r.get("组分名称") or r.get("CAS No.")):
            issues.append("存在缺少名称/CAS 的行")
            break
        if not r.get("标准来源") or not r.get("限值"):
            issues.append("存在缺少来源或限值的行")
            break
    return {"source": "oel_supplied_2026.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_dnel() -> Dict[str, Any]:
    import json
    path = DB / "dnel_dguv_2026.json"
    if not path.exists():
        return {"source": "dnel_dguv_2026.json", "rows": 0, "issues": ["缺少 DNEL 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "dnel_dguv_2026.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    with_value = 0
    for r in rows:
        if isinstance(r, dict) and (r.get("DNEL inhalation local") or r.get("DNEL inhalation systemic")):
            with_value += 1
    if with_value == 0:
        issues.append("没有可用 DNEL 数值")
    return {"source": "dnel_dguv_2026.json", "rows": len(rows), "with_value": with_value, "issues": issues, "ok": not issues}


def validate_acgih() -> Dict[str, Any]:
    import json
    path = DB / "acgih_2024.json"
    if not path.exists():
        return {"source": "acgih_2024.json", "rows": 0, "issues": ["缺少 ACGIH 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "acgih_2024.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    for r in rows:
        if not isinstance(r, dict) or not r.get("CAS No.") or not r.get("限值"):
            issues.append("存在缺少 CAS/限值的行")
            break
    return {"source": "acgih_2024.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_un_tdg() -> Dict[str, Any]:
    import json
    path = DB / "un_tdg_2013_zh.json"
    if not path.exists():
        return {"source": "un_tdg_2013_zh.json", "rows": 0, "issues": ["缺少 UN 危险货物表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "un_tdg_2013_zh.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    if not data.get("source"):
        issues.append("缺少来源说明")
    return {"source": "un_tdg_2013_zh.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_osha_sqlite() -> Dict[str, Any]:
    path = DB / "oel_osha_annotated.sqlite3"
    if not path.exists():
        return {"source": "oel_osha_annotated.sqlite3", "rows": 0, "issues": ["缺少 OSHA 数据"], "ok": False}
    import sqlite3
    try:
        conn = sqlite3.connect(str(path))
        raw = conn.execute("SELECT COUNT(*) FROM osha_raw").fetchone()[0]
        limits = conn.execute("SELECT COUNT(*) FROM oel_limits").fetchone()[0]
        conn.close()
    except Exception as exc:
        return {"source": "oel_osha_annotated.sqlite3", "rows": 0, "issues": [f"SQLite 读取失败: {exc}"], "ok": False}
    issues: List[str] = []
    if raw == 0 or limits == 0:
        issues.append("OSHA 数据为空")
    return {"source": "oel_osha_annotated.sqlite3", "rows": raw, "limits": limits, "issues": issues, "ok": not issues}


def validate_dataset_manifest() -> Dict[str, Any]:
    try:
        from src.dataset_registry import verify_manifest
        result = verify_manifest()
        return {"source": "dataset_manifest.json", "count": result.get("count", 0),
                "generated_at": result.get("generated_at", ""), "issues": result.get("issues") or [],
                "ok": bool(result.get("ok"))}
    except Exception as exc:
        return {"source": "dataset_manifest.json", "count": 0, "issues": [str(exc)], "ok": False}


def validate_pnec() -> Dict[str, Any]:
    import json
    path = DB / "pnec_norman_2026.json"
    if not path.exists():
        return {"source": "pnec_norman_2026.json", "rows": 0, "issues": ["缺少 PNEC 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "pnec_norman_2026.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    if not data.get("source"):
        issues.append("缺少来源说明")
    return {"source": "pnec_norman_2026.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_dnel_echa() -> Dict[str, Any]:
    import json
    path = DB / "dnel_echa_2026.json"
    if not path.exists():
        return {"source": "dnel_echa_2026.json", "rows": 0, "issues": ["缺少 ECHA DNEL 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "dnel_echa_2026.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    if not any(r.get("route") in ("oral", "dermal") for r in rows if isinstance(r, dict)):
        issues.append("没有经口/经皮 DNEL 行")
    return {"source": "dnel_echa_2026.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_jtt617_rules() -> Dict[str, Any]:
    import json
    path = DB / "jtt617_rules_2018.json"
    if not path.exists():
        return {"source": "jtt617_rules_2018.json", "rows": 0, "issues": ["缺少 JT/T 617 规则表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "jtt617_rules_2018.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    parts = data.get("parts") or {}
    issues: List[str] = []
    if not parts.get("617.4", {}).get("packaging_instructions"):
        issues.append("缺少 617.4 包装指南")
    if not parts.get("617.5", {}).get("hazard_identification_numbers"):
        issues.append("缺少 617.5 危险性识别号")
    if not parts.get("617.7", {}).get("tunnel_restrictions"):
        issues.append("缺少 617.7 隧道限制")
    return {"source": "jtt617_rules_2018.json", "rows": len(parts), "issues": issues, "ok": not issues}


def validate_un_dgl_source() -> Dict[str, Any]:
    import json
    path = DB / "un_dgl_source.json"
    if not path.exists():
        return {"source": "un_dgl_source.json", "rows": 0, "issues": ["缺少 UN DGL 源表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "un_dgl_source.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    missing_class = [r for r in rows if isinstance(r, dict) and not r.get("class_div")]
    # 原表 UN 0190（爆炸性物质样品）类别栏为空；保留原样，不伪造。
    unexpected = [r for r in missing_class if str(r.get("un") or "") != "0190"]
    if unexpected:
        issues.append(f"存在缺少 class_div 的行：{len(unexpected)}")
    return {"source": "un_dgl_source.json", "rows": len(rows), "issues": issues, "ok": not issues,
            "known_blank_class": [str(r.get("un") or "") for r in missing_class]}


def validate_adr_table() -> Dict[str, Any]:
    import json
    path = DB / "adr_table_a_2025.json"
    if not path.exists():
        return {"source": "adr_table_a_2025.json", "rows": 0, "issues": ["缺少 ADR Table A"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_table_a_2025.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    if any(not r.get("class") for r in rows if isinstance(r, dict)):
        issues.append("存在缺少 class 的行")
    return {"source": "adr_table_a_2025.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_adr_trilingual() -> Dict[str, Any]:
    import json
    path = DB / "adr_table_a_2025_trilingual.json"
    if not path.exists():
        return {"source": "adr_table_a_2025_trilingual.json", "rows": 0, "issues": ["缺少三语 ADR 表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_table_a_2025_trilingual.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not rows:
        issues.append("rows 为空")
    if any(not r.get("name_zh") for r in rows if isinstance(r, dict)):
        issues.append("存在缺少中文名称的行")
    if any(not r.get("name_en") for r in rows if isinstance(r, dict)):
        issues.append("存在缺少英文名称的行")
    return {"source": "adr_table_a_2025_trilingual.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_adr_part2() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_part2.json"
    if not path.exists():
        return {"source": "adr_2025_part2.json", "rows": 0, "issues": ["缺少 ADR Part 2 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_part2.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    paragraphs = {str(p.get("id")): p for p in data.get("paragraphs") or [] if isinstance(p, dict)}
    issues: List[str] = []
    for required in ("2.1.3.5.3", "2.1.3.6", "2.2.61.1.1", "2.2.9.1.10"):
        if required not in paragraphs:
            issues.append(f"缺少段落 {required}")
    if not data.get("precedence", {}).get("items"):
        issues.append("缺少 2.1.3.5.3 优先顺序")
    if not any(t.get("page") == 127 for t in data.get("tables") or []):
        issues.append("缺少 2.1.3.10 优先顺序表")
    return {"source": "adr_2025_part2.json", "rows": len(paragraphs), "issues": issues, "ok": not issues}


def validate_adr_criteria() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class_criteria.json"
    if not path.exists():
        return {"source": "adr_2025_class_criteria.json", "rows": 0, "issues": ["缺少 ADR 类别阈值"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class_criteria.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    classes = data.get("classes") or {}
    issues: List[str] = []
    for cls in ("1", "2", "3", "4.1", "4.2", "4.3", "5.1", "5.2", "6.1", "6.2", "7", "8", "9"):
        if cls not in classes:
            issues.append(f"缺少 Class {cls}")
    return {"source": "adr_2025_class_criteria.json", "rows": len(classes),
            "thresholds": sum(len(v.get("thresholds") or []) for v in classes.values()),
            "issues": issues, "ok": not issues}


def validate_adr_precedence() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_part2.json"
    if not path.exists():
        return {"source": "adr_2025_part2.json", "rows": 0, "issues": ["缺少 ADR 优先顺序"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_part2.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    matrix = data.get("precedence_matrix") or {}
    issues: List[str] = []
    if not matrix.get("rows") or not matrix.get("columns"):
        issues.append("优先顺序矩阵为空")
    if len(data.get("precedence", {}).get("items") or []) != 9:
        issues.append("2.1.3.5.3 优先顺序不是 9 项")
    return {"source": "adr_2025_part2.json", "rows": len(matrix.get("rows") or []),
            "columns": len(matrix.get("columns") or []), "issues": issues, "ok": not issues}


def validate_adr_rules() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_transport_rules.json"
    if not path.exists():
        return {"source": "adr_2025_transport_rules.json", "rows": 0, "issues": ["缺少 ADR 运输规则"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_transport_rules.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rules = data.get("rules") or []
    classes = {str(r.get("hazard_class") or "") for r in rules if isinstance(r, dict)}
    issues: List[str] = []
    for cls in ("1", "2", "3", "4.1", "4.2", "4.3", "5.1", "5.2", "6.1", "6.2", "7", "8", "9"):
        if cls not in classes:
            issues.append(f"缺少 Class {cls} 规则")
    return {"source": "adr_2025_transport_rules.json", "rows": len(rules),
            "classes": len(classes), "issues": issues, "ok": not issues}


def validate_adr_infectious() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_infectious_pathogens.json"
    if not path.exists():
        return {"source": "adr_2025_infectious_pathogens.json", "rows": 0, "issues": ["缺少 Category A 病原体清单"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_infectious_pathogens.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues: List[str] = []
    if not any("Bacillus anthracis" in str(r.get("pathogen") or "") for r in rows if isinstance(r, dict)):
        issues.append("缺少 Bacillus anthracis 示例")
    return {"source": "adr_2025_infectious_pathogens.json", "rows": len(rows),
            "issues": issues, "ok": not issues}


def validate_adr_peroxides() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_organic_peroxides.json"
    if not path.exists():
        return {"source": "adr_2025_organic_peroxides.json", "rows": 0, "issues": ["缺少有机过氧化物表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_organic_peroxides.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    uns = {str(r.get("un") or "") for r in rows if isinstance(r, dict)}
    issues = [f"缺少 UN {u}" for u in ("3101", "3105", "3110", "3111", "3120") if u not in uns]
    return {"source": "adr_2025_organic_peroxides.json", "rows": len(rows),
            "un": len(uns), "issues": issues, "ok": not issues}


def validate_adr_class1_codes() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class1_codes.json"
    if not path.exists():
        return {"source": "adr_2025_class1_codes.json", "rows": 0, "issues": ["缺少 Class 1 分类代码表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class1_codes.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues = [] if any(r.get("classification_code") == "1.1C" for r in rows) else ["缺少 1.1C"]
    return {"source": "adr_2025_class1_codes.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_adr_radioactive() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_radioactive.json"
    if not path.exists():
        return {"source": "adr_2025_radioactive.json", "rows": 0, "issues": ["缺少 Class 7 A1/A2 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_radioactive.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    return {"source": "adr_2025_radioactive.json", "rows": len(rows),
            "issues": [] if len(rows) >= 3 else ["A1/A2 通用类别不足"], "ok": len(rows) >= 3}


def validate_adr_radionuclides() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_radionuclides.json"
    if not path.exists():
        return {"source": "adr_2025_radionuclides.json", "rows": 0, "issues": ["缺少具体核素表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_radionuclides.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues = [] if any(str(r.get("radionuclide") or "").startswith("Co-60") for r in rows) else ["缺少 Co-60"]
    return {"source": "adr_2025_radionuclides.json", "rows": len(rows), "issues": issues, "ok": not issues}


def validate_adr_aquatic() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_aquatic_m_factors.json"
    if not path.exists():
        return {"source": "adr_2025_aquatic_m_factors.json", "rows": 0, "issues": ["缺少 M 因子表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_aquatic_m_factors.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    acute = data.get("acute") or []
    chronic = data.get("chronic") or []
    return {"source": "adr_2025_aquatic_m_factors.json", "rows": len(acute) + len(chronic),
            "issues": [] if acute and chronic else ["M 因子表为空"], "ok": bool(acute and chronic)}


def validate_adr_class1_series() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class1_test_series.json"
    if not path.exists():
        return {"source": "adr_2025_class1_test_series.json", "rows": 0, "issues": ["缺少 Class 1 试验系列数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class1_test_series.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("series") or []
    return {"source": "adr_2025_class1_test_series.json", "rows": len(rows),
            "issues": [] if len(rows) >= 8 else ["试验系列不足 8 个"], "ok": len(rows) >= 8}


def validate_adr_class9_entries() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class9_entries.json"
    if not path.exists():
        return {"source": "adr_2025_class9_entries.json", "rows": 0, "issues": ["缺少 Class 9 杂项条目"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class9_entries.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("groups") or []
    return {"source": "adr_2025_class9_entries.json", "rows": len(rows),
            "un": sum(len(r.get("un_numbers") or []) for r in rows),
            "issues": [] if rows else ["无 M 组"], "ok": bool(rows)}


def validate_un_manual_class1() -> Dict[str, Any]:
    import json
    path = DB / "un_manual_class1.json"
    if not path.exists():
        return {"source": "un_manual_class1.json", "rows": 0, "issues": ["缺少 UN Manual Class 1 数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "un_manual_class1.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    tests = data.get("test_types") or []
    series = {str(t.get("test_series")) for t in tests if isinstance(t, dict)}
    missing = [str(i) for i in range(1, 9) if str(i) not in series]
    return {"source": "un_manual_class1.json", "rows": len(tests),
            "series": len(series), "issues": [f"缺少系列 {i}" for i in missing], "ok": not missing}


def validate_adr_class8_flow() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class8_flow.json"
    if not path.exists():
        return {"source": "adr_2025_class8_flow.json", "rows": 0, "issues": ["缺少 Class 8 流程图数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class8_flow.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    nodes = data.get("nodes") or []
    edges = data.get("edges") or []
    return {"source": "adr_2025_class8_flow.json", "rows": len(nodes),
            "edges": len(edges), "issues": [] if len(nodes) >= 9 and len(edges) >= 9 else ["流程图不完整"],
            "ok": len(nodes) >= 9 and len(edges) >= 9}


def validate_adr_class7_package() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class7_package.json"
    if not path.exists():
        return {"source": "adr_2025_class7_package.json", "rows": 0, "issues": ["缺少 Class 7 包装分类数据"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class7_package.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    sections = data.get("sections") or {}
    return {"source": "adr_2025_class7_package.json",
            "rows": sum(len(v) for v in sections.values()),
            "tables": len(data.get("tables") or []),
            "issues": [] if sections.get("2.2.7.2.4") else ["缺少 2.2.7.2.4"],
            "ok": bool(sections.get("2.2.7.2.4"))}


def validate_adr_class9_table_a() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class9_table_a.json"
    if not path.exists():
        return {"source": "adr_2025_class9_table_a.json", "rows": 0, "issues": ["缺少 Class 9 Table A"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class9_table_a.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    return {"source": "adr_2025_class9_table_a.json", "rows": len(rows),
            "issues": [] if len(rows) >= 50 else ["Class 9 Table A 行数不足"], "ok": len(rows) >= 50}


def validate_adr_class9_index() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_class9_index.json"
    if not path.exists():
        return {"source": "adr_2025_class9_index.json", "rows": 0, "issues": ["缺少 Class 9 名称索引"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_class9_index.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    names = data.get("by_name") or {}
    issues = [] if len(rows) >= 50 and names else ["索引行或名称为空"]
    return {"source": "adr_2025_class9_index.json", "rows": len(rows),
            "aliases": len(names), "issues": issues, "ok": not issues}


def validate_imdg_2024() -> Dict[str, Any]:
    import json
    path = DB / "imdg_dgl_2024.json"
    if not path.exists():
        return {"source": "imdg_dgl_2024.json", "rows": 0, "issues": ["缺少 IMDG 2024 DGL"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "imdg_dgl_2024.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    quality = data.get("quality") or {}
    issues = []
    if len(rows) < 2800:
        issues.append("IMDG 行数不足")
    if quality.get("rows_with_empty_en"):
        issues.append("存在空英文名称")
    if quality.get("rows_without_zh"):
        issues.append("存在空中文名称")
    if not quality.get("xlsx_consistent", False):
        issues.append("JSON/XLSX 不一致")
    return {"source": "imdg_dgl_2024.json", "rows": len(rows),
            "unique_un": quality.get("unique_un", 0),
            "quarantine": len(data.get("quarantine") or []),
            "issues": issues, "ok": not issues}


def validate_jtt617_road() -> Dict[str, Any]:
    import json
    path = DB / "jtt617_3_2018.json"
    if not path.exists():
        return {"source": "jtt617_3_2018.json", "rows": 0, "issues": ["缺少 JT/T 617.3 道路表"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "jtt617_3_2018.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    rows = data.get("rows") or []
    issues = []
    if len(rows) < 2800:
        issues.append("JT/T 617.3 行数不足")
    if any(r.get("class") == "三" for r in rows):
        issues.append("存在未规范化的中文类别三")
    if any(r.get("pg") not in ("", "I", "II", "III") for r in rows):
        issues.append("存在未规范化的 PG")
    quality = data.get("quality") or {}
    return {"source": "jtt617_3_2018.json", "rows": len(rows),
            "unique_un": quality.get("unique_un", 0),
            "prohibited": quality.get("prohibited", 0),
            "not_subject": quality.get("not_subject", 0),
            "issues": issues, "ok": not issues}


def validate_adr_special_provisions() -> Dict[str, Any]:
    import json
    path = DB / "adr_2025_special_provisions.json"
    if not path.exists():
        return {"source": "adr_2025_special_provisions.json", "rows": 0, "issues": ["缺少 ADR 特殊规定"], "ok": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"source": "adr_2025_special_provisions.json", "rows": 0, "issues": ["JSON 无法解析"], "ok": False}
    quality = data.get("quality") or {}
    issues = []
    if quality.get("parsed", 0) < 330:
        issues.append("特殊规定条款数不足")
    if quality.get("missing_used", 0):
        issues.append("存在未解析的 Table A 特殊规定编号")
    if quality.get("with_text", 0) != quality.get("parsed", 0):
        issues.append("存在无原文的特殊规定")
    return {"source": "adr_2025_special_provisions.json", "rows": quality.get("parsed", 0),
            "used_ids": quality.get("used_ids", 0),
            "missing_used": quality.get("missing_used", 0),
            "issues": issues, "ok": not issues}


def summary() -> Dict[str, Any]:
    checks = {
        "gb12268": validate_gb12268(),
        "gb6944": validate_gb6944(),
        "hp": validate_hp_texts(),
        "oel": validate_oel(),
        "transport_modes": validate_transport_modes(),
        "oel_crosswalk": validate_oel_crosswalk(),
        "oel_supplied": validate_oel_supplied(),
        "dnel": validate_dnel(),
        "dnel_echa": validate_dnel_echa(),
        "acgih": validate_acgih(),
        "pnec": validate_pnec(),
        "un_tdg": validate_un_tdg(),
        "osha_sqlite": validate_osha_sqlite(),
        "dataset_manifest": validate_dataset_manifest(),
        "jtt617_rules": validate_jtt617_rules(),
        "un_dgl_source": validate_un_dgl_source(),
        "adr_table": validate_adr_table(),
        "adr_trilingual": validate_adr_trilingual(),
        "adr_part2": validate_adr_part2(),
        "adr_criteria": validate_adr_criteria(),
        "adr_precedence": validate_adr_precedence(),
        "adr_rules": validate_adr_rules(),
        "adr_infectious": validate_adr_infectious(),
        "adr_peroxides": validate_adr_peroxides(),
        "adr_class1_codes": validate_adr_class1_codes(),
        "adr_radioactive": validate_adr_radioactive(),
        "adr_radionuclides": validate_adr_radionuclides(),
        "adr_aquatic": validate_adr_aquatic(),
        "adr_class1_series": validate_adr_class1_series(),
        "adr_class9_entries": validate_adr_class9_entries(),
        "adr_class8_flow": validate_adr_class8_flow(),
        "adr_class7_package": validate_adr_class7_package(),
        "adr_class9_table_a": validate_adr_class9_table_a(),
        "adr_class9_index": validate_adr_class9_index(),
        "adr_special_provisions": validate_adr_special_provisions(),
        "imdg_dgl_2024": validate_imdg_2024(),
        "jtt617_road": validate_jtt617_road(),
        "un_manual_class1": validate_un_manual_class1(),
    }
    return {
        "checks": checks,
        "ok": all(c.get("ok") for c in checks.values()),
        "issues": [issue for c in checks.values() for issue in (c.get("issues") or [])],
    }


def summary_text() -> str:
    result = summary()
    lines = ["本地标准数据质量检查：" + ("通过" if result["ok"] else "存在问题")]
    c = result["checks"]
    lines.append(f"- GB12268：{c['gb12268'].get('rows', 0)} 行 / {c['gb12268'].get('unique_un', 0)} UN / {c['gb12268'].get('same_pg_variant_groups', 0)} 组同 PG 变体")
    lines.append(f"- GB6944：{c['gb6944'].get('precedence_rows', 0)} 行 × {c['gb6944'].get('precedence_cols', 0)} 列")
    lines.append(f"- H/P：H {c['hp'].get('h_count', 0)} / P {c['hp'].get('p_count', 0)}")
    lines.append(f"- OEL：{c['oel'].get('counts', {})}")
    lines.append(f"- 运输方式规则表：{c.get('transport_modes', {}).get('modes', {})}")
    lines.append(f"- 公开 OEL 交叉数据集：{c.get('oel_crosswalk', {}).get('rows', 0)} 行")
    lines.append(f"- 用户提供 OEL 对照数据：{c.get('oel_supplied', {}).get('rows', 0)} 行")
    lines.append(f"- DNEL 数据（DGUV）：{c.get('dnel', {}).get('rows', 0)} 行（含数值 {c.get('dnel', {}).get('with_value', 0)} 行）")
    lines.append(f"- DNEL 数据（ECHA）：{c.get('dnel_echa', {}).get('rows', 0)} 行")
    lines.append(f"- ACGIH TLV 数据：{c.get('acgih', {}).get('rows', 0)} 行")
    lines.append(f"- PNEC 数据：{c.get('pnec', {}).get('rows', 0)} 行")
    lines.append(f"- UN 危险货物表：{c.get('un_tdg', {}).get('rows', 0)} 行")
    lines.append(f"- OSHA Annotated PELs：{c.get('osha_sqlite', {}).get('rows', 0)} 行 / {c.get('osha_sqlite', {}).get('limits', 0)} 限值")
    lines.append(f"- 数据版本清单：{c.get('dataset_manifest', {}).get('count', 0)} 个数据集")
    lines.append(f"- JT/T 617 规则表：{c.get('jtt617_rules', {}).get('rows', 0)} 个分册")
    lines.append(f"- UN DGL 源表：{c.get('un_dgl_source', {}).get('rows', 0)} 行")
    lines.append(f"- ADR 2025 Table A：{c.get('adr_table', {}).get('rows', 0)} 行")
    lines.append(f"- ADR 2025 三语表：{c.get('adr_trilingual', {}).get('rows', 0)} 行")
    lines.append(f"- ADR 2025 Part 2：{c.get('adr_part2', {}).get('rows', 0)} 个段落")
    lines.append(f"- ADR 2025 类别阈值：{c.get('adr_criteria', {}).get('rows', 0)} 类 / {c.get('adr_criteria', {}).get('thresholds', 0)} 项")
    lines.append(f"- ADR 2025 优先顺序矩阵：{c.get('adr_precedence', {}).get('rows', 0)} 行 × {c.get('adr_precedence', {}).get('columns', 0)} 列")
    lines.append(f"- ADR 2025 运输规则：{c.get('adr_rules', {}).get('rows', 0)} 条 / {c.get('adr_rules', {}).get('classes', 0)} 类")
    lines.append(f"- ADR 2025 6.2 病原体示例：{c.get('adr_infectious', {}).get('rows', 0)} 条")
    lines.append(f"- ADR 2025 有机过氧化物：{c.get('adr_peroxides', {}).get('rows', 0)} 条 / UN {c.get('adr_peroxides', {}).get('un', 0)}")
    lines.append(f"- ADR 2025 Class 1 分类代码：{c.get('adr_class1_codes', {}).get('rows', 0)} 条")
    lines.append(f"- ADR 2025 Class 7 A1/A2：{c.get('adr_radioactive', {}).get('rows', 0)} 类")
    lines.append(f"- ADR 2025 具体核素表：{c.get('adr_radionuclides', {}).get('rows', 0)} 条")
    lines.append(f"- ADR 2025 Class 9 M 因子：{c.get('adr_aquatic', {}).get('rows', 0)} 个区间")
    lines.append(f"- ADR 2025 Class 1 试验系列：{c.get('adr_class1_series', {}).get('rows', 0)} 个")
    lines.append(f"- ADR 2025 Class 9 杂项条目：{c.get('adr_class9_entries', {}).get('rows', 0)} 组 / UN {c.get('adr_class9_entries', {}).get('un', 0)}")
    lines.append(f"- UN Manual Class 1：{c.get('un_manual_class1', {}).get('rows', 0)} 个试验类型 / {c.get('un_manual_class1', {}).get('series', 0)} 个系列")
    lines.append(f"- ADR 2025 Class 8 流程图：{c.get('adr_class8_flow', {}).get('rows', 0)} 节点 / {c.get('adr_class8_flow', {}).get('edges', 0)} 边")
    lines.append(f"- ADR 2025 Class 7 包装分类：{c.get('adr_class7_package', {}).get('rows', 0)} 段 / {c.get('adr_class7_package', {}).get('tables', 0)} 表")
    lines.append(f"- ADR 2025 Class 9 Table A：{c.get('adr_class9_table_a', {}).get('rows', 0)} 行")
    lines.append(f"- ADR 2025 Class 9 名称索引：{c.get('adr_class9_index', {}).get('rows', 0)} 行 / {c.get('adr_class9_index', {}).get('aliases', 0)} 个名称键")
    lines.append(f"- IMDG 2024 DGL：{c.get('imdg_dgl_2024', {}).get('rows', 0)} 行 / {c.get('imdg_dgl_2024', {}).get('unique_un', 0)} 个 UN")
    lines.append(f"- JT/T 617.3 道路表：{c.get('jtt617_road', {}).get('rows', 0)} 行 / {c.get('jtt617_road', {}).get('unique_un', 0)} 个 UN")
    lines.append(f"- ADR 2025 特殊规定：{c.get('adr_special_provisions', {}).get('rows', 0)} 条 / Table A 使用 {c.get('adr_special_provisions', {}).get('used_ids', 0)} 个编号")
    for issue in result["issues"]:
        lines.append(f"- 问题：{issue}")
    return "\n".join(lines)


__all__ = [
    "validate_gb12268", "validate_gb6944", "validate_hp_texts",
    "validate_oel", "validate_imdg_2024", "validate_jtt617_road", "validate_adr_special_provisions", "summary", "summary_text",
]
