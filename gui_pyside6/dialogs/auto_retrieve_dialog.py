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
    QApplication,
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
    QComboBox,
    QSplitter,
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
        mixture_properties: Optional[Dict[str, Any]] = None,
        transport_mode: str = "road",
        oel_region: str = "",
        oel_source: str = "",
    ):
        super().__init__()
        self.identifiers = identifiers
        self.ingredients = ingredients
        self.oel_prefetch = oel_prefetch
        self.use_cache = use_cache
        self.mixture_properties = dict(mixture_properties or {})
        self.transport_mode = str(transport_mode or "road")
        self.oel_region = str(oel_region or "")
        self.oel_source = str(oel_source or "")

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
            self.progress.emit(n_ids, total_phases, "计算统一混合物评估…")
            mixture_h, mixture_p = [], []
            oel_rows = []
            exposure_rows = []
            ghs_classification_text = ""
            ghs_pictogram_paths = []
            all_pictogram_codes = []
            transport_info = {}
            tox_detail = {}
            eco_detail = {}
            project_pictograms = Path(__file__).resolve().parent.parent.parent / "pictograms"

            # 统一混合物评估：第 2/11/12 部分、GHS 象形图和后续自动填写都使用
            # 这一个结果，不再把多个引擎的结论拼在一起。
            assessment = None
            try:
                from src.classification import assess_mixture, assessment_to_legacy
                assessment = assess_mixture(
                    current_ingredients, per_ingredient_data,
                    mixture_properties=self.mixture_properties or None,
                )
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
                    oel_rows = build_oel_rows(
                        current_ingredients, self.oel_prefetch,
                        region=self.oel_region or None,
                        source=self.oel_source or None,
                    )
                    from src.oel_service import oel_row_has_value
                    # 只保留真正有限值的组分 OEL；无资料占位不能进入第8部分。
                    oel_rows = [r for r in oel_rows if oel_row_has_value(r)]
                    assessment.oel_rows = oel_rows
                except Exception:
                    oel_rows = []
                try:
                    from src.exposure_data import build_exposure_rows
                    exposure_rows = build_exposure_rows(current_ingredients, self.oel_prefetch)
                    assessment.exposure_rows = exposure_rows
                except Exception:
                    exposure_rows = []
                try:
                    from src.transport_service import build_transport_info
                    preferred_un = ""
                    if len(current_ingredients) == 1 and per_ingredient_data:
                        preferred_un = str((per_ingredient_data[0].get("raw") or {}).get("un_number") or "")
                    transport_info = build_transport_info(
                        assessment, current_ingredients, per_ingredient_data,
                        mixture_properties=self.mixture_properties or None,
                        preferred_un=preferred_un,
                        mode=self.transport_mode,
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
                "exposure_rows": exposure_rows,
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
        # 非模态独立窗口：打开时置前，但不阻断主窗口或其他窗口操作。
        self.setModal(False)
        self.setWindowModality(Qt.NonModal)
        self.setSizeGripEnabled(True)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None and avail.width() > 0 and avail.height() > 0:
            target_w = min(1600, max(640, avail.width() - 40))
            target_h = min(1000, max(500, avail.height() - 40))
            min_w = min(760, max(640, avail.width() - 40))
            min_h = min(560, max(460, avail.height() - 40))
        else:
            target_w, target_h, min_w, min_h = 1480, 900, 760, 560
        self.setMinimumSize(min_w, min_h)
        self.resize(target_w, target_h)
        self._worker = None
        self._dialog_closed = False  # 关闭后不再在 _on_retrieve_done 中访问控件，避免 C++ 对象已删除
        self._review_report = None
        self._review_confirmed = False
        self._review_note = ""
        self._transport_comparison = None
        self._build_ui()

    def _build_ui(self):
        """两栏布局：左侧检索进度/审核/检索操作，右侧自动检索结果。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        self._splitter = splitter

        # ---------- 左栏：检索进度 + 第一步 + 审核签核 + 检索操作 ----------
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setMinimumWidth(330)
        left_content = QWidget()
        left_layout = QVBoxLayout(left_content)
        left_layout.setContentsMargins(0, 0, 10, 0)
        left_layout.setSpacing(10)
        left_scroll.setWidget(left_content)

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

        # 忽略缓存与检索操作移到检索进度内
        self._skip_cache_cb = QCheckBox("忽略缓存重新检索（曾失败时空结果可能已被缓存 7 天）")
        self._skip_cache_cb.setChecked(False)
        prog_layout.addWidget(self._skip_cache_cb)
        self._diag_label = QLabel(
            "提示：需能访问 PubChem；ECHA 接口不稳定仅作补全。若长期无 H/P，请勾选「忽略缓存」后重试。"
        )
        self._diag_label.setWordWrap(True)
        self._diag_label.setStyleSheet("color: #64748b; font-size: 11px;")
        prog_layout.addWidget(self._diag_label)

        btn_layout = QHBoxLayout()
        self._retrieve_btn = QPushButton("开始检索")
        self._retrieve_btn.setStyleSheet("background: #3b82f6; color: white; border: none; padding: 10px 24px;")
        self._retrieve_btn.setCursor(Qt.PointingHandCursor)
        self._retrieve_btn.clicked.connect(self._on_retrieve)
        btn_layout.addWidget(self._retrieve_btn)
        self._fill_all_btn = QPushButton("一键填写全部 MSDS")
        self._fill_all_btn.setStyleSheet("background: #0d9488; color: white; border: none; padding: 10px 18px;")
        self._fill_all_btn.setCursor(Qt.PointingHandCursor)
        self._fill_all_btn.setToolTip("使用检索结果、企业配置、产品信息和理化性质，一次填写 16 个部分")
        self._fill_all_btn.clicked.connect(self._on_fill_all)
        btn_layout.addWidget(self._fill_all_btn)
        prog_layout.addLayout(btn_layout)

        second_btn_layout = QHBoxLayout()
        self._fill_btn = QPushButton("仅填入检索结果")
        self._fill_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 10px 24px;")
        self._fill_btn.setCursor(Qt.PointingHandCursor)
        self._fill_btn.setToolTip("只填写由自动检索得到的 MSDS 部分，不修改企业信息、产品名称、理化性质和第三部分")
        self._fill_btn.clicked.connect(self._on_fill)
        second_btn_layout.addWidget(self._fill_btn)
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 10px 24px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self._on_close_clicked)
        second_btn_layout.addWidget(close_btn)
        prog_layout.addLayout(second_btn_layout)

        # 审核与签核移到检索进度内
        review_group = QGroupBox("审核与签核")
        review_layout = QVBoxLayout(review_group)
        self._review_text = QTextEdit()
        self._review_text.setReadOnly(True)
        self._review_text.setMaximumHeight(110)
        review_layout.addWidget(self._review_text)
        self._review_ack_cb = QCheckBox("我已核对上述评估、运输和来源限制，并确认以当前数据生成 SDS")
        review_layout.addWidget(self._review_ack_cb)
        self._review_confirm_btn = QPushButton("确认审核")
        self._review_confirm_btn.clicked.connect(self._on_confirm_review)
        review_layout.addWidget(self._review_confirm_btn)
        prog_layout.addWidget(review_group)
        left_layout.addWidget(prog_group)

        steps = QGroupBox("第一步：检索步骤")
        steps_layout = QVBoxLayout(steps)
        steps_label = QLabel(
            "首选：本地危险化学品信息表（含 GHS/H/P 或映射）\n"
            "次选：PubChem PUG VIEW（Safety and Hazards，ECHA 来源优先）\n"
            "三选：chemicals 库（物理估算）\n"
            "兜底：chemicals 库（补物理性质）\n"
            "校验：ECHA CLP（仅补全缺失 GHS/H/P）"
        )
        steps_label.setWordWrap(True)
        steps_layout.addWidget(steps_label)
        left_layout.addWidget(steps)
        left_layout.addStretch(1)

        # ---------- 右栏：解锁结果 ----------
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_content = QWidget()
        right_layout = QVBoxLayout(right_content)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(10)
        right_scroll.setWidget(right_content)
        result_header = QLabel("解锁结果")
        result_header.setStyleSheet("font-size: 15px; font-weight: bold; color: #0f172a;")
        right_layout.addWidget(result_header)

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
        right_layout.addWidget(result_group)

        oel_group = QGroupBox("职业接触限值列表")
        oel_layout = QVBoxLayout(oel_group)
        region_row = QHBoxLayout()
        region_row.addWidget(QLabel("区域筛选："))
        self._oel_region_cb = QComboBox()
        for label, value in (("全部", ""), ("中国", "中国"), ("英国", "英国"), ("美国", "美国"), ("欧盟", "欧盟"), ("国际/国外", "国际/国外")):
            self._oel_region_cb.addItem(label, value)
        region_row.addWidget(self._oel_region_cb)
        region_row.addWidget(QLabel("来源："))
        self._oel_source_cb = QComboBox()
        for label, value in (
            ("全部", ""), ("OSHA PEL", "OSHA PEL"), ("Cal/OSHA PEL", "Cal/OSHA PEL"),
            ("NIOSH REL", "NIOSH REL"), ("ACGIH TLV", "ACGIH TLV"),
            ("GBZ 2.1-2019", "GBZ 2.1-2019"), ("EH40", "EH40"), ("EU IOELV", "EU IOELV"),
        ):
            self._oel_source_cb.addItem(label, value)
        region_row.addWidget(self._oel_source_cb)
        region_row.addStretch()
        oel_layout.addLayout(region_row)
        self._oel_table = QTableWidget()
        self._oel_table.setColumnCount(8)
        self._oel_table.setHorizontalHeaderLabels(["组分名称", "CAS No.", "区域", "标准来源", "类型", "限值", "临界效应", "备注"])
        self._oel_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._oel_table.setMaximumHeight(120)
        oel_layout.addWidget(self._oel_table)
        right_layout.addWidget(oel_group)

        exposure_group = QGroupBox("DNEL / PNEC 暴露数据")
        exposure_layout = QVBoxLayout(exposure_group)
        self._exposure_table = QTableWidget()
        self._exposure_table.setColumnCount(7)
        self._exposure_table.setHorizontalHeaderLabels(
            ["组分名称", "CAS No.", "数据类型", "终点", "数值", "单位", "来源"]
        )
        self._exposure_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._exposure_table.setMaximumHeight(100)
        exposure_layout.addWidget(self._exposure_table)
        right_layout.addWidget(exposure_group)

        ghs_group = QGroupBox("GHS 分类与象形图")
        ghs_layout = QHBoxLayout(ghs_group)
        left_frame = QFrame()
        left_frame.setStyleSheet("QFrame { border: 1px solid #e2e8f0; border-radius: 4px; }")
        ghs_left_layout = QVBoxLayout(left_frame)
        ghs_left_layout.addWidget(QLabel("GHS 分类"))
        self._ghs_text = QTextEdit()
        self._ghs_text.setReadOnly(True)
        self._ghs_text.setMinimumHeight(80)
        self._ghs_text.setMaximumHeight(120)
        ghs_left_layout.addWidget(self._ghs_text)
        ghs_layout.addWidget(left_frame, 1)
        right_frame = QFrame()
        right_frame.setStyleSheet("QFrame { border: 1px solid #e2e8f0; border-radius: 4px; }")
        right_layout_ghs = QVBoxLayout(right_frame)
        right_layout_ghs.addWidget(QLabel("象形图"))
        self._ghs_pictogram_container = QFrame()
        self._ghs_pictogram_layout = QHBoxLayout(self._ghs_pictogram_container)
        self._ghs_pictogram_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        right_layout_ghs.addWidget(self._ghs_pictogram_container)
        ghs_layout.addWidget(right_frame, 1)
        right_layout.addWidget(ghs_group)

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
        right_layout.addLayout(tox_eco)

        transport_group = QGroupBox("运输信息")
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("运输方式："))
        self._transport_mode_cb = QComboBox()
        for label, value in (("道路", "road"), ("铁路", "rail"), ("海运", "sea"), ("空运", "air"), ("ADR（欧洲道路）", "adr")):
            self._transport_mode_cb.addItem(label, value)
        mode_row.addWidget(self._transport_mode_cb)
        self._transport_compare_btn = QPushButton("比较多模式")
        self._transport_compare_btn.clicked.connect(self._on_compare_transport_modes)
        mode_row.addWidget(self._transport_compare_btn)
        mode_row.addStretch()
        self._transport_text = QTextEdit()
        self._transport_text.setReadOnly(True)
        self._transport_text.setMaximumHeight(180)
        transport_layout = QVBoxLayout(transport_group)
        transport_layout.addLayout(mode_row)
        transport_layout.addWidget(self._transport_text)
        self._transport_missing_label = QLabel("")
        self._transport_missing_label.setWordWrap(True)
        transport_layout.addWidget(self._transport_missing_label)
        self._physical_data_btn = QPushButton("补充混合物试验数据")
        self._physical_data_btn.setCursor(Qt.PointingHandCursor)
        self._physical_data_btn.clicked.connect(self._on_edit_physical_data)
        transport_layout.addWidget(self._physical_data_btn)
        self._transport_compare_text = QTextEdit()
        self._transport_compare_text.setReadOnly(True)
        self._transport_compare_text.setMaximumHeight(170)
        self._transport_compare_text.setPlaceholderText("点击「比较多模式」生成道路 / ADR / 海运对比与审计指纹")
        transport_layout.addWidget(self._transport_compare_text)
        right_layout.addWidget(transport_group)
        right_layout.addStretch(1)

        splitter.addWidget(left_scroll)
        splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([520, 920])
        root.addWidget(splitter)

    def _apply_default_split_sizes(self) -> None:
        """首次显示后按实际宽度分配左右栏，确保左栏审核提示和按钮完整可见。"""
        try:
            splitter = getattr(self, "_splitter", None)
            if splitter is None:
                return
            total = splitter.width()
            if total <= 0:
                QTimer.singleShot(0, self._apply_default_split_sizes)
                return
            if total < 900:
                left = max(320, int(total * 0.42))
            else:
                left = min(600, max(520, int(total * 0.38)))
                try:
                    content = splitter.widget(0).widget()
                    needed = content.sizeHint().width() if content is not None else 0
                    left = min(600, max(left, needed + 24))
                except Exception:
                    pass
            right = max(320, total - left)
            if left + right > total:
                left = max(280, total - right)
            splitter.setSizes([left, right])
            self._split_initialized = True
        except RuntimeError:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_split_initialized", False):
            # show 之前 splitter 可能还没有最终宽度；下一次事件循环再设置一次。
            QTimer.singleShot(0, self._apply_default_split_sizes)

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

    def _collect_mixture_properties(self) -> Dict[str, Any]:
        """读取第 9 节当前表单中的混合物/产品实测闪点、沸点等。

        只有用户在当前产品表单中明确填写了这些实测值时，才作为混合物
        物理试验输入；成分最低值不会被当作混合物实测值。
        """
        try:
            fd = self._main.collect_form_data() if hasattr(self._main, "collect_form_data") else {}
        except Exception:
            fd = {}
        items = ((fd.get("sections") or {}).get("section9") or []) if isinstance(fd, dict) else []
        # 物理试验数据窗口中的显式数据优先；第 9 节只补充未填写的闪点/沸点。
        props: Dict[str, Any] = dict(fd.get("physical_test_data") or {}) if isinstance(fd, dict) else {}
        for item in items:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label") or "").strip()
            value = str(item.get("value") or "").strip()
            if not value:
                continue
            if "闪点" in label and "flash_point_c" not in props:
                props["flash_point_c"] = value
            elif ("沸点" in label or "初沸点" in label) and "initial_boiling_point_c" not in props:
                props["initial_boiling_point_c"] = value
        try:
            from src.classification.inputs import mixture_properties_from_raw
            return mixture_properties_from_raw(props)
        except Exception:
            return props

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
        # 新检索即废弃旧结果/审核，失败或取消时不得重新暴露旧数据。
        if hasattr(self._main, "_auto_retrieve_dialog_result"):
            self._main._auto_retrieve_dialog_result = None
        self._review_confirmed = False
        self._review_report = None
        try:
            self._fill_btn.setEnabled(False)
            self._review_ack_cb.setChecked(False)
            self._review_ack_cb.setEnabled(False)
            self._review_text.clear()
        except RuntimeError:
            pass
        self._retrieve_revision = int(getattr(self._main, "_data_revision", 0))
        prev = self._worker
        if prev is not None:
            try:
                prev.finished.disconnect(self._on_retrieve_done)
                prev.progress.disconnect(self._on_worker_progress)
            except (TypeError, RuntimeError):
                pass
            if prev.isRunning():
                prev.requestInterruption()
                # 线程仍受主窗口 orphan 列表持有，结束后 deleteLater；这里不阻塞 GUI。
                if hasattr(self._main, "_register_orphan_worker"):
                    self._main._register_orphan_worker(prev)
            else:
                prev.deleteLater()
            self._worker = None
        ow = getattr(self._main, "_auto_retrieve_worker", None)
        if ow is not None and ow is not self._worker:
            if ow.isRunning():
                ow.requestInterruption()
                if hasattr(self._main, "_register_orphan_worker"):
                    self._main._register_orphan_worker(ow)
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
            mixture_properties=self._collect_mixture_properties(),
            transport_mode=str(self._transport_mode_cb.currentData() or "road"),
            oel_region=str(self._oel_region_cb.currentData() or ""),
            oel_source=str(self._oel_source_cb.currentData() or ""),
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
            self._fill_btn.setEnabled(bool(success))
            self._progress_bar.setVisible(False)
            self._cancel_retrieve_btn.setVisible(False)
            self._cancel_retrieve_btn.setEnabled(True)
            self._progress_label.setText("点击「开始检索」后在此显示进度；窗口可最小化，主界面可继续操作。")
        except RuntimeError:
            pass
        if not success or int(getattr(self._main, "_data_revision", 0)) != int(getattr(self, "_retrieve_revision", 0)):
            if hasattr(self._main, "_auto_retrieve_dialog_result"):
                self._main._auto_retrieve_dialog_result = None
            self._review_confirmed = False
            self._review_report = None
            try:
                self._fill_btn.setEnabled(False)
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
        if int(getattr(self._main, "_data_revision", 0)) != int(getattr(self, "_retrieve_revision", 0)):
            try:
                QMessageBox.information(self, "提示", "检索期间成分/试验数据已变化，结果已作废，请重新检索。")
            except RuntimeError:
                pass
            return
        self._main._auto_retrieve_dialog_result = result
        try:
            self._fill_btn.setEnabled(True)
        except RuntimeError:
            pass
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
                self._oel_table.setItem(row, 2, QTableWidgetItem(r.get("区域", "")))
                self._oel_table.setItem(row, 3, QTableWidgetItem(r.get("标准来源", "")))
                self._oel_table.setItem(row, 4, QTableWidgetItem(r.get("类型", "")))
                self._oel_table.setItem(row, 5, QTableWidgetItem(r.get("限值", "")))
                self._oel_table.setItem(row, 6, QTableWidgetItem(r.get("临界效应", "")))
                self._oel_table.setItem(row, 7, QTableWidgetItem(r.get("备注", "")))
        except RuntimeError:
            pass
        exposure_rows = result.get("exposure_rows") or []
        try:
            self._exposure_table.setRowCount(len(exposure_rows))
            for row, r in enumerate(exposure_rows):
                for col, key in enumerate(("组分名称", "CAS No.", "数据类型", "终点", "数值", "单位", "来源")):
                    self._exposure_table.setItem(row, col, QTableWidgetItem(str(r.get(key, ""))))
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
        self._update_transport_view(transport_info)

        comparison = self._refresh_transport_comparison(result)
        try:
            from src.assessment_review import build_review_report
            report = build_review_report(
                result.get("assessment"),
                transport_info, oel_rows, mode_comparison=comparison,
            )
            self._review_report = report
            self._review_confirmed = False
            try:
                self._review_ack_cb.setChecked(False)
                self._review_ack_cb.setEnabled(not bool(report.blocking))
                self._review_confirm_btn.setEnabled(not bool(report.blocking))
            except RuntimeError:
                pass
            self._review_text.setPlainText(report.summary_text())
        except Exception as ex:
            self._review_report = None
            self._review_text.setPlainText(f"审核报告生成失败：{ex}")
        try:
            QMessageBox.information(
                self, "完成",
                f"已检索 {len(result.get('ingredients') or [])} 个成分，汇总 H 代码 {len(all_h)} 条、P 代码 {len(all_p)} 条；"
                f"混合物级 H {len(mix_h)} 条、P {len(mix_p)} 条；职业接触限值 {len(oel_rows)} 条；GHS 象形图 {len(ghs_paths)} 个。"
            )
        except RuntimeError:
            pass

    def _update_transport_view(self, transport_info: Dict[str, Any]) -> None:
        """更新自动检索窗口的运输分类/缺失试验字段显示。"""
        labels = transport_info.get("包装标志") or []
        labels_str = ", ".join(str(x) for x in labels if x) if isinstance(labels, (list, tuple)) else str(labels) if labels else "不适用"
        status_code = str(transport_info.get("状态") or "")
        transport_status = {
            "confirmed": "已由混合物实测/完整数据确认",
            "provisional": "暂定/需人工核对",
            "not_determinable": "数据不足，无法判定",
            "not_regulated": "不适用（非危险货物）",
            "requires_input": "待补充混合物试验数据",
        }.get(status_code, status_code or "未提供")
        transport_lines = [
            f"运输方式: {transport_info.get('运输方式', '道路')}",
            f"规则完整性: {transport_info.get('规则完整性', '')}",
            f"状态: {transport_status}",
            f"联合国危险货物运输编号 (UN No.): {transport_info.get('UN编号', '')}",
            f"联合国运输名称 (PSN): {transport_info.get('运输名称', '')}",
            f"PSN (English): {transport_info.get('运输名称英文', '')}",
            f"联合国危险性分类 (Class/Sub-risk): {transport_info.get('运输危险类别', '')}",
            f"包装类别 (PG): {transport_info.get('包装类别', '')}",
            f"包装标志 (Labels): {labels_str}",
            f"包装方法 (IATA): {transport_info.get('IATA包装说明', '')}",
            f"包装方法 (IMDG): {transport_info.get('IMDG信息', '')}",
        ]
        missing = [str(x) for x in (transport_info.get("缺失试验数据") or []) if str(x).strip()]
        if missing:
            transport_lines.append("缺失试验数据: " + "、".join(missing))
        adr_info = transport_info.get("ADR信息") or ""
        if adr_info:
            transport_lines.append(str(adr_info))
        elif transport_info.get("运输方式代码") == "adr":
            transport_lines.append("ADR 2025: 未匹配到唯一条目，需人工确认。")
        for note in list(transport_info.get("假设") or []):
            transport_lines.append(f"假设/限制: {note}")
        try:
            self._transport_text.setPlainText("\n".join(transport_lines))
            if missing:
                self._transport_missing_label.setText("缺少混合物试验数据：" + "、".join(missing) + "。请点击下方按钮补充，保存后会自动重新计算运输分类。")
                self._transport_missing_label.setStyleSheet("color: #b45309;")
            elif status_code == "not_regulated":
                self._transport_missing_label.setText("运输判定：不适用（非危险货物）。现有数据未发现运输危险货物分类依据。")
                self._transport_missing_label.setStyleSheet("color: #047857;")
            else:
                self._transport_missing_label.setText("")
            self._physical_data_btn.setVisible(bool(missing) or status_code in ("requires_input", "provisional"))
        except RuntimeError:
            pass

    def _on_edit_physical_data(self) -> None:
        """手动补充混合物试验数据后，直接用已有检索结果重新计算运输分类。"""
        res = getattr(self._main, "_auto_retrieve_dialog_result", None) or {}
        if not res.get("assessment"):
            QMessageBox.warning(self, "提示", "请先完成检索，再补充混合物试验数据。")
            return
        try:
            from .physical_test_dialog import PhysicalTestDialog
            dlg = PhysicalTestDialog(
                dict((getattr(self._main, "_form_data", {}) or {}).get("physical_test_data") or {}),
                getattr(self._main, "_product_name", "") or "",
                self,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            data = dlg.get_data()
            if not hasattr(self._main, "_form_data"):
                self._main._form_data = {}
            self._main._form_data["physical_test_data"] = dict(data)
            props = self._collect_mixture_properties()
            ings = res.get("ingredients") or []
            per = res.get("per_ingredient_data") or []
            from src.classification import assess_mixture
            from src.transport_service import build_transport_info
            from src.classification.service import tox_detail_from_assessment, eco_detail_from_assessment
            assessment = assess_mixture(ings, per, mixture_properties=props or None)
            transport_info = build_transport_info(assessment, ings, per, mixture_properties=props or None)
            assessment.transport = transport_info
            res["assessment"] = assessment
            res["transport_info"] = transport_info
            try:
                res["tox_detail"] = tox_detail_from_assessment(assessment)
                res["eco_detail"] = eco_detail_from_assessment(assessment)
            except Exception:
                pass
            self._main._last_assessment = assessment
            self._main._form_data["assessment_snapshot"] = assessment.to_dict() if hasattr(assessment, "to_dict") else {}
            # 立即刷新第14部分，无需重新联网检索或再次点击自动填写。
            try:
                from src.msds_section_generators import generate_full_msds_from_ingredients
                generated = generate_full_msds_from_ingredients(ings, res, options={})
                if hasattr(self._main, "_sections") and len(self._main._sections) >= 14:
                    sec14 = self._main._sections[13]
                    for label_text, value in (generated.get(14) or {}).items():
                        if value:
                            self._main._fill_field_by_label(sec14, label_text, str(value))
            except Exception:
                pass
            self._review_confirmed = False
            self._review_report = None
            try:
                from src.assessment_review import build_review_report
                report = build_review_report(assessment, transport_info, res.get("oel_rows") or [])
                self._review_report = report
                self._review_ack_cb.setChecked(False)
                self._review_ack_cb.setEnabled(not bool(report.blocking))
                self._review_confirm_btn.setEnabled(not bool(report.blocking))
                self._review_text.setPlainText(report.summary_text())
                self._update_transport_view(transport_info)
            except Exception:
                pass
            QMessageBox.information(self, "已重新计算", "已使用补充的混合物试验数据重新计算运输分类并刷新第14部分；请核对结果并重新确认审核。")
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"重新计算运输分类失败：{exc}")

    def _refresh_transport_comparison(self, result: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        res = result or getattr(self._main, "_auto_retrieve_dialog_result", None) or {}
        assessment = res.get("assessment")
        if assessment is None:
            return None
        try:
            from src.multimodal_transport import build_mode_comparison
            preferred_un = ""
            per_data = res.get("per_ingredient_data") or []
            if len(res.get("ingredients") or []) == 1 and per_data:
                preferred_un = str((per_data[0].get("raw") or {}).get("un_number") or "")
            comp = build_mode_comparison(
                assessment, res.get("ingredients") or [], per_data,
                mixture_properties=None, preferred_un=preferred_un,
                modes=("road", "adr", "sea"),
            )
            self._transport_comparison = comp
            try:
                self._transport_compare_text.setPlainText(comp.get("comparison_text") or "")
            except RuntimeError:
                pass
            return comp
        except Exception as exc:
            self._transport_comparison = None
            try:
                self._transport_compare_text.setPlainText(f"多模式比较失败：{exc}")
            except RuntimeError:
                pass
            return None

    def _on_compare_transport_modes(self):
        res = getattr(self._main, "_auto_retrieve_dialog_result", None) or {}
        if not res.get("assessment"):
            QMessageBox.warning(self, "提示", "请先完成检索后再比较运输模式。")
            return
        comp = self._refresh_transport_comparison(res)
        try:
            from src.assessment_review import build_review_report
            report = build_review_report(
                res.get("assessment"), res.get("transport_info") or {},
                res.get("oel_rows") or [], mode_comparison=comp,
            )
            self._review_report = report
            self._review_confirmed = False
            self._review_ack_cb.setChecked(False)
            self._review_ack_cb.setEnabled(not bool(report.blocking))
            self._review_confirm_btn.setEnabled(not bool(report.blocking))
            self._review_text.setPlainText(report.summary_text())
        except Exception as exc:
            self._review_text.setPlainText(f"多模式审计报告生成失败：{exc}")

    def _on_confirm_review(self):
        report = getattr(self, "_review_report", None)
        if report is None:
            QMessageBox.warning(self, "审核", "请先完成检索并生成审核报告。")
            return
        if report.blocking:
            QMessageBox.critical(self, "审核", "存在阻塞项，必须先修正数据：" + "；".join(i.message for i in report.blocking[:5]))
            return
        if not self._review_ack_cb.isChecked():
            QMessageBox.warning(self, "审核", "请先勾选“已核对上述评估、运输和来源限制”。")
            return
        self._review_confirmed = True
        try:
            res = getattr(self._main, "_auto_retrieve_dialog_result", None) or {}
            self._main._last_assessment = res.get("assessment")
            from src.assessment_review import make_review_ack
            fd = self._main.collect_form_data() if hasattr(self._main, "collect_form_data") else None
            self._main._assessment_review_ack = make_review_ack(
                report, note=self._review_note or "自动检索弹窗审核确认", form_data=fd,
            )
            if hasattr(self._main, "_form_data") and isinstance(self._main._form_data, dict):
                self._main._form_data["review_approval"] = dict(self._main._assessment_review_ack or {})
                assessment = res.get("assessment")
                if assessment is not None and hasattr(assessment, "to_dict"):
                    self._main._form_data["assessment_snapshot"] = assessment.to_dict()
        except Exception:
            pass
        try:
            from src.audit_log import append_audit
            import getpass
            res = getattr(self._main, "_auto_retrieve_dialog_result", None) or {}
            append_audit(
                "review_confirm", "msds",
                str(res.get("productName") or ""),
                getpass.getuser(),
                extra={"fingerprint": report.fingerprint, "warnings": len(report.warnings),
                       "mode_comparison_fingerprint": (getattr(self, "_transport_comparison", None) or {}).get("fingerprint", "")},
            )
        except Exception:
            pass
        QMessageBox.information(self, "审核", "审核确认已记录；自动填写后导出将按该确认进行校验。")

    def _on_fill_all(self):
        """一键填写全部 MSDS：检索结果 + 企业信息 + 产品/配方/理化性质。"""
        res = getattr(self._main, "_auto_retrieve_dialog_result", None)
        if not res:
            QMessageBox.warning(self, "提示", "请先点击「开始检索」完成检索后再一键填写全部 MSDS。")
            return
        ingredient_dialog = getattr(self._main, "_ingredient_dialog", None)
        if ingredient_dialog is None or not hasattr(ingredient_dialog, "fill_all_msds_from_retrieval"):
            QMessageBox.warning(
                self, "提示",
                "请保持「成分表管理」窗口打开；需要从中读取企业信息、产品名称和理化性质。",
            )
            return
        try:
            ok, message = ingredient_dialog.fill_all_msds_from_retrieval(
                res,
                review_confirmed=bool(self._review_confirmed and self._review_report is not None),
                review_report=self._review_report,
                review_note=self._review_note,
            )
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"一键填写全部 MSDS 失败：{exc}")
            return
        if ok:
            QMessageBox.information(self, "完成", message)
        else:
            QMessageBox.warning(self, "提示", message)

    def _on_fill(self):
        if not getattr(self._main, "_auto_retrieve_dialog_result", None):
            QMessageBox.warning(self, "提示", "请先点击「开始检索」完成检索后再执行自动填写。")
            return
        res = self._main._auto_retrieve_dialog_result
        ingredients = res.get("ingredients") or []
        assessment_for_save = res.get("assessment")
        self._main._last_assessment = assessment_for_save
        if assessment_for_save is not None and hasattr(assessment_for_save, "to_dict") and hasattr(self._main, "_form_data"):
            self._main._form_data["assessment_snapshot"] = assessment_for_save.to_dict()
        if self._review_confirmed and self._review_report is not None:
            try:
                from src.assessment_review import make_review_ack
                self._main._assessment_review_ack = make_review_ack(
                    self._review_report, note=self._review_note or "自动检索弹窗审核确认",
                )
            except Exception:
                self._main._assessment_review_ack = None
        else:
            self._main._assessment_review_ack = None
            if hasattr(self._main, "_form_data") and isinstance(self._main._form_data, dict):
                self._main._form_data["review_approval"] = {}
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
                    if value or (section_num == 8 and "职业接触限值" in str(label_text)):
                        self._main._fill_field_by_label(sec, label_text, str(value))
                filled_parts.append(str(section_num))
            self._main._fill_section2_pictograms(res.get("ghs_pictogram_paths") or [])
            if self._review_confirmed and self._review_report is not None:
                try:
                    from src.assessment_review import make_review_ack
                    fd = self._main.collect_form_data() if hasattr(self._main, "collect_form_data") else None
                    self._main._assessment_review_ack = make_review_ack(
                        self._review_report,
                        note=self._review_note or "自动检索弹窗审核确认",
                        form_data=fd,
                    )
                    if hasattr(self._main, "_form_data") and isinstance(self._main._form_data, dict):
                        self._main._form_data["review_approval"] = dict(self._main._assessment_review_ack or {})
                        if assessment_for_save is not None and hasattr(assessment_for_save, "to_dict"):
                            self._main._form_data["assessment_snapshot"] = assessment_for_save.to_dict()
                except Exception:
                    pass
            if filled_parts:
                QMessageBox.information(self, "完成", f"已根据检索结果自动填写 MSDS 第 {', '.join(filled_parts)} 部分。")
            else:
                QMessageBox.warning(self, "提示", "当前未加载可填写部分界面，无法写入。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"自动填写时出错：{e}")
