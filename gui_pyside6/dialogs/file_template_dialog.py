# -*- coding: utf-8 -*-
"""文件模板管理弹窗：模板列表、编辑（页面/页脚/Logo/字体/页眉配置）、保存/另存为/删除、实时预览"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QGroupBox,
    QMessageBox,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QFormLayout,
    QSplitter,
    QScrollArea,
    QFrame,
)
from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtGui import QPixmap, QPainter, QColor, QPen

try:
    from src.template_manager import (
        list_templates,
        load_template,
        save_template,
        delete_template,
        _default_template_data,
        list_fonts_from_project,
        resolve_font_path,
        FONT_NAME_TO_FILE,
    )
    from src.paper_sizes import list_paper_options, get_paper_by_id, get_paper_by_size
except ImportError:
    list_templates = load_template = save_template = delete_template = None
    _default_template_data = None
    list_fonts_from_project = lambda: []
    resolve_font_path = lambda v, b=None: None
    FONT_NAME_TO_FILE = {}
    list_paper_options = lambda: [("A4", "A4 21厘米 x 29.7厘米")]
    get_paper_by_id = lambda x: (8.27, 11.69) if x else None
    get_paper_by_size = lambda w, h: "A4"


class TemplatePreviewWidget(QFrame):
    """模板预览：模拟页面、边距、页眉 Logo 与产品名称/版本号位置"""

    def __init__(self, parent: Optional[QWidget] = None, get_data=None):
        super().__init__(parent)
        self.get_data = get_data or (lambda: {})
        self.setMinimumSize(180, 240)
        self.setStyleSheet("background: #f8f9fa; border: 1px solid #dee2e6; border-radius: 4px;")

    def paintEvent(self, event):
        super().paintEvent(event)
        data = self.get_data()
        if not data:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(8, 8, -8, -8)
        if r.width() <= 0 or r.height() <= 0:
            return
        # 纸张比例 A4
        page_w = 8.27
        page_h = 11.69
        try:
            w = (data.get("page_width") or "").strip() or "8.27"
            h = (data.get("page_height") or "").strip() or "11.69"
            page_w = float(w)
            page_h = float(h)
        except (TypeError, ValueError):
            pass
        scale = min(r.width() / page_w, r.height() / page_h) * 0.85
        pw = int(page_w * scale)
        ph = int(page_h * scale)
        px = r.x() + (r.width() - pw) // 2
        py = r.y() + (r.height() - ph) // 2
        painter.setPen(QPen(QColor(0x33, 0x33, 0x33), 1))
        painter.setBrush(QColor(0xff, 0xff, 0xff))
        painter.drawRect(px, py, pw, ph)
        # 边距示意
        mt = float((data.get("page_margin_top") or "1.0").strip() or "1.0") * scale
        mb = float((data.get("page_margin_bottom") or "1.0").strip() or "1.0") * scale
        ml = float((data.get("page_margin_left") or "1.0").strip() or "1.0") * scale
        mr = float((data.get("page_margin_right") or "1.0").strip() or "1.0") * scale
        inner = QRect(px + int(ml), py + int(mt), pw - int(ml) - int(mr), ph - int(mt) - int(mb))
        painter.setPen(QPen(QColor(0xcc, 0xcc, 0xcc), 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(inner)
        # 页眉区域
        header_h = min(40, inner.height() // 6)
        logo_pos = (data.get("logo_position") or "居右").strip()
        pv_pos = (data.get("product_version_position") or "居左").strip()
        logo_x = {"居左": inner.left(), "居中": inner.center().x() - 12, "居右": inner.right() - 24}.get(logo_pos, inner.right() - 24)
        pv_x = {"居左": inner.left(), "居中": inner.center().x() - 30, "居右": inner.right() - 60}.get(pv_pos, inner.left())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0x4a, 0x90, 0xd9))
        painter.drawRect(logo_x, py + 4, 24, 18)
        painter.setBrush(QColor(0x6c, 0x75, 0x7d))
        painter.drawRoundedRect(pv_x, py + 6, 50, 14, 2, 2)
        painter.end()


class FileTemplateDialog(QDialog):
    """文件模板管理：左侧模板列表，中间属性设置（缩小），右侧预览；纸张下拉、Logo 图形、fonts 字体、页眉配置"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("文件模板管理")
        self.setMinimumSize(1000, 720)
        self.resize(1150, 820)
        self._current_id: Optional[str] = None
        self._logo_path = ""
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        splitter = QSplitter(Qt.Horizontal)

        # 左侧：模板列表
        left = QWidget()
        left.setMaximumWidth(200)
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("模板列表"))
        self._list = QListWidget()
        self._list.currentItemChanged.connect(self._on_list_selection_changed)
        left_layout.addWidget(self._list)
        btn_row = QHBoxLayout()
        new_btn = QPushButton("新建")
        new_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 6px 12px;")
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.clicked.connect(self._on_new)
        btn_row.addWidget(new_btn)
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 6px 12px;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(self._on_delete)
        btn_row.addWidget(del_btn)
        left_layout.addLayout(btn_row)
        splitter.addWidget(left)

        # 中间：编辑表单（不用 QScrollArea，确保全部设置无需滚动可见）
        center = QFrame()
        center.setMaximumWidth(380)
        center.setMinimumHeight(580)
        center_w = QWidget()
        center_w.setMinimumWidth(360)
        form_layout_main = QVBoxLayout(center_w)

        form_group = QGroupBox("模板属性")
        form_group.setStyleSheet("font-size: 8pt;")
        form_group.setMinimumHeight(550)
        form_layout = QFormLayout(form_group)
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("模板名称")
        form_layout.addRow("名称：", self._name_edit)

        form_layout.addRow(QLabel("页边距（英寸）"))
        margin_row = QHBoxLayout()
        self._margin_top = QLineEdit()
        self._margin_top.setPlaceholderText("上")
        self._margin_bottom = QLineEdit()
        self._margin_bottom.setPlaceholderText("下")
        self._margin_left = QLineEdit()
        self._margin_left.setPlaceholderText("左")
        self._margin_right = QLineEdit()
        self._margin_right.setPlaceholderText("右")
        for w in [self._margin_top, self._margin_bottom, self._margin_left, self._margin_right]:
            w.setMaximumWidth(55)
        margin_row.addWidget(self._margin_top)
        margin_row.addWidget(self._margin_bottom)
        margin_row.addWidget(self._margin_left)
        margin_row.addWidget(self._margin_right)
        margin_row.addStretch()
        form_layout.addRow("", margin_row)

        self._paper_combo = QComboBox()
        for pid, label in list_paper_options():
            self._paper_combo.addItem(label, pid)
        self._paper_combo.currentIndexChanged.connect(self._on_paper_changed)
        self._paper_combo.currentIndexChanged.connect(self._refresh_preview)
        form_layout.addRow("纸张：", self._paper_combo)

        self._footer_edit = QLineEdit()
        self._footer_edit.setPlaceholderText("页脚自定义文字（可选）")
        form_layout.addRow("页脚：", self._footer_edit)

        # Logo：显示图形
        logo_row = QHBoxLayout()
        self._logo_label = QLabel()
        self._logo_label.setFixedSize(64, 48)
        self._logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._logo_label.setStyleSheet("background: #e9ecef; border: 1px dashed #adb5bd; border-radius: 4px;")
        self._logo_label.setText("(无)")
        logo_row.addWidget(self._logo_label)
        browse_btn = QPushButton("浏览...")
        browse_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 4px 10px;")
        browse_btn.setCursor(Qt.PointingHandCursor)
        browse_btn.clicked.connect(self._on_browse_logo)
        logo_row.addWidget(browse_btn)
        form_layout.addRow("Logo：", logo_row)

        # 页眉配置
        self._logo_position_combo = QComboBox()
        self._logo_position_combo.addItems(["居左", "居中", "居右"])
        self._logo_position_combo.currentIndexChanged.connect(self._on_header_position_changed)
        self._logo_position_combo.currentIndexChanged.connect(self._refresh_preview)
        form_layout.addRow("Logo 位置：", self._logo_position_combo)

        self._product_version_position_combo = QComboBox()
        self._product_version_position_combo.addItems(["居左", "居中", "居右"])
        self._product_version_position_combo.currentIndexChanged.connect(self._on_header_position_changed)
        self._product_version_position_combo.currentIndexChanged.connect(self._refresh_preview)
        form_layout.addRow("产品名称/版本号：", self._product_version_position_combo)

        font_list = list_fonts_from_project() if list_fonts_from_project else []
        self._font_cn = QComboBox()
        self._font_cn.addItem("(默认)", "")
        for f in font_list:
            self._font_cn.addItem(f, f)
        self._font_cn.currentIndexChanged.connect(self._refresh_preview)
        form_layout.addRow("中文字体：", self._font_cn)
        self._font_en = QComboBox()
        self._font_en.addItem("(默认)", "")
        for f in font_list:
            self._font_en.addItem(f, f)
        self._font_en.currentIndexChanged.connect(self._refresh_preview)
        form_layout.addRow("英文字体：", self._font_en)

        form_layout_main.addWidget(form_group)

        save_row = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 16px;")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        save_row.addWidget(save_btn)
        save_as_btn = QPushButton("另存为")
        save_as_btn.setStyleSheet("background: #f59e0b; color: white; border: none; padding: 8px 16px;")
        save_as_btn.setCursor(Qt.PointingHandCursor)
        save_as_btn.clicked.connect(self._on_save_as)
        save_row.addWidget(save_as_btn)
        save_row.addStretch()
        form_layout_main.addLayout(save_row)

        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.addWidget(center_w)
        splitter.addWidget(center)

        # 右侧：预览
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("模板预览"))
        self._preview = TemplatePreviewWidget(self, get_data=self._form_to_data)
        right_layout.addWidget(self._preview, 1)

        for w in [self._name_edit, self._margin_top, self._margin_bottom, self._margin_left, self._margin_right, self._footer_edit]:
            if hasattr(w, "textChanged"):
                w.textChanged.connect(self._refresh_preview)

        splitter.addWidget(right)
        splitter.setSizes([220, 380, 420])
        layout.addWidget(splitter)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 28px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _check_header_position_conflict(self) -> bool:
        logo_pos = self._logo_position_combo.currentText()
        pv_pos = self._product_version_position_combo.currentText()
        if logo_pos == pv_pos:
            QMessageBox.warning(self, "提示", "Logo 位置与产品名称、版本号位置不能相同，请修改。")
            return True
        return False

    def _on_header_position_changed(self):
        if self._check_header_position_conflict():
            pass  # 已弹窗，用户需手动修改

    def _on_paper_changed(self):
        pass  # 纸张变更时仅更新预览，由 _form_to_data 读取选中纸张尺寸

    def _refresh_preview(self):
        if hasattr(self, "_preview") and self._preview:
            self._preview.update()

    def _refresh_list(self):
        self._list.clear()
        if list_templates is None:
            self._list.addItem(QListWidgetItem("(模板模块不可用)"))
            return
        for t in list_templates():
            item = QListWidgetItem(t.get("name") or t.get("id") or "")
            item.setData(Qt.UserRole, t.get("id", ""))
            self._list.addItem(item)

    def _form_to_data(self) -> Dict[str, Any]:
        pid = self._paper_combo.currentData() if hasattr(self, "_paper_combo") and self._paper_combo else None
        w, h = "8.27", "11.69"
        if pid:
            size = get_paper_by_id(pid) if get_paper_by_id else None
            if size:
                w, h = str(round(size[0], 2)), str(round(size[1], 2))
        return {
            "name": (self._name_edit.text() or "").strip() or "未命名模板",
            "page_margin_top": (self._margin_top.text() or "").strip() or "1.0",
            "page_margin_bottom": (self._margin_bottom.text() or "").strip() or "1.0",
            "page_margin_left": (self._margin_left.text() or "").strip() or "1.0",
            "page_margin_right": (self._margin_right.text() or "").strip() or "1.0",
            "page_width": w,
            "page_height": h,
            "footer_text": (self._footer_edit.text() or "").strip(),
            "logo_path": self._logo_path,
            "logo_position": self._logo_position_combo.currentText() or "居右",
            "product_version_position": self._product_version_position_combo.currentText() or "居左",
            "font_cn": self._font_cn.currentData() or "",
            "font_en": self._font_en.currentData() or "",
        }

    def _data_to_form(self, data: Dict[str, Any]) -> None:
        self._name_edit.setText(data.get("name") or "")
        self._margin_top.setText(data.get("page_margin_top") or "1.0")
        self._margin_bottom.setText(data.get("page_margin_bottom") or "1.0")
        self._margin_left.setText(data.get("page_margin_left") or "1.0")
        self._margin_right.setText(data.get("page_margin_right") or "1.0")
        w = (data.get("page_width") or "").strip() or "8.27"
        h = (data.get("page_height") or "").strip() or "11.69"
        try:
            pid = get_paper_by_size(float(w), float(h))
            if pid:
                idx = self._paper_combo.findData(pid)
                if idx >= 0:
                    self._paper_combo.setCurrentIndex(idx)
        except (TypeError, ValueError):
            pass
        self._footer_edit.setText(data.get("footer_text") or "")
        self._logo_path = (data.get("logo_path") or "").strip()
        self._update_logo_display()
        lp = (data.get("logo_position") or "居右").strip()
        idx = self._logo_position_combo.findText(lp)
        if idx >= 0:
            self._logo_position_combo.setCurrentIndex(idx)
        pv = (data.get("product_version_position") or "居左").strip()
        idx = self._product_version_position_combo.findText(pv)
        if idx >= 0:
            self._product_version_position_combo.setCurrentIndex(idx)
        cn = (data.get("font_cn") or "").strip()
        if cn:
            cn_file = FONT_NAME_TO_FILE.get(cn, cn) if FONT_NAME_TO_FILE else cn
            idx = self._font_cn.findData(cn_file)
            if idx < 0:
                idx = self._font_cn.findData(cn)
            if idx >= 0:
                self._font_cn.setCurrentIndex(idx)
            else:
                self._font_cn.addItem(cn_file or cn, cn_file or cn)
                self._font_cn.setCurrentIndex(self._font_cn.count() - 1)
        en = (data.get("font_en") or "").strip()
        if en:
            en_file = FONT_NAME_TO_FILE.get(en, en) if FONT_NAME_TO_FILE else en
            idx = self._font_en.findData(en_file)
            if idx < 0:
                idx = self._font_en.findData(en)
            if idx >= 0:
                self._font_en.setCurrentIndex(idx)
            else:
                self._font_en.addItem(en_file or en, en_file or en)
                self._font_en.setCurrentIndex(self._font_en.count() - 1)

    def _update_logo_display(self):
        if not self._logo_path or not Path(self._logo_path).exists():
            self._logo_label.clear()
            self._logo_label.setText("(无)")
            return
        try:
            pix = QPixmap(self._logo_path)
            if not pix.isNull():
                scaled = pix.scaled(60, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                self._logo_label.setPixmap(scaled)
                self._logo_label.setText("")
            else:
                self._logo_label.setText("(无效)")
        except Exception:
            self._logo_label.setText("(无效)")

    def _on_list_selection_changed(self, current: Optional[QListWidgetItem], _previous):
        if current is None:
            self._current_id = None
            return
        tid = current.data(Qt.UserRole) or ""
        self._current_id = tid
        if not tid or load_template is None:
            self._data_to_form(_default_template_data() if _default_template_data else {})
            return
        data = load_template(tid)
        if data:
            self._data_to_form(data)
        else:
            self._data_to_form(_default_template_data(tid, current.text()) if _default_template_data else {})
        self._refresh_preview()

    def _on_new(self):
        self._current_id = None
        self._list.clearSelection()
        self._data_to_form(_default_template_data(name="新模板") if _default_template_data else {})
        self._refresh_preview()

    def _on_save(self):
        if save_template is None:
            QMessageBox.warning(self, "提示", "模板模块不可用。")
            return
        if self._check_header_position_conflict():
            return
        data = self._form_to_data()
        if self._current_id:
            save_template(self._current_id, data)
            QMessageBox.information(self, "完成", "已保存当前模板。")
        else:
            name = data.get("name") or "未命名模板"
            new_id = save_template("", data)
            self._current_id = new_id
            QMessageBox.information(self, "完成", "已另存为新模板。")
        self._refresh_list()
        for i in range(self._list.count()):
            if self._list.item(i).data(Qt.UserRole) == self._current_id:
                self._list.setCurrentRow(i)
                break

    def _on_save_as(self):
        if save_template is None:
            QMessageBox.warning(self, "提示", "模板模块不可用。")
            return
        if self._check_header_position_conflict():
            return
        data = self._form_to_data()
        new_id = save_template("", data)
        self._current_id = new_id
        QMessageBox.information(self, "完成", "已另存为新模板。")
        self._refresh_list()
        for i in range(self._list.count()):
            if self._list.item(i).data(Qt.UserRole) == new_id:
                self._list.setCurrentRow(i)
                break

    def _on_delete(self):
        if not self._current_id or delete_template is None:
            QMessageBox.warning(self, "提示", "请先选择要删除的模板，或模板模块不可用。")
            return
        if QMessageBox.question(
            self, "确认", "确定要删除当前选中的模板吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No
        ) != QMessageBox.StandardButton.Yes:
            return
        if delete_template(self._current_id):
            self._current_id = None
            self._refresh_list()
            self._on_new()
            QMessageBox.information(self, "完成", "已删除该模板。")
        else:
            QMessageBox.warning(self, "错误", "删除失败。")

    def _on_browse_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Logo 图片", "",
            "图片 (*.png *.jpg *.jpeg *.gif *.bmp);;All (*.*)",
        )
        if path:
            self._logo_path = path
            self._update_logo_display()
            self._refresh_preview()
