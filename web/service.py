# -*- coding: utf-8 -*-
"""在线版核心工作流：复用 src 业务规则完成检索、评估、自动填写和导出。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


def _extract_hp_codes_from_text(text: str):
    if not text:
        return [], []
    s = str(text)
    h = re.findall(r"\bH\d{3,4}\b", s, flags=re.IGNORECASE)
    p = re.findall(r"\bP\d{3}\b", s, flags=re.IGNORECASE)
    return list(dict.fromkeys(x.upper() for x in h)), list(dict.fromkeys(x.upper() for x in p))


def _json_clone(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _mixture_props(product: Dict[str, Any]) -> Dict[str, Any]:
    from src.classification.inputs import mixture_properties_from_raw
    props = dict(product.get("physical_test_data") or {})
    for item in product.get("physical_props") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "")
        value = str(item.get("value") or "").strip()
        if not value:
            continue
        if "闪点" in label and not props.get("flash_point_c"):
            props["flash_point_c"] = value
        elif ("沸点" in label or "初沸点" in label) and not props.get("initial_boiling_point_c"):
            props["initial_boiling_point_c"] = value
    try:
        return mixture_properties_from_raw(props)
    except Exception:
        return props


def _identifiers(ingredients: List[Dict[str, Any]]) -> List[str]:
    out = []
    for ing in ingredients:
        cas = str(ing.get("cas_number") or "").strip()
        if cas:
            out.append(cas)
        else:
            name = str(ing.get("english_name") or ing.get("chinese_name") or "").strip()
            if name:
                out.append(name)
    return out


def _build_oel_prefetch(ingredients: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        from src.oel_gbz_database import OelGbzDatabase
        from src.oel_eh40_database import OelEh40Database
        gbz_db = OelGbzDatabase()
        eh40_db = OelEh40Database()
    except Exception:
        gbz_db = eh40_db = None
    for ing in ingredients:
        cas = str(ing.get("cas_number") or "").strip()
        name = str(ing.get("chinese_name") or ing.get("english_name") or "").strip()
        id_ = cas or name
        gbz_rows, eh40_rows = [], []
        if id_ and gbz_db is not None:
            try:
                gbz_rows = list(gbz_db.get_oel_rows_by_cas(cas or id_, name) or [])
            except Exception:
                gbz_rows = []
        if id_ and eh40_db is not None:
            try:
                eh40_rows = list(eh40_db.get_oel_rows_by_cas(cas or id_, name) or [])
            except Exception:
                eh40_rows = []
        out.append({"gbz_rows": gbz_rows, "eh40_rows": eh40_rows})
    return out


def retrieve_and_evaluate(product: Dict[str, Any], use_cache: bool = True) -> Dict[str, Any]:
    """执行自动检索和统一混合物评估，返回可 JSON 持久化的结果字典。"""
    ingredients = list(product.get("ingredients") or [])
    identifiers = _identifiers(ingredients)
    if not identifiers:
        return {"error": "成分列表为空或没有可用的 CAS / 化学名称。"}
    per: List[Dict[str, Any]] = []
    all_h: List[str] = []
    all_p: List[str] = []
    ghs_list: List[str] = []
    warnings: List[str] = []
    from src.msds_auto_retrieve import retrieve_for_msds
    for id_ in identifiers:
        try:
            r = retrieve_for_msds(id_, identifier_type="auto", use_cache=use_cache) or {}
            raw = r.get("raw") or {}
            sec2 = r.get("section2") or {}
            raw_h = list(raw.get("h_codes") or [])
            raw_p = list(raw.get("p_codes") or [])
            h_text = sec2.get("H代码") or sec2.get("危险性说明") or ""
            p_text = sec2.get("P代码") or sec2.get("防范说明") or ""
            if not h_text and sec2:
                h_text = "\n".join(str(v) for v in sec2.values() if isinstance(v, str))
            if not p_text:
                p_text = h_text
            ph, _ = _extract_hp_codes_from_text(h_text)
            _, pp = _extract_hp_codes_from_text(p_text)
            h_codes = raw_h + ph
            p_codes = raw_p + pp
            for c in raw.get("ghs_classification_list") or []:
                if c and str(c).strip():
                    ghs_list.append(str(c).strip())
            ghs_str = sec2.get("GHS危险性类别") or sec2.get("GHS分类") or ""
            for cx in re.split(r"[;；,，]", str(ghs_str)):
                cx = cx.strip()
                if cx and cx not in ghs_list:
                    ghs_list.append(cx)
            per.append({"id": id_, "raw": raw, "section2": sec2})
            all_h.extend(h_codes)
            all_p.extend(p_codes)
            if r.get("_error"):
                warnings.append(f"{id_}：{r.get('_error')}")
        except Exception as exc:
            per.append({"id": id_, "raw": {}, "section2": {}})
            warnings.append(f"{id_} 检索失败：{type(exc).__name__}: {exc}")

    try:
        from src.auto_fill import extract_hp_codes_only
        all_h = extract_hp_codes_only(list(dict.fromkeys(all_h)), kind="H")
        all_p = extract_hp_codes_only(list(dict.fromkeys(all_p)), kind="P")
    except Exception:
        all_h = list(dict.fromkeys(all_h))
        all_p = list(dict.fromkeys(all_p))

    props = _mixture_props(product)
    from src.classification import assess_mixture, assessment_to_legacy
    assessment = assess_mixture(ingredients, per, mixture_properties=props or None)
    legacy = assessment_to_legacy(assessment)
    mixture_h = list(legacy.get("mixture_h_codes") or [])
    mixture_p = list(legacy.get("mixture_p_codes") or [])
    tox_detail = legacy.get("tox_detail") or {}
    eco_detail = legacy.get("eco_detail") or {}
    ghs_classification_text = "; ".join(t for t in (assessment.label.classification_texts or []) if t)
    ghs_codes = list(assessment.label.pictograms or [])
    try:
        from src.ghs_pictogram_paths import get_pictogram_png_path
        pict_dir = Path(__file__).resolve().parent.parent / "pictograms"
        ghs_pictogram_paths = []
        for code in ghs_codes:
            try:
                p = get_pictogram_png_path(pict_dir, code)
                if p is not None and str(p) not in ghs_pictogram_paths:
                    ghs_pictogram_paths.append(str(p))
            except Exception:
                pass
    except Exception:
        ghs_pictogram_paths = []

    oel_rows: List[Dict[str, Any]] = []
    try:
        from src.oel_service import build_oel_rows, oel_row_has_value
        prefetch = _build_oel_prefetch(ingredients)
        oel_rows = [
            r for r in build_oel_rows(ingredients, prefetch, use_pubchem=True)
            if oel_row_has_value(r)
        ]
    except Exception as exc:
        warnings.append(f"OEL 检索失败：{type(exc).__name__}: {exc}")
        oel_rows = []
    exposure_rows: List[Dict[str, Any]] = []
    try:
        from src.exposure_data import build_exposure_rows
        exposure_rows = build_exposure_rows(ingredients, prefetch if 'prefetch' in locals() else [])
    except Exception:
        exposure_rows = []
    transport_info: Dict[str, Any] = {}
    try:
        from src.transport_service import build_transport_info
        preferred_un = ""
        if len(ingredients) == 1 and per:
            preferred_un = str((per[0].get("raw") or {}).get("un_number") or "")
        transport_info = build_transport_info(
            assessment, ingredients, per,
            mixture_properties=props or None,
            preferred_un=preferred_un,
            mode=str(product.get("transport_mode") or "road"),
        )
        assessment.transport = transport_info
    except Exception as exc:
        warnings.append(f"运输评估失败：{type(exc).__name__}: {exc}")
    warnings.extend(assessment.warnings or [])
    result = {
        "h_codes": all_h, "p_codes": all_p,
        "ghs_classification": list(dict.fromkeys(ghs_list)),
        "ingredients": ingredients, "per_ingredient_data": per,
        "mixture_h_codes": mixture_h, "mixture_p_codes": mixture_p,
        "oel_rows": _json_clone(oel_rows), "exposure_rows": _json_clone(exposure_rows),
        "ghs_classification_text": ghs_classification_text,
        "ghs_pictogram_codes": ghs_codes, "ghs_pictogram_paths": ghs_pictogram_paths,
        "transport_info": _json_clone(transport_info),
        "tox_detail": _json_clone(tox_detail), "eco_detail": _json_clone(eco_detail),
        "retrieve_warnings": list(dict.fromkeys(str(x) for x in warnings if str(x).strip())),
        "assessment_snapshot": _json_clone(assessment.to_dict() if hasattr(assessment, "to_dict") else {}),
        "hazard_summary": [
            {"hazard_class": h.hazard_class, "h_codes": list(h.h_codes or []),
             "category": h.category, "confidence": h.confidence}
            for h in assessment.hazards
        ],
        "assessment_warnings": list(assessment.warnings or []),
        "unresolved": list(assessment.unresolved or []),
    }
    # 保证最终可以存入 SQLite JSON 列
    return _json_clone(result)


def _section_list(mapping: Dict[str, Any]) -> List[Dict[str, str]]:
    out = []
    for label, value in (mapping or {}).items():
        if value is None:
            continue
        out.append({"label": str(label), "value": str(value)})
    return out


def fill_all_sections(product: Dict[str, Any], retrieval: Dict[str, Any]) -> Dict[str, Any]:
    """根据配方、理化性质、企业字段和检索结果生成 16 个部分的表单数据。"""
    ingredients = list(product.get("ingredients") or [])
    per = retrieval.get("per_ingredient_data") or []
    props = _mixture_props(product)
    from src.classification import assess_mixture, assessment_to_legacy
    assessment = assess_mixture(ingredients, per, mixture_properties=props or None)
    legacy = assessment_to_legacy(assessment)
    ret = dict(retrieval)
    ret["assessment"] = assessment
    # 使用新鲜评估值覆盖旧检索结果中的结论字段。
    for key in ("mixture_h_codes", "mixture_p_codes", "tox_detail", "eco_detail", "transport_info"):
        if key in legacy:
            ret[key] = legacy[key]
    try:
        from src.transport_service import build_transport_info
        transport_info = build_transport_info(
            assessment, ingredients, per,
            mixture_properties=props or None,
            mode=str(product.get("transport_mode") or "road"),
        )
        assessment.transport = transport_info
        ret["transport_info"] = transport_info
    except Exception:
        pass
    from src.msds_section_generators import generate_full_msds_from_ingredients
    generated = generate_full_msds_from_ingredients(ingredients, ret, options={})
    sections: Dict[str, Any] = {
        f"section{num}": _section_list(mapping) for num, mapping in generated.items()
    }
    # 第 1 部分：产品和企业信息
    sec1 = {
        "产品名称": product.get("name") or "",
        "化学品中文名称": product.get("name") or "",
        "化学品英文名称": product.get("name_en") or "",
        "公司": product.get("company") or "",
        "地址": product.get("address") or "",
        "电话": product.get("phone") or "",
        "Email": product.get("email") or "",
        "应急咨询电话": product.get("emergency_phone") or "",
        "产品代码": product.get("product_code") or "",
        "SDS编号": product.get("product_code") or "",
    }
    sections["section1"] = _section_list(sec1)
    # 第 3 部分：危险组分
    sec3 = [{"label": "物质/混合物", "value": "混合物" if len(ingredients) > 1 else "物质"}]
    for ing in ingredients:
        if str(ing.get("hazard_status") or "").strip() != "危险化学品":
            continue
        val = "\t".join([
            str(ing.get("chinese_name") or ""), str(ing.get("english_name") or ""),
            str(ing.get("cas_number") or ""), str(ing.get("concentration") or ""),
        ])
        sec3.append({"label": "成分行", "value": val})
    sections["section3"] = sec3
    # 第 9 部分：用户维护的理化性质
    sections["section9"] = [
        {"label": str(p.get("label") or ""), "value": str(p.get("value") or "")}
        for p in (product.get("physical_props") or [])
        if isinstance(p, dict) and str(p.get("label") or "").strip()
    ]
    return sections


def product_fingerprint(product: Dict[str, Any]) -> str:
    payload = {
        "company": product.get("company") or "",
        "name": product.get("name") or "",
        "name_en": product.get("name_en") or "",
        "version": product.get("version") or "",
        "revision_date": product.get("revision_date") or "",
        "ingredients": product.get("ingredients") or [],
        "physical_props": product.get("physical_props") or [],
        "physical_test_data": product.get("physical_test_data") or {},
        "sections": product.get("sections") or {},
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def export_form_data(product: Dict[str, Any]) -> Dict[str, Any]:
    sections = product.get("sections") or {}
    # 保证每个 section 都是 [{label,value}] 形式
    out_sections: Dict[str, List[Dict[str, str]]] = {}
    for i in range(1, 17):
        key = f"section{i}"
        rows = sections.get(key)
        if isinstance(rows, list):
            out_sections[key] = [
                {"label": str(r.get("label") or ""), "value": str(r.get("value") or "")}
                for r in rows if isinstance(r, dict)
            ]
        elif isinstance(rows, dict):
            out_sections[key] = _section_list(rows)
        else:
            out_sections[key] = []
    return {
        "version": product.get("version") or "1.0",
        "revisionDate": product.get("revision_date") or "",
        "productName": product.get("name") or "",
        "productNameEn": product.get("name_en") or "",
        "sections": out_sections,
        "logo_path": None,
    }


def export_product(product: Dict[str, Any], fmt: str, out_dir: Path) -> Path:
    """使用现有 Word/PDF 导出引擎生成文件，返回文件路径。"""
    fmt = (fmt or "").lower()
    if fmt not in ("docx", "pdf"):
        raise ValueError("仅支持 docx/pdf")
    out_dir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(product.get("name") or "MSDS")).strip() or "MSDS"
    path = out_dir / f"{name}_{product.get('version') or '1.0'}.{fmt}"
    form_data = export_form_data(product)
    if fmt == "docx":
        from src.msds_export_helper import resolve_msds_export_template
        from src.word_exporter import export_msds_to_word
        template = resolve_msds_export_template(form_data)
        ok = export_msds_to_word(form_data, path, template=template)
    else:
        from src.msds_export_helper import export_msds_pdf_from_form_data
        ok = export_msds_pdf_from_form_data(form_data, path)
    if not ok:
        raise RuntimeError(f"{fmt} 导出失败")
    return path
