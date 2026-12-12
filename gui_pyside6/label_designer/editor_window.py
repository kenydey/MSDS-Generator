# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 主编辑器窗口
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QDialog,
    QInputDialog,
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QTabWidget,
    QLabel,
    QPushButton,
    QSlider,
    QComboBox,
    QMessageBox,
    QFileDialog,
    QFrame,
    QSizePolicy,
    QColorDialog,
    QCheckBox,
    QGroupBox,
    QDoubleSpinBox,
    QFormLayout,
    QMenu,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QFont, QColor, QDrag, QTransform, QKeySequence, QAction

from .canvas import LabelScene, LabelView
from .items import (
    GHSQRCodeItem,
    GHSBorderItem,
    GHSTextItem,
    GHSPictogramItem,
    GHSLogoItem,
    apply_text_item_font,
    reapply_user_font_if_set,
)
from .exporter import LabelExporter
from .ghs_layout import (
    apply_default_layout,
    ensure_missing_text_roles,
    ROLE_LABELS,
    get_display_value_for_role,
    refresh_labeled_item_html,
    _get_section_value,
    _parse_ghs_pictograms,
)
from .scene_msds_sync import apply_form_data_to_scene
from .qr_content import build_msds_summary_text
from .item_display_panel import ItemDisplayPanel, MANUAL_INPUT_ROLES

_LABEL_FIELDS_SYNC_TO_MAIN = frozenset(MANUAL_INPUT_ROLES)

LABEL_SIZE_PRESETS = {
    "52x74mm": (52, 74),
    "74x105mm": (74, 105),
    "105x148mm": (105, 148),
    "148x210mm": (148, 210),
    "A5横版 210×148mm": (210, 148),
    "A4横版 297×210mm": (297, 210),
    "A4竖版 210×297mm": (210, 297),
}
CUSTOM_SIZE_KEY = "自定义"


class ToolListWidget(QListWidget):
    """可拖拽的工具列表"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragDropMode.DragOnly)

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item or not item.data(Qt.ItemDataRole.UserRole):
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        mime = self.model().mimeData([self.indexFromItem(item)])
        mime.setData("application/x-ghs-tool", json.dumps(data).encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class LabelDesignerWindow(QMainWindow):
    """GHS 标签设计器主窗口"""

    def __init__(self, form_data: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.setWindowTitle("GHS 标签设计器")
        self.setMinimumSize(1000, 700)
        self.resize(1200, 800)

        self._form_data = form_data or {}
        self._msds_main_window = parent
        self._exporter = LabelExporter()
        self._default_font_family = "微软雅黑"
        self._default_font_size = 10
        self._closing = False
        self._current_label_file: Optional[Path] = None
        self._label_dirty = False
        self._zoom_slider: Optional[QSlider] = None
        self._zoom_label: Optional[QLabel] = None

        w, h = LABEL_SIZE_PRESETS.get("105x148mm", (105, 148))
        self._scene = LabelScene(label_width_mm=w, label_height_mm=h)
        self._scene.set_form_data(self._form_data_for_layout())

        self._view = LabelView(self._scene)

        self._build_ui()
        default_tid = self._get_default_template_id()
        if default_tid:
            try:
                self._apply_template(default_tid)
            except Exception:
                apply_default_layout(self._scene, self._form_data_for_layout())
        else:
            apply_default_layout(self._scene, self._form_data_for_layout())

        if self._msds_main_window and hasattr(self._msds_main_window, "get_label_designer_form_data"):
            try:
                self._on_sync_current_msds_label(silent=True)
            except Exception:
                pass

        if self._msds_main_window is not None:
            self._msds_main_window._label_designer_window = self

        self._build_menu_bar()
        self._update_window_title()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._confirm_discard_dirty("关闭设计器"):
            event.ignore()
            return
        self._closing = True
        self._sync_manual_fields_to_main_window()
        mw = self._msds_main_window
        if mw is not None and getattr(mw, "_label_designer_window", None) is self:
            mw._label_designer_window = None
        try:
            self._scene.selectionChanged.disconnect(self._on_selection_changed)
        except (TypeError, RuntimeError):
            pass
        super().closeEvent(event)

    def _scene_is_usable(self) -> bool:
        if getattr(self, "_closing", False):
            return False
        try:
            from shiboken6 import isValid

            return isValid(self._scene)
        except Exception:
            return False

    def _sync_manual_fields_to_main_window(self) -> None:
        """关闭设计器时把净重/毛重/生产日期/生产批号/保质期写回主界面，避免保存 MSDS 时丢失。"""
        mw = self._msds_main_window
        if not mw or not hasattr(mw, "_form_data"):
            return
        target: Dict[str, Any] = mw._form_data
        for key in _LABEL_FIELDS_SYNC_TO_MAIN:
            target[key] = str(self._form_data.get(key) or "").strip()

    def _form_data_for_layout(self) -> Dict[str, Any]:
        fd = dict(self._form_data)
        fd.setdefault("productName", fd.get("productName") or "产品名称")
        return fd

    def _mark_dirty(self) -> None:
        if getattr(self, "_closing", False):
            return
        self._label_dirty = True
        self._update_window_title()

    def _mark_clean(self) -> None:
        self._label_dirty = False
        self._update_window_title()

    def _is_label_dirty(self) -> bool:
        return bool(self._label_dirty)

    def _confirm_discard_dirty(self, action: str = "继续") -> bool:
        if not self._is_label_dirty():
            return True
        reply = QMessageBox.question(
            self,
            "未保存的更改",
            f"当前标签尚未保存，确定要{action}吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _update_window_title(self) -> None:
        name = "GHS 标签设计器"
        if self._current_label_file:
            name = f"{self._current_label_file.name} - {name}"
        if self._is_label_dirty():
            name = f"* {name}"
        self.setWindowTitle(name)

    def _build_menu_bar(self) -> None:
        menubar = self.menuBar()

        label_menu = menubar.addMenu("标签")
        act_new = QAction("新建空白标签", self)
        act_new.setShortcut(QKeySequence("Ctrl+N"))
        act_new.triggered.connect(self._on_new_blank_label)
        label_menu.addAction(act_new)
        act_open = QAction("打开标签文件…", self)
        act_open.setShortcut(QKeySequence("Ctrl+O"))
        act_open.triggered.connect(self._on_open_label_file)
        label_menu.addAction(act_open)
        act_save = QAction("保存标签文件…", self)
        act_save.setShortcut(QKeySequence("Ctrl+S"))
        act_save.triggered.connect(self._on_save_label_file)
        label_menu.addAction(act_save)
        act_save_as = QAction("另存标签文件…", self)
        act_save_as.setShortcut(QKeySequence("Ctrl+Shift+S"))
        act_save_as.triggered.connect(self._on_save_label_file_as)
        label_menu.addAction(act_save_as)
        label_menu.addSeparator()
        act_close = QAction("关闭设计器", self)
        act_close.setShortcut(QKeySequence("Ctrl+W"))
        act_close.triggered.connect(self._on_close_designer)
        label_menu.addAction(act_close)

        output_menu = menubar.addMenu("输出")
        output_menu.addAction("导出 PDF…", self._on_export_pdf)
        output_menu.addAction("导出 Word…", self._on_export_word)
        output_menu.addAction("导出 PNG 图片…", self._on_export_image)
        output_menu.addSeparator()
        output_menu.addAction("打印预览…", self._on_print_preview)
        act_print = QAction("打印…", self)
        act_print.setShortcut(QKeySequence("Ctrl+P"))
        act_print.triggered.connect(self._on_print_label)
        output_menu.addAction(act_print)

        db_menu = menubar.addMenu("标签库")
        db_menu.addAction("从当前 MSDS 同步", self._on_sync_current_msds_label)
        db_menu.addAction("打开标签库…", self._on_open_label_database)
        db_menu.addAction("保存到标签库…", self._on_save_to_label_database)

        tools_menu = menubar.addMenu("工具")
        tools_menu.addAction("生成二维码", self._on_generate_qr)
        tools_menu.addAction("保存为 GHS 模板…", self._on_save_template)
        tools_menu.addAction("批量生成 GHS 标签…", self._on_batch_ghs_labels)

    def _build_view_bar(self, parent_layout: QVBoxLayout) -> None:
        bar = QHBoxLayout()
        fit_btn = QPushButton("适应窗口")
        fit_btn.clicked.connect(self._on_fit_view)
        bar.addWidget(fit_btn)
        reset_btn = QPushButton("100%")
        reset_btn.clicked.connect(self._on_zoom_100)
        bar.addWidget(reset_btn)
        bar.addWidget(QLabel("缩放:"))
        self._zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self._zoom_slider.setRange(25, 200)
        self._zoom_slider.setValue(100)
        self._zoom_slider.setMaximumWidth(160)
        self._zoom_slider.valueChanged.connect(self._on_zoom_changed)
        bar.addWidget(self._zoom_slider)
        self._zoom_label = QLabel("100%")
        bar.addWidget(self._zoom_label)
        bar.addStretch()
        parent_layout.addLayout(bar)

    def _on_zoom_changed(self, value: int) -> None:
        s = value / 100.0
        self._view.setTransform(QTransform().scale(s, s))
        if self._zoom_label:
            self._zoom_label.setText(f"{value}%")

    def _on_zoom_100(self) -> None:
        if self._zoom_slider:
            self._zoom_slider.setValue(100)
        self._view.setTransform(QTransform())

    def _on_fit_view(self) -> None:
        self._view.fitInView(
            self._scene.sceneRect(),
            Qt.AspectRatioMode.KeepAspectRatio,
        )

    def _form_data_for_save(self) -> Dict[str, Any]:
        fd = dict(self._form_data_for_layout())
        if self._msds_main_window and hasattr(self._msds_main_window, "get_label_designer_form_data"):
            try:
                fresh = self._msds_main_window.get_label_designer_form_data() or {}
                for k, v in fresh.items():
                    if k not in fd or not fd.get(k):
                        fd[k] = v
            except Exception:
                pass
        return fd

    def _on_new_blank_label(self) -> None:
        if not self._confirm_discard_dirty("新建空白标签"):
            return
        self._form_data = {
            "productName": "",
            "version": "1.0",
            "revisionDate": "",
            "sections": {},
        }
        w, h = LABEL_SIZE_PRESETS.get("105x148mm", (105, 148))
        self._scene.clear()
        self._scene.label_width_mm = w
        self._scene.label_height_mm = h
        margin_px = 20
        mm = self._scene.mm_to_px
        self._scene.setSceneRect(
            -margin_px,
            -margin_px,
            w * mm + margin_px * 2,
            h * mm + margin_px * 2,
        )
        self._scene.set_form_data(self._form_data_for_layout())
        self._sync_size_combo_to_scene(w, h)
        if hasattr(self, "_toolbox"):
            toolbox = self._toolbox
            for row in range(toolbox.count()):
                item = toolbox.item(row)
                if item:
                    toolbox.blockSignals(True)
                    item.setCheckState(Qt.CheckState.Checked)
                    toolbox.blockSignals(False)
        self._item_display.set_form_data(self._form_data_for_layout())
        self._current_label_file = None
        self._mark_dirty()
        self._scene.update()
        if self._view:
            self._view.viewport().update()

    def _on_open_label_file(self) -> None:
        if not self._confirm_discard_dirty("打开其他标签文件"):
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        initial = get_last_file_dir() or ""
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开标签文件",
            initial,
            "JSON (*.json);;All (*.*)",
        )
        if not path:
            return
        try:
            from .label_file_io import load_label_record_from_path

            record = load_label_record_from_path(path)
            self.load_label_record(record)
            self._current_label_file = Path(path)
            self._mark_clean()
            set_last_file_dir(path)
            QMessageBox.information(self, "成功", "已加载标签文件")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开失败：{e}")

    def _on_save_label_file(self) -> None:
        if self._current_label_file:
            self._save_label_file_to_path(self._current_label_file)
            return
        self._on_save_label_file_as()

    def _on_save_label_file_as(self) -> None:
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        initial = str(self._current_label_file.parent) if self._current_label_file else get_last_file_dir()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存标签文件",
            initial,
            "JSON (*.json);;All (*.*)",
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        self._save_label_file_to_path(Path(path))
        set_last_file_dir(path)

    def _save_label_file_to_path(self, path: Path) -> None:
        from .items import GHSBorderItem
        from .label_file_io import export_label_record_to_path

        items = [i for i in self._scene.items() if not isinstance(i, GHSBorderItem)]
        if not items:
            QMessageBox.warning(self, "提示", "画布为空，无法保存。")
            return
        try:
            fd = self._form_data_for_save()
            product = (fd.get("productName") or "").strip()
            export_label_record_to_path(
                self._scene,
                fd,
                path,
                label_name=product or "标签",
            )
            self._current_label_file = Path(path)
            self._mark_clean()
            QMessageBox.information(self, "成功", f"已保存：{path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _on_close_designer(self) -> None:
        self.close()

    def _on_print_preview(self) -> None:
        try:
            from .label_printer import print_scene

            print_scene(self._scene, self, preview=True)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打印预览失败：{e}")

    def _on_print_label(self) -> None:
        try:
            from .label_printer import print_scene

            if print_scene(self._scene, self, preview=False):
                QMessageBox.information(self, "成功", "已发送到打印机")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打印失败：{e}")

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)

        # 工具箱（每项可勾选控制 Canvas 显示）
        self._toolbox = ToolListWidget()
        toolbox = self._toolbox
        toolbox.setFixedWidth(180)
        tools = [
            ("公司 Logo", {"type": "logo"}),
            ("产品名称", {"type": "text", "role": "product_name"}),
            ("信号词", {"type": "text", "role": "signal_word"}),
            ("保质期", {"type": "text", "role": "shelf_life"}),
            ("象形图", {"type": "pictogram", "code": "GHS02"}),
            ("危险说明(H)", {"type": "text", "role": "h_statement"}),
            ("防范说明(P)", {"type": "text", "role": "p_statement"}),
            ("储存", {"type": "text", "role": "storage"}),
            ("废弃处置前应参阅法规", {"type": "text", "role": "disposal"}),
            ("净重", {"type": "text", "role": "net_weight"}),
            ("毛重", {"type": "text", "role": "gross_weight"}),
            ("生产日期", {"type": "text", "role": "production_date"}),
            ("生产批号", {"type": "text", "role": "production_batch"}),
            ("供应商信息", {"type": "text", "role": "supplier_info"}),
            ("二维码", {"type": "qr"}),
        ]
        for text, data in tools:
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, data)
            item.setCheckState(Qt.CheckState.Checked)
            toolbox.addItem(item)
        toolbox.itemChanged.connect(self._on_tool_item_changed)
        layout.addWidget(toolbox)

        # 项显示区域（净重/毛重/生产日期 手动输入联动 Canvas）
        self._item_display = ItemDisplayPanel(
            self._form_data_for_layout(),
            on_manual_value_changed=self._on_manual_value_changed,
        )
        self._item_display.set_form_data(self._form_data_for_layout())
        toolbox.itemSelectionChanged.connect(self._on_tool_item_selected)
        layout.addWidget(self._item_display)
        toolbox.setCurrentRow(0)
        self._on_tool_item_selected()

        # 设计区
        design = QWidget()
        design_layout = QVBoxLayout(design)
        design_layout.setContentsMargins(0, 0, 0, 0)

        self._build_view_bar(design_layout)
        design_layout.addWidget(self._view, 1)

        layout.addWidget(design, 1)

        # 属性面板
        self._prop_panel = QTabWidget()
        self._prop_panel.setFixedWidth(280)

        tab1 = QWidget()
        t1_layout = QVBoxLayout(tab1)
        t1_layout.addWidget(QLabel("标签尺寸:"))
        self._size_combo = QComboBox()
        self._size_combo.addItems(list(LABEL_SIZE_PRESETS.keys()) + [CUSTOM_SIZE_KEY])
        self._size_combo.currentTextChanged.connect(self._on_size_changed)
        t1_layout.addWidget(self._size_combo)
        custom_form = QFormLayout()
        self._custom_width_spin = QDoubleSpinBox()
        self._custom_width_spin.setRange(10.0, 1000.0)
        self._custom_width_spin.setDecimals(1)
        self._custom_width_spin.setSingleStep(1.0)
        self._custom_width_spin.setMinimumWidth(120)
        self._custom_width_spin.setValue(float(self._scene.label_width_mm))
        self._custom_width_spin.valueChanged.connect(self._on_custom_size_spin_changed)
        custom_form.addRow("宽 (mm):", self._custom_width_spin)
        self._custom_height_spin = QDoubleSpinBox()
        self._custom_height_spin.setRange(10.0, 1000.0)
        self._custom_height_spin.setDecimals(1)
        self._custom_height_spin.setSingleStep(1.0)
        self._custom_height_spin.setMinimumWidth(120)
        self._custom_height_spin.setValue(float(self._scene.label_height_mm))
        self._custom_height_spin.valueChanged.connect(self._on_custom_size_spin_changed)
        custom_form.addRow("高 (mm):", self._custom_height_spin)
        self._custom_size_widget = QWidget()
        self._custom_size_widget.setLayout(custom_form)
        self._custom_size_widget.setVisible(False)
        t1_layout.addWidget(self._custom_size_widget)
        self._sync_size_combo_to_scene(self._scene.label_width_mm, self._scene.label_height_mm)
        t1_layout.addStretch()
        self._prop_panel.addTab(tab1, "标签设置")

        tab2 = QWidget()
        self._element_layout = QVBoxLayout(tab2)
        # 添加元素
        add_grp = QGroupBox("添加元素")
        add_layout = QVBoxLayout(add_grp)
        free_text_btn = QPushButton("添加自由文本框")
        free_text_btn.clicked.connect(self._on_add_free_text)
        add_layout.addWidget(free_text_btn)
        add_img_btn = QPushButton("添加图片")
        add_img_btn.clicked.connect(self._on_add_image)
        add_layout.addWidget(add_img_btn)
        add_divider_btn = QPushButton("添加分割线")
        add_divider_btn.clicked.connect(self._on_add_divider)
        add_layout.addWidget(add_divider_btn)
        self._element_layout.addWidget(add_grp)
        # 默认字体
        font_grp = QGroupBox("默认字体")
        font_layout = QVBoxLayout(font_grp)
        font_row = QHBoxLayout()
        font_row.addWidget(QLabel("字体:"))
        self._default_font_combo = QComboBox()
        self._default_font_combo.addItems(["宋体", "黑体", "微软雅黑", "Arial", "Times New Roman"])
        self._default_font_combo.setCurrentText(self._default_font_family)
        self._default_font_combo.currentTextChanged.connect(self._on_default_font_changed)
        font_row.addWidget(self._default_font_combo, 1)
        font_layout.addLayout(font_row)
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("字号:"))
        self._default_size_combo = QComboBox()
        from .element_settings_dialog import FONT_SIZES

        self._default_size_combo.setEditable(True)
        self._default_size_combo.addItems([str(s) for s in FONT_SIZES])
        self._default_size_combo.setCurrentText(str(self._default_font_size))
        self._default_size_combo.currentTextChanged.connect(self._on_default_font_changed)
        size_row.addWidget(self._default_size_combo, 1)
        font_layout.addLayout(size_row)
        self._element_layout.addWidget(font_grp)
        # 对齐辅助线
        self._guides_check = QCheckBox("显示对齐辅助线")
        self._guides_check.toggled.connect(self._on_guides_toggled)
        self._element_layout.addWidget(self._guides_check)
        # 显示项字段名（取消勾选时 Canvas 只显示内容，不显示【字段名】前缀，便于预印标签纸只打印内容）
        self._show_field_names_check = QCheckBox("显示项字段名")
        self._show_field_names_check.setChecked(True)
        self._show_field_names_check.toggled.connect(self._on_show_field_names_toggled)
        self._element_layout.addWidget(self._show_field_names_check)
        # 批量设置（选中多项时显示）
        self._batch_grp = QGroupBox("批量设置")
        batch_layout = QVBoxLayout(self._batch_grp)
        batch_font_row = QHBoxLayout()
        batch_font_row.addWidget(QLabel("字体:"))
        self._batch_font_combo = QComboBox()
        self._batch_font_combo.addItems(["宋体", "黑体", "微软雅黑", "Arial", "Times New Roman"])
        batch_font_row.addWidget(self._batch_font_combo, 1)
        batch_layout.addLayout(batch_font_row)
        batch_size_row = QHBoxLayout()
        batch_size_row.addWidget(QLabel("字号:"))
        self._batch_size_combo = QComboBox()
        self._batch_size_combo.setEditable(True)
        self._batch_size_combo.addItems([str(s) for s in FONT_SIZES])
        batch_size_row.addWidget(self._batch_size_combo, 1)
        batch_layout.addLayout(batch_size_row)
        batch_apply_btn = QPushButton("应用到选中项")
        batch_apply_btn.clicked.connect(self._on_batch_apply)
        batch_layout.addWidget(batch_apply_btn)
        self._element_layout.addWidget(self._batch_grp)
        self._batch_grp.setVisible(False)
        self._element_layout.addStretch()
        self._prop_panel.addTab(tab2, "元素设置")

        # 模板设置（与标签设置、元素设置平行的第三个 Tab）
        tab3 = QWidget()
        t3_layout = QVBoxLayout(tab3)
        self._template_panel = self._create_template_settings_panel()
        t3_layout.addWidget(self._template_panel)
        self._prop_panel.addTab(tab3, "模板设置")
        self._prop_panel.currentChanged.connect(self._on_prop_tab_changed)

        layout.addWidget(self._prop_panel)
        self._view.setFocus()
        self._scene.selectionChanged.connect(self._on_selection_changed)

    def _on_manual_value_changed(self, role: str, value: str):
        """项显示区域手动输入变化时，更新 form_data 和 Canvas 对应项"""
        self._form_data[role] = value
        self._scene.set_form_data(self._form_data_for_layout())
        display = get_display_value_for_role(self._form_data, role)
        for item in self._scene.items():
            if isinstance(item, GHSTextItem) and item.role == role:
                item._custom_content = value
                refresh_labeled_item_html(item, display, self._scene)
                reapply_user_font_if_set(item)
                item.setVisible(True)
                item.update()
                break
        self._mark_dirty()

    def _on_tool_item_selected(self):
        item = self._toolbox.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self._item_display.set_form_data(self._form_data_for_layout())
            self._item_display.show_item(data)

    def _on_tool_item_changed(self, list_item: QListWidgetItem):
        """勾选状态变化时更新 Canvas 上对应元素可见性"""
        data = list_item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        visible = list_item.checkState() == Qt.CheckState.Checked
        typ = data.get("type") or ""
        role = data.get("role") or ""
        if typ == "text" and role and visible:
            has_role = any(
                isinstance(item, GHSTextItem) and item.role == role
                for item in self._scene.items()
            )
            if not has_role and role in ("production_batch", "shelf_life"):
                ensure_missing_text_roles(
                    self._scene,
                    self._form_data_for_layout(),
                    roles=(role,),
                )
        for item in self._scene.items():
            if isinstance(item, GHSBorderItem):
                continue
            if typ == "logo" and isinstance(item, GHSLogoItem):
                item.setVisible(visible)
            elif typ == "pictogram" and isinstance(item, GHSPictogramItem):
                item.setVisible(visible)
            elif typ == "qr" and isinstance(item, GHSQRCodeItem):
                item.setVisible(visible)
            elif typ == "text" and isinstance(item, GHSTextItem) and item.role == role:
                item.setVisible(visible)

    def _apply_label_size_mm(self, w_mm: float, h_mm: float, *, reflow_text_widths: bool = True) -> None:
        """应用标签宽高（mm）并刷新画布边框与文本宽度。"""
        w_mm = max(10.0, float(w_mm))
        h_mm = max(10.0, float(h_mm))
        self._scene.label_width_mm = w_mm
        self._scene.label_height_mm = h_mm
        self._scene.setSceneRect(
            -20, -20,
            w_mm * self._scene.mm_to_px + 40,
            h_mm * self._scene.mm_to_px + 40,
        )
        from .border_layout import find_border_item, reflow_scene_after_border_change
        border = find_border_item(self._scene)
        if border is not None:
            border.set_content_size_mm(
                min(border.content_width_mm, w_mm),
                min(border.content_height_mm, h_mm),
            )
        reflow_scene_after_border_change(self._scene, reflow_text_widths=reflow_text_widths)

    def _sync_size_combo_to_scene(self, w_mm: float, h_mm: float) -> None:
        """根据当前场景尺寸同步下拉框与自定义输入框。"""
        matched = False
        for key, (pw, ph) in LABEL_SIZE_PRESETS.items():
            if abs(pw - w_mm) < 0.05 and abs(ph - h_mm) < 0.05:
                self._size_combo.blockSignals(True)
                self._size_combo.setCurrentText(key)
                self._size_combo.blockSignals(False)
                self._custom_size_widget.setVisible(False)
                matched = True
                break
        if not matched:
            self._size_combo.blockSignals(True)
            self._size_combo.setCurrentText(CUSTOM_SIZE_KEY)
            self._size_combo.blockSignals(False)
            self._custom_width_spin.blockSignals(True)
            self._custom_height_spin.blockSignals(True)
            self._custom_width_spin.setValue(float(w_mm))
            self._custom_height_spin.setValue(float(h_mm))
            self._custom_width_spin.blockSignals(False)
            self._custom_height_spin.blockSignals(False)
            self._custom_size_widget.setVisible(True)

    def _on_size_changed(self, text: str):
        if text == CUSTOM_SIZE_KEY:
            self._custom_size_widget.setVisible(True)
            self._apply_label_size_mm(
                self._custom_width_spin.value(),
                self._custom_height_spin.value(),
            )
            return
        self._custom_size_widget.setVisible(False)
        size = LABEL_SIZE_PRESETS.get(text)
        if not size:
            return
        w_mm, h_mm = size
        self._custom_width_spin.blockSignals(True)
        self._custom_height_spin.blockSignals(True)
        self._custom_width_spin.setValue(float(w_mm))
        self._custom_height_spin.setValue(float(h_mm))
        self._custom_width_spin.blockSignals(False)
        self._custom_height_spin.blockSignals(False)
        self._apply_label_size_mm(w_mm, h_mm)

    def _on_custom_size_spin_changed(self, _value: float = 0) -> None:
        if self._size_combo.currentText() != CUSTOM_SIZE_KEY:
            return
        self._apply_label_size_mm(
            self._custom_width_spin.value(),
            self._custom_height_spin.value(),
        )

    def _on_generate_qr(self):
        text = build_msds_summary_text(self._form_data_for_layout())
        for item in self._scene.items():
            if isinstance(item, GHSQRCodeItem):
                item.set_content(text)
                QMessageBox.information(self, "成功", "已更新二维码内容")
                return
        qr = GHSQRCodeItem()
        qr.set_content(text)
        mm = self._scene.mm_to_px
        w_mm, h_mm = self._scene.label_width_mm, self._scene.label_height_mm
        margin_mm = 5.0
        qr_size_mm = qr.qr_size_mm
        qr.setPos((w_mm - margin_mm - qr_size_mm) * mm, (h_mm - margin_mm - qr_size_mm) * mm)
        self._scene.addItem(qr)
        QMessageBox.information(self, "成功", "已生成二维码")

    def _on_sync_current_msds_label(self, silent: bool = False):
        """从主窗口同步当前 MSDS 页面到画布内容（保留版式）。"""
        try:
            if not self._msds_main_window or not hasattr(self._msds_main_window, "get_label_designer_form_data"):
                if not silent:
                    QMessageBox.warning(self, "提示", "当前环境不可用：无法从主窗口获取 MSDS 数据。")
                return
            fresh = self._msds_main_window.get_label_designer_form_data() or {}
            self._form_data = fresh

            fd = self._form_data_for_layout()
            self._scene.set_form_data(fd)
            self._item_display.set_form_data(fd)
            self._refresh_msds_bound_scene_items(fd)
            self._on_tool_item_selected()
            if not silent:
                QMessageBox.information(self, "成功", "已从当前 MSDS 更新标签内容")
        except Exception as e:
            if not silent:
                QMessageBox.critical(self, "错误", f"同步失败：{e}")

    def _refresh_msds_bound_scene_items(self, form_data: Dict[str, Any]) -> None:
        """只更新与 MSDS 绑定的图元内容，尽量不动用户的布局/位置。"""
        apply_form_data_to_scene(self._scene, form_data, respect_custom_content=True)

    def load_label_record(self, record: Dict[str, Any]) -> None:
        """从标签数据库记录或 JSON 文件记录恢复画布。"""
        from src.label_database import label_record_assets_dir

        data = record.get("scene") or {}
        if not data:
            raise ValueError("标签记录缺少 scene 数据")
        resolved = str(record.get("_resolved_assets_dir") or "").strip()
        if resolved:
            assets_dir = Path(resolved)
        else:
            assets_dir = label_record_assets_dir(record)
        fd = self._form_data_for_layout()
        manual = data.get("manual_fields") or {}
        if manual:
            fd = {**fd, **manual}
            self._form_data.update(manual)
        product = str(record.get("产品名称") or "").strip()
        if product:
            fd["productName"] = product
            self._form_data["productName"] = product
        from .template_serializer import load_scene_from_dict

        load_scene_from_dict(
            self._scene,
            data,
            template_dir=assets_dir if assets_dir.exists() else None,
            form_data=fd,
        )
        ensure_missing_text_roles(self._scene, fd)
        self._restore_toolbox_visibility(data.get("toolbox_visibility"))
        if hasattr(self, "_show_field_names_check") and self._show_field_names_check is not None:
            self._show_field_names_check.setChecked(getattr(self._scene, "show_field_names", True))
        self._sync_size_combo_to_scene(self._scene.label_width_mm, self._scene.label_height_mm)
        self._item_display.set_form_data(self._form_data_for_layout())
        self._scene.update()
        if hasattr(self, "_view") and self._view:
            self._view.viewport().update()
        self._mark_dirty()

    def _on_open_label_database(self):
        try:
            from gui_pyside6.dialogs.label_db_dialog import LabelDbDialog

            dlg = LabelDbDialog(self, main_window=self._msds_main_window, label_editor=self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开标签数据库失败：{e}")

    def _on_save_to_label_database(self):
        try:
            from src.label_database import LabelDatabase, build_label_record_from_scene
        except ImportError:
            QMessageBox.critical(self, "错误", "标签数据库模块不可用。")
            return

        from .items import GHSBorderItem

        items = [i for i in self._scene.items() if not isinstance(i, GHSBorderItem)]
        if not items:
            QMessageBox.warning(self, "提示", "画布为空，无法保存。")
            return

        fd = dict(self._form_data_for_layout())
        if self._msds_main_window and hasattr(self._msds_main_window, "get_label_designer_form_data"):
            try:
                fresh = self._msds_main_window.get_label_designer_form_data() or {}
                fd.update(fresh)
            except Exception:
                pass

        company = ""
        for item in (fd.get("sections") or {}).get("section1") or []:
            label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
            if label in ("公司", "公司名称") and item.get("value"):
                company = (item.get("value") or "").strip()
                break
        product = (fd.get("productName") or "").strip()
        if not product:
            QMessageBox.warning(self, "提示", "请先填写产品名称后再保存。")
            return

        product_id = ""
        try:
            from src.product_linkage import ensure_product_id_on_save

            ok, product_id, err = ensure_product_id_on_save(company, product)
            if not ok:
                QMessageBox.warning(self, "提示", err)
                return
        except ImportError:
            pass

        if product_id:
            fd["产品ID"] = product_id
            try:
                from src.product_archive import ProductArchive

                info = ProductArchive().get_by_id(product_id, company=company)
                if info:
                    fd["产品类别"] = info.get("产品类别") or ""
                    fd["MYH产品编号"] = info.get("MYH产品编号") or ""
                    fd["产品编号前缀"] = info.get("产品编号前缀") or ""
                    fd["产品型号"] = info.get("产品型号") or ""
                    fd["版本后缀"] = info.get("版本后缀") or ""
                    fd["产品英文名称"] = info.get("产品英文名称") or ""
            except ImportError:
                pass

        label_name, ok = QInputDialog.getText(
            self,
            "保存到标签数据库",
            "标签备注名称（可选）：",
            text=f"{product} 标签",
        )
        if not ok:
            return

        try:
            db = LabelDatabase()
            rec = build_label_record_from_scene(
                self._scene,
                fd,
                label_name=label_name.strip(),
                db_folder=db.db_folder,
            )
            if product_id:
                rec["产品ID"] = product_id
            rid = db.add_record(rec)
            QMessageBox.information(self, "成功", f"标签已保存到数据库。\n记录 ID：{rid}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")


    def _on_export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出 PDF", "", "PDF (*.pdf);;All (*.*)")
        if not path:
            return
        # 导出当前画布所见内容，不触发 MSDS 同步覆盖用户编辑
        scene_form_data = getattr(self._scene, "_form_data", None) or self._form_data_for_layout()
        try:
            from .scene_reportlab_exporter import export_scene_to_pdf

            ok = export_scene_to_pdf(
                self._scene,
                scene_form_data,
                path,
            )
            if ok:
                QMessageBox.information(self, "成功", f"已保存：{path}")
                return
            # 矢量导出失败时，回退为画布位图渲染 PDF（所见即所得）
            if self._exporter.export_pdf(self._scene, path):
                QMessageBox.information(self, "成功", f"已保存：{path}")
                return
            QMessageBox.critical(
                self,
                "错误",
                "PDF 导出失败：矢量导出未能正确渲染文字（字段/文本可能为空）。",
            )
            return
        except Exception as e:
            if self._exporter.export_pdf(self._scene, path):
                QMessageBox.information(self, "成功", f"已保存：{path}")
                return
            QMessageBox.critical(
                self,
                "错误",
                f"PDF 导出失败：矢量导出器异常。\n{e}\n\n如需定位原因，请开启 `GHS_SCENE_EXPORT_DEBUG=1` 后重试并把 `*.debug.txt` 发我。",
            )
            return

    def _on_export_word(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出 Word", "", "Word (*.docx);;All (*.*)")
        if not path:
            return
        # 导出当前画布所见内容，不触发 MSDS 同步覆盖用户编辑（与 PDF 导出保持一致）
        if self._exporter.export_word(self._scene, path):
            QMessageBox.information(self, "成功", f"已保存：{path}")
        else:
            QMessageBox.critical(self, "错误", "Word 导出失败")

    def _on_export_image(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出图片", "", "PNG (*.png);;All (*.*)")
        if not path:
            return
        # 导出当前画布所见内容，不触发 MSDS 同步覆盖用户编辑（与 PDF 导出保持一致）
        if self._exporter.export_image(self._scene, path):
            QMessageBox.information(self, "成功", f"已保存：{path}")
        else:
            QMessageBox.critical(self, "错误", "图片导出失败")

    def _on_save_template(self):
        from .template_manager import save_template
        from .items import GHSBorderItem
        items = [i for i in self._scene.items() if not isinstance(i, GHSBorderItem)]
        if not items:
            QMessageBox.warning(self, "提示", "画布至少需要保留一个元素（除边框外）才能保存为模板。")
            return
        name, ok = QInputDialog.getText(self, "保存为模板", "模板名称:")

        if not ok or not (name or "").strip():
            return
        try:
            save_template(name.strip(), self._scene)
            if hasattr(self, "_template_panel") and self._template_panel:
                self._template_panel.refresh()
            QMessageBox.information(self, "成功", "模板已保存")
        except ValueError as e:
            QMessageBox.warning(self, "提示", str(e))
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _on_batch_ghs_labels(self):
        """打开 NodeGraphQt 批量生成配置窗口"""
        from .batch import BatchGraphWindow
        BatchGraphWindow.show(self)

    def _create_template_settings_panel(self) -> QWidget:
        from .template_settings_panel import TemplateSettingsPanel
        return TemplateSettingsPanel(self, on_load=self._on_load_template)

    def _on_prop_tab_changed(self, index: int) -> None:
        """切换到模板设置 Tab 时刷新面板"""
        if hasattr(self, "_template_panel") and self._template_panel and index == 2:
            self._template_panel.refresh()

    def _get_default_template_id(self):
        from .template_manager import get_default_template_id
        return get_default_template_id()

    def _apply_template(self, template_id: str) -> None:
        """应用模板到画布（静默，无确认）"""
        from .template_manager import load_template
        from .template_serializer import load_scene_from_dict
        result = load_template(template_id)
        data = result.get("data") or {}
        template_dir = result.get("template_dir")
        fd = self._form_data_for_layout()
        manual = data.get("manual_fields") or {}
        if manual:
            fd = {**fd, **manual}
            self._form_data.update(manual)
        load_scene_from_dict(
            self._scene,
            data,
            template_dir=template_dir,
            form_data=fd,
        )
        ensure_missing_text_roles(self._scene, fd)
        self._restore_toolbox_visibility(data.get("toolbox_visibility"))
        if hasattr(self, "_show_field_names_check") and self._show_field_names_check is not None:
            self._show_field_names_check.setChecked(getattr(self._scene, "show_field_names", True))
        w_mm = self._scene.label_width_mm
        h_mm = self._scene.label_height_mm
        self._sync_size_combo_to_scene(w_mm, h_mm)
        self._item_display.set_form_data(self._form_data_for_layout())

    def _restore_toolbox_visibility(self, visibility: Optional[Dict[str, bool]]) -> None:
        """根据模板恢复工具箱勾选与图元可见性。"""
        if not visibility or not hasattr(self, "_toolbox"):
            return
        toolbox = self._toolbox
        for row in range(toolbox.count()):
            item = toolbox.item(row)
            if item is None:
                continue
            data = item.data(Qt.ItemDataRole.UserRole) or {}
            typ = data.get("type") or ""
            role = data.get("role") or ""
            key = role if typ == "text" and role else typ
            if key == "logo":
                key = "logo"
            elif typ == "pictogram":
                key = "pictogram"
            elif typ == "qr":
                key = "qr"
            if key not in visibility:
                continue
            checked = bool(visibility[key])
            toolbox.blockSignals(True)
            item.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            toolbox.blockSignals(False)
            for scene_item in self._scene.items():
                if typ == "logo" and isinstance(scene_item, GHSLogoItem):
                    scene_item.setVisible(checked)
                elif typ == "pictogram" and isinstance(scene_item, GHSPictogramItem):
                    scene_item.setVisible(checked)
                elif typ == "qr" and isinstance(scene_item, GHSQRCodeItem):
                    scene_item.setVisible(checked)
                elif typ == "text" and isinstance(scene_item, GHSTextItem) and scene_item.role == role:
                    scene_item.setVisible(checked)

    def _on_load_template(self, template_id: str):
        from .items import GHSBorderItem
        items = [i for i in self._scene.items() if not isinstance(i, GHSBorderItem)]
        if items:
            if QMessageBox.question(
                self, "确认",
                "当前画布有内容，加载模板将覆盖。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
        try:
            self._apply_template(template_id)
            self._scene.update()
            QMessageBox.information(self, "成功", "模板已加载")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载失败：{e}")

    def _on_add_free_text(self):
        from .items import GHSTextItem
        mm = self._scene.mm_to_px
        w_mm, h_mm = self._scene.label_width_mm, self._scene.label_height_mm
        cx = (w_mm / 2 - 10) * mm
        cy = (h_mm / 2 - 5) * mm
        item = GHSTextItem(role="free_text")
        default_f = QFont(self._default_font_family)
        default_f.setPointSize(self._default_font_size)
        item.setPlainText("请输入")
        apply_text_item_font(item, default_f)
        item.setPos(cx, cy)
        self._scene.addItem(item)
        item.setSelected(True)

    def _on_add_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择图片", "", "图片 (*.png *.jpg *.jpeg *.bmp *.gif);;All (*.*)")
        if not path:
            return
        try:
            from .items import GHSImageItem
            mm = self._scene.mm_to_px
            w_mm, h_mm = self._scene.label_width_mm, self._scene.label_height_mm
            cx = (w_mm / 2 - 15) * mm
            cy = (h_mm / 2 - 15) * mm
            item = GHSImageItem(path)
            item.setPos(cx, cy)
            self._scene.addItem(item)
            item.setSelected(True)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"添加图片失败：{e}")

    def _on_add_divider(self):
        try:
            from .element_settings_dialog import DividerSettingsDialog
            from .items import GHSDividerItem
            dlg = DividerSettingsDialog(thickness_mm=0.5, length_mm=30, is_horizontal=True, parent=self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            t, l, h = dlg.get_values()
            mm = self._scene.mm_to_px
            w_mm, h_mm = self._scene.label_width_mm, self._scene.label_height_mm
            cx = (w_mm / 2 - l / 2) * mm
            cy = (h_mm / 2 - t / 2) * mm
            item = GHSDividerItem(thickness_mm=t, length_mm=l, is_horizontal=h)
            item.setPos(cx, cy)
            self._scene.addItem(item)
            item.setSelected(True)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"添加分割线失败：{e}")

    def _on_default_font_changed(self):
        from .element_settings_dialog import parse_font_point_size

        self._default_font_family = self._default_font_combo.currentText() or "微软雅黑"
        self._default_font_size = int(round(parse_font_point_size(
            self._default_size_combo.currentText(), 10.0
        )))

    def _on_guides_toggled(self, checked: bool):
        self._scene.show_guides = bool(checked)
        self._scene.update()

    def _on_show_field_names_toggled(self, checked: bool):
        self._scene.show_field_names = bool(checked)
        form_data = self._form_data_for_layout()
        for item in self._scene.items():
            if not isinstance(item, GHSTextItem):
                continue
            role = getattr(item, "role", None)
            if not role:
                continue
            if role == "free_text":
                value = getattr(item, "_custom_content", None)
                if value is None:
                    value = item.toPlainText()
            else:
                custom = getattr(item, "_custom_content", None)
                value = custom if custom is not None else get_display_value_for_role(form_data, role)
            refresh_labeled_item_html(item, value, self._scene)
            reapply_user_font_if_set(item)
        self._scene.update()

    def _on_selection_changed(self):
        if not self._scene_is_usable():
            return
        try:
            sel = [i for i in self._scene.selectedItems() if isinstance(i, GHSTextItem)]
        except RuntimeError:
            return
        self._batch_grp.setVisible(len(sel) >= 2)

    def _on_batch_apply(self):
        if not self._scene_is_usable():
            return
        sel = [i for i in self._scene.selectedItems() if isinstance(i, GHSTextItem)]
        if not sel:
            return
        from .element_settings_dialog import parse_font_point_size

        fam = self._batch_font_combo.currentText() or "微软雅黑"
        f = QFont(fam)
        f.setPointSizeF(parse_font_point_size(self._batch_size_combo.currentText(), 10.0))
        for item in sel:
            item._user_font = f
            apply_text_item_font(item, f)
