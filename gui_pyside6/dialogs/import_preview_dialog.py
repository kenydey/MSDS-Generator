# -*- coding: utf-8 -*-
"""MSDS 导入预览弹窗：左右分栏，左侧 16 章节 + 原始文本，右侧可编辑 Key-Value"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QPushButton,
    QLabel,
    QSizePolicy,
    QMessageBox,
    QCheckBox,
    QAbstractItemView,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextCharFormat

try:
    from src.pdf_import_validator import PDFImportValidator, _preview_dict_to_import_data
except ImportError:
    PDFImportValidator = None
    _preview_dict_to_import_data = None

try:
    from src.pdf_parse_result_editor import EditableParseResult, EditableField
    from src.import_confidence_scorer import tier_label
    from src.import_proofread_audit import append_audit_record, field_audit_entry
    from src.vendor_import_profile import get_or_create_profile, learn_from_corrections, save_profile
except ImportError:
    EditableParseResult = None
    EditableField = None
    tier_label = lambda t: t  # type: ignore
    append_audit_record = None
    field_audit_entry = None
    get_or_create_profile = None
    learn_from_corrections = None
    save_profile = None

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow

_LOW_BG = QColor("#fee2e2")
_MOD_BG = QColor("#fef9c3")

SECTION_NAMES = [
    "第一部分 化学品及企业标识", "第二部分 危险性概述", "第三部分 组成/成分信息",
    "第四部分 急救措施", "第五部分 消防措施", "第六部分 泄漏应急措施",
    "第七部分 操作处置与储存", "第八部分 接触控制和个体防护", "第九部分 理化性质",
    "第十部分 稳定性和反应性", "第十一部分 毒理学信息", "第十二部分 生态学信息",
    "第十三部分 废弃处置", "第十四部分 运输信息", "第十五部分 法规信息",
    "第十六部分 其他信息",
]

# 简化版章节标题正则（用于 raw_text 切分 fallback）
_SECTION_PATTERNS: List[Tuple[int, List[str]]] = [
    (1, [r"第一部分\s*[：:]\s*化学品", r"1\.\s*化学品", r"1\.\s*Identification"]),
    (2, [r"第二部分\s*[：:]\s*危险性", r"2\.\s*危险性", r"2\.\s*Hazard"]),
    (3, [r"第三部分\s*[：:]\s*(?:组成|组分)", r"3\.\s*Composition", r"3\.\s*组成"]),
    (4, [r"第四部分\s*[：:]\s*急救", r"4\.\s*First", r"4\.\s*急救"]),
    (5, [r"第五部分\s*[：:]\s*消防", r"5\.\s*Fire", r"5\.\s*消防"]),
    (6, [r"第六部分\s*[：:]\s*泄漏", r"6\.\s*Accidental", r"6\.\s*泄漏"]),
    (7, [r"第七部分\s*[：:]\s*操作", r"7\.\s*Handling", r"7\.\s*操作"]),
    (8, [r"第八部分\s*[：:]\s*接触", r"8\.\s*Exposure", r"8\.\s*接触"]),
    (9, [r"第九部分\s*[：:]\s*理化", r"9\.\s*Physical", r"9\.\s*理化"]),
    (10, [r"第十部分\s*[：:]\s*稳定性", r"10\.\s*Stability", r"10\.\s*稳定性"]),
    (11, [r"第十一部分\s*[：:]\s*毒理学", r"11\.\s*Toxicological", r"11\.\s*毒理学"]),
    (12, [r"第十二部分\s*[：:]\s*生态", r"12\.\s*Ecological", r"12\.\s*生态"]),
    (13, [r"第十三部分\s*[：:]\s*废弃", r"13\.\s*Disposal", r"13\.\s*废弃"]),
    (14, [r"第十四部分\s*[：:]\s*运输", r"14\.\s*Transport", r"14\.\s*运输"]),
    (15, [r"第十五部分\s*[：:]\s*法规", r"15\.\s*Regulatory", r"15\.\s*法规"]),
    (16, [r"第十六部分\s*[：:]\s*其他", r"16\.\s*Other", r"16\.\s*其他"]),
]


def _build_sections_from_raw_text(raw_text: str) -> Dict[int, str]:
    """当 sections 为空时，从 raw_text 用正则切分构建章节。"""
    if not raw_text or not raw_text.strip():
        return {}
    lines = raw_text.split("\n")
    positions: Dict[int, int] = {}
    for section_num, patterns in _SECTION_PATTERNS:
        if section_num in positions:
            continue
        for pat in patterns:
            try:
                prog = re.compile(pat, re.IGNORECASE)
            except re.error:
                continue
            for i, line in enumerate(lines):
                if prog.search(line):
                    positions[section_num] = i
                    break
            if section_num in positions:
                break
    if not positions:
        return {}
    result: Dict[int, str] = {}
    sorted_nums = sorted(positions.keys())
    for i, section_num in enumerate(sorted_nums):
        start = positions[section_num]
        end = positions[sorted_nums[i + 1]] if i + 1 < len(sorted_nums) else len(lines)
        block = "\n".join(lines[start:end]).strip()
        if block:
            result[section_num] = block
    return result


def _build_field_to_section() -> Dict[str, int]:
    """基于 SECTION_FIELDS 建立字段名 -> 章节号的映射"""
    from src.pdf_import_constants import SECTION_FIELDS as DEFAULT_FIELDS
    out: Dict[str, int] = {}
    for section_num, fields in DEFAULT_FIELDS.items():
        for f in fields:
            out[f] = section_num
    return out


def _parse_ingredients_from_text(text: str) -> List[Dict[str, str]]:
    """从「成分信息」文本解析为 ingredients 列表。
    支持：竖线 | 分隔、制表符 \\t 分隔、多列疑似表格、多行换行分隔。
    """
    if not text or not text.strip():
        return []

    def _parse_with_delimiter(delimiter: str) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        for line in text.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(delimiter) if p.strip()]
            if len(parts) >= 4:
                out.append({
                    "chinese_name": parts[0],
                    "english_name": parts[1],
                    "cas_number": parts[2],
                    "concentration": parts[3],
                })
            elif len(parts) == 3:
                out.append({
                    "chinese_name": parts[0],
                    "english_name": "",
                    "cas_number": parts[1],
                    "concentration": parts[2],
                })
            elif len(parts) == 2:
                out.append({
                    "chinese_name": parts[0],
                    "english_name": "",
                    "cas_number": parts[1],
                    "concentration": "",
                })
            elif len(parts) == 1 and parts[0]:
                out.append({
                    "chinese_name": parts[0],
                    "english_name": "",
                    "cas_number": "",
                    "concentration": "",
                })
        return out

    # 1. 优先尝试竖线 | 分隔（兼容原有格式）
    result = _parse_with_delimiter("|")
    # 若 pipe 解析出多列数据，直接返回；若仅得到单列且含制表符，可能误用分隔符，尝试 tab
    if result and any(
        (r.get("english_name") or r.get("cas_number") or r.get("concentration"))
        for r in result
    ):
        return result
    if result and any("\t" in str(r.get("chinese_name", "")) for r in result):
        result = _parse_with_delimiter("\t")
        if result:
            return result

    # 2. 尝试制表符分隔（pipe 无多列数据时）
    result = _parse_with_delimiter("\t")
    if result:
        return result

    # 3. 尝试多空格/制表符混合（疑似表格：2 个以上连续空白作分隔）
    out: List[Dict[str, str]] = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in re.split(r"[\t ]{2,}", line) if p.strip()]
        if len(parts) >= 4:
            out.append({
                "chinese_name": parts[0],
                "english_name": parts[1],
                "cas_number": parts[2],
                "concentration": parts[3],
            })
        elif len(parts) == 3:
            out.append({
                "chinese_name": parts[0],
                "english_name": "",
                "cas_number": parts[1],
                "concentration": parts[2],
            })
        elif len(parts) == 2:
            out.append({
                "chinese_name": parts[0],
                "english_name": "",
                "cas_number": parts[1],
                "concentration": "",
            })
        elif len(parts) == 1 and parts[0]:
            out.append({
                "chinese_name": parts[0],
                "english_name": "",
                "cas_number": "",
                "concentration": "",
            })
    return out


def _parse_oel_from_text(text: str) -> List[List[str]]:
    """从「职业接触限值」文本解析为 oel_rows。格式：[[组分名称, CAS, 限值, 类型, 备注], ...]。
    支持竖线 |、制表符 \\t、多空格分隔。"""
    if not text or not text.strip():
        return []

    def _parse_with_delim(delim: str) -> List[List[str]]:
        out: List[List[str]] = []
        for line in text.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(delim) if p.strip()]
            if len(parts) >= 3:
                row = [parts[0], parts[1] if len(parts) > 1 else "", parts[2], parts[3] if len(parts) > 3 else "", parts[4] if len(parts) > 4 else ""]
                if row[0] or row[1] or row[2]:
                    out.append(row)
            elif len(parts) == 2 and (parts[0] or parts[1]):
                out.append([parts[0], parts[1], "", "", ""])
            elif len(parts) == 1 and parts[0]:
                out.append([parts[0], "", "", "", ""])
        return out

    for delim in ("|", "\t"):
        result = _parse_with_delim(delim)
        if result:
            return result

    # 多空格分隔
    out: List[List[str]] = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in re.split(r"[\t ]{2,}", line) if p.strip()]
        if len(parts) >= 3:
            row = [parts[0], parts[1], parts[2], parts[3] if len(parts) > 3 else "", parts[4] if len(parts) > 4 else ""]
            if row[0] or row[1] or row[2]:
                out.append(row)
    return out


def _assign_field_to_section(field_key: str, field_to_section: Dict[str, int]) -> int:
    """将 form_data 的 key 映射到章节号。精确匹配优先，模糊匹配次之，未匹配归入 16。"""
    # 精确匹配
    if field_key in field_to_section:
        return field_to_section[field_key]
    # 模糊匹配：key 包含某字段名，或某字段名包含 key
    key_lower = field_key.lower()
    for default_field, sec in field_to_section.items():
        df_lower = default_field.lower()
        if key_lower in df_lower or df_lower in key_lower:
            return sec
    return 16


class ImportPreviewDialog(QDialog):
    """
    MSDS 导入校对工作台：左侧章节原文，右侧带置信度/diff 的字段表。
    """

    def __init__(self, main_window: "MSDSMainWindow", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._main = main_window
        self._form_data: Dict[str, Any] = {}
        self._sections: Dict[int, str] = {}
        self._sections_raw: Dict[int, str] = {}
        self._form_data_by_section: Dict[int, Dict[str, Any]] = {}
        self._field_sources: Dict[int, Dict[str, str]] = {}
        self._field_meta: Dict[int, Dict[str, EditableField]] = {}
        self._ingredients: List[Dict[str, str]] = []
        self._oel_rows: List[List[str]] = []
        self._current_section_idx: Optional[int] = None
        self._editable: Optional[EditableParseResult] = None
        self._change_map: Dict[Tuple[int, str], str] = {}
        self._existing_form_data: Dict[str, Any] = {}
        self._show_low_only = False
        self.setWindowTitle("MSDS 导入校对工作台")
        self.setMinimumSize(1000, 650)
        self.resize(1100, 750)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("导入校对工作台 - 核对置信度并编辑字段")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)

        self._summary_label = QLabel("")
        self._summary_label.setStyleSheet("color: #475569; font-size: 9pt;")
        layout.addWidget(self._summary_label)

        filter_row = QHBoxLayout()
        self._low_only_chk = QCheckBox("仅显示低置信度字段")
        self._low_only_chk.toggled.connect(self._on_low_only_toggled)
        filter_row.addWidget(self._low_only_chk)
        filter_row.addStretch()
        layout.addLayout(filter_row)

        # 主 splitter：左 | 右
        main_splitter = QSplitter(Qt.Horizontal)

        # 左侧：章节列表 + 原始文本（垂直 splitter）
        left_widget = QWidget()
        left_widget_layout = QVBoxLayout(left_widget)
        left_widget_layout.setContentsMargins(0, 0, 0, 0)
        left_label = QLabel("原始文本（按章节）")
        left_label.setStyleSheet("font-weight: bold; font-size: 9pt;")
        left_widget_layout.addWidget(left_label)

        left_splitter = QSplitter(Qt.Vertical)
        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["章节"])
        self._tree.setColumnWidth(0, 220)
        self._tree.itemClicked.connect(self._on_section_clicked)
        left_splitter.addWidget(self._tree)

        self._section_text = QTextEdit()
        self._section_text.setReadOnly(True)
        self._section_text.setPlaceholderText("点击左侧章节查看原文")
        self._section_text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        left_splitter.addWidget(self._section_text)

        left_splitter.setSizes([220, 220])
        left_splitter.setStretchFactor(0, 1)
        left_splitter.setStretchFactor(1, 1)
        left_widget_layout.addWidget(left_splitter)
        main_splitter.addWidget(left_widget)

        # 右侧：解析字段表格
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_label = QLabel("解析字段（可编辑）")
        right_label.setStyleSheet("font-weight: bold; font-size: 9pt;")
        right_layout.addWidget(right_label)
        self._add_row_btn = QPushButton("添加行")
        self._add_row_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 4px 12px; font-size: 9pt;")
        self._add_row_btn.setCursor(Qt.PointingHandCursor)
        self._add_row_btn.clicked.connect(self._on_add_row)
        self._add_row_btn.hide()
        right_layout.addWidget(self._add_row_btn)
        self._table = QTableWidget()
        self._table.setColumnCount(3)
        self._table.setHorizontalHeaderLabels(["字段名", "提取值", "操作"])
        self._table.setColumnWidth(0, 180)
        self._table.setColumnWidth(2, 60)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.cellClicked.connect(self._on_table_cell_clicked)
        self._table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout.addWidget(self._table)
        main_splitter.addWidget(right_widget)

        main_splitter.setSizes([350, 550])
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 1)
        layout.addWidget(main_splitter)

        # 底部按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        high_btn = QPushButton("仅应用高置信")
        high_btn.setStyleSheet("background: #059669; color: white; border: none; padding: 8px 16px;")
        high_btn.clicked.connect(lambda: self._apply_to_form(mode="high"))
        btn_layout.addWidget(high_btn)
        accepted_btn = QPushButton("应用已接受")
        accepted_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 16px;")
        accepted_btn.clicked.connect(lambda: self._apply_to_form(mode="accepted"))
        btn_layout.addWidget(accepted_btn)
        apply_btn = QPushButton("全部应用")
        apply_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 20px;")
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.clicked.connect(lambda: self._apply_to_form(mode="all"))
        btn_layout.addWidget(apply_btn)
        save_tpl_btn = QPushButton("保存供应商模板")
        save_tpl_btn.setStyleSheet("background: #7c3aed; color: white; border: none; padding: 8px 16px;")
        save_tpl_btn.clicked.connect(self._save_vendor_template)
        btn_layout.addWidget(save_tpl_btn)
        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 20px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

    def set_editable_result(self, editable: EditableParseResult) -> None:
        """设置 EditableParseResult 并刷新 UI。"""
        self._editable = editable
        preview = editable.to_preview_dict()
        self._sync_from_editable()
        self._load_preview_dict(preview)
        self._compute_changes()
        self._refresh_summary()
        self._refresh_tree_badges()

    def set_data(
        self,
        form_data: Dict[str, Any],
        sections: Optional[Dict[int, str]] = None,
        raw_text: str = "",
        ingredients: Optional[List[Dict[str, str]]] = None,
        oel_rows: Optional[List[List[str]]] = None,
        field_sources: Optional[Dict[int, Dict[str, str]]] = None,
        sections_raw: Optional[Dict[int, str]] = None,
        source_file: str = "",
    ):
        """设置解析数据；内部转为 EditableParseResult 并评分。"""
        preview_dict = {
            "success": True,
            "message": "",
            "form_data": form_data or {},
            "raw_text": raw_text or "",
            "meta": {
                "sections": sections or {},
                "sections_raw": sections_raw or sections or {},
                "ingredients": ingredients or [],
                "oel_rows": oel_rows or [],
                "field_sources": field_sources or {},
                "source_file": source_file,
            },
        }
        try:
            from src.pdf_parser_with_progress import preview_dict_to_editable
            self._editable = preview_dict_to_editable(preview_dict, source_file=source_file)
        except Exception:
            if EditableParseResult:
                from src.pdf_parse_result_editor import build_editable_from_preview_dict
                self._editable = build_editable_from_preview_dict(preview_dict)
            else:
                self._editable = None
        if self._editable:
            self._sync_from_editable()
        self._load_preview_dict(preview_dict if not self._editable else self._editable.to_preview_dict())
        self._compute_changes()
        self._refresh_summary()
        self._refresh_tree_badges()

    def _load_preview_dict(self, preview_dict: Dict[str, Any]) -> None:
        form_data = preview_dict.get("form_data") or {}
        meta = preview_dict.get("meta") or {}
        self._form_data = dict(form_data)
        self._sections = dict(meta.get("sections") or {})
        self._sections_raw = dict(meta.get("sections_raw") or {})
        self._field_sources = dict(meta.get("field_sources") or {})
        raw_text = preview_dict.get("raw_text") or ""
        if not self._sections_raw and raw_text:
            built = _build_sections_from_raw_text(raw_text)
            self._sections_raw = built
            if not self._sections:
                self._sections = built
        self._ingredients = list(meta.get("ingredients") or [])
        self._oel_rows = list(meta.get("oel_rows") or [])

        if not self._ingredients and self._form_data.get("成分信息"):
            self._ingredients = _parse_ingredients_from_text(str(self._form_data["成分信息"]))
        if not self._oel_rows and self._form_data.get("职业接触限值"):
            self._oel_rows = _parse_oel_from_text(str(self._form_data["职业接触限值"]))

        self._tree.clear()
        for idx in range(1, 17):
            name = SECTION_NAMES[idx - 1]
            item = QTreeWidgetItem([name])
            item.setData(0, Qt.UserRole, idx)
            self._tree.addTopLevelItem(item)

        field_to_section = _build_field_to_section()
        self._form_data_by_section = {i: {} for i in range(1, 17)}
        for key, value in self._form_data.items():
            if key in ("__ingredients__", "__oel_rows__"):
                continue
            sec = _assign_field_to_section(key, field_to_section)
            self._form_data_by_section[sec][key] = str(value or "")
        if self._ingredients:
            self._form_data_by_section[3]["__ingredients__"] = self._ingredients
        if self._oel_rows:
            self._form_data_by_section[8]["__oel_rows__"] = self._oel_rows

        self._current_section_idx = 1
        top = self._tree.topLevelItem(0)
        if top:
            self._tree.setCurrentItem(top)
            self._on_section_clicked(top, 0)

    def _sync_from_editable(self) -> None:
        """从 _editable 同步 field_meta 与 form_data_by_section。"""
        if not self._editable:
            return
        self._field_meta = {}
        self._form_data_by_section = {i: {} for i in range(1, 17)}
        for sec_num, section in self._editable.sections.items():
            self._field_meta[sec_num] = {}
            if section.raw_content:
                self._sections_raw[sec_num] = section.raw_content
            for fname, fobj in section.fields.items():
                self._field_meta[sec_num][fname] = fobj
                if fname.startswith("__"):
                    self._form_data_by_section[sec_num][fname] = fobj.value
                else:
                    self._form_data_by_section[sec_num][fname] = str(fobj.value or "")
        if self._editable.ingredients:
            self._ingredients = list(self._editable.ingredients)
            self._form_data_by_section[3]["__ingredients__"] = self._ingredients

    def _refresh_summary(self) -> None:
        if not self._editable:
            self._summary_label.setText("未加载解析结果")
            return
        counts = self._editable.count_by_tier()
        supplier = self._editable.supplier_name or "（未识别供应商）"
        engine = (self._editable.parse_meta or {}).get("engine_used") or "—"
        cov = self._editable.sections_with_data()
        self._summary_label.setText(
            f"供应商: {supplier}  |  引擎: {engine}  |  有数据章节: {cov}/16  "
            f"|  高/中/低: {counts.get('high', 0)}/{counts.get('medium', 0)}/{counts.get('low', 0)}"
        )

    def _refresh_tree_badges(self) -> None:
        if not self._editable:
            return
        for i in range(16):
            item = self._tree.topLevelItem(i)
            if not item:
                continue
            sec = i + 1
            low = 0
            if sec in self._editable.sections:
                low = sum(
                    1 for f in self._editable.sections[sec].fields.values()
                    if f.confidence_tier == "low"
                )
            base = SECTION_NAMES[i]
            item.setText(0, f"{base} ({low})" if low else base)

    def _compute_changes(self) -> None:
        self._change_map = {}
        if not PDFImportValidator or not self._editable:
            return
        try:
            preview = self._editable.to_preview_dict()
            existing = {}
            if self._main and hasattr(self._main, "collect_form_data"):
                existing = self._main.collect_form_data() or {}
            self._existing_form_data = existing
            validator = PDFImportValidator()
            import_data = _preview_dict_to_import_data(preview) if _preview_dict_to_import_data else {}
            existing_import = {"sections": {}}
            for key, val in existing.items():
                if key.startswith("__") or not val:
                    continue
                sec = _assign_field_to_section(key, _build_field_to_section())
                existing_import.setdefault("sections", {}).setdefault(sec, {"fields": {}})["fields"][key] = val
            info = validator.create_import_preview(import_data, existing_import)
            changes = info.get("changes") or {}
            for item in changes.get("new_fields") or []:
                self._change_map[(item["section_num"], item["field_name"])] = "new"
            for item in changes.get("modified_fields") or []:
                self._change_map[(item["section_num"], item["field_name"])] = "modified"
            for item in changes.get("conflicting_fields") or []:
                self._change_map[(item["section_num"], item["field_name"])] = "conflict"
        except Exception:
            pass

    def _on_low_only_toggled(self, checked: bool) -> None:
        self._show_low_only = checked
        if self._current_section_idx:
            self._populate_table_for_section(self._current_section_idx)

    def _save_current_section_edits(self):
        """将当前表格编辑写回 _form_data_by_section（操作列不参与数据）"""
        if self._current_section_idx is None:
            return
        sec = self._current_section_idx
        if sec == 3 and self._table.columnCount() >= 5:
            ingredients: List[Dict[str, str]] = []
            for i in range(self._table.rowCount()):
                row = [
                    (self._table.item(i, c).text() or "").strip() if self._table.item(i, c) else ""
                    for c in range(4)
                ]
                if row[0] or row[1] or row[2] or row[3]:
                    ingredients.append({
                        "chinese_name": row[0],
                        "english_name": row[1],
                        "cas_number": row[2],
                        "concentration": row[3],
                    })
            prev = self._form_data_by_section.get(sec, {})
            self._form_data_by_section[sec] = {k: v for k, v in prev.items() if not k.startswith("__")}
            self._form_data_by_section[sec]["__ingredients__"] = ingredients
        elif sec == 8 and self._table.columnCount() >= 6:
            oel_rows: List[List[str]] = []
            for i in range(self._table.rowCount()):
                row = [
                    (self._table.item(i, c).text() or "").strip() if self._table.item(i, c) else ""
                    for c in range(5)
                ]
                if row[0] or row[1] or row[2] or row[3] or row[4]:
                    oel_rows.append(row)
            prev = self._form_data_by_section.get(sec, {})
            self._form_data_by_section[sec] = {k: v for k, v in prev.items() if not k.startswith("__")}
            self._form_data_by_section[sec]["__oel_rows__"] = oel_rows
        elif self._table.columnCount() >= 3:
            data: Dict[str, str] = {}
            for i in range(self._table.rowCount()):
                key_item = self._table.item(i, 0)
                val_item = self._table.item(i, 1)
                if key_item and val_item:
                    k = (key_item.text() or "").strip()
                    v = (val_item.text() or "").strip()
                    if k and not k.startswith("__"):
                        data[k] = v
                        if self._editable and sec in self._editable.sections:
                            if k in self._editable.sections[sec].fields:
                                fo = self._editable.sections[sec].fields[k]
                                fo.value = v
                                fo.is_modified = v != str(fo.original_value)
                                if fo.is_modified:
                                    fo.apply_state = "accepted"
            self._form_data_by_section[sec] = data

    def _populate_table_for_section(self, section_idx: int):
        """从 _form_data_by_section[section_idx] 填充右侧表格。第3、8部分用多列表格。统一列名为提取值，每行带删除按钮。"""
        data = self._form_data_by_section.get(section_idx, {})
        ingredients = data.get("__ingredients__")
        oel_rows = data.get("__oel_rows__")

        if section_idx == 3 and ingredients is not None and len(ingredients) > 0:
            self._table.setColumnCount(5)
            self._table.setHorizontalHeaderLabels(["中文名称", "英文名称", "CAS号", "浓度（%）", "操作"])
            self._table.setColumnWidth(4, 60)
            self._table.setRowCount(len(ingredients))
            for i, ing in enumerate(ingredients):
                self._table.setItem(i, 0, QTableWidgetItem(ing.get("chinese_name", "")))
                self._table.setItem(i, 1, QTableWidgetItem(ing.get("english_name", "")))
                self._table.setItem(i, 2, QTableWidgetItem(ing.get("cas_number", "")))
                self._table.setItem(i, 3, QTableWidgetItem(ing.get("concentration", "")))
                btn = QPushButton("删除")
                btn.setStyleSheet("font-size: 9pt; padding: 2px 8px;")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(self._on_delete_row_clicked)
                self._table.setCellWidget(i, 4, btn)
            return
        if section_idx == 8 and oel_rows is not None and len(oel_rows) > 0:
            self._table.setColumnCount(6)
            self._table.setHorizontalHeaderLabels(["组分名称", "CAS No.", "限值", "类型", "备注", "操作"])
            self._table.setColumnWidth(5, 60)
            self._table.setRowCount(len(oel_rows))
            for i, row in enumerate(oel_rows):
                for c in range(5):
                    self._table.setItem(i, c, QTableWidgetItem(row[c] if c < len(row) else ""))
                btn = QPushButton("删除")
                btn.setStyleSheet("font-size: 9pt; padding: 2px 8px;")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(self._on_delete_row_clicked)
                self._table.setCellWidget(i, 5, btn)
            return

        self._table.setColumnCount(6)
        self._table.setHorizontalHeaderLabels(["字段名", "提取值", "置信度", "源片段", "变更", "操作"])
        self._table.setColumnWidth(0, 140)
        self._table.setColumnWidth(2, 56)
        self._table.setColumnWidth(4, 56)
        self._table.setColumnWidth(5, 56)
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self._table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        items = [(k, v) for k, v in sorted(data.items()) if not k.startswith("__")]
        meta_map = self._field_meta.get(section_idx, {})
        if self._show_low_only:
            items = [
                (k, v) for k, v in items
                if meta_map.get(k) and meta_map[k].confidence_tier == "low"
            ]
        self._table.setRowCount(len(items))
        for i, (key, value) in enumerate(items):
            self._table.setItem(i, 0, QTableWidgetItem(str(key)))
            self._table.setItem(i, 1, QTableWidgetItem(str(value or "")))
            fmeta = meta_map.get(key)
            if fmeta:
                conf_text = f"{tier_label(fmeta.confidence_tier)} ({fmeta.confidence:.0%})"
                conf_item = QTableWidgetItem(conf_text)
                conf_item.setToolTip("; ".join(fmeta.confidence_reasons) if fmeta.confidence_reasons else "")
                self._table.setItem(i, 2, conf_item)
                src_item = QTableWidgetItem((fmeta.raw_text or "")[:120])
                src_item.setToolTip(fmeta.raw_text or "")
                self._table.setItem(i, 3, src_item)
            else:
                self._table.setItem(i, 2, QTableWidgetItem("—"))
                self._table.setItem(i, 3, QTableWidgetItem(""))
            ch = self._change_map.get((section_idx, key), "")
            ch_label = {"new": "新增", "modified": "变更", "conflict": "冲突"}.get(ch, "")
            self._table.setItem(i, 4, QTableWidgetItem(ch_label))
            btn = QPushButton("删除")
            btn.setStyleSheet("font-size: 9pt; padding: 2px 8px;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(i, 5, btn)
            if fmeta and fmeta.confidence_tier == "low":
                for c in range(5):
                    it = self._table.item(i, c)
                    if it:
                        it.setBackground(_LOW_BG)
            elif fmeta and fmeta.is_modified:
                for c in range(5):
                    it = self._table.item(i, c)
                    if it:
                        it.setBackground(_MOD_BG)

    def _on_delete_row_clicked(self):
        """删除按钮点击：根据发送者定位行并移除。"""
        btn = self.sender()
        if not btn or not isinstance(btn, QPushButton):
            return
        for row in range(self._table.rowCount()):
            for col in range(self._table.columnCount()):
                if self._table.cellWidget(row, col) == btn:
                    self._on_delete_row(row)
                    return

    def _on_delete_row(self, row: int):
        """移除指定行。"""
        if 0 <= row < self._table.rowCount():
            self._table.removeRow(row)

    def _on_section_clicked(self, item: Optional[QTreeWidgetItem], column: int):
        if item is None:
            return
        idx = item.data(0, Qt.UserRole)
        if idx is None or not isinstance(idx, int) or idx < 1 or idx > 16:
            return
        # 切换前保存当前编辑（仅当从其他章节切换时）
        if self._current_section_idx is not None and self._current_section_idx != idx:
            self._save_current_section_edits()
        self._current_section_idx = idx
        raw = self._sections_raw.get(idx) or self._sections.get(idx, "")
        self._section_text.setPlainText(raw)
        # 右侧：该章节解析字段
        self._populate_table_for_section(idx)
        self._add_row_btn.setVisible(
            (idx == 3 and self._table.columnCount() == 5) or (idx == 8 and self._table.columnCount() == 6)
        )

    def _on_add_row(self):
        """第三、第八部分多列表格添加空行"""
        if self._current_section_idx is None:
            return
        idx = self._current_section_idx
        if idx == 3 and self._table.columnCount() == 5:
            r = self._table.rowCount()
            self._table.insertRow(r)
            for c in range(4):
                self._table.setItem(r, c, QTableWidgetItem(""))
            btn = QPushButton("删除")
            btn.setStyleSheet("font-size: 9pt; padding: 2px 8px;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(r, 4, btn)
        elif idx == 8 and self._table.columnCount() == 6:
            r = self._table.rowCount()
            self._table.insertRow(r)
            for c in range(5):
                self._table.setItem(r, c, QTableWidgetItem(""))
            btn = QPushButton("删除")
            btn.setStyleSheet("font-size: 9pt; padding: 2px 8px;")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(self._on_delete_row_clicked)
            self._table.setCellWidget(r, 5, btn)

    def _on_table_cell_clicked(self, row: int, col: int) -> None:
        if self._current_section_idx is None:
            return
        key_item = self._table.item(row, 0)
        if not key_item:
            return
        key = (key_item.text() or "").strip()
        fmeta = self._field_meta.get(self._current_section_idx, {}).get(key)
        if fmeta and fmeta.raw_text:
            self._highlight_source_in_text(fmeta.raw_text)

    def _highlight_source_in_text(self, snippet: str) -> None:
        if not snippet or not snippet.strip():
            return
        text = self._section_text.toPlainText()
        needle = snippet.strip()[:80]
        pos = text.find(needle)
        if pos < 0 and "\n" in needle:
            pos = text.find(needle.split("\n")[0][:40])
        if pos < 0:
            return
        cursor = self._section_text.textCursor()
        cursor.setPosition(pos)
        cursor.setPosition(pos + len(needle), QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#fde047"))
        cursor.mergeCharFormat(fmt)
        self._section_text.setTextCursor(cursor)
        self._section_text.ensureCursorVisible()

    def get_edited_data(self) -> Dict[str, Any]:
        """合并所有章节的数据（含当前未保存的编辑），含 __ingredients__、__oel_rows__。"""
        self._save_current_section_edits()
        out: Dict[str, Any] = {}
        for sec in range(1, 17):
            for k, v in self._form_data_by_section.get(sec, {}).items():
                if k:
                    out[k] = v
        return out

    def _apply_to_form(self, mode: str = "all") -> None:
        """将编辑后的数据应用到主表单。mode: high / accepted / all"""
        self._save_current_section_edits()
        if self._editable:
            if mode == "high":
                data = self._editable.to_form_data(tier_filter={"high"})
            elif mode == "accepted":
                data = {}
                for sec in self._editable.sections.values():
                    for f in sec.fields.values():
                        if f.name.startswith("__"):
                            continue
                        if f.apply_state == "accepted" or f.is_modified or f.confidence_tier == "high":
                            if f.value is not None and str(f.value).strip():
                                data[f.name] = f.value
                if self._editable.ingredients:
                    data["__ingredients__"] = self._editable.ingredients
            else:
                data = self.get_edited_data()
        else:
            data = self.get_edited_data()

        if not data:
            QMessageBox.information(self, "提示", "未有可应用的字段数据")
            return
        main = self._main
        if not getattr(main, "_sections", []):
            QMessageBox.warning(self, "警告", "主表单未加载")
            return

        form_data = {k: v for k, v in data.items() if not (isinstance(k, str) and k.startswith("__"))}
        ingredients = data.get("__ingredients__") or []
        oel_rows = data.get("__oel_rows__") or []
        preview_dict = {
            "form_data": form_data,
            "meta": {"ingredients": ingredients, "oel_rows": oel_rows},
            "raw_text": self._editable.raw_text if self._editable else "",
        }
        existing = main.collect_form_data() if hasattr(main, "collect_form_data") else None

        if PDFImportValidator:
            try:
                validator = PDFImportValidator()
                vr = validator.validate_preview_dict(preview_dict, existing_data=existing)
                if not vr.is_valid:
                    err_msgs = [f"• {e.field_name} ({e.section_num}): {e.message}" for e in vr.errors]
                    QMessageBox.critical(
                        self, "导入校验失败",
                        "以下错误阻止导入，请修正后再试：\n\n" + "\n".join(err_msgs),
                    )
                    return
                if vr.warnings and mode == "all":
                    warn_msgs = [f"• {w.field_name} ({w.section_num}): {w.message}" for w in vr.warnings]
                    msg = QMessageBox(self)
                    msg.setIcon(QMessageBox.Warning)
                    msg.setWindowTitle("导入校验警告")
                    msg.setText("检测到以下警告，是否继续导入？")
                    msg.setInformativeText("\n".join(warn_msgs[:10]) + ("\n..." if len(warn_msgs) > 10 else ""))
                    msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
                    if msg.exec() != QMessageBox.StandardButton.Yes:
                        return
            except Exception as e:
                QMessageBox.warning(self, "校验异常", f"校验过程出错: {e}")
                return

        applied = main.apply_form_data_to_sections(data)
        self._write_audit_log(data, mode, applied)
        mode_label = {"high": "高置信", "accepted": "已接受", "all": "全部"}.get(mode, mode)
        QMessageBox.information(self, "成功", f"已应用 {applied} 个字段（{mode_label}）")
        self.accept()

    def _write_audit_log(self, data: Dict[str, Any], mode: str, applied_count: int) -> None:
        if not append_audit_record or not field_audit_entry:
            return
        entries = []
        if self._editable:
            for sec in self._editable.sections.values():
                for f in sec.fields.values():
                    if f.name.startswith("__"):
                        continue
                    if mode == "high" and f.confidence_tier != "high":
                        continue
                    if mode == "accepted" and f.apply_state not in ("accepted", "pending") and f.confidence_tier != "high":
                        continue
                    old = self._existing_form_data.get(f.name, "")
                    entries.append(field_audit_entry(
                        f.name,
                        old_value=old,
                        new_value=f.value,
                        confidence=f.confidence,
                        tier=f.confidence_tier,
                        user_action=mode,
                        section_num=f.section_num,
                    ))
        append_audit_record(
            source_file=self._editable.source_file if self._editable else "",
            supplier=self._editable.supplier_name if self._editable else "",
            action=mode,
            applied_fields=entries,
            summary=f"applied {applied_count} fields",
        )

    def _save_vendor_template(self) -> None:
        if not self._editable or not learn_from_corrections or not save_profile:
            QMessageBox.warning(self, "提示", "供应商模板模块不可用")
            return
        self._save_current_section_edits()
        supplier = self._editable.supplier_name
        if not supplier:
            supplier = (self._form_data_by_section.get(1, {}).get("公司") or "").strip()
        if not supplier:
            QMessageBox.warning(self, "提示", "未能识别供应商名称，请先在第一部分填写「公司/供应商」。")
            return
        corrections = self._editable.collect_corrections()
        profile = get_or_create_profile(supplier) if get_or_create_profile else {"supplier_name": supplier}
        profile = learn_from_corrections(profile, corrections)
        path = save_profile(profile)
        QMessageBox.information(self, "成功", f"已保存供应商校对模板：\n{path}")
