# -*- coding: utf-8 -*-
"""MSDS PySide6 主窗口：单页垂直滚动 + 右侧快速导航"""

from __future__ import annotations

import sys
from functools import partial
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QScrollArea,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QFileDialog,
    QFrame,
    QMenuBar,
    QMenu,
    QColorDialog,
    QDialog,
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont, QPixmap, QColor, QImage, QPainter

from .sections.section_widget import SectionWidget, append_pictogram_cell
from .sections.section3_widget import Section3Widget
from .sections.section8_widget import Section8Widget
from src.pdf_import_constants import SECTION_TITLES

# 生成器/解析器字段名 → GUI 字段名映射（与 Tkinter 对齐，用于 _fill_field_by_label）
# 注：运输分类、包装组、保护消防人员特殊的防护装备等已由生成器直接输出与 GUI 一致的字段名，无需映射
PARSER_TO_GUI_FIELD: Dict[str, str] = {
    "公司名称": "公司",
    "紧急联系电话": "应急咨询电话",
    "灭火方法": "灭火方法和灭火剂",
    "特殊危险性": "特别危险性",
    "个人防护": "作业人员防护措施、防护装备和应急处置程序",
    "清理方法": "防止发生次生危害的预防措施",
    "操作注意事项": "操作处置",
    "储存条件": "储存",
    "储存注意事项": "储存",
    "危险反应": "危险反应性",
    "皮肤刺激": "皮肤刺激或腐蚀",
    "眼睛刺激": "眼睛刺激或腐蚀",
    "致敏性": "呼吸或皮肤过敏",
    "急性毒性-经口 (ate mix)": "急性毒性",
    "急性毒性-经口 (ATE mix)": "急性毒性",
    "法规信息": "适用法规",
    "标准依据": "适用法规",
    "其他信息": "免责声明",
    "GHS分类": "GHS危险性类别",
    "UN编号": "联合国危险货物编号(UN号)",
    "运输名称": "联合国运输名称",
    "运输危险类别": "联合国危险性分类",
    "运输分类": "联合国危险性分类",
    "包装组": "包装类别",
    "环境危害与海洋污染物": "海洋污染物(是/否)",
}

# 16 部分标题由 pdf_import_constants.SECTION_TITLES 提供


class MSDSMainWindow(QMainWindow):
    """MSDS 主窗口：工具栏 + 单页垂直滚动内容 + 右侧快速导航"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("MSDS 表单生成工具 - V6专业版 (PySide6)")
        self.setMinimumSize(1000, 700)
        self.resize(1200, 800)

        # 与 Tkinter 版本一致的数据
        self._version = "1.0"
        self._revision_date = ""
        self._product_name = ""
        # 成分表相关最近一次数据缓存（供成分表弹窗恢复使用）
        self._last_physical_props: List[Tuple[str, str]] = []
        self._last_production_process: str = ""
        self._form_data: Dict[str, Any] = {
            "logo_path": None, "physical_test_data": {},
            "assessment_snapshot": {}, "review_approval": {},
        }
        self._sections: List[QWidget] = []
        self._scroll_area: Optional[QScrollArea] = None
        self._content_widget: Optional[QWidget] = None
        self._nav_list: Optional[QListWidget] = None

        # 主题色（配置管理-颜色管理可修改）
        self._theme_color = "#5D5CDE"

        # 业务模块（延迟导入，与 Tkinter 一致）
        self._ingredient_manager = None
        self._export_word_fn = None
        self._generate_pdf_fn = None
        self._auto_retrieve_dialog_result = None  # 自动检索弹窗结果，供「执行自动填写」使用
        self._auto_retrieve_worker = None  # 弹窗关闭后仍在跑的 RetrieveWorker，防止被回收导致闪退
        self._orphan_workers: list = []  # 通用：弹窗关闭后仍在跑的后台线程，由主窗口持有直至结束
        self._auto_retrieve_dialog = None  # 非模态自动检索窗口引用（show 模式）
        self._ingredient_dialog = None  # 非模态成分表/配方窗口引用（show 模式）
        self._transport_info_dialog = None  # 非模态运输规则/数据弹窗引用
        self._oel_data_dialog = None  # 非模态 OEL/数据版本弹窗引用
        self._last_assessment = None  # 最近一次自动填写使用的统一评估
        self._assessment_review_ack = None  # 与评估 fingerprint 绑定的审核签核
        self._pending_formula_load = None  # 配方版本选择后待加载到成分表的数据
        self._last_saved_form_snapshot: Dict[str, Any] = {}
        self._doc_status = "draft"
        self._label_designer_window = None
        self._load_src()

        self._build_menu()
        self._build_ui()
        self._update_remote_status()
        self._startup_health_hint()

    def _build_menu(self):
        """菜单栏：文件、导出、工具"""
        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")
        file_menu.addAction("新建", self._new_file)
        file_menu.addAction("打开", self._open_file)
        file_menu.addAction("保存至数据库", self._save_to_msds_database)
        file_menu.addAction("另存为", self._save_file)
        file_menu.addSeparator()
        file_menu.addAction("保存为默认", self._save_as_default)
        file_menu.addAction("加载默认", self._load_default)
        file_menu.addSeparator()
        file_menu.addAction("退出", self.close)
        export_menu = menubar.addMenu("导出")
        export_menu.addAction("导出 Word", self._export_word)
        export_menu.addAction("导出 PDF", self._export_pdf)
        export_menu.addSeparator()
        export_menu.addAction("批量导出…", self._batch_export)
        export_menu.addAction("生成客户交付包…", self._delivery_package)
        product_menu = menubar.addMenu("产品")
        product_menu.addAction("产品工作台", self._show_product_hub)
        product_menu.addAction("新建产品向导", self._show_new_product_wizard)
        workflow_menu = product_menu.addMenu("审核工作流")
        workflow_menu.addAction("提交审核", lambda: self._workflow_action("submit_review"))
        workflow_menu.addAction("批准发布", lambda: self._workflow_action("approve"))
        workflow_menu.addAction("退回草稿", lambda: self._workflow_action("reject"))
        workflow_menu.addAction("标记废止", lambda: self._workflow_action("obsolete"))
        workflow_menu.addSeparator()
        workflow_menu.addAction("审核中心 / 版本差异…", self._show_review_center)
        tools_menu = menubar.addMenu("工具")
        tools_menu.addAction("系统诊断", self._show_health_check)
        tools_menu.addAction("审计日志", self._show_audit_viewer)
        tools_menu.addAction("配置管理", self._show_config)
        tools_menu.addAction("文件管理", self._show_file_management)
        tools_menu.addAction("数据库", self._show_database)
        tools_menu.addAction("API管理", self._show_api_management)
        tools_menu.addAction("备份还原", self._show_backup_restore)
        tools_menu.addAction("依赖管理", self._show_dependency_manager)
        tools_menu.addAction("文件模板管理", self._show_file_template_management)
        tools_menu.addAction("SDS一致性检查", self._show_consistency_check)
        tools_menu.addAction("数据质量检查", self._show_data_quality)
        tools_menu.addAction("OEL与数据版本", self._show_oel_data_info)
        tools_menu.addAction("运输规则与数据", self._show_transport_info)
        tools_menu.addAction("服务器连接…", self._show_server_connection)

    def _new_file(self):
        self.load_form_data({
            "version": "1.0",
            "revisionDate": "",
            "productName": "",
            "sections": {},
        })

    def _open_file(self):
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        initial = get_last_file_dir() or ""
        path, _ = QFileDialog.getOpenFileName(self, "打开 JSON", initial, "JSON (*.json);;All (*.*)")
        if not path:
            return
        try:
            import json
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.load_form_data(data)
            set_last_file_dir(path)
            QMessageBox.information(self, "成功", "已加载文件")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开失败：{e}")

    def _load_src(self):
        """加载 src 业务模块（延迟导入）"""
        try:
            from src.word_exporter import export_msds_to_word
            self._export_word_fn = export_msds_to_word
        except ImportError:
            self._export_word_fn = None
        try:
            from src.pdf_generator import generate_msds_pdf
            self._generate_pdf_fn = generate_msds_pdf
        except ImportError:
            self._generate_pdf_fn = None
        try:
            from src.ingredient_manager import IngredientManager
            self._ingredient_manager = IngredientManager()
            self._ingredient_manager.load()
        except ImportError:
            self._ingredient_manager = None
        # 职业接触限值数据库（供自动检索 RetrieveWorker 使用，与 Tkinter 一致）
        try:
            from src.oel_eh40_database import OelEh40Database
            self.oel_eh40_db = OelEh40Database()
        except Exception:
            self.oel_eh40_db = None
        try:
            from src.oel_gbz_database import OelGbzDatabase
            self.oel_gbz_db = OelGbzDatabase()
        except Exception:
            self.oel_gbz_db = None

    def _register_orphan_auto_retrieve_worker(self, worker) -> None:
        """用户关闭自动检索窗口但后台仍在检索时，由主窗口持有 QThread 直至结束，避免进程闪退。"""
        prev = getattr(self, "_auto_retrieve_worker", None)
        if prev is not None and prev is not worker and prev.isRunning():
            prev.requestInterruption()
            # 不在 GUI 线程同步等待旧线程；交由通用 orphan 列表异步清理。
            self._register_orphan_worker(prev)
        self._auto_retrieve_worker = worker
        worker.finished.connect(
            partial(MSDSMainWindow._on_orphan_auto_retrieve_worker_finished, self, worker)
        )

    def _on_orphan_auto_retrieve_worker_finished(self, worker, success: bool, result: object, err_msg: str) -> None:
        if getattr(self, "_auto_retrieve_worker", None) is worker:
            self._auto_retrieve_worker = None
        worker.deleteLater()

    def _register_orphan_worker(self, worker) -> None:
        """通用：弹窗关闭后仍在运行的 QThread 交由主窗口持有，避免被回收导致闪退。"""
        workers = getattr(self, "_orphan_workers", None)
        if workers is None:
            workers = []
            self._orphan_workers = workers
        workers.append(worker)
        worker.finished.connect(lambda *_: self._release_orphan_worker(worker))

    def _release_orphan_worker(self, worker) -> None:
        workers = getattr(self, "_orphan_workers", None)
        if workers and worker in workers:
            workers.remove(worker)
        worker.deleteLater()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # 顶部标题区（背景用主题色，标题文字白色）
        self._header = QFrame()
        self._header.setStyleSheet(
            "background: %s; border-radius: 4px; padding: 12px;" % self._theme_color
        )
        header_layout = QVBoxLayout(self._header)
        self._title_label = QLabel("MSDS 表单生成工具 - V6专业版")
        self._title_label.setStyleSheet("color: white; font-size: 18pt; font-weight: bold;")
        header_layout.addWidget(self._title_label)
        main_layout.addWidget(self._header)

        # 工具栏
        toolbar = QWidget()
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setSpacing(8)
        buttons = [
            ("成分表", self._show_ingredient_manager),
            ("保存为默认", self._save_as_default),
            ("加载默认", self._load_default),
            ("保存至数据库", self._save_to_msds_database),
            ("导出Word", self._export_word),
            ("导出PDF", self._export_pdf),
            ("GHS标签设计器", self._show_label_designer),
            ("TDS生成器", self._show_tds_generator),
            ("配置管理", self._show_config),
            ("文件管理", self._show_file_management),
            ("数据库", self._show_database),
        ]
        for text, slot in buttons:
            btn = QPushButton(text)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(slot)
            if "导出Word" in text:
                btn.setStyleSheet("background: #ea580c; color: white; border: none; padding: 6px 12px; border-radius: 4px;")
            elif "导出PDF" in text:
                btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 6px 12px; border-radius: 4px;")
            elif "GHS标签设计器" in text:
                btn.setStyleSheet("background: #059669; color: white; border: none; padding: 6px 12px; border-radius: 4px;")
            elif "TDS生成器" in text:
                btn.setStyleSheet("background: #7c3aed; color: white; border: none; padding: 6px 12px; border-radius: 4px;")
            else:
                btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 6px 12px; border-radius: 4px;")
            toolbar_layout.addWidget(btn)
        toolbar_layout.addStretch()
        main_layout.addWidget(toolbar)

        # 中央：滚动区 + 右侧导航
        content_row = QWidget()
        row_layout = QHBoxLayout(content_row)
        row_layout.setContentsMargins(0, 10, 0, 0)

        # QScrollArea
        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area.setStyleSheet("QScrollArea { background: #f3f4f6; border: none; }")

        self._content_widget = QWidget()
        self._content_widget.setStyleSheet("background: white;")
        content_layout = QVBoxLayout(self._content_widget)
        content_layout.setSpacing(0)
        content_layout.setAlignment(Qt.AlignTop)

        # 16 个部分
        for i, title in enumerate(SECTION_TITLES):
            section_num = i + 1
            if section_num == 3:
                sec = Section3Widget(section_num, title, self._product_name)
            elif section_num == 8:
                sec = Section8Widget(section_num, title, self._product_name)
            else:
                sec = SectionWidget(section_num, title, self._product_name)
            sec.setObjectName(f"section_{section_num}")
            content_layout.addWidget(sec)
            self._sections.append(sec)

        self._scroll_area.setWidget(self._content_widget)
        row_layout.addWidget(self._scroll_area, 1)

        # 右侧快速导航
        nav_frame = QFrame()
        nav_frame.setFixedWidth(180)
        nav_frame.setStyleSheet("background: #f8fafc; border-left: 1px solid #e2e8f0; padding: 8px;")
        nav_layout = QVBoxLayout(nav_frame)
        nav_label = QLabel("快速导航")
        nav_label.setStyleSheet("font-weight: bold; font-size: 11pt; color: #334155;")
        nav_layout.addWidget(nav_label)
        self._nav_list = QListWidget()
        self._nav_list.setStyleSheet("font-size: 9pt; border: none; background: transparent;")
        for i, title in enumerate(SECTION_TITLES):
            item = QListWidgetItem(f"第{i+1}部分")
            item.setData(Qt.UserRole, i)
            self._nav_list.addItem(item)
        self._nav_list.currentRowChanged.connect(self._on_nav_click)
        nav_layout.addWidget(self._nav_list)
        row_layout.addWidget(nav_frame)

        main_layout.addWidget(content_row)

    def _on_nav_click(self, row: int):
        if row < 0 or row >= len(self._sections):
            return
        widget = self._sections[row]
        if self._scroll_area:
            self._scroll_area.ensureWidgetVisible(widget, 0, 50)

    def set_product_name(self, name: str):
        self._product_name = name or ""
        for sec in self._sections:
            if hasattr(sec, "set_product_name"):
                sec.set_product_name(self._product_name)

    def collect_form_data(self) -> Dict[str, Any]:
        """收集 MSDS 表单数据（JSON 序列化格式）"""
        data = {
            "version": self._version,
            "revisionDate": self._revision_date,
            "productName": self._product_name,
            "sections": {},
            "logo_path": self._form_data.get("logo_path"),
            "net_weight": str(self._form_data.get("net_weight") or "").strip(),
            "gross_weight": str(self._form_data.get("gross_weight") or "").strip(),
            "production_date": str(self._form_data.get("production_date") or "").strip(),
            "production_batch": str(self._form_data.get("production_batch") or "").strip(),
            "physical_test_data": dict(self._form_data.get("physical_test_data") or {}),
            "assessment_snapshot": dict(self._form_data.get("assessment_snapshot") or {}),
            "review_approval": dict(self._form_data.get("review_approval") or {}),
        }
        for i, sec in enumerate(self._sections):
            section_id = f"section{i + 1}"
            if hasattr(sec, "collect_section_data"):
                section_list = sec.collect_section_data()
                data["sections"][section_id] = section_list
                if i == 0:
                    for item in section_list:
                        if (item.get("label") or "").strip() == "产品名称" and item.get("value"):
                            data["productName"] = item["value"].strip()
                            self._product_name = data["productName"]
                            break
            else:
                data["sections"][section_id] = []
        return data

    def load_form_data(self, data: Dict[str, Any]):
        """加载 MSDS 表单数据（JSON 反序列化格式）"""
        if not data:
            return
        # 加载另一份表单后，之前自动检索的评估/签核不再适用于当前数据。
        self._last_assessment = None
        self._assessment_review_ack = None
        from src.classification.models import MixtureAssessment
        snapshot = data.get("assessment_snapshot") or {}
        restored = MixtureAssessment.from_dict(snapshot) if isinstance(snapshot, dict) and snapshot else None
        if restored is not None:
            self._last_assessment = restored
        self._version = data.get("version", self._version)
        self._revision_date = data.get("revisionDate", self._revision_date)
        self._product_name = data.get("productName", self._product_name)
        self.set_product_name(self._product_name)
        sections = data.get("sections") or {}
        for i, sec in enumerate(self._sections):
            section_id = f"section{i + 1}"
            section_data = sections.get(section_id, [])
            if hasattr(sec, "load_section_data"):
                sec.load_section_data(section_data)
        if data.get("logo_path"):
            self._form_data["logo_path"] = data["logo_path"]
        for _k in ("net_weight", "gross_weight", "production_date", "production_batch"):
            if _k in data:
                self._form_data[_k] = str(data.get(_k) or "").strip()
        self._form_data["physical_test_data"] = dict(data.get("physical_test_data") or {})
        self._form_data["assessment_snapshot"] = dict(data.get("assessment_snapshot") or {})
        self._form_data["review_approval"] = dict(data.get("review_approval") or {})
        if restored is not None and data.get("review_approval"):
            self._assessment_review_ack = dict(data.get("review_approval") or {})
        self._refresh_section1_logo()
        if "ingredients" in data and self._ingredient_manager:
            self._ingredient_manager.ingredients = list(data["ingredients"])
            self._ingredient_manager.save()
        self._refresh_nav_completion()

    def _refresh_nav_completion(self) -> None:
        """导航栏展示各节完成度（只读）。"""
        if not hasattr(self, "_nav_list") or self._nav_list is None:
            return
        try:
            from src.msds_export_validator import compute_section_completion
            completion = compute_section_completion(self.collect_form_data())
        except ImportError:
            completion = {}
        for i in range(self._nav_list.count()):
            sec_num = i + 1
            ratio = completion.get(sec_num, 1.0)
            if ratio >= 1.0:
                mark = "✓"
            elif ratio > 0:
                mark = "◐"
            else:
                mark = "○"
            item = self._nav_list.item(i)
            if item:
                item.setText(f"{mark} 第{sec_num}部分")

    def _check_concentration_sum_100(self, ingredients: List[Dict[str, Any]]) -> bool:
        """校验成分表所有成分含量比例之和是否为 100%（允许 99.5～100.5）。"""
        if not ingredients:
            return False
        total = 0.0
        for ing in ingredients:
            s = str((ing.get("concentration") or "").replace("%", "")).strip() or "0"
            try:
                total += float(s)
            except (TypeError, ValueError):
                pass
        return 99.5 <= total <= 100.5

    def _concentration_to_fuzzy_range(self, concentration_str: str) -> str:
        """将含量字符串转为第三部分模糊范围：±10% 后按 5% 取整。"""
        import math
        s = str(concentration_str or "").replace("%", "").strip() or "0"
        try:
            p = float(s)
        except (TypeError, ValueError):
            return str(concentration_str) if concentration_str else "0% - 100%"
        lower_raw = p * 0.9
        upper_raw = p * 1.1
        lower = max(0, math.floor(lower_raw / 5) * 5)
        upper = min(100, math.ceil(upper_raw / 5) * 5)
        if lower > upper:
            lower, upper = upper, lower
        if lower == upper:
            return f"{int(lower)}%"
        return f"{int(lower)}% - {int(upper)}%"

    def _fill_field_by_label(self, section_widget: QWidget, label_text: str, value: str) -> None:
        """根据标签文本查找并填写字段（SectionWidget / Section8Widget）。使用 PARSER_TO_GUI_FIELD 映射生成器字段名到 GUI 字段名。"""
        if not value or not str(value).strip():
            # 空 OEL 结果表示没有有效限值行，应清空旧 OEL 表，避免残留旧数据。
            clean_label = (label_text or "").replace("：", "").replace(":", "").strip()
            if "职业接触限值" in clean_label and hasattr(section_widget, "section8_data"):
                clear_oel = section_widget.section8_data.get("clear_oel_rows")
                if clear_oel:
                    clear_oel()
            return
        value = str(value).strip()
        # SectionWidget：通过 _fields 匹配标签
        if hasattr(section_widget, "_fields"):
            label_clean = (label_text or "").replace("：", "").replace(":", "").strip()
            label_clean_lower = label_clean.lower()
            # 生成器字段名 → GUI 字段名映射（覆盖第 4、5、6、7、10、11、13、15、16 等部分）
            target_label = PARSER_TO_GUI_FIELD.get(label_clean_lower) or PARSER_TO_GUI_FIELD.get(label_clean) or label_clean
            target_clean = (target_label or "").replace("：", "").replace(":", "").strip().lower()
            for f in section_widget._fields:
                w = f.get("value")
                if w is None:
                    continue
                field_label = (f["label"].text() or "").replace("：", "").replace(":", "").strip().lower()
                if target_clean == field_label or (len(target_clean) >= 2 and field_label.find(target_clean) >= 0) or (len(field_label) >= 2 and target_clean.find(field_label) >= 0):
                    if isinstance(w, QLineEdit):
                        w.setText(value)
                    else:
                        w.setPlainText(value)
                    return
        # Section8Widget：若有 section8_data 则处理职业接触限值及文本字段
        if hasattr(section_widget, "section8_data"):
            sd = section_widget.section8_data
            label_clean = (label_text or "").replace("：", "").replace(":", "").strip()
            if "职业接触限值" in label_clean:
                clear_oel = sd.get("clear_oel_rows")
                add_oel = sd.get("add_oel_row")
                if clear_oel:
                    clear_oel()
                if add_oel:
                    try:
                        from src.oel_notes import clean_oel_remark
                    except Exception:
                        clean_oel_remark = lambda x, _row=None: x
                    for line in value.splitlines():
                        parts = [p.strip() for p in line.split("\t")]
                        add_oel(
                            parts[0] if len(parts) > 0 else "",
                            parts[1] if len(parts) > 1 else "",
                            parts[2] if len(parts) > 2 else "",
                            parts[3] if len(parts) > 3 else "",
                            clean_oel_remark(parts[4] if len(parts) > 4 else ""),
                        )
                return
            for k in ("工程控制", "呼吸系统防护", "眼睛防护", "手防护", "皮肤和身体防护", "特殊条件下的特殊防护措施"):
                if k in label_clean or label_clean == k:
                    w = sd.get(k)
                    if w is not None and hasattr(w, "setPlainText"):
                        w.setPlainText(value)
                    return

    def apply_form_data_to_sections(self, form_data: Dict[str, Any]) -> int:
        """将 form_data 按字段名映射到对应部分，返回填充数量。供 ImportPreviewDialog 和 FileManagementDialog 使用。"""
        applied_count = 0
        sections = self._sections
        if not sections:
            return 0

        # 处理成分表（第三部分）
        ingredients = form_data.get("__ingredients__")
        if ingredients and isinstance(ingredients, list) and self._ingredient_manager:
            for ing in ingredients:
                if not isinstance(ing, dict):
                    continue
                chinese = str(ing.get("chinese_name", "") or "").strip()
                english = str(ing.get("english_name", "") or "").strip()
                cas = str(ing.get("cas_number", "") or "").strip()
                concentration = str(ing.get("concentration", "") or "").strip()
                if "%" in concentration:
                    concentration = concentration.replace("%", "").strip()
                if chinese or english or cas:
                    self._ingredient_manager.add_ingredient(
                        chinese_name=chinese,
                        english_name=english,
                        cas_number=cas,
                        concentration=concentration,
                    )
                    self._add_section3_row(chinese, english, cas, concentration or "")
                    applied_count += 1

        # 处理职业接触限值表（第八部分）
        oel_rows = form_data.get("__oel_rows__")
        if oel_rows is not None and isinstance(oel_rows, list) and len(sections) >= 8:
            sec8 = sections[7]
            if hasattr(sec8, "section8_data"):
                sd = sec8.section8_data
                clear_oel = sd.get("clear_oel_rows")
                add_oel = sd.get("add_oel_row")
                if clear_oel:
                    clear_oel()
                if add_oel:
                    try:
                        from src.oel_notes import clean_oel_remark
                    except Exception:
                        clean_oel_remark = lambda x, _row=None: x
                    for row in oel_rows:
                        if isinstance(row, (list, tuple)) and len(row) >= 5:
                            add_oel(row[0], row[1], row[2], row[3], clean_oel_remark(row[4]))
                            applied_count += 1
                        elif isinstance(row, (list, tuple)):
                            parts = [str(x or "") for x in row] + ["", "", "", "", ""]
                            add_oel(parts[0], parts[1], parts[2], parts[3], clean_oel_remark(parts[4]))
                            applied_count += 1
                    if not oel_rows and add_oel:
                        add_oel("", "", "", "", "")

        for key, value in form_data.items():
            if key in ("__ingredients__", "__oel_rows__"):
                continue
            if not value or not str(value).strip():
                continue
            value = str(value).strip()
            key_lower = key.lower()
            if "产品名称" in key or "product_name" in key_lower or "chemical_name" in key_lower:
                self._fill_field_by_label(sections[0], "产品名称", value)
                applied_count += 1
            elif "公司" in key or "company" in key_lower:
                self._fill_field_by_label(sections[0], "公司", value)
                applied_count += 1
            elif "地址" in key or "address" in key_lower:
                self._fill_field_by_label(sections[0], "地址", value)
                applied_count += 1
            elif "电话" in key or "phone" in key_lower:
                self._fill_field_by_label(sections[0], "电话", value)
                applied_count += 1
            elif "email" in key_lower or "电子邮箱" in key:
                self._fill_field_by_label(sections[0], "Email", value)
                applied_count += 1
            elif "ghs" in key_lower or "危险性" in key or "hazard" in key_lower:
                if len(sections) >= 2:
                    self._fill_field_by_label(sections[1], key, value)
                applied_count += 1
            elif "cas" in key_lower or "成分" in key or "ingredient" in key_lower:
                if len(sections) >= 3:
                    self._fill_field_by_label(sections[2], key, value)
                applied_count += 1
            elif any(k in key for k in ("工程控制", "职业接触限值", "呼吸系统防护", "眼睛防护", "手防护", "皮肤和身体防护", "特殊条件下的特殊防护措施")):
                if len(sections) >= 8:
                    self._fill_field_by_label(sections[7], key, value)
                applied_count += 1
            elif "密度" in key or "沸点" in key or "熔点" in key or "闪点" in key or "density" in key_lower or "boiling" in key_lower or "melting" in key_lower or "flash" in key_lower:
                if len(sections) >= 9:
                    self._fill_field_by_label(sections[8], key, value)
                applied_count += 1
            elif "ld50" in key_lower or "lc50" in key_lower or "毒性" in key or "toxicity" in key_lower:
                if len(sections) >= 11:
                    self._fill_field_by_label(sections[10], key, value)
                applied_count += 1
            elif "un" in key_lower or "运输" in key or "transport" in key_lower:
                if len(sections) >= 14:
                    self._fill_field_by_label(sections[13], key, value)
                applied_count += 1
            else:
                for sec in sections:
                    self._fill_field_by_label(sec, key, value)
                applied_count += 1

        return applied_count

    def _fill_section2_pictograms(self, pictogram_paths: List[str]) -> None:
        """将象形图图片显示到第二部分 GHS象形图 的占位容器。"""
        if not pictogram_paths or len(self._sections) < 2:
            return
        section2 = self._sections[1]
        if not hasattr(section2, "_fields"):
            return
        for f in section2._fields:
            if f.get("pictogram_container") is None:
                continue
            container = f["pictogram_container"]
            # 清空已有子控件
            layout = container.layout()
            if layout:
                while layout.count():
                    item = layout.takeAt(0)
                    if item.widget():
                        item.widget().deleteLater()
            else:
                layout = QHBoxLayout(container)
                layout.setContentsMargins(0, 4, 0, 4)
            paths_mut: List[str] = []
            container.pictogram_paths = paths_mut
            for path in (pictogram_paths or [])[:12]:
                path = (path or "").strip()
                if not path or not Path(path).exists():
                    continue
                try:
                    append_pictogram_cell(container, path, paths_mut, 48)
                except Exception:
                    pass
            return

    def _pixmap_from_pictogram_path(self, path: str) -> Optional[QPixmap]:
        """从象形图路径（.svg 或 .png）加载为 QPixmap，供第二部分 GHS 象形图显示。"""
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

    def _auto_fill_section_data(self, data: Dict[str, Any]) -> None:
        """将检索结果填写到第 2/9/11/14 部分。"""
        if not data:
            return
        for key, section_key in [("section2", 2), ("section9", 9), ("section11", 11), ("section14", 14)]:
            sec_data = data.get(key) or {}
            idx = section_key - 1
            if idx < 0 or idx >= len(self._sections):
                continue
            sec = self._sections[idx]
            for label_text, value in sec_data.items():
                if value:
                    self._fill_field_by_label(sec, label_text, str(value))

    def _add_section3_row(self, chinese: str = "", english: str = "", cas: str = "", concentration: str = "") -> None:
        """添加第三部分危险组分行。"""
        if len(self._sections) < 3:
            return
        sec3 = self._sections[2]
        if hasattr(sec3, "add_danger_row"):
            sec3.add_danger_row(chinese or "", english or "", cas or "", concentration or "")

    def _get_section3_rows(self) -> List[Dict[str, Any]]:
        """返回第三部分行数据（与 Tkinter section3_rows 一致，value 为 QLineEdit）。"""
        if len(self._sections) < 3:
            return []
        sec3 = self._sections[2]
        if hasattr(sec3, "get_rows"):
            return sec3.get_rows()
        return []

    def _is_empty_section3_row(self, row_data: Dict[str, Any]) -> bool:
        """判断第三部分一行是否为空。"""
        if len(self._sections) < 3:
            return True
        sec3 = self._sections[2]
        if hasattr(sec3, "is_empty_row"):
            return sec3.is_empty_row(row_data)
        return True

    def _refresh_section1_logo(self) -> None:
        """刷新第一部分右上角公司 Logo 显示（与 GHS 标签设计器共用 form_data.logo_path）。"""
        if not self._sections or len(self._sections) < 1:
            return
        sec1 = self._sections[0]
        if hasattr(sec1, "set_logo_path"):
            sec1.set_logo_path(self._form_data.get("logo_path") or "")

    def _apply_theme_color(self, color_hex: str) -> None:
        """应用主题色到顶部标题区及各部分标题（配置管理-颜色管理调用）。"""
        if not color_hex or not isinstance(color_hex, str):
            return
        color_hex = color_hex.strip()
        if not color_hex.startswith("#"):
            return
        self._theme_color = color_hex
        if hasattr(self, "_header") and self._header:
            self._header.setStyleSheet(
                "background: %s; border-radius: 4px; padding: 12px;" % color_hex
            )
        for sec in self._sections:
            if hasattr(sec, "set_theme_color"):
                sec.set_theme_color(color_hex)

    def _show_color_picker_and_apply(self) -> None:
        """打开颜色选择器并应用主题色。"""
        color = QColorDialog.getColor(
            QColor(self._theme_color),
            self,
            "选择主题颜色",
        )
        if color.isValid():
            hex_name = color.name()
            self._apply_theme_color(hex_name)
            QMessageBox.information(self, "完成", "主题颜色已应用。")

    def _save_as_default(self):
        try:
            from pathlib import Path
            default_path = Path.home() / ".msds_default.json"
            data = self.collect_form_data()
            import json
            with open(default_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "成功", "已保存为默认配置")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _load_default(self):
        try:
            default_path = Path.home() / ".msds_default.json"
            if not default_path.exists():
                QMessageBox.warning(self, "提示", "未找到默认配置文件")
                return
            import json
            with open(default_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.load_form_data(data)
            QMessageBox.information(self, "成功", "已加载默认配置")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载失败：{e}")

    def _get_default_save_filename(self, extension: str) -> Optional[str]:
        """获取默认保存文件名（自动命名）。校验失败时弹窗并返回 None。"""
        try:
            from src.msds_filename_helper import get_msds_filename
        except ImportError:
            return ""
        data = self.collect_form_data()
        product_name = (data.get("productName") or "").strip()
        revision_date = (data.get("revisionDate") or "").strip()
        version = (data.get("version") or "").strip()
        filename, err = get_msds_filename(product_name, revision_date, version, extension)
        if err:
            QMessageBox.warning(self, "提示", err)
            return None
        return filename

    def _save_to_msds_database(self):
        """直接保存当前表单到 MSDS 数据库（无弹窗）"""
        try:
            from src.msds_database import MSDSDatabase, form_data_to_record
        except ImportError:
            QMessageBox.critical(self, "错误", "MSDS 数据库模块不可用。")
            return
        data = self.collect_form_data()
        if self._ingredient_manager:
            data["ingredients"] = self._ingredient_manager.get_all()
        company_name = ""
        for item in (data.get("sections") or {}).get("section1") or []:
            if (item.get("label") or "").strip() == "公司" and item.get("value"):
                company_name = (item.get("value") or "").strip()
                break
        product_name = (data.get("productName") or "").strip()
        if not company_name and not product_name:
            QMessageBox.warning(self, "提示", "请先填写公司名称和产品名称后再保存。")
            return
        if not product_name:
            QMessageBox.warning(self, "提示", "请先填写产品名称后再保存。")
            return
        try:
            from src.product_linkage import ensure_product_id_on_save
            ok, product_id, err = ensure_product_id_on_save(company_name, product_name)
            if not ok:
                QMessageBox.warning(self, "提示", err)
                return
        except ImportError:
            product_id = ""
        try:
            rec = form_data_to_record(data)
            if product_id:
                rec["产品ID"] = product_id
                try:
                    from src.product_archive import ProductArchive
                    arch = ProductArchive()
                    info = arch.get_by_id(product_id, company=company_name)
                    if info:
                        rec["产品类别"] = info.get("产品类别") or ""
                        rec["MYH产品编号"] = info.get("MYH产品编号") or ""
                        rec["产品编号前缀"] = info.get("产品编号前缀") or ""
                        rec["产品型号"] = info.get("产品型号") or ""
                        rec["版本后缀"] = info.get("版本后缀") or ""
                        rec["产品英文名称"] = info.get("产品英文名称") or ""
                except ImportError:
                    pass
            rec["status"] = self._doc_status
            try:
                from src.audit_log import append_audit, diff_form_data
                user = company_name or "未知"
                changes = diff_form_data(self._last_saved_form_snapshot, data)
                append_audit("save", "msds", product_id or product_name, user, changes)
                self._last_saved_form_snapshot = data.copy()
            except ImportError:
                pass
            db = MSDSDatabase()
            db.add_record(rec)
            QMessageBox.information(self, "成功", "已保存到安全技术说明书数据库。")
        except Exception as e:
            try:
                from src.user_errors import show_error_dialog
                show_error_dialog(self, e)
            except ImportError:
                QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _save_file(self):
        """另存为 JSON 到本地文件"""
        default_name = self._get_default_save_filename(".json")
        if default_name is None:
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else (default_name or "")
        path, _ = QFileDialog.getSaveFileName(
            self, "保存为 JSON", initial, "JSON (*.json);;All (*.*)"
        )
        if not path:
            return
        try:
            data = self.collect_form_data()
            if self._ingredient_manager:
                data["ingredients"] = self._ingredient_manager.get_all()
            import json
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            set_last_file_dir(path)
            QMessageBox.information(self, "成功", "保存成功")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _resolve_export_template(self, form_data: Dict[str, Any]):
        """解析当前公司对应的文件模板（委托 msds_export_helper）。"""
        try:
            from src.msds_export_helper import resolve_msds_export_template
            return resolve_msds_export_template(form_data)
        except ImportError:
            return None

    def _export_word(self):
        if not self._export_word_fn:
            QMessageBox.critical(self, "错误", "Word 导出模块不可用，请安装 python-docx")
            return
        default_name = self._get_default_save_filename(".docx")
        if default_name is None:
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else (default_name or "")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Word", initial, "Word (*.docx);;All (*.*)"
        )
        if not path:
            return
        try:
            data = self.collect_form_data()
            if not self._validate_before_export(data):
                return
            template = self._resolve_export_template(data)
            success = self._export_word_fn(
                data, path,
                logo_path=self._form_data.get("logo_path"),
                template=template,
            )
            if success:
                set_last_file_dir(path)
                QMessageBox.information(self, "成功", "Word 文档导出成功！")
            else:
                QMessageBox.critical(self, "错误", "Word 文档导出失败！")
        except Exception as e:
            try:
                from src.user_errors import show_error_dialog
                show_error_dialog(self, e)
            except ImportError:
                QMessageBox.critical(self, "错误", f"导出失败：{e}")

    def _export_pdf(self):
        if not self._generate_pdf_fn:
            QMessageBox.critical(
                self, "错误",
                "PDF 生成功能不可用。请安装：pip install reportlab"
            )
            return
        default_name = self._get_default_save_filename(".pdf")
        if default_name is None:
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else (default_name or "")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PDF", initial, "PDF (*.pdf);;All (*.*)"
        )
        if not path:
            return
        form_data = self.collect_form_data()
        if not self._validate_before_export(form_data):
            return
        try:
            from src.msds_export_helper import export_msds_pdf_from_form_data

            success = export_msds_pdf_from_form_data(
                form_data,
                path,
                logo_path=form_data.get("logo_path"),
            )
            if success:
                set_last_file_dir(path)
                QMessageBox.information(self, "成功", f"MSDS PDF 已保存：\n{path}")
            else:
                QMessageBox.critical(self, "错误", "PDF 生成失败！")
        except Exception as e:
            try:
                from src.user_errors import show_error_dialog
                show_error_dialog(self, e)
            except ImportError:
                QMessageBox.critical(self, "错误", f"PDF 生成失败：{e}")

    def _batch_export(self):
        try:
            from gui_pyside6.dialogs.batch_export_dialog import show_batch_export_dialog
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"批量导出模块不可用：{e}")
            return
        show_batch_export_dialog(self, mode="flat", default_source="msds")

    def _delivery_package(self):
        try:
            from gui_pyside6.dialogs.batch_export_dialog import show_batch_export_dialog
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"交付包模块不可用：{e}")
            return
        show_batch_export_dialog(self, mode="delivery", default_source="msds")

    def load_msds_record(self, rec: Dict[str, Any]) -> None:
        """从数据库记录加载 MSDS 到主窗口。"""
        try:
            from src.msds_database import record_to_form_data
            form_data = record_to_form_data(rec)
        except ImportError:
            return
        self.load_form_data(form_data)
        self._doc_status = (rec.get("status") or "draft").strip()
        self._update_status_title()

    def _update_status_title(self) -> None:
        try:
            from src.document_workflow import status_display
            label = status_display(self._doc_status)  # type: ignore[arg-type]
        except ImportError:
            label = self._doc_status
        base = "MSDS 表单生成工具 - V6专业版 (PySide6)"
        if label and label != "draft":
            self.setWindowTitle(f"{base} [{label}]")
        else:
            self.setWindowTitle(base)

    def _show_health_check(self):
        try:
            from gui_pyside6.dialogs.health_check_dialog import show_health_check_dialog
            show_health_check_dialog(self)
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"系统诊断不可用：{e}")

    def _startup_health_hint(self):
        try:
            from src.health_check import has_errors, run_health_check
            report = run_health_check()
            if has_errors(report):
                QMessageBox.warning(
                    self, "系统诊断",
                    f"检测到 {report.summary.get('error', 0)} 项错误。"
                    "请打开 工具 → 系统诊断 查看详情。",
                )
        except ImportError:
            pass

    def _show_review_center(self):
        try:
            from gui_pyside6.dialogs.review_center_dialog import show_review_center
            show_review_center(self)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开审核中心失败：{e}")

    def _show_product_hub(self):
        try:
            from gui_pyside6.dialogs.product_hub_dialog import show_product_hub_dialog
            show_product_hub_dialog(self)
        except ImportError as e:
            QMessageBox.critical(self, "错误", str(e))

    def _show_new_product_wizard(self):
        try:
            from gui_pyside6.dialogs.new_product_wizard import show_new_product_wizard
            show_new_product_wizard(self)
        except ImportError as e:
            QMessageBox.critical(self, "错误", str(e))

    def _show_audit_viewer(self):
        try:
            from gui_pyside6.dialogs.audit_viewer_dialog import show_audit_viewer_dialog
            show_audit_viewer_dialog(self)
        except ImportError as e:
            QMessageBox.critical(self, "错误", str(e))

    def _workflow_action(self, action: str):
        try:
            from src.document_workflow import transition, status_display
        except ImportError:
            QMessageBox.warning(self, "提示", "工作流模块不可用。")
            return
        user = "编制人"
        try:
            from src.company_config_database import CompanyConfigDatabase
            rows = CompanyConfigDatabase().load_all()
            if rows:
                user = (rows[0].get("编制人") or rows[0].get("联系人") or user).strip()
        except ImportError:
            pass
        rec = {"status": self._doc_status, "workflow_log": []}
        try:
            updated, desc = transition(rec, action, user)  # type: ignore[arg-type]
            self._doc_status = updated.get("status", self._doc_status)
            self._update_status_title()
            QMessageBox.information(self, "工作流", f"已{desc}，当前状态：{status_display(self._doc_status)}")  # type: ignore[arg-type]
        except ValueError as e:
            QMessageBox.warning(self, "工作流", str(e))

    def _validate_before_export(self, form_data: Dict[str, Any]) -> bool:
        try:
            from src.msds_export_validator import validate_msds_for_export
        except ImportError:
            return True
        ingredients = form_data.get("ingredients") or []
        if self._ingredient_manager:
            ingredients = self._ingredient_manager.get_all()
        company_config = {}
        try:
            from src.company_config_database import CompanyConfigDatabase
            rows = CompanyConfigDatabase().load_all()
            if rows:
                company_config = rows[0]
        except ImportError:
            pass
        result = validate_msds_for_export(
            form_data, ingredients, company_config,
            assessment=getattr(self, "_last_assessment", None),
            review_ack=getattr(self, "_assessment_review_ack", None),
        )
        if result.ok and not result.warnings:
            return True
        msg = result.summary_text()
        if not result.ok:
            QMessageBox.critical(self, "导出校验失败", msg)
            return False
        reply = QMessageBox.question(
            self, "导出校验警告", msg + "\n\n是否仍继续导出？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def get_label_designer_form_data(self) -> Dict[str, Any]:
        """给 GHS 标签设计器取用的“当前页面 MSDS 表单快照”。"""
        form_data = self.collect_form_data()
        if self._ingredient_manager:
            form_data["ingredients"] = self._ingredient_manager.get_all()

        # 自动加载当前页面公司的 Logo（若未设置或路径无效）
        try:
            from src.company_logo_helper import resolve_logo_for_msds_form_data
            logo = resolve_logo_for_msds_form_data(form_data)
            if logo:
                form_data["logo_path"] = logo
                self._form_data["logo_path"] = logo
        except ImportError:
            if not form_data.get("logo_path") or not Path(form_data["logo_path"]).exists():
                company_name = ""
                for item in (form_data.get("sections") or {}).get("section1") or []:
                    label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
                    if label in ("公司", "公司名称") and item.get("value"):
                        company_name = (item.get("value") or "").strip()
                        break
                if company_name:
                    try:
                        from src.company_config_database import CompanyConfigDatabase
                        db = CompanyConfigDatabase()
                        rec = db.get_by_company_name(company_name)
                        if rec and rec.get("公司Logo"):
                            lp = (rec.get("公司Logo") or "").strip()
                            if Path(lp).exists():
                                form_data["logo_path"] = lp
                                self._form_data["logo_path"] = lp
                    except Exception:
                        pass

        return form_data

    def _show_label_designer(self):
        try:
            from .label_designer.editor_window import LabelDesignerWindow
            form_data = self.get_label_designer_form_data()
            win = LabelDesignerWindow(form_data, self)
            win.show()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开 GHS 标签设计器失败：{e}")

    def _show_tds_generator(self):
        try:
            from .tds_generator.tds_window import TDSGeneratorWindow
            initial = TDSGeneratorWindow.build_open_data_from_msds(self)
            TDSGeneratorWindow.show_window(parent=self, initial_data=initial)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开 TDS 生成器失败：{e}")

    def _show_ingredient_manager(self):
        if not self._ingredient_manager:
            QMessageBox.warning(self, "错误", "成分表管理器不可用。")
            return
        try:
            existing = getattr(self, "_ingredient_dialog", None)
            if existing is not None:
                try:
                    if existing.isMinimized():
                        existing.showNormal()
                    existing.raise_()
                    existing.activateWindow()
                    return
                except RuntimeError:
                    self._ingredient_dialog = None
            from .dialogs.ingredient_dialog import IngredientDialog
            dlg = IngredientDialog(self, self)
            # 使用 show 而非 exec：配方表窗口保持非模态，主窗口和其他窗口仍可操作；
            # 自动检索/自动填写窗口因此也不会被模态父窗口阻塞。
            dlg.setModal(False)
            dlg.setWindowModality(Qt.NonModal)
            dlg.setAttribute(Qt.WA_DeleteOnClose, True)
            self._ingredient_dialog = dlg
            try:
                dlg.finished.connect(lambda _result, d=dlg: self._on_ingredient_dialog_finished(d))
            except Exception:
                pass
            if self._pending_formula_load:
                dlg.load_formula_data(self._pending_formula_load)
                self._pending_formula_load = None
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开成分表失败：{e}")

    def _on_ingredient_dialog_finished(self, dlg) -> None:
        """成分表窗口关闭后清理引用；不影响同时打开的非模态自动检索窗口。"""
        try:
            if getattr(self, "_ingredient_dialog", None) is dlg:
                self._ingredient_dialog = None
        except RuntimeError:
            pass

    def _show_ingredient_dialog_with_formula(self):
        """打开成分表弹窗并加载 _pending_formula_load（配方版本选择后调用）"""
        self._show_ingredient_manager()

    def _show_physical_test_data(self):
        """打开混合物物理试验数据录入窗口，并保存到当前产品。"""
        try:
            from .dialogs.physical_test_dialog import PhysicalTestDialog
            dlg = PhysicalTestDialog(
                self._form_data.get("physical_test_data") or {},
                self._product_name,
                self,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            data = dlg.get_data()
            self._form_data["physical_test_data"] = data
            # 物理试验数据变化后，之前的评估/签核不再有效。
            self._last_assessment = None
            self._assessment_review_ack = None
            self._form_data["assessment_snapshot"] = {}
            self._form_data["review_approval"] = {}
            QMessageBox.information(self, "混合物试验数据", "已保存到当前产品；重新执行自动检索/分类后生效。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开混合物试验数据窗口失败：{e}")

    def _show_consistency_check(self):
        assessment = getattr(self, "_last_assessment", None)
        if assessment is None:
            QMessageBox.warning(self, "SDS一致性检查", "当前没有统一评估快照，请先执行自动检索/分类。")
            return
        try:
            from src.sds_consistency import build_consistency_report
            ingredients = self._ingredient_manager.get_all() if getattr(self, "_ingredient_manager", None) else []
            report = build_consistency_report(self.collect_form_data(), assessment, ingredients)
            QMessageBox.information(self, "SDS一致性检查", report.summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"SDS一致性检查失败：{e}")

    def _show_adr_rules(self):
        try:
            from src.transport_classification.rule_engine import summary_text
            QMessageBox.information(self, "ADR 2025 运输规则", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取 ADR 2025 运输规则失败：{e}")

    def _show_adr_criteria(self):
        try:
            from src.adr_criteria import summary_text
            QMessageBox.information(self, "ADR 2025 类别阈值", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取 ADR 2025 类别阈值失败：{e}")

    def _show_adr_part2(self):
        try:
            from src.adr_part2 import summary_text
            QMessageBox.information(self, "ADR 2025 Part 2", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取 ADR 2025 Part 2 失败：{e}")

    def _show_jtt617_rules(self):
        try:
            from src.jtt617_rules import summary_text
            QMessageBox.information(self, "JT/T 617 规则表", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取 JT/T 617 规则表失败：{e}")

    def _show_transport_info(self):
        """打开统一的运输规则与数据弹窗（重复打开时置前已有窗口）。"""
        try:
            existing = getattr(self, "_transport_info_dialog", None)
            if existing is not None:
                try:
                    if existing.isMinimized():
                        existing.showNormal()
                    existing.raise_()
                    existing.activateWindow()
                    return
                except RuntimeError:
                    self._transport_info_dialog = None
            from .dialogs.transport_info_dialog import TransportInfoDialog
            dlg = TransportInfoDialog(self)
            self._transport_info_dialog = dlg
            dlg.setAttribute(Qt.WA_DeleteOnClose, True)
            dlg.finished.connect(lambda _result, d=dlg: self._on_transport_info_dialog_closed(d))
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开运输规则与数据窗口失败：{e}")

    def _on_transport_info_dialog_closed(self, dlg) -> None:
        try:
            if getattr(self, "_transport_info_dialog", None) is dlg:
                self._transport_info_dialog = None
        except RuntimeError:
            pass

    def _show_oel_data_info(self):
        """打开统一的 OEL 与数据版本弹窗（重复打开时置前已有窗口）。"""
        try:
            existing = getattr(self, "_oel_data_dialog", None)
            if existing is not None:
                try:
                    if existing.isMinimized():
                        existing.showNormal()
                    existing.raise_()
                    existing.activateWindow()
                    return
                except RuntimeError:
                    self._oel_data_dialog = None
            from .dialogs.oel_data_dialog import OelDataInfoDialog
            dlg = OelDataInfoDialog(self, self)
            self._oel_data_dialog = dlg
            dlg.setAttribute(Qt.WA_DeleteOnClose, True)
            dlg.finished.connect(lambda _result, d=dlg: self._on_oel_data_dialog_closed(d))
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开 OEL与数据版本窗口失败：{e}")

    def _on_oel_data_dialog_closed(self, dlg) -> None:
        try:
            if getattr(self, "_oel_data_dialog", None) is dlg:
                self._oel_data_dialog = None
        except RuntimeError:
            pass

    def _update_remote_status(self) -> None:
        """状态栏显示本地/远程模式及未同步冲突数量。"""
        try:
            from src import remote_backend
            st = remote_backend.get_status()
            if not st.get("enabled"):
                text = "数据模式：本地"
            elif not st.get("online", True):
                text = f"数据模式：远程（离线缓存） {st.get('username','')}@{st.get('server','')}"
            else:
                text = f"数据模式：远程 {st.get('username','')}@{st.get('server','')}"
            pending = st.get("pending_conflicts") or []
            if pending:
                text += f"  ⚠ 待同步/冲突 {len(pending)} 项"
            self.statusBar().showMessage(text)
        except Exception:
            pass

    def _show_server_connection(self):
        try:
            from .dialogs.server_connection_dialog import ServerConnectionDialog
            dlg = ServerConnectionDialog(self, self)
            dlg.exec()
            self._update_remote_status()
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"打开服务器连接窗口失败：{exc}")

    def _show_oel_conflicts(self):
        try:
            from src.oel_conflicts import summary_text
            assessment = getattr(self, "_last_assessment", None)
            rows = list(getattr(assessment, "oel_rows", []) or []) if assessment is not None else []
            if not rows:
                QMessageBox.information(self, "OEL多来源差异检查", "当前没有 OEL 评估行，请先执行自动检索/分类。")
                return
            QMessageBox.information(self, "OEL多来源差异检查", summary_text(rows))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"OEL多来源差异检查失败：{e}")

    def _show_transport_gaps(self):
        try:
            from src.transport_gap_report import summary_text
            QMessageBox.information(self, "运输数据缺口报告", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"生成运输数据缺口报告失败：{e}")

    def _show_dataset_versions(self):
        try:
            from src.dataset_registry import summary_text
            QMessageBox.information(self, "数据版本检查", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"数据版本检查失败：{e}")

    def _update_osha_oel(self):
        try:
            from src.osha_oel_sync import sync
            from src.oel_osha_store import clear_cache
            summary = sync()
            clear_cache()
            tables = summary.get("tables") or {}
            QMessageBox.information(
                self, "OSHA/NIOSH OEL 更新",
                "已抓取 OSHA Annotated PELs Z-1/Z-2/Z-3。\n"
                f"Z-1: {tables.get('Z-1', {}).get('raw', 0)} 行; "
                f"Z-2: {tables.get('Z-2', {}).get('raw', 0)} 行; "
                f"Z-3: {tables.get('Z-3', {}).get('raw', 0)} 行。\n"
                "已写入 local SQLite，重新检索后生效。",
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", f"更新 OSHA/NIOSH OEL 失败：{e}")

    def _show_data_quality(self):
        try:
            from src.data_quality import summary_text
            QMessageBox.information(self, "数据质量检查", summary_text())
        except Exception as e:
            QMessageBox.critical(self, "错误", f"数据质量检查失败：{e}")

    def _show_config(self):
        try:
            from .dialogs.config_dialog import ConfigManagementDialog
            dlg = ConfigManagementDialog(self, self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开配置管理失败：{e}")

    def _show_company_config_database(self):
        try:
            from .dialogs.company_config_db_dialog import CompanyConfigDbDialog
            dlg = CompanyConfigDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"公司配置数据库不可用：{e}")

    def _show_database(self):
        try:
            from .dialogs.database_management_dialog import DatabaseManagementDialog
            dlg = DatabaseManagementDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开数据库管理失败：{e}")

    def _show_file_management(self):
        try:
            from .dialogs.file_management_dialog import FileManagementDialog
            dlg = FileManagementDialog(self, self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开文件管理失败：{e}")

    def _show_api_management(self):
        try:
            from .dialogs.api_management_dialog import ApiManagementDialog
            dlg = ApiManagementDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开 API 管理失败：{e}")

    def _show_backup_restore(self):
        try:
            from .dialogs.backup_restore_dialog import BackupRestoreDialog
            dlg = BackupRestoreDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开备份还原失败：{e}")

    def _show_dependency_manager(self):
        try:
            from .dialogs.dependency_manager_dialog import DependencyManagerDialog
            dlg = DependencyManagerDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开依赖管理失败：{e}")

    def _show_file_template_management(self):
        try:
            from .dialogs.file_template_dialog import FileTemplateDialog
            dlg = FileTemplateDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开文件模板管理失败：{e}")
