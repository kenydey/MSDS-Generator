# -*- coding: utf-8 -*-
"""自动检索和自动填写弹窗：H/P 代码、混合物 H/P、OEL、GHS 象形图、毒理学/生态/运输、执行自动填写"""

from __future__ import annotations

import logging
import re
from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QScrollArea,
    QTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QHeaderView,
    QGroupBox,
    QProgressBar,
    QCheckBox,
)
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QSize
from PySide6.QtGui import QPixmap, QImage, QPainter

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow

_log = logging.getLogger(__name__)


def _pixmap_from_pictogram_path(path: str) -> Optional[QPixmap]:
    """从象形图路径（.svg 或 .png）加载为 QPixmap。"""
    p = Path(path)
    if not p.exists():
        return None
    if p.suffix.lower() == ".svg":
        try:
            from PySide6.QtSvg import QSvgRenderer
            r = QSvgRenderer(str(p))
            if not r.isValid():
                return None
            size = r.defaultSize()
            if not size.isValid():
                size = QSize(200, 200)
            img = QImage(size.width(), size.height(), QImage.Format.Format_ARGB32)
            img.fill(0)
            painter = QPainter(img)
            r.render(painter)
            painter.end()
            return QPixmap.fromImage(img)
        except Exception:
            return None
    return QPixmap(str(p))


def _extract_hp_codes_from_text(text: str):
    if not text:
        return [], []
    s = str(text)
    h = re.findall(r"\bH\d{3,4}\b", s, flags=re.IGNORECASE)
    p = re.findall(r"\bP\d{3}\b", s, flags=re.IGNORECASE)
    h_norm = list(dict.fromkeys(x.upper() for x in h))
    p_norm = list(dict.fromkeys(x.upper() for x in p))
    return h_norm, p_norm


class RetrieveWorker(QThread):
    """后台线程：执行完整检索（H/P、混合物、OEL、GHS、毒理学、运输等）"""
    finished = Signal(bool, object, str)  # success, result_dict, error_msg
    progress = Signal(int, int, str)  # done_count, total, message

    def __init__(
        self,
        identifiers: List[str],
        ingredients: List[Dict],
        oel_prefetch: List[Dict[str, Any]],
        use_cache: bool = True,
    ):
        super().__init__()
        self.identifiers = identifiers
        self.ingredients = ingredients
        self.oel_prefetch = oel_prefetch
        self.use_cache = use_cache

    def run(self):
        try:
            retrieve_fn = None
            try:
                from src.msds_auto_retrieve import retrieve_for_msds
                retrieve_fn = retrieve_for_msds
            except ImportError:
                pass
            if not retrieve_fn:
                try:
                    from src.auto_fill import fetch_and_fill_msds_data
                except ImportError:
                    fetch_and_fill_msds_data = None
            else:
                fetch_and_fill_msds_data = None

            all_h, all_p = [], []
            per_ingredient_data = []
            ghs_list = []
            retrieve_warnings: List[str] = []
            current_ingredients = self.ingredients
            n_ids = len(self.identifiers)
            total_phases = max(1, n_ids)

            for idx, id_ in enumerate(self.identifiers):
                if self.isInterruptionRequested():
                    self.finished.emit(False, None, "已取消")
                    return
                self.progress.emit(idx, total_phases, f"检索成分 {idx + 1}/{n_ids}: {id_}")
                try:
                    if retrieve_fn:
                        r = retrieve_fn(
                            id_, identifier_type="auto", use_cache=self.use_cache
                        )
                        raw_dict = (r or {}).get("raw") or {}
                        sec2 = (r or {}).get("section2") or {}
                        echa_err = raw_dict.get("_echa_clp_fetch_error")
                        if echa_err:
                            retrieve_warnings.append(
                                f"{id_}：ECHA CLP 补全失败（{echa_err}）"
                            )
                        raw_h = list(raw_dict.get("h_codes") or [])
                        raw_p = list(raw_dict.get("p_codes") or [])
                        h_text_src = sec2.get("H代码") or sec2.get("危险性说明") or ""
                        p_text_src = sec2.get("P代码") or sec2.get("防范说明") or ""
                        if not h_text_src and sec2:
                            h_text_src = "\n".join(str(v) for v in sec2.values() if isinstance(v, str))
                        if not p_text_src:
                            p_text_src = h_text_src
                        ph, _ = _extract_hp_codes_from_text(h_text_src)
                        _, pp = _extract_hp_codes_from_text(p_text_src)
                        h_codes = raw_h + ph
                        p_codes = raw_p + pp
                        for c in (raw_dict.get("ghs_classification_list") or []):
                            if c and str(c).strip():
                                ghs_list.append(str(c).strip())
                        ghs_str = sec2.get("GHS危险性类别") or sec2.get("GHS分类") or ""
                        for cx in ghs_str.replace("；", ";").replace("，", ",").replace(",", ";").split(";"):
                            cx = cx.strip()
                            if cx and cx not in ghs_list:
                                ghs_list.append(cx)
                        per_ingredient_data.append({"id": id_, "raw": raw_dict, "section2": sec2})
                        all_h.extend(h_codes)
                        all_p.extend(p_codes)
                    elif fetch_and_fill_msds_data:
                        data = fetch_and_fill_msds_data(id_)
                        sec2 = (data or {}).get("section2") or {}
                        raw_h = list((data or {}).get("h_codes") or [])
                        raw_p = list((data or {}).get("p_codes") or [])
                        h_text_src = sec2.get("H代码") or sec2.get("危险性说明") or ""
                        p_text_src = sec2.get("P代码") or sec2.get("防范说明") or ""
                        if not h_text_src and sec2:
                            h_text_src = "\n".join(str(v) for v in sec2.values() if isinstance(v, str))
                        if not p_text_src:
                            p_text_src = h_text_src
                        ph, _ = _extract_hp_codes_from_text(h_text_src)
                        _, pp = _extract_hp_codes_from_text(p_text_src)
                        h_codes = raw_h + ph
                        p_codes = raw_p + pp
                        ghs_str = sec2.get("GHS危险性类别") or sec2.get("GHS分类") or ""
                        for cx in ghs_str.replace("；", ";").replace("，", ",").split(";"):
                            if cx.strip():
                                ghs_list.append(cx.strip())
                        per_ingredient_data.append({"id": id_, "raw": (data or {}).get("raw") or {}, "section2": sec2})
                        all_h.extend(h_codes)
                        all_p.extend(p_codes)
                    else:
                        per_ingredient_data.append({"id": id_, "raw": {}, "section2": {}})
                except Exception as ex:
                    _log.exception("RetrieveWorker 单成分检索失败: %s", id_)
                    retrieve_warnings.append(f"{id_}：{type(ex).__name__}: {ex}")
                    per_ingredient_data.append({"id": id_, "raw": {}, "section2": {}})
                self.progress.emit(idx + 1, total_phases, f"已完成 {idx + 1}/{n_ids}")

            if self.isInterruptionRequested():
                self.finished.emit(False, None, "已取消")
                return

            self.progress.emit(n_ids, total_phases, "计算混合物 H/P…")

            for item in per_ingredient_data:
                raw = item.get("raw") or {}
                sec2 = item.get("section2") or {}
                for c in (raw.get("h_codes") or []):
                    if c and str(c).strip():
                        all_h.append(str(c).strip())
                for c in (raw.get("p_codes") or []):
                    if c and str(c).strip():
                        all_p.append(str(c).strip())
                h_src = sec2.get("H代码") or sec2.get("危险性说明") or ""
                p_src = sec2.get("P代码") or sec2.get("防范说明") or ""
                if not h_src and sec2:
                    h_src = "\n".join(str(v) for v in sec2.values() if isinstance(v, str))
                if not p_src:
                    p_src = h_src
                ph, _ = _extract_hp_codes_from_text(h_src)
                _, pp = _extract_hp_codes_from_text(p_src)
                all_h.extend(ph)
                all_p.extend(pp)

            all_h = list(dict.fromkeys(all_h))
            all_p = list(dict.fromkeys(all_p))
            try:
                from src.auto_fill import extract_hp_codes_only
                all_h = extract_hp_codes_only(all_h, kind="H")
                all_p = extract_hp_codes_only(all_p, kind="P")
            except ImportError:
                pass
            mixture_h, mixture_p = [], []
            try:
                from src.ghs_cn_mixture_engine import calculate_mixture as ghs_mixture_calculate
                comps = []
                for i, ing in enumerate(current_ingredients):
                    pid = per_ingredient_data[i] if i < len(per_ingredient_data) else {}
                    raw = pid.get("raw") or {}
                    sec2 = pid.get("section2") or {}
                    h_from_raw = list(raw.get("h_codes") or [])
                    h_text = sec2.get("H代码") or sec2.get("危险性说明") or ""
                    if not h_text and sec2:
                        h_text = " ".join(str(v) for v in sec2.values() if isinstance(v, str))
                    ph, _ = _extract_hp_codes_from_text(h_text)
                    h_merged = list(dict.fromkeys(h_from_raw + ph))
                    conc = str(ing.get("concentration") or "0").replace("%", "").strip() or "0"
                    try:
                        mp = float(conc)
                    except ValueError:
                        mp = 0.0
                    ghs_classification = {}
                    for c in (raw.get("ghs_classification_list") or []):
                        if c and str(c).strip():
                            ghs_classification[str(c).strip()] = True
                    for sx in (sec2.get("GHS危险性类别") or sec2.get("GHS分类") or "").replace("；", ";").replace("，", ",").split(";"):
                        if (sx or "").strip():
                            ghs_classification[(sx or "").strip()] = True
                    comps.append({
                        "name_cn": ing.get("chinese_name"),
                        "name_en": ing.get("english_name"),
                        "cas": ing.get("cas_number"),
                        "mass_percent": mp,
                        "h_statements": h_merged,
                        "ghs_classification": ghs_classification,
                    })
                if comps:
                    total_pct = sum((c.get("mass_percent") or 0) for c in comps)
                    # 不自动等权；质量百分比缺失时不用 100/n 伪造配方。
                    mix = ghs_mixture_calculate(comps)
                    mixture_h = list(mix.get("h_codes") or [])
                    mixture_p = list(mix.get("p_codes") or [])
            except Exception:
                pass

            if self.isInterruptionRequested():
                self.finished.emit(False, None, "已取消")
                return

            self.progress.emit(n_ids, total_phases, "汇总职业接触限值…")

            oel_rows = []
            try:
                OEL_PUBCHEM_AVAILABLE = False
                fetch_pubchem_oel = None
                try:
                    from src.oel_pubchem_fetcher import fetch_pubchem_oel
                    OEL_PUBCHEM_AVAILABLE = True
                except ImportError:
                    pass
                for i, ing in enumerate(current_ingredients):
                    if self.isInterruptionRequested():
                        self.finished.emit(False, None, "已取消")
                        return
                    cas = (ing.get("cas_number") or "").strip()
                    component_name = (ing.get("chinese_name") or ing.get("english_name") or "").strip()
                    id_ = cas or component_name or (ing.get("english_name") or ing.get("chinese_name") or "").strip()
                    if not id_:
                        continue
                    got = False
                    slot = self.oel_prefetch[i] if i < len(self.oel_prefetch) else {}
                    gbz_list = slot.get("gbz_rows") or []
                    eh40_list = slot.get("eh40_rows") or []
                    if isinstance(gbz_list, list) and gbz_list:
                        oel_rows.extend(gbz_list)
                        got = True
                    if not got and isinstance(eh40_list, list) and eh40_list:
                        oel_rows.extend(eh40_list)
                        got = True
                    if not got and OEL_PUBCHEM_AVAILABLE and fetch_pubchem_oel:
                        try:
                            rows = fetch_pubchem_oel(cas or id_, component_name)
                            if rows:
                                oel_rows.extend(rows)
                                got = True
                        except Exception:
                            pass
                    if not got:
                        oel_rows.append({
                            "组分名称": component_name or id_ or "",
                            "CAS No.": cas or id_ or "",
                            "限值": "无资料",
                            "类型": "",
                            "备注": "",
                        })
            except Exception:
                pass

            if self.isInterruptionRequested():
                self.finished.emit(False, None, "已取消")
                return

            self.progress.emit(n_ids, total_phases, "计算 GHS 象形图与运输信息…")

            ghs_classification_text = ""
            ghs_pictogram_paths = []
            all_pictogram_codes = []
            project_pictograms = Path(__file__).resolve().parent.parent.parent / "pictograms"
            try:
                from src.ghs_regulation_engine import classify_mixture_msds
                from src.ghs_pictogram_mapper import get_section2_ghs_data
                comps_for_regulation = []
                all_pictogram_codes = []
                for i, ing in enumerate(current_ingredients):
                    pid = per_ingredient_data[i] if i < len(per_ingredient_data) else {}
                    raw = pid.get("raw") or {}
                    sec2 = pid.get("section2") or {}
                    ghs_classification = {}
                    ing_classifications = []
                    for c in (raw.get("ghs_classification_list") or []):
                        if c and str(c).strip():
                            cx = str(c).strip()
                            ghs_classification[cx] = True
                            ing_classifications.append(cx)
                    for sx in (sec2.get("GHS危险性类别") or sec2.get("GHS分类") or "").replace("；", ";").replace("，", ",").split(";"):
                        if (sx or "").strip():
                            cx = (sx or "").strip()
                            ghs_classification[cx] = True
                            if cx not in ing_classifications:
                                ing_classifications.append(cx)
                    conc = str(ing.get("concentration") or "0").replace("%", "").strip() or "0"
                    try:
                        mp_val = float(conc)
                    except ValueError:
                        mp_val = 0.0
                    h_from_raw = list(raw.get("h_codes") or [])
                    h_text = sec2.get("H代码") or sec2.get("危险性说明") or ""
                    if not h_text and sec2:
                        h_text = " ".join(str(v) for v in sec2.values() if isinstance(v, str))
                    ph, _ = _extract_hp_codes_from_text(h_text)
                    h_merged = list(dict.fromkeys(h_from_raw + ph))
                    comps_for_regulation.append({
                        "name_cn": ing.get("chinese_name"),
                        "name_en": ing.get("english_name"),
                        "cas": ing.get("cas_number"),
                        "mass_percent": mp_val,
                        "ghs_classification": ghs_classification,
                        "h_statements": h_merged,
                    })
                    # 象形图仅按混合物级分类计算，禁止按成分并集（避免稀水溶液继承纯物质 Ox./Flam. 象形图）
                if comps_for_regulation:
                    total_pct = sum((c.get("mass_percent") or 0) for c in comps_for_regulation)
                    # 不自动等权；缺失百分比由统一评估给出 input_valid=False。
                    reg_out = classify_mixture_msds(
                        comps_for_regulation,
                        all_components=comps_for_regulation,
                    )
                    class_dict = reg_out.get("classification") or {}
                    classifications = list(dict.fromkeys(
                        (class_dict.get("health") or []) + (class_dict.get("physical") or []) + (class_dict.get("environment") or [])
                    ))
                    if not classifications:
                        classifications = list(dict.fromkeys(ghs_list))
                    # 用水溶液过滤后的 H 码再映射一次象形图兜底（Ox./Flam. 已抑制时不应出 GHS02/GHS03）
                    try:
                        from src.aqueous_mixture_rules import (
                            filter_physical_ghs_classes,
                            should_suppress_physical_h,
                        )
                        if should_suppress_physical_h(comps_for_regulation):
                            classifications = filter_physical_ghs_classes(
                                classifications,
                                components=comps_for_regulation,
                            )
                    except ImportError:
                        pass
                    ghs_s2 = get_section2_ghs_data(classifications, pictogram_folder=project_pictograms)
                    ghs_classification_text = ghs_s2.get("ghs_classification_text") or ""
                    all_pictogram_codes = list(ghs_s2.get("pictogram_codes") or [])
                    try:
                        # 只收集 PNG 路径，避免 SVG 导致 PDF/Word 导出错误
                        from src.ghs_pictogram_paths import get_pictogram_png_path
                        for code in sorted(all_pictogram_codes, key=lambda x: (x or "").replace("GHS", "").zfill(2)):
                            p = get_pictogram_png_path(project_pictograms, code)
                            if p is not None:
                                path_str = str(p)
                                if path_str not in ghs_pictogram_paths:
                                    ghs_pictogram_paths.append(path_str)
                    except ImportError:
                        for code in sorted(all_pictogram_codes, key=lambda x: (x or "").replace("GHS", "").zfill(2)):
                            p = project_pictograms / f"{code}.png"
                            if p.exists():
                                path_str = str(p)
                                if path_str not in ghs_pictogram_paths:
                                    ghs_pictogram_paths.append(path_str)
            except Exception:
                pass

            transport_info = {}
            try:
                from src.transport_engine import generate_transport_info
                transport_info = generate_transport_info(current_ingredients, per_ingredient_data) or {}
            except Exception:
                pass

            tox_detail = {}
            eco_detail = {}
            try:
                from src.mixture_additivity_classifier import classify_mixture, format_result_for_msds
                additivity_input = []
                for i, ing in enumerate(current_ingredients):
                    pid = per_ingredient_data[i] if i < len(per_ingredient_data) else {}
                    raw = pid.get("raw") or {}
                    sec2 = pid.get("section2") or {}
                    conc = str(ing.get("concentration") or "0").replace("%", "").strip() or "0"
                    try:
                        mp = float(conc)
                    except ValueError:
                        mp = 0.0
                    ghs_classification = []
                    for c in (raw.get("ghs_classification_list") or []):
                        if c and str(c).strip():
                            ghs_classification.append(str(c).strip())
                    for sx in (sec2.get("GHS危险性类别") or sec2.get("GHS分类") or "").replace("；", ";").replace("，", ",").split(";"):
                        if (sx or "").strip() and (sx or "").strip() not in ghs_classification:
                            ghs_classification.append((sx or "").strip())
                    h_from_raw = list(raw.get("h_codes") or [])
                    h_text_src = sec2.get("H代码") or sec2.get("危险性说明") or ""
                    if not h_text_src and sec2:
                        h_text_src = "\n".join(str(v) for v in sec2.values() if isinstance(v, str))
                    ph, _ = _extract_hp_codes_from_text(h_text_src)
                    h_codes = list(dict.fromkeys(h_from_raw + ph))
                    acute_toxicity = {
                        "oral_ld50": raw.get("ld50_oral"),
                        "dermal_ld50": raw.get("ld50_dermal"),
                        "inhalation_lc50": raw.get("lc50_inhalation"),
                    }
                    aquatic_classification = {"chronic": None, "m_factor": 1}
                    for ghs_class in ghs_classification:
                        if "Aquatic Chronic 1" in ghs_class or "类别1" in ghs_class:
                            aquatic_classification["chronic"] = 1
                            break
                        elif "Aquatic Chronic 2" in ghs_class or "类别2" in ghs_class:
                            aquatic_classification["chronic"] = 2
                            break
                        elif "Aquatic Chronic 3" in ghs_class or "类别3" in ghs_class:
                            aquatic_classification["chronic"] = 3
                            break
                    additivity_input.append({
                        "cas": (ing.get("cas_number") or "").strip(),
                        "name": (ing.get("english_name") or "").strip(),
                        "name_cn": (ing.get("chinese_name") or "").strip(),
                        "mass_percent": mp,
                        "ghs_classification": ghs_classification,
                        "h_codes": h_codes,
                        "acute_toxicity": acute_toxicity,
                        "aquatic_classification": aquatic_classification,
                    })
                if additivity_input and any(a.get("mass_percent", 0) > 0 for a in additivity_input):
                    additivity_result = classify_mixture(additivity_input)
                    formatted = format_result_for_msds(additivity_result)
                    tox_detail = formatted.get("tox_detail") or {}
                    eco_detail = formatted.get("eco_detail") or {}
            except Exception:
                pass

            # 统一混合物评估：第 2/11/12 部分、GHS 象形图和后续自动填写都使用
            # 这一个结果，不再把多个引擎的结论拼在一起。
            assessment = None
            try:
                from src.classification import assess_mixture, assessment_to_legacy
                assessment = assess_mixture(current_ingredients, per_ingredient_data)
                legacy = assessment_to_legacy(assessment)
                mixture_h = list(legacy.get("mixture_h_codes") or [])
                mixture_p = list(legacy.get("mixture_p_codes") or [])
                tox_detail = legacy.get("tox_detail") or {}
                eco_detail = legacy.get("eco_detail") or {}
                ghs_classification_text = "; ".join(
                    t for t in (assessment.label.classification_texts or []) if t
                )
                all_pictogram_codes = list(assessment.label.pictograms or [])
                ghs_pictogram_paths = []
                project_pictograms = Path(__file__).resolve().parent.parent.parent / "pictograms"
                try:
                    from src.ghs_pictogram_paths import get_pictogram_png_path
                    for code in all_pictogram_codes:
                        p = get_pictogram_png_path(project_pictograms, code)
                        if p is not None:
                            path_str = str(p)
                            if path_str not in ghs_pictogram_paths:
                                ghs_pictogram_paths.append(path_str)
                except ImportError:
                    for code in all_pictogram_codes:
                        p = project_pictograms / f"{code}.png"
                        if p.exists():
                            path_str = str(p)
                            if path_str not in ghs_pictogram_paths:
                                ghs_pictogram_paths.append(path_str)
                ghs_list = list(legacy.get("ghs_classification") or [])
                try:
                    from src.oel_service import build_oel_rows
                    oel_rows = build_oel_rows(current_ingredients, self.oel_prefetch)
                    assessment.oel_rows = oel_rows
                except Exception:
                    oel_rows = []
                try:
                    from src.transport_service import build_transport_info
                    preferred_un = ""
                    if len(current_ingredients) == 1 and per_ingredient_data:
                        preferred_un = str((per_ingredient_data[0].get("raw") or {}).get("un_number") or "")
                    transport_info = build_transport_info(
                        assessment, current_ingredients, per_ingredient_data,
                        preferred_un=preferred_un,
                    )
                    assessment.transport = transport_info
                except Exception as ex:
                    _log.exception("统一运输评估失败")
                    retrieve_warnings.append(f"统一运输评估失败：{type(ex).__name__}: {ex}")
                if assessment.warnings:
                    retrieve_warnings.extend(assessment.warnings)
            except Exception as ex:
                _log.exception("统一混合物评估失败")
                retrieve_warnings.append(f"统一混合物评估失败：{type(ex).__name__}: {ex}")

            result = {
                "h_codes": all_h,
                "p_codes": all_p,
                "ghs_classification": list(dict.fromkeys(ghs_list)),
                "ingredients": current_ingredients,
                "per_ingredient_data": per_ingredient_data,
                "mixture_h_codes": mixture_h,
                "mixture_p_codes": mixture_p,
                "oel_rows": oel_rows,
                "ghs_classification_text": ghs_classification_text,
                "ghs_pictogram_paths": ghs_pictogram_paths,
                "ghs_pictogram_codes": all_pictogram_codes,
                "transport_info": transport_info,
                "tox_detail": tox_detail,
                "eco_detail": eco_detail,
                "retrieve_warnings": retrieve_warnings,
                "assessment": assessment,
            }
            self.progress.emit(total_phases, total_phases, "完成")
            self.finished.emit(True, result, "")
        except Exception as e:
            _log.exception("RetrieveWorker 检索异常")
            self.finished.emit(False, None, str(e))


class AutoRetrieveDialog(QDialog):
    """自动检索和自动填写：开始检索、展示 H/P、混合物 H/P、OEL、GHS 象形图、毒理学/生态/运输、执行自动填写"""

    def __init__(self, main_window: "MSDSMainWindow", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._main = main_window
        self._ingredient_manager = getattr(main_window, "_ingredient_manager", None)
        self.setWindowTitle("自动检索和自动填写")
        self.setMinimumSize(760, 680)
        self.resize(800, 750)
        self.setWindowModality(Qt.NonModal)
        self._worker = None
        self._dialog_closed = False  # 关闭后不再在 _on_retrieve_done 中访问控件，避免 C++ 对象已删除
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; }")
        content = QWidget()
        content_layout = QVBoxLayout(content)
        scroll.setWidget(content)

        prog_group = QGroupBox("检索进度")
        prog_layout = QVBoxLayout(prog_group)
        self._progress_label = QLabel("点击「开始检索」后在此显示进度；窗口可最小化，主界面可继续操作。")
        self._progress_label.setWordWrap(True)
        prog_layout.addWidget(self._progress_label)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 1)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        prog_layout.addWidget(self._progress_bar)
        self._cancel_retrieve_btn = QPushButton("取消检索")
        self._cancel_retrieve_btn.setStyleSheet("background: #b45309; color: white; border: none; padding: 8px 16px;")
        self._cancel_retrieve_btn.setCursor(Qt.PointingHandCursor)
        self._cancel_retrieve_btn.setVisible(False)
        self._cancel_retrieve_btn.clicked.connect(self._on_cancel_retrieve)
        prog_layout.addWidget(self._cancel_retrieve_btn)
        content_layout.addWidget(prog_group)

        steps = QGroupBox("第一步：检索步骤")
        steps_layout = QVBoxLayout(steps)
        steps_layout.addWidget(QLabel(
            "首选：本地危险化学品信息表（含 GHS/H/P 或映射）\n"
            "次选：PubChem PUG VIEW（Safety and Hazards，ECHA 来源优先）\n"
            "三选：chemicals 库（物理估算）\n"
            "兜底：chemicals 库（补物理性质）\n"
            "校验：ECHA CLP（仅补全缺失 GHS/H/P）"
        ))
        content_layout.addWidget(steps)

        result_group = QGroupBox("检索结果：H 代码 / P 代码")
        result_layout = QVBoxLayout(result_group)
        hp_row = QHBoxLayout()
        hp_row.addWidget(QLabel("H 代码（单组份并集）"))
        self._h_text = QTextEdit()
        self._h_text.setReadOnly(True)
        self._h_text.setMaximumHeight(100)
        hp_row.addWidget(self._h_text, 1)
        hp_row.addWidget(QLabel("P 代码（单组份并集）"))
        self._p_text = QTextEdit()
        self._p_text.setReadOnly(True)
        self._p_text.setMaximumHeight(100)
        hp_row.addWidget(self._p_text, 1)
        result_layout.addLayout(hp_row)
        result_layout.addWidget(QLabel("混合物级 H 代码"))
        self._mix_h_text = QTextEdit()
        self._mix_h_text.setReadOnly(True)
        self._mix_h_text.setMaximumHeight(80)
        result_layout.addWidget(self._mix_h_text)
        result_layout.addWidget(QLabel("混合物级 P 代码"))
        self._mix_p_text = QTextEdit()
        self._mix_p_text.setReadOnly(True)
        self._mix_p_text.setMaximumHeight(80)
        result_layout.addWidget(self._mix_p_text)
        content_layout.addWidget(result_group)

        oel_group = QGroupBox("职业接触限值列表")
        oel_layout = QVBoxLayout(oel_group)
        self._oel_table = QTableWidget()
        self._oel_table.setColumnCount(7)
        self._oel_table.setHorizontalHeaderLabels(["组分名称", "CAS No.", "标准来源", "类型", "限值", "临界效应", "备注"])
        self._oel_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._oel_table.setMaximumHeight(120)
        oel_layout.addWidget(self._oel_table)
        content_layout.addWidget(oel_group)

        ghs_group = QGroupBox("GHS 分类与象形图")
        ghs_layout = QHBoxLayout(ghs_group)
        left_frame = QFrame()
        left_frame.setStyleSheet("QFrame { border: 1px solid #e2e8f0; border-radius: 4px; }")
        left_layout = QVBoxLayout(left_frame)
        left_layout.addWidget(QLabel("GHS 分类"))
        self._ghs_text = QTextEdit()
        self._ghs_text.setReadOnly(True)
        self._ghs_text.setMinimumHeight(80)
        self._ghs_text.setMaximumHeight(120)
        left_layout.addWidget(self._ghs_text)
        ghs_layout.addWidget(left_frame, 1)
        right_frame = QFrame()
        right_frame.setStyleSheet("QFrame { border: 1px solid #e2e8f0; border-radius: 4px; }")
        right_layout = QVBoxLayout(right_frame)
        right_layout.addWidget(QLabel("象形图"))
        self._ghs_pictogram_container = QFrame()
        self._ghs_pictogram_layout = QHBoxLayout(self._ghs_pictogram_container)
        self._ghs_pictogram_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        right_layout.addWidget(self._ghs_pictogram_container)
        ghs_layout.addWidget(right_frame, 1)
        content_layout.addWidget(ghs_group)

        tox_eco = QHBoxLayout()
        tox_group = QGroupBox("急性毒性（计算输出）")
        self._tox_text = QTextEdit()
        self._tox_text.setReadOnly(True)
        self._tox_text.setMaximumHeight(80)
        tox_layout = QVBoxLayout(tox_group)
        tox_layout.addWidget(self._tox_text)
        tox_eco.addWidget(tox_group, 1)
        eco_group = QGroupBox("生态毒性（计算输出）")
        self._eco_text = QTextEdit()
        self._eco_text.setReadOnly(True)
        self._eco_text.setMaximumHeight(80)
        eco_layout = QVBoxLayout(eco_group)
        eco_layout.addWidget(self._eco_text)
        tox_eco.addWidget(eco_group, 1)
        content_layout.addLayout(tox_eco)

        transport_group = QGroupBox("运输信息")
        self._transport_text = QTextEdit()
        self._transport_text.setReadOnly(True)
        self._transport_text.setMaximumHeight(180)
        transport_layout = QVBoxLayout(transport_group)
        transport_layout.addWidget(self._transport_text)
        content_layout.addWidget(transport_group)

        self._skip_cache_cb = QCheckBox("忽略缓存重新检索（曾失败时空结果可能已被缓存 7 天）")
        self._skip_cache_cb.setChecked(False)
        content_layout.addWidget(self._skip_cache_cb)
        self._diag_label = QLabel(
            "提示：需能访问 PubChem；ECHA 接口不稳定仅作补全。若长期无 H/P，请勾选「忽略缓存」后重试。"
        )
        self._diag_label.setWordWrap(True)
        self._diag_label.setStyleSheet("color: #64748b; font-size: 11px;")
        content_layout.addWidget(self._diag_label)

        btn_layout = QHBoxLayout()
        self._retrieve_btn = QPushButton("开始检索")
        self._retrieve_btn.setStyleSheet("background: #3b82f6; color: white; border: none; padding: 10px 24px;")
        self._retrieve_btn.setCursor(Qt.PointingHandCursor)
        self._retrieve_btn.clicked.connect(self._on_retrieve)
        btn_layout.addWidget(self._retrieve_btn)
        self._fill_btn = QPushButton("执行自动填写")
        self._fill_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 10px 24px;")
        self._fill_btn.setCursor(Qt.PointingHandCursor)
        self._fill_btn.clicked.connect(self._on_fill)
        btn_layout.addWidget(self._fill_btn)
        btn_layout.addStretch()
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 10px 24px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self._on_close_clicked)
        btn_layout.addWidget(close_btn)
        content_layout.addLayout(btn_layout)

        layout.addWidget(scroll)

    def _on_close_clicked(self):
        self.close()

    def _stop_worker_or_hand_off(self) -> None:
        """关闭窗口时：若线程仍在跑则 requestInterruption 并由主窗口持有线程直至结束，避免 QThread 被回收闪退。"""
        w = self._worker
        if not w:
            return
        try:
            w.finished.disconnect(self._on_retrieve_done)
        except (TypeError, RuntimeError):
            pass
        try:
            w.progress.disconnect(self._on_worker_progress)
        except (TypeError, RuntimeError):
            pass
        if w.isRunning():
            w.requestInterruption()
            self._worker = None
            self._main._register_orphan_auto_retrieve_worker(w)
        else:
            w.deleteLater()
            self._worker = None

    def closeEvent(self, event):
        """关闭时断开 worker 回调并标记已关闭，避免检索完成后访问已销毁的控件。"""
        self._dialog_closed = True
        self._stop_worker_or_hand_off()
        super().closeEvent(event)

    def reject(self):
        """Escape 或取消时同样断开 worker，避免检索完成后访问已销毁的控件。"""
        self._dialog_closed = True
        self._stop_worker_or_hand_off()
        super().reject()

    def _on_cancel_retrieve(self):
        if self._worker and self._worker.isRunning():
            self._worker.requestInterruption()
            self._progress_label.setText("正在取消…")
            self._cancel_retrieve_btn.setEnabled(False)

    def _on_worker_progress(self, done: int, total: int, msg: str):
        if getattr(self, "_dialog_closed", False):
            return
        try:
            self._progress_bar.setVisible(True)
            self._progress_bar.setMaximum(max(1, total))
            self._progress_bar.setValue(min(done, total))
            self._progress_label.setText(msg)
        except RuntimeError:
            pass

    def _build_oel_prefetch(self, ingredients: List[Dict]) -> List[Dict[str, Any]]:
        """在主线程预查 GBZ/EH40 OEL，避免工作线程访问 main_window。"""
        out: List[Dict[str, Any]] = []
        gbz_db = getattr(self._main, "oel_gbz_db", None)
        eh40_db = getattr(self._main, "oel_eh40_db", None)
        for ing in ingredients:
            cas = (ing.get("cas_number") or "").strip()
            component_name = (ing.get("chinese_name") or ing.get("english_name") or "").strip()
            id_ = cas or component_name or (ing.get("english_name") or ing.get("chinese_name") or "").strip()
            gbz_rows: List = []
            eh40_rows: List = []
            if gbz_db and id_:
                try:
                    gbz_rows = list(gbz_db.get_oel_rows_by_cas(cas or id_, component_name) or [])
                except Exception:
                    gbz_rows = []
            if eh40_db and id_:
                try:
                    eh40_rows = list(eh40_db.get_oel_rows_by_cas(cas or id_, component_name) or [])
                except Exception:
                    eh40_rows = []
            out.append({"gbz_rows": gbz_rows, "eh40_rows": eh40_rows})
        return out

    def _on_retrieve(self):
        ingredients = self._ingredient_manager.get_all() if self._ingredient_manager else []
        identifiers = []
        for ing in ingredients:
            cas = (ing.get("cas_number") or "").strip()
            if cas:
                identifiers.append(cas)
            else:
                name = (ing.get("english_name") or ing.get("chinese_name") or "").strip()
                if name:
                    identifiers.append(name)
        if not identifiers:
            QMessageBox.warning(self, "警告", "成分列表中无有效 CAS 号或化学名称！")
            return
        prev = self._worker
        if prev is not None:
            if prev.isRunning():
                prev.requestInterruption()
                prev.wait(120_000)
            prev.deleteLater()
            self._worker = None
        ow = getattr(self._main, "_auto_retrieve_worker", None)
        if ow is not None and ow.isRunning():
            ow.requestInterruption()
            ow.wait(120_000)
            ow.deleteLater()
            self._main._auto_retrieve_worker = None

        oel_prefetch = self._build_oel_prefetch(ingredients)
        self._retrieve_btn.setEnabled(False)
        self._retrieve_btn.setText("检索中...")
        self._fill_btn.setEnabled(False)
        self._progress_bar.setVisible(True)
        self._progress_bar.setMaximum(max(1, len(identifiers)))
        self._progress_bar.setValue(0)
        self._progress_label.setText("准备检索…")
        self._cancel_retrieve_btn.setVisible(True)
        self._cancel_retrieve_btn.setEnabled(True)

        self._worker = RetrieveWorker(
            identifiers,
            ingredients,
            oel_prefetch,
            use_cache=not self._skip_cache_cb.isChecked(),
        )
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.finished.connect(self._on_retrieve_done)
        self._worker.start()

    def _on_retrieve_done(self, success: bool, result: Optional[Dict], error_msg: str):
        w = self._worker
        if w:
            try:
                w.progress.disconnect(self._on_worker_progress)
            except (TypeError, RuntimeError):
                pass
            w.deleteLater()
            self._worker = None
        try:
            if getattr(self, "_dialog_closed", False):
                return
        except RuntimeError:
            return
        try:
            self._retrieve_btn.setEnabled(True)
            self._retrieve_btn.setText("开始检索")
            self._fill_btn.setEnabled(True)
            self._progress_bar.setVisible(False)
            self._cancel_retrieve_btn.setVisible(False)
            self._cancel_retrieve_btn.setEnabled(True)
            self._progress_label.setText("点击「开始检索」后在此显示进度；窗口可最小化，主界面可继续操作。")
        except RuntimeError:
            pass
        if not success:
            try:
                if (error_msg or "").strip() == "已取消":
                    QMessageBox.information(self, "已取消", "检索已取消。")
                else:
                    QMessageBox.critical(self, "检索失败", error_msg or "检索过程发生未知错误。")
            except RuntimeError:
                pass
            return
        self._main._auto_retrieve_dialog_result = result
        QTimer.singleShot(0, partial(self._apply_retrieve_result, success, result, error_msg))

    def _apply_retrieve_result(self, success: bool, result: Optional[Dict], error_msg: str):
        """延后更新 UI，避免信号槽上下文中控件失效；每项更新单独 try/except 防止单点失败影响整体。"""
        if getattr(self, "_dialog_closed", False):
            return
        if not result:
            return
        warns = list(result.get("retrieve_warnings") or [])
        all_h = result.get("h_codes") or []
        all_p = result.get("p_codes") or []
        mix_h = result.get("mixture_h_codes") or []
        mix_p = result.get("mixture_p_codes") or []
        try:
            from src.auto_fill import extract_hp_codes_only, format_h_statements, format_p_statements
            all_h = extract_hp_codes_only(list(all_h), kind="H")
            all_p = extract_hp_codes_only(list(all_p), kind="P")
            mix_h = extract_hp_codes_only(list(mix_h), kind="H")
            mix_p = extract_hp_codes_only(list(mix_p), kind="P")
        except ImportError:
            format_h_statements = format_p_statements = None  # type: ignore
        try:
            if format_h_statements and format_p_statements:
                h_str = format_h_statements(all_h)
                p_str = format_p_statements(all_p)
            else:
                raise RuntimeError("auto_fill unavailable")
        except Exception:
            h_str = "\n".join(str(x) for x in all_h)
            p_str = "\n".join(str(x) for x in all_p)
        if all_h and not (h_str or "").strip():
            h_str = "\n".join(str(x) for x in all_h)
        if all_p and not (p_str or "").strip():
            p_str = "\n".join(str(x) for x in all_p)

        def _has_cjk(text: str) -> bool:
            return bool(re.search(r"[\u4e00-\u9fff]", text or ""))

        hp_diag: List[str] = []
        if all_h and (h_str or "").strip() and not _has_cjk(h_str) and re.search(r"[A-Za-z]", h_str):
            hp_diag.append(
                "H 语句格式化后仍以英文为主：已过滤非代码文本，请确认 hpstatements-zh.json 可加载。"
            )
        if all_p and (p_str or "").strip() and not _has_cjk(p_str) and re.search(r"[A-Za-z]", p_str):
            hp_diag.append(
                "P 语句格式化后仍以英文为主：已过滤非代码文本，请确认 hpstatements-zh.json 可加载。"
            )
        if hp_diag:
            warns.extend(hp_diag)
        ghs_display = result.get("ghs_classification_text") or ""
        try:
            from src.ghs_classification_zh import format_ghs_classifications_zh
            ghs_en = result.get("ghs_classification") or []
            if ghs_en:
                ghs_display = format_ghs_classifications_zh(list(ghs_en))
            elif ghs_display:
                ghs_display = format_ghs_classifications_zh(
                    [ln.strip() for ln in re.split(r"[\n;；]", ghs_display) if ln.strip()]
                )
            if ghs_display and not _has_cjk(ghs_display) and re.search(r"[A-Za-z]", ghs_display):
                warns.append(
                    "GHS 分类仍以英文为主：请确认 ghs_classification_zh 映射可加载。"
                )
        except ImportError:
            pass
        try:
            base_hint = (
                "提示：需能访问 PubChem；ECHA 仅作补全。若长期无 H/P，可勾选「忽略缓存」后重试。"
            )
            self._diag_label.setText("\n".join(warns) if warns else base_hint)
        except RuntimeError:
            pass
        try:
            self._h_text.setPlainText(h_str or "（未检索到 H 代码）")
        except RuntimeError:
            pass
        try:
            self._p_text.setPlainText(p_str or "（未检索到 P 代码）")
        except RuntimeError:
            pass
        try:
            if not format_h_statements or not format_p_statements:
                raise RuntimeError("auto_fill unavailable")
            mix_h_str = format_h_statements(mix_h) if mix_h else "（未计算混合物级 H 代码）"
            mix_p_str = format_p_statements(mix_p) if mix_p else "（未计算混合物级 P 代码）"
        except Exception:
            mix_h_str = "\n".join(str(x) for x in mix_h) if mix_h else "（未计算混合物级 H 代码）"
            mix_p_str = "\n".join(str(x) for x in mix_p) if mix_p else "（未计算混合物级 P 代码）"
        try:
            self._mix_h_text.setPlainText(mix_h_str)
        except RuntimeError:
            pass
        try:
            self._mix_p_text.setPlainText(mix_p_str)
        except RuntimeError:
            pass
        oel_rows = result.get("oel_rows") or []
        try:
            self._oel_table.setRowCount(len(oel_rows))
            for row, r in enumerate(oel_rows):
                self._oel_table.setItem(row, 0, QTableWidgetItem(r.get("组分名称", "")))
                self._oel_table.setItem(row, 1, QTableWidgetItem(r.get("CAS No.", "")))
                self._oel_table.setItem(row, 2, QTableWidgetItem(r.get("标准来源", "")))
                self._oel_table.setItem(row, 3, QTableWidgetItem(r.get("类型", "")))
                self._oel_table.setItem(row, 4, QTableWidgetItem(r.get("限值", "")))
                self._oel_table.setItem(row, 5, QTableWidgetItem(r.get("临界效应", "")))
                self._oel_table.setItem(row, 6, QTableWidgetItem(r.get("备注", "")))
        except RuntimeError:
            pass
        try:
            self._ghs_text.setPlainText(ghs_display or "（无 GHS 分类）")
        except RuntimeError:
            pass
        ghs_paths = result.get("ghs_pictogram_paths") or []
        try:
            while self._ghs_pictogram_layout.count():
                item = self._ghs_pictogram_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            for path in ghs_paths:
                path = (path or "").strip()
                if path and Path(path).exists():
                    try:
                        pix = _pixmap_from_pictogram_path(path)
                        if pix is not None and not pix.isNull():
                            lbl = QLabel()
                            lbl.setPixmap(pix.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                            self._ghs_pictogram_layout.addWidget(lbl)
                    except Exception:
                        pass
        except RuntimeError:
            pass
        tox_detail = result.get("tox_detail") or {}
        tox_lines = []
        for route in ["oral", "dermal", "inhalation"]:
            d = tox_detail.get(route)
            if d and d.get("summary_text"):
                tox_lines.append(d["summary_text"])
        try:
            self._tox_text.setPlainText("\n".join(tox_lines) if tox_lines else "未计算或无有效成分/浓度数据。")
        except RuntimeError:
            pass
        eco_detail = result.get("eco_detail") or {}
        eco_lines = []
        for key in ("aquatic_acute", "aquatic_chronic"):
            item = eco_detail.get(key)
            if isinstance(item, dict) and item.get("summary_text"):
                eco_lines.append(item["summary_text"])
        eco_str = "\n".join(eco_lines) if eco_lines else "未计算或无有效数据。"
        try:
            self._eco_text.setPlainText(eco_str)
        except RuntimeError:
            pass
        transport_info = result.get("transport_info") or {}
        labels = transport_info.get("包装标志") or []
        labels_str = ", ".join(str(x) for x in labels if x) if isinstance(labels, (list, tuple)) else str(labels) if labels else "无资料"
        transport_status = {
            "confirmed": "已由混合物实测/完整数据确认",
            "provisional": "暂定/需人工核对",
            "not_determinable": "数据不足，无法判定",
        }.get(str(transport_info.get("状态") or ""), str(transport_info.get("状态") or "未提供"))
        transport_lines = [
            f"状态: {transport_status}",
            f"联合国危险货物运输编号 (UN No.): {transport_info.get('UN编号', '无资料')}",
            f"联合国运输名称 (PSN): {transport_info.get('运输名称', '无资料')}",
            f"PSN (English): {transport_info.get('运输名称英文', '无资料')}",
            f"联合国危险性分类 (Class/Sub-risk): {transport_info.get('运输危险类别', '无资料')}",
            f"包装类别 (PG): {transport_info.get('包装类别', '无资料')}",
            f"包装标志 (Labels): {labels_str}",
            f"包装方法 (IATA): {transport_info.get('IATA包装说明', '无资料')}",
            f"包装方法 (IMDG): {transport_info.get('IMDG信息', '无资料')}",
        ]
        for note in list(transport_info.get("假设") or []):
            transport_lines.append(f"假设/限制: {note}")
        try:
            self._transport_text.setPlainText("\n".join(transport_lines))
        except RuntimeError:
            pass
        try:
            QMessageBox.information(
                self, "完成",
                f"已检索 {len(result.get('ingredients') or [])} 个成分，汇总 H 代码 {len(all_h)} 条、P 代码 {len(all_p)} 条；"
                f"混合物级 H {len(mix_h)} 条、P {len(mix_p)} 条；职业接触限值 {len(oel_rows)} 条；GHS 象形图 {len(ghs_paths)} 个。"
            )
        except RuntimeError:
            pass

    def _on_fill(self):
        if not getattr(self._main, "_auto_retrieve_dialog_result", None):
            QMessageBox.warning(self, "提示", "请先点击「开始检索」完成检索后再执行自动填写。")
            return
        res = self._main._auto_retrieve_dialog_result
        ingredients = res.get("ingredients") or []
        try:
            from src.msds_section_generators import generate_full_msds_from_ingredients
            sections_data = generate_full_msds_from_ingredients(ingredients, res, options={})
            filled_parts = []
            for section_num, label_to_value in sections_data.items():
                idx = section_num - 1
                if idx < 0 or idx >= len(self._main._sections):
                    continue
                sec = self._main._sections[idx]
                for label_text, value in label_to_value.items():
                    if value:
                        self._main._fill_field_by_label(sec, label_text, str(value))
                filled_parts.append(str(section_num))
            self._main._fill_section2_pictograms(res.get("ghs_pictogram_paths") or [])
            if filled_parts:
                QMessageBox.information(self, "完成", f"已根据检索结果自动填写 MSDS 第 {', '.join(filled_parts)} 部分。")
            else:
                QMessageBox.warning(self, "提示", "当前未加载可填写部分界面，无法写入。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"自动填写时出错：{e}")
