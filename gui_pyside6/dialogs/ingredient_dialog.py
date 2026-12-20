# -*- coding: utf-8 -*-
"""成分表管理弹窗：公司配置、版本信息、添加成分、成分列表、理化性质（第九部分）、一键导入、自动检索"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

_log = logging.getLogger(__name__)

# 成分表格列数：操作列（删除按钮）为最后一列，避免误写到第 0 列
_INGREDIENT_TABLE_OPERATION_COL = 5

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFrame,
    QFileDialog,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QHeaderView,
    QGroupBox,
    QComboBox,
    QGridLayout,
    QTextEdit,
    QSplitter,
    QApplication,
)
from PySide6.QtCore import Qt, QThread, QTimer, Signal

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow


class HazardWorker(QThread):
    """后台线程：对单条成分做危险判定"""
    finished = Signal(int, str, str)  # ing_idx, hazard_status, hazard_reason

    def __init__(self, ing_idx: int, ing_for_check: Dict[str, Any], ingredient_ref: Optional[Dict[str, Any]] = None):
        super().__init__()
        self.ing_idx = ing_idx
        self.ing_for_check = ing_for_check
        # 用原记录对象身份定位，不能把会随删除/重排变化的列表索引当身份。
        self.ingredient_ref = ingredient_ref

    def run(self):
        status = "未知"
        reason = ""
        try:
            from src.msds_auto_generator import add_hazard_column_to_table
            updated = add_hazard_column_to_table([self.ing_for_check])
            if updated:
                status = updated[0].get("hazard_status", "未知")
                reason = updated[0].get("hazard_reason", "")
        except Exception as e:
            _log.warning("HazardWorker 判定失败: %s", e)
            status = "判定失败"
        self.finished.emit(self.ing_idx, status, reason)


class ImportWorker(QThread):
    """后台线程：执行一键导入（危险判定、网络检索等耗时操作）"""
    finished = Signal(bool, object, str)  # success, payload_dict, error_msg

    def __init__(
        self,
        version: str,
        revision_date: str,
        product_name: str,
        physical_props: List[Tuple[str, str]],
        ingredients: List[Dict[str, Any]],
        check_concentration_sum_100,
        concentration_to_fuzzy_range,
    ):
        super().__init__()
        self.version = version
        self.revision_date = revision_date
        self.product_name = product_name
        self.physical_props = physical_props
        self.ingredients = ingredients
        self._check_concentration_sum_100 = check_concentration_sum_100
        self._concentration_to_fuzzy_range = concentration_to_fuzzy_range

    def run(self):
        try:
            if not self.ingredients:
                self.finished.emit(False, None, "成分列表为空！")
                return
            if not self._check_concentration_sum_100(self.ingredients):
                self.finished.emit(False, None, "请补全成分表，成分含量比例总和必须为 100%。")
                return
            # 整表一次危险判定（批量入口）
            ingredients_list = []
            for ing in self.ingredients:
                conc = str(ing.get("concentration") or "0").replace("%", "").strip() or "0"
                try:
                    mass = float(conc)
                except (TypeError, ValueError):
                    mass = 0.0
                ingredients_list.append({
                    "cas": (ing.get("cas_number") or "").strip(),
                    "name": (ing.get("english_name") or "").strip(),
                    "name_cn": (ing.get("chinese_name") or "").strip(),
                    "mass_percent": mass,
                })
            try:
                from src.msds_auto_generator import add_hazard_column_to_table
                updated = add_hazard_column_to_table(ingredients_list, progress_callback=None)
                for i, ing in enumerate(self.ingredients):
                    if i < len(updated):
                        ing["hazard_status"] = updated[i].get("hazard_status", "未知")
                        ing["hazard_reason"] = updated[i].get("hazard_reason", "")
            except Exception as e:
                _log.warning("add_hazard_column_to_table 失败: %s", e)
                for ing in self.ingredients:
                    if not ing.get("hazard_status") or ing.get("hazard_status") in ("判定中...", "未知"):
                        ing["hazard_status"] = "未知"
            hazardous = [ing for ing in self.ingredients if ing.get("hazard_status") == "危险化学品"]
            if not hazardous:
                payload = {
                    "version": self.version,
                    "revision_date": self.revision_date,
                    "product_name": self.product_name,
                    "physical_props": self.physical_props,
                    "hazardous": [],
                    "ingredients": self.ingredients,
                    "fetch_results": [],
                }
                self.finished.emit(True, payload, "成分表中没有危险化学品，无需导入到第三部分。")
                return
            identifiers = []
            for ing in hazardous:
                cas = (ing.get("cas_number") or "").strip()
                if cas:
                    identifiers.append(cas)
                else:
                    name = (ing.get("english_name") or ing.get("chinese_name") or "").strip()
                    if name:
                        identifiers.append(name)
            fetch_results = []
            if identifiers:
                try:
                    from src.auto_fill import fetch_and_fill_msds_data
                    for id_ in identifiers:
                        try:
                            data = fetch_and_fill_msds_data(id_)
                            fetch_results.append(data)
                        except Exception as e:
                            _log.warning("fetch_and_fill_msds_data(%r) 失败: %s", id_, e)
                            fetch_results.append(None)
                except Exception as e:
                    _log.warning("fetch_and_fill_msds_data 导入失败: %s", e)
            payload = {
                "version": self.version,
                "revision_date": self.revision_date,
                "product_name": self.product_name,
                "physical_props": self.physical_props,
                "hazardous": hazardous,
                "ingredients": self.ingredients,
                "fetch_results": fetch_results,
            }
            self.finished.emit(True, payload, "")
        except Exception as e:
            _log.exception("ImportWorker 异常")
            self.finished.emit(False, None, str(e))


class IngredientDialog(QDialog):
    """成分表管理对话框：公司配置、版本信息、添加成分、成分列表、理化性质（第九部分）、一键导入、自动检索、清空、关闭"""

    def __init__(self, main_window: "MSDSMainWindow", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._main = main_window
        self._ingredient_manager = getattr(main_window, "_ingredient_manager", None)
        # 后台危险判定线程：可能同时有多个在跑（快速连续添加），用列表保持引用，
        # 避免单个引用被覆盖后 QThread 被 GC 导致「QThread destroyed while running」闪退。
        self._hazard_workers: List[HazardWorker] = []
        self._import_worker: Optional[ImportWorker] = None
        self._dialog_closed = False
        self._edit_product_id = ""
        self._identity_readonly = False
        self._loading_record = False
        self._configs: List[Dict[str, Any]] = []
        self._current_config: Optional[Dict[str, Any]] = None
        self._name_auto_filled = True
        self._name_en_auto_filled = True
        self._last_auto_cn = ""
        self._last_auto_en = ""
        self._product_id_preview_timer = QTimer(self)  # 防抖：产品编号输入不每击键就重建 ProductArchive
        self._product_id_preview_timer.setSingleShot(True)
        self._product_id_preview_timer.setInterval(300)
        self._product_id_preview_timer.timeout.connect(self._update_product_id_preview)
        self._physical_props_fields: List[Dict[str, Any]] = []  # {"label": QLineEdit, "value": QLineEdit, "row_widget": QWidget}
        if not self._ingredient_manager:
            QMessageBox.warning(self, "错误", "成分表管理器不可用。")
            return
        self.setWindowTitle("成分表管理")
        # 默认尺寸按屏幕可用工作区计算，避免固定 1480x960 超出笔记本屏幕；
        # 宽屏目标左栏约 900px、右栏约 550px，小屏保留可滚动/可拖动分隔条。
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None and avail.width() > 0 and avail.height() > 0:
            target_w = min(1480, max(600, avail.width() - 40))
            target_h = min(960, max(480, avail.height() - 40))
            min_w = min(900, max(400, avail.width() - 40))
            min_h = min(620, max(400, avail.height() - 40))
        else:
            target_w, target_h, min_w, min_h = 1480, 960, 900, 620
        self.setMinimumSize(min_w, min_h)
        self.resize(target_w, target_h)
        self._build_ui()
        self._reload_categories_for_company()
        self._product_edit.setText(getattr(self._main, "_product_name", "") or "")
        self._refresh_table()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # 主工作区分成左右两栏：左栏是配方/成分/生产工艺等；
        # 右列再用垂直分隔器分为“理化性质”和“混合物试验数据”两个独立滚动区。
        body = QSplitter(Qt.Horizontal)
        self._body_splitter = body
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        left_scroll.setStyleSheet("QScrollArea { border: none; background: white; }")
        left_content = QWidget()
        left_layout = QVBoxLayout(left_content)
        left_layout.setContentsMargins(0, 0, 8, 0)
        left_layout.setSpacing(12)
        left_scroll.setWidget(left_content)
        body.addWidget(left_scroll)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        self._right_splitter = QSplitter(Qt.Vertical)
        self._right_splitter.setChildrenCollapsible(False)
        right_layout.addWidget(self._right_splitter)
        body.addWidget(right_panel)
        body.setStretchFactor(0, 3)
        body.setStretchFactor(1, 2)
        body.setSizes([900, 540])
        layout.addWidget(body, 1)
        QTimer.singleShot(0, self._apply_default_split_sizes)

        # 公司配置
        company_group = QGroupBox("公司配置")
        company_layout = QHBoxLayout(company_group)
        company_layout.addWidget(QLabel("公司名称："))
        self._company_combo = QComboBox()
        self._company_combo.setEditable(True)
        self._company_combo.setMinimumWidth(200)
        try:
            from src.company_config_database import CompanyConfigDatabase
            db = CompanyConfigDatabase()
            rows = db.load_all()
            names = [(r.get("公司名称") or "").strip() for r in rows if (r.get("公司名称") or "").strip()]
            self._company_combo.addItems(names)
        except Exception:
            pass
        company_layout.addWidget(self._company_combo, 1)
        self._company_combo.currentTextChanged.connect(self._on_company_changed)
        load_company_btn = QPushButton("加载公司信息")
        load_company_btn.setStyleSheet("background: #3b82f6; color: white; border: none; padding: 8px 16px;")
        load_company_btn.setCursor(Qt.PointingHandCursor)
        load_company_btn.clicked.connect(self._on_load_company_info)
        company_layout.addWidget(load_company_btn)
        left_layout.addWidget(company_group)

        # 产品标识（公司 → 类别 → 自动匹配前缀/中英文名 → 自动型号）
        product_id_group = QGroupBox("产品标识")
        pid_layout = QVBoxLayout(product_id_group)

        pid_row1 = QHBoxLayout()
        pid_row1.addWidget(QLabel("产品类别："))
        self._category_combo = QComboBox()
        self._category_combo.setMinimumWidth(220)
        self._category_combo.currentIndexChanged.connect(self._on_category_changed)
        pid_row1.addWidget(self._category_combo)
        pid_row1.addWidget(QLabel("产品编号："))
        self._prefix_edit = QLineEdit()
        self._prefix_edit.setReadOnly(True)
        self._prefix_edit.setMaximumWidth(110)
        self._prefix_edit.setPlaceholderText("如 MAK")
        pid_row1.addWidget(self._prefix_edit)
        pid_row1.addWidget(QLabel("产品型号："))
        self._model_edit = QLineEdit()
        self._model_edit.setPlaceholderText("如 102")
        self._model_edit.setMaximumWidth(90)
        self._model_edit.textChanged.connect(self._on_product_identity_changed)
        pid_row1.addWidget(self._model_edit)
        pid_row1.addWidget(QLabel("版本后缀："))
        self._suffix_edit = QLineEdit()
        self._suffix_edit.setPlaceholderText("/1、A、E1")
        self._suffix_edit.setMaximumWidth(80)
        self._suffix_edit.textChanged.connect(self._on_product_identity_changed)
        pid_row1.addWidget(self._suffix_edit)
        auto_btn = QPushButton("自动编号")
        auto_btn.setStyleSheet("background: #0ea5e9; color: white; border: none; padding: 6px 12px;")
        auto_btn.setCursor(Qt.PointingHandCursor)
        auto_btn.clicked.connect(self._on_auto_code_clicked)
        self._auto_btn = auto_btn
        pid_row1.addWidget(auto_btn)
        pid_row1.addWidget(QLabel("产品ID："))
        self._product_id_label = QLabel("—")
        self._product_id_label.setStyleSheet("font-weight: bold; color: #2563eb; min-width: 72px;")
        pid_row1.addWidget(self._product_id_label)
        pid_row1.addStretch()
        pid_layout.addLayout(pid_row1)

        pid_row2 = QHBoxLayout()
        pid_row2.addWidget(QLabel("已有型号："))
        self._variant_combo = QComboBox()
        self._variant_combo.setMinimumWidth(240)
        self._variant_combo.currentIndexChanged.connect(self._on_variant_changed)
        pid_row2.addWidget(self._variant_combo)
        self._id_hint_label = QLabel("选择产品类别后自动匹配编号并分配型号")
        self._id_hint_label.setStyleSheet("color: #6b7280; font-size: 8pt;")
        pid_row2.addWidget(self._id_hint_label, 1)
        pid_layout.addLayout(pid_row2)

        pid_row3 = QHBoxLayout()
        pid_row3.addWidget(QLabel("中文名称："))
        self._product_edit = QLineEdit()
        self._product_edit.setPlaceholderText("产品中文名称")
        self._product_edit.textEdited.connect(lambda: setattr(self, "_name_auto_filled", False))
        pid_row3.addWidget(self._product_edit, 1)
        pid_row3.addWidget(QLabel("英文名称："))
        self._product_en_edit = QLineEdit()
        self._product_en_edit.setPlaceholderText("Product English name")
        self._product_en_edit.textEdited.connect(lambda: setattr(self, "_name_en_auto_filled", False))
        pid_row3.addWidget(self._product_en_edit, 1)
        pid_layout.addLayout(pid_row3)

        self._id_error_label = QLabel("")
        self._id_error_label.setStyleSheet("color: #dc2626; font-size: 8pt;")
        self._id_error_label.setWordWrap(True)
        pid_layout.addWidget(self._id_error_label)
        left_layout.addWidget(product_id_group)

        # 版本信息
        version_group = QGroupBox("版本信息")
        version_layout = QHBoxLayout(version_group)
        version_layout.addWidget(QLabel("版本号："))
        self._version_edit = QLineEdit()
        self._version_edit.setPlaceholderText("1.0")
        self._version_edit.setText(getattr(self._main, "_version", "1.0") or "1.0")
        version_layout.addWidget(self._version_edit)
        version_layout.addWidget(QLabel("修订日期："))
        self._revision_edit = QLineEdit()
        self._revision_edit.setPlaceholderText("YYYY-MM-DD")
        self._revision_edit.setText(getattr(self._main, "_revision_date", "") or "")
        version_layout.addWidget(self._revision_edit)
        version_layout.addStretch()
        save_formula_btn = QPushButton("保存产品成分表")
        save_formula_btn.setStyleSheet("background: #8b5cf6; color: white; border: none; padding: 8px 16px;")
        save_formula_btn.setCursor(Qt.PointingHandCursor)
        save_formula_btn.clicked.connect(self._on_save_formula)
        version_layout.addWidget(save_formula_btn)
        export_ingredient_btn = QPushButton("导出成分表")
        export_ingredient_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 8px 16px;")
        export_ingredient_btn.setCursor(Qt.PointingHandCursor)
        export_ingredient_btn.clicked.connect(self._on_export_ingredient_table)
        version_layout.addWidget(export_ingredient_btn)
        left_layout.addWidget(version_group)

        # 添加成分
        add_group = QGroupBox("添加成分")
        add_layout = QVBoxLayout(add_group)
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("中文名称："))
        self._chinese_edit = QLineEdit()
        self._chinese_edit.setPlaceholderText("中文名称")
        row1.addWidget(self._chinese_edit)
        row1.addWidget(QLabel("英文名称："))
        self._english_edit = QLineEdit()
        self._english_edit.setPlaceholderText("英文名称")
        row1.addWidget(self._english_edit)
        add_layout.addLayout(row1)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("CAS号："))
        self._cas_edit = QLineEdit()
        self._cas_edit.setPlaceholderText("CAS号")
        row2.addWidget(self._cas_edit)
        row2.addWidget(QLabel("含量比例："))
        self._concentration_edit = QLineEdit()
        self._concentration_edit.setPlaceholderText("例如 25 或 25%")
        row2.addWidget(self._concentration_edit)
        add_btn = QPushButton("添加")
        add_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 20px;")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_ingredient)
        row2.addWidget(add_btn)
        auto_fill_btn = QPushButton("自动完善信息")
        auto_fill_btn.setStyleSheet("background: #3b82f6; color: white; border: none; padding: 8px 16px;")
        auto_fill_btn.setCursor(Qt.PointingHandCursor)
        auto_fill_btn.clicked.connect(self._on_auto_fill_info)
        row2.addWidget(auto_fill_btn)
        add_layout.addLayout(row2)
        left_layout.addWidget(add_group)

        # 成分列表
        list_group = QGroupBox("成分列表")
        list_layout = QVBoxLayout(list_group)
        self._table = QTableWidget()
        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(["中文名称", "英文名称", "CAS号", "含量比例", "危险状态", "操作"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setMaximumHeight(280)
        list_layout.addWidget(self._table)
        left_layout.addWidget(list_group)

        # 理化性质（第九部分）——右列上半部分
        right_top = QWidget()
        right_top_layout = QVBoxLayout(right_top)
        right_top_layout.setContentsMargins(0, 0, 0, 0)
        right_top_layout.setSpacing(0)
        phys_group = QGroupBox("理化性质（第九部分）")
        phys_main = QVBoxLayout(phys_group)
        phys_scroll = QScrollArea()
        phys_scroll.setWidgetResizable(True)
        phys_scroll.setMinimumHeight(150)
        phys_scroll.setStyleSheet("QScrollArea { border: none; background: white; }")
        phys_content = QWidget()
        self._phys_grid = QGridLayout(phys_content)
        phys_scroll.setWidget(phys_content)
        phys_main.addWidget(phys_scroll, 1)
        cached_props = getattr(self._main, "_last_physical_props", []) or []
        if cached_props:
            for label_text, value_text in cached_props:
                self._add_physical_prop_row(label_text, value_text)
        else:
            default_props = ["外观", "气味", "pH值", "熔点", "沸点", "闪点", "密度", "溶解性"]
            for label_text in default_props:
                self._add_physical_prop_row(label_text)
        add_prop_btn = QPushButton("添加字段")
        add_prop_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 16px;")
        add_prop_btn.setCursor(Qt.PointingHandCursor)
        add_prop_btn.clicked.connect(self._on_add_physical_prop_field)
        phys_main.addWidget(add_prop_btn)
        right_top_layout.addWidget(phys_group, 1)
        self._right_splitter.addWidget(right_top)

        # 生产工艺
        process_group = QGroupBox("生产工艺")
        process_layout = QVBoxLayout(process_group)
        self._process_edit = QTextEdit()
        self._process_edit.setPlaceholderText("请输入生产制造工艺描述，例如主要工序、关键控制点等。")
        self._process_edit.setStyleSheet("font-size: 9pt; padding: 6px;")
        cached_process = getattr(self._main, "_last_production_process", "")
        if cached_process:
            self._process_edit.setPlainText(cached_process)
        process_layout.addWidget(self._process_edit)
        left_layout.addWidget(process_group)

        # 右列下半部分：混合物试验数据（可独立滚动）
        try:
            from .physical_test_dialog import PhysicalTestDialog
            mixture_widget = PhysicalTestDialog(
                (getattr(self._main, "_form_data", {}) or {}).get("physical_test_data") or {},
                getattr(self._main, "_product_name", "") or "",
                self,
                embedded=True,
            )
            self._physical_test_widget = mixture_widget
        except Exception:
            self._physical_test_widget = None
            mixture_widget = QLabel("混合物试验数据组件加载失败")
        self._right_splitter.addWidget(mixture_widget)
        self._right_splitter.setSizes([360, 500])

        # 底部动作按钮（不随左右列滚动）
        btn_layout = QHBoxLayout()
        self._import_btn = QPushButton("一键导入")
        self._import_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 10px 24px;")
        self._import_btn.setCursor(Qt.PointingHandCursor)
        self._import_btn.clicked.connect(self._on_import_to_section3)
        btn_layout.addWidget(self._import_btn)
        retrieve_btn = QPushButton("自动检索")
        retrieve_btn.setStyleSheet("background: #3b82f6; color: white; border: none; padding: 10px 24px;")
        retrieve_btn.setCursor(Qt.PointingHandCursor)
        retrieve_btn.clicked.connect(self._on_show_auto_retrieve)
        btn_layout.addWidget(retrieve_btn)
        clear_btn = QPushButton("清空全部")
        clear_btn.setStyleSheet("background: #ea580c; color: white; border: none; padding: 10px 24px;")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._on_clear_all)
        btn_layout.addWidget(clear_btn)
        btn_layout.addStretch()
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 10px 24px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self._on_close_clicked)
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

    def _apply_default_split_sizes(self) -> None:
        """首次显示后按实际窗口宽度分配左右栏，避免使用旧固定尺寸导致裁切。"""
        try:
            body = getattr(self, "_body_splitter", None)
            if body is None:
                return
            total = max(body.width(), 100)
            left_min = 810
            right_min = 500
            if total < left_min + right_min:
                # 窗口被用户缩到极窄时允许滚动，但仍保持两栏结构。
                left = max(260, int(total * 0.6))
                right = max(200, total - left)
            else:
                left = max(left_min, min(940, int(total * 0.62)))
                right = max(right_min, total - left)
            body.setSizes([left, right])
            rs = getattr(self, "_right_splitter", None)
            if rs is not None and rs.height() > 0:
                h = rs.height()
                rs.setSizes([max(260, int(h * 0.42)), max(280, h - max(260, int(h * 0.42)))])
        except Exception:
            pass

    def _refresh_table(self):
        """刷新成分表格"""
        ingredients = self._ingredient_manager.get_all() if self._ingredient_manager else []
        # 先结束活动单元格编辑器，避免正在编辑时销毁其引用的 QTableWidgetItem 导致
        # 「Internal C++ object already deleted」闪退。
        self._table.setCurrentItem(None)
        self._table.clearSelection()
        # 清除已有行的 cell widget，避免从配方加载后残留「删除」等控件。
        # removeCellWidget 不保证立即销毁旧按钮，旧控件可能留在 viewport 上形成
        # 悬浮/错位按钮；这里立即隐藏并脱离父控件，再 deleteLater。
        old_rows = self._table.rowCount()
        for row in range(old_rows):
            for col in range(self._table.columnCount()):
                w = self._table.cellWidget(row, col)
                if w is not None:
                    self._table.removeCellWidget(row, col)
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
        self._table.clearContents()
        self._table.setRowCount(0)
        self._table.setRowCount(len(ingredients))
        for row, ing in enumerate(ingredients):
            self._table.setItem(row, 0, QTableWidgetItem(ing.get("chinese_name", "") or ""))
            self._table.setItem(row, 1, QTableWidgetItem(ing.get("english_name", "") or ""))
            self._table.setItem(row, 2, QTableWidgetItem(ing.get("cas_number", "") or ""))
            self._table.setItem(row, 3, QTableWidgetItem(ing.get("concentration", "") or ""))
            status = ing.get("hazard_status", "判定中...")
            status_item = QTableWidgetItem(status)
            if status == "危险化学品":
                status_item.setForeground(Qt.red)
            elif status == "非危化学品":
                status_item.setForeground(Qt.darkGreen)
            reason = ing.get("hazard_reason", "").strip()
            if reason:
                status_item.setToolTip(reason)
            self._table.setItem(row, 4, status_item)
            del_btn = QPushButton("删除")
            del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.setProperty("row_index", row)
            del_btn.clicked.connect(lambda checked=False, r=row: self._on_delete_ingredient(r))
            self._table.setCellWidget(row, _INGREDIENT_TABLE_OPERATION_COL, del_btn)
        self._table.resizeRowsToContents()

    def _apply_company_info_to_main(self) -> bool:
        """把当前选中公司的企业配置填入第一部分（不弹消息框）。"""
        main = getattr(self, "_main", None)
        if main is None or not getattr(main, "_sections", None):
            return False
        company_name = (self._company_combo.currentText() or "").strip()
        if not company_name:
            return False
        rec = None
        try:
            from src.company_config_database import CompanyConfigDatabase
            rec = CompanyConfigDatabase().get_by_company_name(company_name)
        except Exception:
            rec = None
        sec1 = main._sections[0]
        if not rec:
            try:
                main._fill_field_by_label(sec1, "公司", company_name)
            except Exception:
                pass
            return False
        for label, key in (
            ("公司", "公司名称"), ("地址", "地址"), ("电话", "电话"),
            ("Email", "Email"), ("应急咨询电话", "紧急联络信息"),
            ("紧急联络信息", "紧急联络信息"),
        ):
            value = str(rec.get(key) or "").strip()
            if value:
                try:
                    main._fill_field_by_label(sec1, label, value)
                except Exception:
                    pass
        try:
            if rec.get("颜色配置") and hasattr(main, "_apply_theme_color"):
                main._apply_theme_color(rec["颜色配置"])
            if rec.get("公司Logo") and hasattr(main, "_form_data"):
                lp = str(rec.get("公司Logo") or "").strip()
                if lp and Path(lp).exists():
                    main._form_data["logo_path"] = lp
                    if hasattr(main, "_refresh_section1_logo"):
                        main._refresh_section1_logo()
        except Exception:
            pass
        return True

    def _fill_section3_from_hazardous(self, hazardous: List[Dict[str, Any]]) -> None:
        """按现有“一键导入”相同规则把危险成分写入第三部分。"""
        main = getattr(self, "_main", None)
        if main is None or len(getattr(main, "_sections", []) or []) < 3:
            return
        if not hazardous:
            return
        try:
            from src.section3_builder import build_section3_rows
            section3_data = build_section3_rows(
                hazardous,
                concentration_formatter=main._concentration_to_fuzzy_range,
            )
        except ImportError:
            section3_data = [{
                "chinese": ing.get("chinese_name", ""),
                "english": ing.get("english_name", ""),
                "cas": ing.get("cas_number", ""),
                "concentration": main._concentration_to_fuzzy_range(ing.get("concentration", "")),
            } for ing in hazardous if ing.get("cas_number")]
        section3_rows = main._get_section3_rows()

        def is_empty(rd):
            c = rd.get("chinese") and rd["chinese"].text().strip()
            e = rd.get("english") and rd["english"].text().strip()
            cas = rd.get("cas") and rd["cas"].text().strip()
            conc = rd.get("concentration") and rd["concentration"].text().strip()
            return not (c or e or cas or conc)

        matched_ings = set()
        for row_data in section3_data:
            cas = row_data.get("cas", "")
            if not cas:
                continue
            for ui_row in section3_rows:
                existing_cas = (ui_row.get("cas") and ui_row["cas"].text().strip()) or ""
                if existing_cas == cas:
                    if ui_row.get("chinese"):
                        ui_row["chinese"].setText(row_data.get("chinese", ""))
                    if ui_row.get("english"):
                        ui_row["english"].setText(row_data.get("english", ""))
                    if ui_row.get("concentration"):
                        ui_row["concentration"].setText(row_data.get("concentration", ""))
                    matched_ings.add(cas)
                    break
        empty_rows = [rd for rd in section3_rows if is_empty(rd)]
        remaining = [d for d in section3_data if d.get("cas") not in matched_ings]
        for i, row_data in enumerate(empty_rows):
            if i >= len(remaining):
                break
            d = remaining[i]
            if row_data.get("chinese"):
                row_data["chinese"].setText(d.get("chinese", ""))
            if row_data.get("english"):
                row_data["english"].setText(d.get("english", ""))
            if row_data.get("cas"):
                row_data["cas"].setText(d.get("cas", ""))
            if row_data.get("concentration"):
                row_data["concentration"].setText(d.get("concentration", ""))
        for d in remaining[len(empty_rows):]:
            main._add_section3_row(
                d.get("chinese", ""), d.get("english", ""),
                d.get("cas", ""), d.get("concentration", ""),
            )

    def fill_all_msds_from_retrieval(
        self,
        result: Dict[str, Any],
        *,
        review_confirmed: bool = False,
        review_report: Optional[Dict[str, Any]] = None,
        review_note: str = "",
    ) -> Tuple[bool, str]:
        """用当前配方、企业配置和自动检索结果填写 MSDS 全部 16 个部分。"""
        main = getattr(self, "_main", None)
        if not result or main is None:
            return False, "尚未完成自动检索或主窗口不可用。"
        ingredients = list(self._ingredient_manager.get_all() or []) if self._ingredient_manager else []
        if not ingredients:
            return False, "成分列表为空，无法填写 MSDS。"
        try:
            if not main._check_concentration_sum_100(ingredients):
                return False, "请先补全成分表，成分含量比例总和必须为 100%。"
        except Exception:
            pass
        physical_data = self._collect_physical_test_data(show_warning=False)
        if physical_data is None:
            return False, "混合物试验数据存在无效值，请先修正右下方试验数据。"
        sections = list(getattr(main, "_sections", []) or [])
        if not sections:
            return False, "MSDS 表单尚未初始化。"

        # 第一部分：企业信息 + 产品标识
        self._apply_company_info_to_main()
        product_name = (self._product_edit.text() or "").strip() or str(getattr(main, "_product_name", "") or "")
        product_en = (self._product_en_edit.text() or "").strip()
        version = (self._version_edit.text() or "").strip() or str(getattr(main, "_version", "") or "")
        revision_date = (self._revision_edit.text() or "").strip() or str(getattr(main, "_revision_date", "") or "")
        if version:
            main._version = version
        if revision_date:
            main._revision_date = revision_date
        if product_name:
            main._product_name = product_name
            if hasattr(main, "set_product_name"):
                main.set_product_name(product_name)
        sec1 = sections[0]
        for label, value in (
            ("产品名称", product_name), ("化学品中文名称", product_name),
            ("化学品英文名称", product_en), ("版本号", version), ("修订日期", revision_date),
        ):
            if value:
                try:
                    main._fill_field_by_label(sec1, label, value)
                except Exception:
                    pass
        product_code = str(getattr(self, "_edit_product_id", "") or "").strip()
        if not product_code:
            try:
                shown = str(self._product_id_label.text() or "").strip()
                product_code = "" if shown in ("", "—", "-") else shown
            except Exception:
                product_code = ""
        if product_code:
            try:
                main._fill_field_by_label(sec1, "产品代码", product_code)
            except Exception:
                pass

        # 第九部分：配方表中维护的理化性质
        if len(sections) >= 9:
            sec9 = sections[8]
            for label_text, value in self._collect_physical_props():
                if label_text and str(value).strip():
                    try:
                        main._fill_field_by_label(sec9, label_text, str(value))
                    except Exception:
                        pass

        # 第三部分：仍按危险化学品标识筛选危险组分，不把全部配方成分塞入第3节。
        hazardous = [
            ing for ing in ingredients
            if str(ing.get("hazard_status") or "").strip() == "危险化学品"
        ]
        if len(sections) >= 3 and hasattr(sections[2], "_type_combo"):
            type_text = "混合物" if len(ingredients) > 1 else "物质"
            idx = sections[2]._type_combo.findText(type_text)
            if idx >= 0:
                sections[2]._type_combo.setCurrentIndex(idx)
        self._fill_section3_from_hazardous(hazardous)

        # 其余部分：H/P、GHS、OEL、DNEL/PNEC、毒理、生态、运输、法规、废弃等
        from src.msds_section_generators import generate_full_msds_from_ingredients
        sections_data = generate_full_msds_from_ingredients(ingredients, result, options={})
        filled_parts = {"1", "3", "9"}
        for section_num, label_to_value in sections_data.items():
            idx = section_num - 1
            if idx < 0 or idx >= len(sections):
                continue
            sec = sections[idx]
            for label_text, value in label_to_value.items():
                # 空 OEL 值代表没有有效限值行，也要传入以清空旧表。
                if value or (section_num == 8 and "职业接触限值" in str(label_text)):
                    try:
                        main._fill_field_by_label(sec, label_text, str(value or ""))
                    except Exception:
                        _log.warning("填写第%s部分字段失败: %s", section_num, label_text)
            filled_parts.add(str(section_num))
        try:
            if hasattr(main, "_fill_section2_pictograms"):
                main._fill_section2_pictograms(result.get("ghs_pictogram_paths") or [])
        except Exception:
            pass

        assessment = result.get("assessment")
        if hasattr(main, "_last_assessment"):
            main._last_assessment = assessment
        if hasattr(main, "_last_physical_props"):
            main._last_physical_props = self._collect_physical_props()
        if hasattr(self, "_process_edit") and hasattr(main, "_last_production_process"):
            main._last_production_process = (self._process_edit.toPlainText() or "").strip()
        if not isinstance(getattr(main, "_form_data", None), dict):
            main._form_data = {}
        main._form_data["physical_test_data"] = dict(physical_data)
        if assessment is not None and hasattr(assessment, "to_dict"):
            main._form_data["assessment_snapshot"] = assessment.to_dict()
        if review_confirmed and review_report is not None:
            try:
                from src.assessment_review import make_review_ack
                fd = main.collect_form_data() if hasattr(main, "collect_form_data") else None
                ack = make_review_ack(
                    review_report,
                    note=review_note or "自动检索弹窗审核确认",
                    form_data=fd,
                )
                main._assessment_review_ack = ack
                main._form_data["review_approval"] = dict(ack or {})
            except Exception:
                main._assessment_review_ack = None
                main._form_data["review_approval"] = {}
        else:
            main._assessment_review_ack = None
            main._form_data["review_approval"] = {}
        try:
            if self._ingredient_manager and hasattr(self._ingredient_manager, "save"):
                self._ingredient_manager.save()
        except Exception:
            pass
        try:
            self._refresh_table()
        except Exception:
            pass
        filled = sorted(int(x) for x in filled_parts)
        return True, "已根据检索结果、企业配置、配方成分、理化性质及混合物试验数据填写 MSDS 第 " + "、".join(str(x) for x in filled) + " 部分。"

    def _on_load_company_info(self):
        """加载选中公司信息到主窗口第一部分"""
        name = (self._company_combo.currentText() or "").strip()
        if not name:
            QMessageBox.warning(self, "提示", "请先选择公司名称")
            return
        if not getattr(self._main, "_sections", None) or len(self._main._sections) < 1:
            QMessageBox.information(self, "提示", "未找到该公司配置或第一部分未就绪。")
            return
        try:
            from src.company_config_database import CompanyConfigDatabase
            db = CompanyConfigDatabase()
            rec = db.get_by_company_name(name)
            if not rec:
                QMessageBox.information(self, "提示", "未找到该公司配置或第一部分未就绪。")
                return
            sec1 = self._main._sections[0]
            self._main._fill_field_by_label(sec1, "公司", rec.get("公司名称", "") or "")
            self._main._fill_field_by_label(sec1, "地址", rec.get("地址", "") or "")
            self._main._fill_field_by_label(sec1, "电话", rec.get("电话", "") or "")
            self._main._fill_field_by_label(sec1, "Email", rec.get("Email", "") or "")
            self._main._fill_field_by_label(sec1, "紧急联络信息", rec.get("紧急联络信息", "") or "")
            if rec.get("颜色配置") and hasattr(self._main, "_apply_theme_color"):
                self._main._apply_theme_color(rec["颜色配置"])
            if rec.get("公司Logo") and hasattr(self._main, "_form_data"):
                lp = (rec.get("公司Logo") or "").strip()
                if lp and Path(lp).exists():
                    self._main._form_data["logo_path"] = lp
                    if hasattr(self._main, "_refresh_section1_logo"):
                        self._main._refresh_section1_logo()
            QMessageBox.information(self, "完成", "已将该公司的企业信息填入第一部分。")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _on_company_changed(self, _text: str = "") -> None:
        if self._loading_record or not hasattr(self, "_category_combo"):
            return
        self._edit_product_id = ""
        self._identity_readonly = False
        self._set_identity_fields_readonly(False)
        self._reload_categories_for_company()

    def _reload_categories_for_company(self) -> None:
        if not hasattr(self, "_category_combo"):
            return
        company = (self._company_combo.currentText() or "").strip()
        try:
            from src.product_code_service import (
                format_config_label,
                get_company_configs,
            )

            self._configs = get_company_configs(company)
        except Exception as _e:
            _log.warning("加载公司产品类别失败: %s", _e)
            self._configs = []

        self._category_combo.blockSignals(True)
        self._category_combo.clear()
        self._category_combo.addItem("", None)
        for cfg in self._configs:
            self._category_combo.addItem(
                format_config_label(cfg, self._configs), cfg
            )
        if not self._configs:
            hint_idx = self._category_combo.count()
            self._category_combo.addItem("（该公司尚未配置产品类别）", None)
            item = self._category_combo.model().item(hint_idx)
            if item is not None:
                item.setEnabled(False)
            self._id_hint_label.setText(
                "请先到「公司配置 → 产品类别设置」中维护类别、编号和型号位数"
            )
        else:
            self._id_hint_label.setText("选择产品类别后自动匹配编号并分配型号")
        self._category_combo.blockSignals(False)
        self._category_combo.setCurrentIndex(0)
        self._on_category_changed()

    def _reload_variant_combo(self) -> None:
        cfg = self._current_config
        self._variant_combo.blockSignals(True)
        self._variant_combo.clear()
        self._variant_combo.addItem("（新编号 / 自动分配）", None)
        if cfg:
            try:
                from src.product_code_service import collect_models

                models = collect_models(
                    (self._company_combo.currentText() or "").strip(), cfg
                )
                for model in models:
                    label = model.get("example_code") or model.get("core") or ""
                    name = model.get("name") or ""
                    self._variant_combo.addItem(
                        f"{label}  {name}".strip(), model.get("core")
                    )
            except Exception as _e:
                _log.warning("加载已有型号失败: %s", _e)
        self._variant_combo.blockSignals(False)
        self._variant_combo.setCurrentIndex(0)

    def _on_category_changed(self, _index: int = -1) -> None:
        if self._loading_record or not hasattr(self, "_suffix_edit"):
            return
        cfg = self._category_combo.currentData()
        self._current_config = cfg if isinstance(cfg, dict) else None
        self._set_line(self._suffix_edit, "")
        self._set_line(self._model_edit, "")
        self._variant_combo.blockSignals(True)
        self._variant_combo.clear()
        self._variant_combo.blockSignals(False)
        if not self._current_config:
            self._prefix_edit.clear()
            self._product_id_label.setText("—")
            self._id_error_label.clear()
            return
        self._prefix_edit.setText(str(self._current_config.get("产品编号") or ""))
        self._name_auto_filled = True
        self._name_en_auto_filled = True
        if not self._identity_readonly:
            self._reload_variant_combo()
            self._on_auto_code_clicked()

    def _set_line(self, widget: QLineEdit, text: str) -> None:
        widget.blockSignals(True)
        widget.setText(text or "")
        widget.blockSignals(False)

    def _on_variant_changed(self, _index: int = -1) -> None:
        if self._loading_record:
            return
        if not self._current_config:
            return
        core = self._variant_combo.currentData()
        if not core:
            self._on_auto_code_clicked()
            return
        self._set_line(self._model_edit, str(core))
        try:
            from src.product_code_service import suggest_variant_suffix

            suffix, err = suggest_variant_suffix(
                (self._company_combo.currentText() or "").strip(),
                self._current_config,
                str(core),
            )
            self._set_line(self._suffix_edit, "" if err else suffix)
        except Exception:
            self._set_line(self._suffix_edit, "")
        self._on_product_identity_changed()

    def _on_auto_code_clicked(self) -> None:
        if self._identity_readonly or not self._current_config:
            return
        try:
            from src.product_code_service import assign_new_code

            result = assign_new_code(
                (self._company_combo.currentText() or "").strip(),
                self._current_config,
            )
        except Exception as e:
            self._id_error_label.setText(str(e))
            return
        if not result.get("ok"):
            self._id_error_label.setText(result.get("error") or "自动编号失败")
            return
        self._set_line(self._model_edit, result.get("core") or "")
        self._set_line(self._suffix_edit, "")
        self._variant_combo.blockSignals(True)
        self._variant_combo.setCurrentIndex(0)
        self._variant_combo.blockSignals(False)
        self._on_product_identity_changed()

    def _on_product_identity_changed(self) -> None:
        # 防抖：连续击键只触发一次预览计算，避免每键都做 ProductArchive 磁盘 I/O
        self._product_id_preview_timer.start()

    def _build_current_code(self) -> str:
        if not self._current_config:
            return ""
        prefix = (self._prefix_edit.text() or "").strip()
        core = (self._model_edit.text() or "").strip()
        suffix = (self._suffix_edit.text() or "").strip()
        if not prefix or not core:
            return ""
        if not suffix:
            return f"{prefix} {core}"
        if suffix.startswith("/"):
            return f"{prefix} {core}{suffix}"
        return f"{prefix} {core} {suffix}"

    def _auto_fill_names(self, cn_name: str, en_name: str) -> None:
        if self._name_auto_filled or not (self._product_edit.text() or "").strip() or (
            self._product_edit.text().strip() == self._last_auto_cn
        ):
            if (self._product_edit.text() or "").strip() != (cn_name or ""):
                self._product_edit.setText(cn_name or "")
        if self._name_en_auto_filled or not (self._product_en_edit.text() or "").strip() or (
            self._product_en_edit.text().strip() == self._last_auto_en
        ):
            if (self._product_en_edit.text() or "").strip() != (en_name or ""):
                self._product_en_edit.setText(en_name or "")
        self._last_auto_cn = cn_name or ""
        self._last_auto_en = en_name or ""

    def _set_identity_fields_readonly(self, readonly: bool) -> None:
        self._identity_readonly = readonly
        for widget in (
            self._category_combo,
            self._prefix_edit,
            self._model_edit,
            self._suffix_edit,
            self._variant_combo,
            self._auto_btn,
        ):
            widget.setEnabled(not readonly)
        if readonly:
            self._id_hint_label.setText("已建档，类别、编号、型号与后缀不可修改")
        else:
            self._id_hint_label.setText("选择产品类别后自动匹配编号并分配型号")

    def _update_product_id_preview(self) -> None:
        if self._identity_readonly and self._edit_product_id:
            self._product_id_label.setText(self._edit_product_id)
            self._id_error_label.setText("")
            return
        if not self._current_config:
            self._product_id_label.setText("—")
            self._id_error_label.clear()
            return
        code = self._build_current_code()
        if not code:
            self._product_id_label.setText("—")
            self._id_error_label.clear()
            return
        try:
            from src.product_code_service import validate_manual_code

            company = (self._company_combo.currentText() or "").strip()
            result = validate_manual_code(
                company,
                self._current_config,
                code,
                owner_product_id=self._edit_product_id,
            )
            if not result.get("ok"):
                self._product_id_label.setText("—")
                self._id_error_label.setText(result.get("error") or "")
                return
            self._product_id_label.setText(result.get("product_id") or "—")
            self._id_error_label.setText("")
            if not self._identity_readonly:
                self._auto_fill_names(
                    result.get("chinese_name") or "",
                    result.get("english_name") or "",
                )
        except Exception as e:
            self._product_id_label.setText("—")
            self._id_error_label.setText(str(e))

    def _on_save_formula(self) -> None:
        """保存当前产品成分表到配方管理数据库"""
        company = (self._company_combo.currentText() or "").strip()
        if not company:
            QMessageBox.warning(self, "提示", "请先选择公司名称。")
            return
        version = (self._version_edit.text() or "").strip()
        revision_date = (self._revision_edit.text() or "").strip()
        product_name = (self._product_edit.text() or "").strip()
        product_name_en = (self._product_en_edit.text() or "").strip()
        product_id = (self._edit_product_id or "").strip()

        cfg = self._current_config if isinstance(self._current_config, dict) else None
        category = str(cfg.get("产品类别") or "").strip() if cfg else ""
        myh_code = self._build_current_code()
        parsed = None

        if not self._identity_readonly:
            if not cfg:
                QMessageBox.warning(self, "提示", "请选择产品类别（请先在公司配置中维护）。")
                return
            if not myh_code:
                QMessageBox.warning(self, "提示", "请填写产品型号。")
                return
            try:
                from src.product_code_service import validate_manual_code

                checked = validate_manual_code(
                    company, cfg, myh_code, owner_product_id=self._edit_product_id
                )
            except Exception as e:
                QMessageBox.critical(self, "错误", f"编号校验失败：{e}")
                return
            if not checked.get("ok"):
                QMessageBox.warning(self, "提示", checked.get("error") or "编号校验失败")
                return
            parsed = checked.get("parsed")
            if not product_name:
                product_name = checked.get("chinese_name") or ""
                self._product_edit.setText(product_name)
            if not product_name_en:
                product_name_en = checked.get("english_name") or ""
                self._product_en_edit.setText(product_name_en)
            try:
                from src.product_archive import ProductArchive

                arch = ProductArchive()
                ok, pid_or_err, _rec = arch.register_product(
                    company,
                    category,
                    myh_code,
                    product_name,
                    english_name=product_name_en,
                    config=cfg,
                )
                if not ok:
                    QMessageBox.warning(self, "提示", pid_or_err)
                    return
                product_id = pid_or_err
                self._edit_product_id = product_id
                self._set_identity_fields_readonly(True)
                self._product_id_label.setText(product_id)
            except ImportError as e:
                QMessageBox.critical(self, "错误", f"产品档案模块不可用：{e}")
                return
        elif not product_id:
            QMessageBox.warning(self, "提示", "当前产品缺少产品 ID，请重新建档。")
            return

        if not product_name:
            QMessageBox.warning(self, "提示", "请填写产品名称。")
            return

        ingredients = self._ingredient_manager.get_all() if self._ingredient_manager else []
        physical_props = [[lbl, val] for (lbl, val) in self._collect_physical_props()]
        process_text = ""
        if hasattr(self, "_process_edit"):
            process_text = (self._process_edit.toPlainText() or "").strip()
        physical_test_data = self._collect_physical_test_data(show_warning=True)
        if physical_test_data is None:
            return
        try:
            from src.formula_database import FormulaDatabase

            db = FormulaDatabase()
            record = {
                "公司名称": company,
                "产品名称": product_name,
                "产品英文名称": product_name_en,
                "产品ID": product_id,
                "产品类别": category,
                "MYH产品编号": myh_code,
                "版本号": version or "1.0",
                "修订日期": revision_date or "",
                "成分列表": ingredients,
                "理化性质": physical_props,
                "生产工艺": process_text,
                "混合物试验数据": physical_test_data,
            }
            if parsed is None and myh_code:
                try:
                    from src.product_id_generator import parse_myh_code

                    parsed = parse_myh_code(
                        myh_code,
                        [str(cfg.get("产品编号") or "")] if cfg else None,
                    )
                except Exception:
                    parsed = None
            if parsed is not None:
                record["产品编号前缀"] = parsed.prefix
                record["产品型号"] = parsed.core
                record["版本后缀"] = parsed.suffix
            elif cfg:
                record["产品编号前缀"] = str(cfg.get("产品编号") or "").strip()
            db.add_record(record)
            # 同步更新主窗口缓存
            if hasattr(self._main, "_last_physical_props"):
                self._main._last_physical_props = self._collect_physical_props()
            if hasattr(self._main, "_last_production_process"):
                self._main._last_production_process = process_text
            self._store_physical_test_data_in_main(physical_test_data)
            QMessageBox.information(self, "完成", f"已保存到配方管理数据库。（产品ID：{product_id}）")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))

    def _resolve_export_template_for_ingredient(self) -> Optional[Dict[str, Any]]:
        """根据公司名称解析导出用文件模板。"""
        try:
            from src.template_manager import load_template, get_default_template_id
            from src.company_config_database import CompanyConfigDatabase
        except ImportError:
            return None
        company_name = (self._company_combo.currentText() or "").strip()
        template_id = None
        if company_name:
            db = CompanyConfigDatabase()
            rec = db.get_by_company_name(company_name)
            if rec:
                template_id = (rec.get("文件模板") or "").strip()
        if not template_id:
            template_id = get_default_template_id()
        if template_id:
            return load_template(template_id)
        return None

    def _on_export_ingredient_table(self) -> None:
        """导出产品成分表为 Word 文档。"""
        product_name = (self._product_edit.text() or "").strip()
        revision_date = (self._revision_edit.text() or "").strip()
        version = (self._version_edit.text() or "").strip()
        try:
            from src.msds_filename_helper import get_ingredient_table_filename
        except ImportError:
            QMessageBox.critical(self, "错误", "无法导入文件名生成模块。")
            return
        default_name, err = get_ingredient_table_filename(product_name, revision_date, version, ".docx")
        if err:
            QMessageBox.warning(self, "提示", err)
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else (default_name or "")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出成分表", initial, "Word (*.docx);;All (*.*)"
        )
        if not path:
            return
        company_name = (self._company_combo.currentText() or "").strip()
        ingredients = self._ingredient_manager.get_all() if self._ingredient_manager else []
        physical_props = self._collect_physical_props()
        process_text = ""
        if hasattr(self, "_process_edit"):
            process_text = (self._process_edit.toPlainText() or "").strip()
        template = self._resolve_export_template_for_ingredient()
        logo_path = None
        if company_name:
            try:
                from src.company_config_database import CompanyConfigDatabase
                db = CompanyConfigDatabase()
                rec = db.get_by_company_name(company_name)
                if rec and (rec.get("公司Logo") or "").strip():
                    logo_path = (rec.get("公司Logo") or "").strip()
                    if not Path(logo_path).exists():
                        logo_path = None
            except Exception:
                pass
        if template and (template.get("logo_path") or "").strip():
            lp = (template.get("logo_path") or "").strip()
            if Path(lp).exists():
                logo_path = lp
        try:
            from src.word_exporter import export_ingredient_table_to_word
            success = export_ingredient_table_to_word(
                company_name=company_name,
                product_name=product_name,
                version=version,
                revision_date=revision_date,
                ingredients=ingredients,
                physical_props=physical_props,
                process_text=process_text,
                output_path=path,
                logo_path=logo_path,
                template=template,
            )
            if success:
                set_last_file_dir(path)
                QMessageBox.information(self, "成功", "产品成分表已导出。")
            else:
                QMessageBox.critical(self, "错误", "导出失败。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败：{e}")

    def load_formula_data(self, record: Dict[str, Any]) -> None:
        """将配方记录加载到当前弹窗（版本号、修订日期、产品名称、成分列表、理化性质）"""
        version = (record.get("版本号") or "").strip()
        revision_date = (record.get("修订日期") or "").strip()
        product_name = (record.get("产品名称") or "").strip()
        product_name_en = (record.get("产品英文名称") or "").strip()
        company = (record.get("公司名称") or "").strip()
        self._edit_product_id = (record.get("产品ID") or "").strip()
        cat = (record.get("产品类别") or "").strip()
        myh = (record.get("MYH产品编号") or "").strip()

        self._loading_record = True
        try:
            # 必须先设公司，再重建类别下拉，最后回填类别/型号
            if company:
                idx = self._company_combo.findText(company)
                if idx < 0:
                    self._company_combo.addItem(company)
                    idx = self._company_combo.count() - 1
                self._company_combo.blockSignals(True)
                self._company_combo.setCurrentIndex(idx)
                self._company_combo.blockSignals(False)
            self._reload_categories_for_company()

            from src.product_id_generator import parse_myh_code

            prefix = (record.get("产品编号前缀") or "").strip()
            core = (record.get("产品型号") or "").strip()
            suffix = (record.get("版本后缀") or "").strip()
            parsed = parse_myh_code(myh, [prefix] if prefix else None) if myh else None
            if parsed:
                prefix = prefix or parsed.prefix
                cur_core = parsed.core
                suf = parsed.suffix
            else:
                cur_core = core
                suf = suffix
            cur_core = cur_core or core
            if not prefix and parsed:
                prefix = parsed.prefix

            config = None
            index = -1
            for i in range(self._category_combo.count()):
                data = self._category_combo.itemData(i)
                if not isinstance(data, dict):
                    continue
                if cat and str(data.get("产品类别") or "").strip() != cat:
                    continue
                if prefix and str(data.get("产品编号") or "").strip().casefold() != prefix.casefold():
                    continue
                if cur_core and int(data.get("型号位数") or 0) != len(cur_core):
                    continue
                config = data
                index = i
                break
            if config is None and cat:
                # 历史记录不在当前配置中：现场补一个只读展示项
                config = {
                    "公司名称": company,
                    "产品类别": cat,
                    "中文名称": product_name,
                    "英文名称": "",
                    "产品编号": prefix,
                    "识别码": cur_core[:1] if cur_core else "",
                    "型号位数": len(cur_core) if cur_core else 3,
                    "起始序号": 1,
                }
                self._category_combo.addItem(cat, config)
                index = self._category_combo.count() - 1
            if index < 0:
                index = 0
            self._category_combo.blockSignals(True)
            self._category_combo.setCurrentIndex(index)
            self._category_combo.blockSignals(False)
            self._current_config = config if isinstance(config, dict) else None

            self._prefix_edit.setText(prefix or "")
            self._set_line(self._model_edit, cur_core or "")
            self._set_line(self._suffix_edit, suf or "")
            self._reload_variant_combo()
            self._set_identity_fields_readonly(bool(self._edit_product_id))
            self._update_product_id_preview()
        finally:
            self._loading_record = False

        self._version_edit.setText(version)
        self._revision_edit.setText(revision_date)
        self._product_edit.setText(product_name)
        self._product_en_edit.setText(product_name_en)
        self._name_auto_filled = False
        self._name_en_auto_filled = False
        if self._main:
            self._main._version = version
            self._main._revision_date = revision_date
            self._main._product_name = product_name
            if hasattr(self._main, "set_product_name") and product_name:
                self._main.set_product_name(product_name)
        ingredients = record.get("成分列表") or []
        if self._ingredient_manager:
            self._ingredient_manager.set_all(ingredients)
        self._refresh_table()
        while self._physical_props_fields:
            entry = self._physical_props_fields.pop(0)
            w = entry.get("row_widget")
            if w:
                self._phys_grid.removeWidget(w)
                # 必须在重建新行前立即隐藏并脱离父控件；旧行等到 DeferredDelete
                # 期间仍会叠在新行上，正是打开配方表时理化性质行堆叠的原因。
                w.hide()
                w.setParent(None)
                w.deleteLater()
        while self._phys_grid.count():
            item = self._phys_grid.takeAt(0)
            w = item.widget() if item else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        phys = record.get("理化性质") or []
        for item in phys:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                label_text = str(item[0]).strip() or "字段名称"
                value_text = str(item[1]).strip()
            elif isinstance(item, dict):
                label_text = str(item.get("label", item.get("label_text", "")) or "").strip() or "字段名称"
                value_text = str(item.get("value", "") or "").strip()
            else:
                continue
            self._add_physical_prop_row(label_text, value_text)
        if not phys:
            for label_text in ["外观", "气味", "pH值", "熔点", "沸点", "闪点", "密度", "溶解性"]:
                self._add_physical_prop_row(label_text)
        self._schedule_phys_layout_refresh()
        # 更新主窗口缓存的理化性质与生产工艺
        if self._main and hasattr(self._main, "_last_physical_props"):
            self._main._last_physical_props = self._collect_physical_props()
        if hasattr(self, "_process_edit") and self._main and hasattr(self._main, "_last_production_process"):
            process_text = str(record.get("生产工艺") or "").strip()
            self._process_edit.setPlainText(process_text)
            self._main._last_production_process = process_text
        mixture_data = record.get("混合物试验数据")
        if isinstance(mixture_data, dict):
            if self._main is not None and hasattr(self._main, "_form_data"):
                self._main._form_data["physical_test_data"] = dict(mixture_data)
            if getattr(self, "_physical_test_widget", None) is not None:
                self._physical_test_widget.set_data(mixture_data)

    def _add_physical_prop_row(self, label_text: str = "字段名称", value_text: str = "") -> None:
        """添加一条理化性质字段（标签 + 输入框 + 删除），并放入网格下一空位。"""
        idx = len(self._physical_props_fields)
        row_widget = QFrame()
        row_widget.setStyleSheet("QFrame { background: white; }")
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(4, 2, 4, 2)
        lbl = QLineEdit()
        lbl.setText(label_text)
        lbl.setPlaceholderText("字段名称")
        lbl.setStyleSheet("font-size: 9pt; color: #374151; min-width: 70px; padding: 2px;")
        row_layout.addWidget(lbl)
        row_layout.addWidget(QLabel("："))
        value_edit = QLineEdit()
        value_edit.setPlaceholderText("请输入")
        value_edit.setStyleSheet("font-size: 9pt; padding: 4px;")
        if value_text:
            value_edit.setText(value_text)
        row_layout.addWidget(value_edit, 1)
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self._remove_physical_prop_row(row_widget))
        row_layout.addWidget(del_btn)
        self._physical_props_fields.append({"label": lbl, "value": value_edit, "row_widget": row_widget})
        self._phys_grid.addWidget(row_widget, idx, 0)
        self._schedule_phys_layout_refresh()

    def _schedule_phys_layout_refresh(self) -> None:
        """动态增删/加载理化性质行后，下一次事件循环重新激活网格布局。"""
        def _refresh() -> None:
            try:
                grid = getattr(self, "_phys_grid", None)
                if grid is None:
                    return
                grid.invalidate()
                grid.activate()
                content = grid.parentWidget()
                if content is not None:
                    content.updateGeometry()
            except RuntimeError:
                pass
        QTimer.singleShot(0, _refresh)

    def _remove_physical_prop_row(self, row_widget: QWidget) -> None:
        """移除一条理化性质字段并重新排布网格。"""
        for i, entry in enumerate(self._physical_props_fields):
            if entry.get("row_widget") is row_widget:
                self._physical_props_fields.pop(i)
                break
        self._phys_grid.removeWidget(row_widget)
        row_widget.hide()
        row_widget.setParent(None)
        row_widget.deleteLater()
        # 重新排布剩余行；先隐藏/移除旧行控件，避免旧行残留叠在新行上。
        for entry in self._physical_props_fields:
            w = entry.get("row_widget")
            if w is not None:
                self._phys_grid.removeWidget(w)
        while self._phys_grid.count():
            item = self._phys_grid.takeAt(0)
            w = item.widget() if item else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for i, entry in enumerate(self._physical_props_fields):
            w = entry.get("row_widget")
            if w:
                w.show()
                self._phys_grid.addWidget(w, i, 0)
        self._schedule_phys_layout_refresh()

    def _on_add_physical_prop_field(self) -> None:
        """添加字段按钮：新增一条默认标签为「字段名称」的理化性质行。"""
        self._add_physical_prop_row("字段名称")

    def _resolve_cas_before_add(self, cas: str, chinese: str, english: str) -> tuple:
        """添加前 CAS Common Chemistry 校验：若配置了 API 则返回 (standard_cas, standard_name)；否则返回 (cas, english)。"""
        query = (cas or chinese or english or "").strip()
        if not query:
            return (cas, english)
        try:
            from src.api_keys import get_cas_api_key, is_offline_mode
            from src.fetchers.cas_auth import CasAuthenticator
        except ImportError:
            return (cas, english)
        # 离线模式直接跳过网络校验，避免 UI 线程被阻塞
        try:
            if is_offline_mode and is_offline_mode():
                return (cas, english)
        except Exception:
            pass
        try:
            if not get_cas_api_key or not get_cas_api_key():
                return (cas, english)
        except Exception:
            return (cas, english)
        try:
            auth = CasAuthenticator()
            v = auth.validate_and_search(query)
            if not v.get("available"):
                return (cas, english)
            if v.get("standard_cas"):
                std_name = (v.get("standard_name") or "").strip() or english
                return (v["standard_cas"], std_name)
            suggestions = v.get("suggestions") or []
            if suggestions:
                msg = "未找到精确匹配，是否采用以下标准信息？\n\n" + "\n".join(
                    f"CAS: {s.get('cas', '')}，名称: {s.get('name', '')}" for s in suggestions[:5]
                )
                msg += "\n\n点击「是」将采用第一条并添加。"
                if QMessageBox.question(
                    self, "CAS 校验", msg,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                ) == QMessageBox.StandardButton.Yes:
                    s0 = suggestions[0]
                    return (s0.get("cas") or cas, (s0.get("name") or "").strip() or english)
        except Exception as e:
            # 网络/HTTP 等异常不应中断添加流程，降级为不做校验
            _log.warning("CAS 校验失败，跳过校验: %s", e)
        return (cas, english)

    def _on_add_ingredient(self):
        chinese = self._chinese_edit.text().strip()
        english = self._english_edit.text().strip()
        cas = self._cas_edit.text().strip()
        concentration = self._concentration_edit.text().strip()
        if not (chinese or english or cas):
            QMessageBox.warning(self, "警告", "请至少填写中文名、英文名或 CAS 号之一！")
            return
        # 添加前调用 CAS Common Chemistry 验证 CAS 正确性（若已配置 API）
        cas, english = self._resolve_cas_before_add(cas, chinese, english)
        self._ingredient_manager.add_ingredient(chinese, english, cas, concentration)
        self._chinese_edit.clear()
        self._english_edit.clear()
        self._cas_edit.clear()
        self._concentration_edit.clear()
        self._refresh_table()
        # 后台判定危险状态（保持 worker 引用，避免被回收导致闪退）
        ingredients = self._ingredient_manager.get_all()
        if ingredients:
            last = ingredients[-1]
            conc = str(last.get("concentration") or "0").replace("%", "").strip() or "0"
            try:
                mass = float(conc)
            except (TypeError, ValueError):
                mass = 0.0
            ing_for_check = {
                "cas": (last.get("cas_number") or "").strip(),
                "name": (last.get("english_name") or "").strip(),
                "name_cn": (last.get("chinese_name") or "").strip(),
                "mass_percent": mass,
            }
            last_ref = self._ingredient_manager.ingredients[-1] if getattr(self._ingredient_manager, "ingredients", None) else None
            worker = HazardWorker(len(ingredients) - 1, ing_for_check, ingredient_ref=last_ref)
            worker.finished.connect(self._on_hazard_finished)
            self._hazard_workers.append(worker)
            worker.start()

    def _on_hazard_finished(self, ing_idx: int, status: str, hazard_reason: str = ""):
        worker = self.sender()
        if worker is not None and worker in self._hazard_workers:
            self._hazard_workers.remove(worker)
            worker.deleteLater()
        if self._dialog_closed:
            return
        target = None
        ref = getattr(worker, "ingredient_ref", None) if worker is not None else None
        if ref is not None:
            for row in self._ingredient_manager.ingredients:
                if row is ref:
                    target = row
                    break
        else:
            # 仅兼容无 sender 的直接调用/旧测试；真实异步任务始终携带 ref。
            if ing_idx < len(self._ingredient_manager.ingredients):
                target = self._ingredient_manager.ingredients[ing_idx]
        if target is not None:
            target["hazard_status"] = status
            target["hazard_reason"] = hazard_reason or ""
            self._ingredient_manager.save()
        self._refresh_table()

    def _on_auto_fill_info(self):
        chinese = self._chinese_edit.text().strip()
        english = self._english_edit.text().strip()
        cas = self._cas_edit.text().strip()
        if not (chinese or english or cas):
            QMessageBox.warning(self, "警告", "请至少输入中文名称、英文名称或 CAS 号之一！")
            return
        try:
            from src.common_chemical_database import CommonChemicalDatabase
            from .fuzzy_search_result_dialog import FuzzySearchResultDialog, _looks_like_cas
            db = CommonChemicalDatabase()
            if cas and _looks_like_cas(cas):
                chem = db.search_by_cas(cas)
                if chem:
                    self._chinese_edit.setText(chem.get("chinese_name", "") or "")
                    self._english_edit.setText(chem.get("english_name", "") or "")
                    self._cas_edit.setText(chem.get("cas_number", "") or "")
                    QMessageBox.information(self, "成功", "已从常见化学品数据库自动填充信息！")
                    return
                QMessageBox.information(self, "提示", "常见化学品数据库未检索到该 CAS 号，请手动输入。")
                return
            name = chinese or english
            if not name:
                QMessageBox.information(self, "提示", "常见化学品数据库未检索到信息，请手动输入。")
                return
            results = db.search_by_name(name)
            if not results:
                QMessageBox.information(self, "提示", "常见化学品数据库未检索到信息，请手动输入。")
                return
            results = db.sort_by_relevance(results, name)
            def on_import(chem: dict):
                self._chinese_edit.setText(chem.get("chinese_name", "") or "")
                self._english_edit.setText(chem.get("english_name", "") or "")
                self._cas_edit.setText(chem.get("cas_number", "") or "")
            dlg = FuzzySearchResultDialog(results, on_import=on_import, parent=self)
            dlg.exec()
        except Exception as e:
            QMessageBox.warning(self, "警告", f"常见化学品数据库不可用或检索失败：{e}")

    def _on_delete_ingredient(self, row: int):
        self._ingredient_manager.remove_ingredient(row)
        self._refresh_table()

    def _on_clear_all(self):
        if QMessageBox.question(
            self, "确认", "确定要清空所有成分吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        ) == QMessageBox.StandardButton.Yes:
            self._ingredient_manager.clear()
            self._refresh_table()

    def _collect_physical_test_data(self, show_warning: bool = False):
        """收集右下方混合物试验数据；校验失败返回 None。"""
        widget = getattr(self, "_physical_test_widget", None)
        if widget is None or not hasattr(widget, "collect_validated_data"):
            return {}
        try:
            data, err = widget.collect_validated_data()
        except Exception as exc:
            if show_warning:
                QMessageBox.warning(self, "混合物试验数据", str(exc))
            return None
        if err:
            if show_warning:
                QMessageBox.warning(self, "混合物试验数据", err)
            return None
        return data or {}

    def _collect_physical_props(self) -> List[Tuple[str, str]]:
        """收集当前理化性质字段，返回 (label, value) 列表。"""
        physical_props: List[Tuple[str, str]] = []
        for prop in self._physical_props_fields:
            lbl = prop.get("label")
            value_w = prop.get("value")
            if not lbl or not value_w:
                continue
            label_text = (lbl.text() or "").replace("：", "").replace(":", "").strip()
            if not label_text:
                continue
            value = (value_w.text() or "").strip()
            physical_props.append((label_text, value))
        return physical_props

    def _store_physical_test_data_in_main(self, data: Optional[Dict[str, Any]] = None) -> None:
        main = getattr(self, "_main", None)
        if main is None or not hasattr(main, "_form_data"):
            return
        if data is None:
            data = self._collect_physical_test_data(show_warning=False)
        if data is None:
            return
        old = (main._form_data or {}).get("physical_test_data") or {}
        if old != data:
            main._form_data["physical_test_data"] = dict(data)
            for attr in ("_last_assessment", "_assessment_review_ack"):
                if hasattr(main, attr):
                    setattr(main, attr, None)
            main._form_data["assessment_snapshot"] = {}
            main._form_data["review_approval"] = {}
            # 旧自动检索结果和仍打开的检索窗口审核状态也必须失效。
            if hasattr(main, "_auto_retrieve_dialog_result"):
                main._auto_retrieve_dialog_result = None
            main._data_revision = int(getattr(main, "_data_revision", 0)) + 1
            dlg = getattr(main, "_auto_retrieve_dialog", None)
            if dlg is not None:
                try:
                    dlg._review_confirmed = False
                    dlg._review_report = None
                    if hasattr(dlg, "_fill_btn"):
                        dlg._fill_btn.setEnabled(False)
                    if hasattr(dlg, "_review_ack_cb"):
                        dlg._review_ack_cb.setChecked(False)
                        dlg._review_ack_cb.setEnabled(False)
                    if hasattr(dlg, "_review_text"):
                        dlg._review_text.clear()
                except RuntimeError:
                    pass

    def _save_dialog_state_to_main(self) -> None:
        """将当前弹窗中的关键信息缓存回主窗口，供下次打开时恢复。"""
        main = getattr(self, "_main", None)
        if not main:
            return
        version = (self._version_edit.text() or "").strip()
        revision_date = (self._revision_edit.text() or "").strip()
        product_name = (self._product_edit.text() or "").strip()
        if version:
            main._version = version
        if revision_date:
            main._revision_date = revision_date
        if product_name:
            main._product_name = product_name
            if hasattr(main, "set_product_name"):
                main.set_product_name(product_name)
        if hasattr(main, "_last_physical_props"):
            main._last_physical_props = self._collect_physical_props()
        if hasattr(self, "_process_edit") and hasattr(main, "_last_production_process"):
            process_text = (self._process_edit.toPlainText() or "").strip()
            main._last_production_process = process_text
        self._store_physical_test_data_in_main()

    def _hand_off_running_workers(self) -> None:
        """关闭弹窗时，把仍在运行的后台线程交由主窗口持有，避免被回收导致闪退。"""
        main = getattr(self, "_main", None)
        # 危险判定线程
        for worker in list(self._hazard_workers):
            try:
                worker.finished.disconnect(self._on_hazard_finished)
            except Exception:
                pass
            if worker.isRunning() and main is not None:
                main._register_orphan_worker(worker)
            else:
                worker.deleteLater()
        self._hazard_workers.clear()
        # 一键导入线程
        if self._import_worker is not None:
            try:
                self._import_worker.finished.disconnect(self._on_import_finished)
            except Exception:
                pass
            if self._import_worker.isRunning() and main is not None:
                main._register_orphan_worker(self._import_worker)
            else:
                self._import_worker.deleteLater()
            self._import_worker = None

    def _validate_embedded_before_close(self) -> bool:
        """关闭前校验内嵌试验数据；非法值必须提示并留在弹窗，不能静默丢失。"""
        widget = getattr(self, "_physical_test_widget", None)
        if widget is None or not hasattr(widget, "collect_validated_data"):
            return True
        try:
            _data, err = widget.collect_validated_data()
        except Exception as exc:
            err = str(exc)
        if err:
            QMessageBox.warning(
                self, "混合物试验数据",
                err + "\n\n请修正右下方试验数据后再关闭。",
            )
            return False
        return True

    def _on_close_clicked(self):
        if not self._validate_embedded_before_close():
            return
        self._dialog_closed = True
        self._save_dialog_state_to_main()
        self._hand_off_running_workers()
        self.accept()

    def closeEvent(self, event):
        """关闭时断开 worker 回调并标记已关闭，避免导入完成后访问已销毁的控件。"""
        if not self._validate_embedded_before_close():
            event.ignore()
            return
        self._dialog_closed = True
        self._save_dialog_state_to_main()
        self._hand_off_running_workers()
        super().closeEvent(event)

    def reject(self):
        """Escape 或取消时同样断开 worker，避免导入完成后访问已销毁的控件。"""
        if not self._validate_embedded_before_close():
            return
        self._dialog_closed = True
        self._save_dialog_state_to_main()
        self._hand_off_running_workers()
        super().reject()

    def _on_import_to_section3(self):
        """一键导入：在后台线程执行危险判定与检索，主线程负责 UI 更新"""
        ingredients = self._ingredient_manager.get_all()
        if not ingredients:
            QMessageBox.warning(self, "警告", "成分列表为空！")
            return
        if not self._main._check_concentration_sum_100(ingredients):
            QMessageBox.warning(self, "警告", "请补全成分表，成分含量比例总和必须为 100%。")
            return
        version = self._version_edit.text().strip()
        revision_date = self._revision_edit.text().strip()
        product_name = self._product_edit.text().strip()
        physical_props = []
        for prop in self._physical_props_fields:
            lbl = prop.get("label")
            value_w = prop.get("value")
            if not lbl or not value_w:
                continue
            label_text = (lbl.text() or "").replace("：", "").replace(":", "").strip()
            if not label_text:
                continue
            value = (value_w.text() or "").strip()
            if not value:
                value = "不适用"
            physical_props.append((label_text, value))
        self._import_btn.setEnabled(False)
        self._import_btn.setText("导入中...")
        self._import_worker = ImportWorker(
            version=version,
            revision_date=revision_date,
            product_name=product_name,
            physical_props=physical_props,
            ingredients=ingredients,
            check_concentration_sum_100=self._main._check_concentration_sum_100,
            concentration_to_fuzzy_range=self._main._concentration_to_fuzzy_range,
        )
        self._import_worker.finished.connect(self._on_import_finished)
        self._import_worker.start()

    def _on_import_finished(self, success: bool, payload: Optional[Dict], error_msg: str):
        try:
            if getattr(self, "_dialog_closed", False):
                return
        except RuntimeError:
            return
        try:
            self._import_btn.setEnabled(True)
            self._import_btn.setText("一键导入")
        except RuntimeError:
            pass
        self._import_worker = None
        if not success:
            QMessageBox.warning(self, "错误", error_msg or "导入过程发生未知错误。")
            return
        if not payload:
            return
        # 无论是否有危险化学品，都先更新版本、产品名称、第九部分理化性质等信息
        version = payload.get("version", "")
        revision_date = payload.get("revision_date", "")
        product_name = payload.get("product_name", "")
        if version:
            self._main._version = version
        if revision_date:
            self._main._revision_date = revision_date
        if product_name:
            self._main._product_name = product_name
            self._main.set_product_name(product_name)
            # 同步写入第一部分的产品名称字段
            try:
                if getattr(self._main, "_sections", None) and len(self._main._sections) >= 1:
                    section1 = self._main._sections[0]
                    if hasattr(self._main, "_fill_field_by_label"):
                        self._main._fill_field_by_label(section1, "产品名称", product_name)
            except Exception as e:
                _log.warning("一键导入后写入第一部分产品名称失败: %s", e)
        if len(getattr(self._main, "_sections", [])) > 8:
            section9 = self._main._sections[8]
            for label_text, value in payload.get("physical_props", []):
                if label_text:
                    self._main._fill_field_by_label(section9, label_text, value)
        hazardous = payload.get("hazardous", [])
        ingredients = payload.get("ingredients", [])
        for ing in ingredients:
            for h in hazardous:
                if (ing.get("cas_number") or "").strip() == (h.get("cas_number") or "").strip():
                    ing["hazard_status"] = h.get("hazard_status", ing.get("hazard_status", "未知"))
                    break
        self._ingredient_manager.save()
        self._refresh_table()
        if not hazardous:
            QMessageBox.information(
                self, "提示",
                "成分表中没有危险化学品，第三部分未导入；已更新产品名称、第九部分理化性质等信息。"
            )
            return
        try:
            from src.section3_builder import build_section3_rows
            section3_data = build_section3_rows(
                hazardous,
                concentration_formatter=self._main._concentration_to_fuzzy_range,
            )
        except ImportError:
            section3_data = [{
                "chinese": ing.get("chinese_name", ""),
                "english": ing.get("english_name", ""),
                "cas": ing.get("cas_number", ""),
                "concentration": self._main._concentration_to_fuzzy_range(ing.get("concentration", "")),
            } for ing in hazardous if ing.get("cas_number")]
        section3_rows = self._main._get_section3_rows()

        def is_empty(rd):
            c = rd.get("chinese") and rd["chinese"].text().strip()
            e = rd.get("english") and rd["english"].text().strip()
            cas = rd.get("cas") and rd["cas"].text().strip()
            conc = rd.get("concentration") and rd["concentration"].text().strip()
            return not (c or e or cas or conc)

        matched_ings = set()
        for row_data in section3_data:
            chinese = row_data.get("chinese", "")
            english = row_data.get("english", "")
            cas = row_data.get("cas", "")
            fuzzy = row_data.get("concentration", "")
            if not cas:
                continue
            for ui_row in section3_rows:
                existing_cas = (ui_row.get("cas") and ui_row["cas"].text().strip()) or ""
                if existing_cas == cas:
                    if ui_row.get("chinese"):
                        ui_row["chinese"].setText(chinese)
                    if ui_row.get("english"):
                        ui_row["english"].setText(english)
                    if ui_row.get("concentration"):
                        ui_row["concentration"].setText(fuzzy)
                    matched_ings.add(cas)
                    break
        empty_rows = [rd for rd in section3_rows if is_empty(rd)]
        remaining = [d for d in section3_data if d.get("cas") not in matched_ings]
        for i, row_data in enumerate(empty_rows):
            if i >= len(remaining):
                break
            d = remaining[i]
            chinese = d.get("chinese", "")
            english = d.get("english", "")
            cas = d.get("cas", "")
            fuzzy = d.get("concentration", "")
            if row_data.get("chinese"):
                row_data["chinese"].setText(chinese)
            if row_data.get("english"):
                row_data["english"].setText(english)
            if row_data.get("cas"):
                row_data["cas"].setText(cas)
            if row_data.get("concentration"):
                row_data["concentration"].setText(fuzzy)
        num_filled = min(len(empty_rows), len(remaining))
        for d in remaining[num_filled:]:
            chinese = d.get("chinese", "")
            english = d.get("english", "")
            cas = d.get("cas", "")
            fuzzy = d.get("concentration", "")
            self._main._add_section3_row(chinese, english, cas, fuzzy)
        fetch_results = payload.get("fetch_results", [])
        success_count = 0
        for data in fetch_results:
            if data and (data.get("section2") or data.get("section9") or data.get("section11") or data.get("section14")):
                try:
                    self._main._auto_fill_section_data(data)
                    success_count += 1
                except Exception as e:
                    _log.warning("_auto_fill_section_data 失败: %s", e)
        msg = f"已导入 {len(hazardous)} 个危险化学品到第三部分（共 {len(ingredients)} 个成分）。"
        if fetch_results:
            msg += f"\n已检索并填写 {success_count}/{len(fetch_results)} 个成分数据到第 2/9/11/14 部分。"
        QMessageBox.information(self, "成功", msg)

    def _raise_auto_retrieve_window(self, dlg) -> None:
        try:
            if dlg.isMinimized():
                dlg.showNormal()
            dlg.raise_()
            dlg.activateWindow()
        except RuntimeError:
            pass

    def _on_show_auto_retrieve(self):
        """打开自动检索和自动填写弹窗"""
        ingredients = self._ingredient_manager.get_all()
        if not ingredients:
            QMessageBox.warning(self, "警告", "成分列表为空！")
            return
        if not self._main._check_concentration_sum_100(ingredients):
            QMessageBox.warning(self, "警告", "请补全成分表，成分含量比例总和必须为 100%。")
            return
        try:
            from .auto_retrieve_dialog import AutoRetrieveDialog
            existing = getattr(self._main, "_auto_retrieve_dialog", None)
            if existing is not None:
                try:
                    if existing.isMinimized():
                        existing.showNormal()
                    existing.raise_()
                    existing.activateWindow()
                    return
                except RuntimeError:
                    self._main._auto_retrieve_dialog = None
            dlg = AutoRetrieveDialog(self._main, self._main)
            self._main._auto_retrieve_dialog = dlg
            dlg.setAttribute(Qt.WA_DeleteOnClose, True)
            dlg.destroyed.connect(lambda: setattr(self._main, "_auto_retrieve_dialog", None))
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            # 等窗口完成首次显示后再置前一次，避免被刚操作过的父窗口抢走焦点。
            QTimer.singleShot(0, lambda d=dlg: self._raise_auto_retrieve_window(d))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开自动检索窗口失败：{e}")
