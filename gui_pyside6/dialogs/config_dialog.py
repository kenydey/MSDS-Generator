# -*- coding: utf-8 -*-
"""配置管理弹窗：公司配置、颜色管理、Logo 管理、文件模板占位、公司配置数据库入口"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, TYPE_CHECKING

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
)
from PySide6.QtCore import Qt

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow


class ConfigManagementDialog(QDialog):
    """配置管理：公司配置区域（下拉+加载/保存/重置）、颜色管理、Logo 管理、文件模板占位、公司配置数据库"""

    def __init__(self, main_window: "MSDSMainWindow", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._main = main_window
        try:
            from src.company_config_database import CompanyConfigDatabase
            self._db = CompanyConfigDatabase()
        except ImportError:
            self._db = None
        self.setWindowTitle("配置管理")
        self.setMinimumSize(520, 420)
        self.resize(620, 520)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        if self._db is None:
            layout.addWidget(QLabel("公司配置数据库模块不可用。"))
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(self.accept)
            layout.addWidget(close_btn)
            return

        # 公司配置
        company_group = QGroupBox("公司配置")
        company_layout = QVBoxLayout(company_group)
        row0 = QHBoxLayout()
        row0.addWidget(QLabel("公司名称："))
        self._company_combo = QComboBox()
        self._company_combo.setEditable(True)
        company_names = [
            (r.get("公司名称") or "").strip()
            for r in self._db.load_all()
            if (r.get("公司名称") or "").strip()
        ]
        self._company_combo.addItems(company_names)
        row0.addWidget(self._company_combo, 1)
        company_layout.addLayout(row0)

        self._field_edits = {}
        for label in ["公司名称", "地址", "电话", "Email", "紧急联络信息"]:
            r = QHBoxLayout()
            r.addWidget(QLabel(label + "："))
            le = QLineEdit()
            le.setPlaceholderText("请输入")
            r.addWidget(le, 1)
            company_layout.addLayout(r)
            self._field_edits[label] = le

        # 默认模板下拉（公司配置保存时写入 rec["文件模板"]）
        template_row = QHBoxLayout()
        template_row.addWidget(QLabel("默认模板："))
        self._template_combo = QComboBox()
        self._template_combo.setMinimumWidth(200)
        self._refresh_template_combo()
        template_row.addWidget(self._template_combo, 1)
        company_layout.addLayout(template_row)

        btn_row = QHBoxLayout()
        load_btn = QPushButton("加载")
        load_btn.setStyleSheet("background: #2563eb; color: white; border: none; padding: 8px 16px;")
        load_btn.setCursor(Qt.PointingHandCursor)
        load_btn.clicked.connect(self._on_load_company)
        btn_row.addWidget(load_btn)
        save_btn = QPushButton("保存")
        save_btn.setStyleSheet("background: #10b981; color: white; border: none; padding: 8px 16px;")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save_company)
        btn_row.addWidget(save_btn)
        reset_btn = QPushButton("重置")
        reset_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 8px 16px;")
        reset_btn.setCursor(Qt.PointingHandCursor)
        reset_btn.clicked.connect(self._on_reset_company)
        btn_row.addWidget(reset_btn)
        company_layout.addLayout(btn_row)
        layout.addWidget(company_group)

        # 工具按钮
        tools_group = QGroupBox("工具")
        tools_layout = QHBoxLayout(tools_group)
        color_btn = QPushButton("颜色管理")
        color_btn.setStyleSheet("background: #ec4899; color: white; border: none; padding: 8px 14px;")
        color_btn.setCursor(Qt.PointingHandCursor)
        color_btn.clicked.connect(self._on_color_management)
        tools_layout.addWidget(color_btn)
        logo_btn = QPushButton("Logo管理")
        logo_btn.setStyleSheet("background: #06b6d4; color: white; border: none; padding: 8px 14px;")
        logo_btn.setCursor(Qt.PointingHandCursor)
        logo_btn.clicked.connect(self._on_logo_management)
        tools_layout.addWidget(logo_btn)
        template_btn = QPushButton("文件模板管理")
        template_btn.setStyleSheet("background: #f59e0b; color: white; border: none; padding: 8px 14px;")
        template_btn.setCursor(Qt.PointingHandCursor)
        template_btn.clicked.connect(self._on_template_management)
        tools_layout.addWidget(template_btn)
        db_btn = QPushButton("公司配置数据库")
        db_btn.setStyleSheet("background: #7c3aed; color: white; border: none; padding: 8px 14px;")
        db_btn.setCursor(Qt.PointingHandCursor)
        db_btn.clicked.connect(self._on_company_config_database)
        tools_layout.addWidget(db_btn)
        category_btn = QPushButton("产品类别设置")
        category_btn.setStyleSheet("background: #0891b2; color: white; border: none; padding: 8px 14px;")
        category_btn.setCursor(Qt.PointingHandCursor)
        category_btn.clicked.connect(self._on_product_categories)
        tools_layout.addWidget(category_btn)
        tools_layout.addStretch()
        layout.addWidget(tools_group)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 28px;")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _refresh_template_combo(self):
        """用 template_manager.list_templates() 刷新默认模板下拉（显示 name，值为 id）。"""
        self._template_combo.clear()
        self._template_combo.addItem("（无）", "")
        try:
            from src.template_manager import list_templates
            for t in list_templates():
                tid = t.get("id") or ""
                name = t.get("name") or tid or "未命名"
                self._template_combo.addItem(name, tid)
        except ImportError:
            pass

    def _on_load_company(self):
        name = (self._company_combo.currentText() or "").strip()
        if not name:
            QMessageBox.warning(self, "提示", "请选择或输入公司名称。")
            return
        rec = self._db.get_by_company_name(name)
        if rec:
            for k, le in self._field_edits.items():
                le.setText(rec.get(k, "") or "")
            # 回显默认模板：从 rec["文件模板"] 设置下拉
            template_id = (rec.get("文件模板") or "").strip()
            idx = self._template_combo.findData(template_id)
            if idx >= 0:
                self._template_combo.setCurrentIndex(idx)
            else:
                self._template_combo.setCurrentIndex(0)
            if rec.get("颜色配置") and hasattr(self._main, "_apply_theme_color"):
                self._main._apply_theme_color(rec["颜色配置"])
            # 应用到主窗口第一部分，并设置 Logo（供 MSDS 界面与 GHS 标签设计器共用）
            self._apply_company_to_main(rec)
            QMessageBox.information(self, "完成", "已加载该公司配置。")
        else:
            self._template_combo.setCurrentIndex(0)
            QMessageBox.information(self, "提示", "未找到该公司，可手动填写后保存。")

    def _apply_company_to_main(self, rec: dict) -> None:
        """将公司配置应用到主窗口第一部分及 form_data（含 Logo），供 MSDS 与 GHS 标签设计器共用。"""
        if not rec or not getattr(self._main, "_sections", None) or len(self._main._sections) < 1:
            return
        sec1 = self._main._sections[0]
        if hasattr(self._main, "_fill_field_by_label"):
            self._main._fill_field_by_label(sec1, "公司", rec.get("公司名称", "") or "")
            self._main._fill_field_by_label(sec1, "地址", rec.get("地址", "") or "")
            self._main._fill_field_by_label(sec1, "电话", rec.get("电话", "") or "")
            self._main._fill_field_by_label(sec1, "Email", rec.get("Email", "") or "")
            self._main._fill_field_by_label(sec1, "紧急联络信息", rec.get("紧急联络信息", "") or "")
        if rec.get("公司Logo") and hasattr(self._main, "_form_data"):
            lp = (rec.get("公司Logo") or "").strip()
            if lp and Path(lp).exists():
                self._main._form_data["logo_path"] = lp
                if hasattr(self._main, "_refresh_section1_logo"):
                    self._main._refresh_section1_logo()

    def _on_save_company(self):
        name = (self._company_combo.currentText() or self._field_edits["公司名称"].text() or "").strip()
        if not name:
            QMessageBox.warning(self, "提示", "请填写公司名称。")
            return
        existing = self._db.get_by_company_name(name) or {}
        field_data = {k: (le.text() or "").strip() for k, le in self._field_edits.items()}
        rec = {**existing, **field_data}
        rec["公司名称"] = name
        rec["文件模板"] = self._template_combo.currentData() or ""
        rec["颜色配置"] = getattr(self._main, "_theme_color", "") or ""
        self._db.upsert_by_company_name(name, rec)
        if self._company_combo.findText(name) < 0:
            self._company_combo.addItem(name)
        QMessageBox.information(self, "完成", "已保存到公司配置数据库。")

    def _on_reset_company(self):
        for le in self._field_edits.values():
            le.clear()
        QMessageBox.information(self, "完成", "已清空当前表单，可重新填写。")

    def _on_color_management(self):
        if hasattr(self._main, "_show_color_picker_and_apply"):
            self._main._show_color_picker_and_apply()

    def _on_logo_management(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择公司 Logo",
            "",
            "图片 (*.png *.jpg *.jpeg *.gif *.bmp);;All (*.*)",
        )
        if not path:
            return
        name = (self._company_combo.currentText() or self._field_edits["公司名称"].text() or "").strip()
        if not name:
            QMessageBox.warning(self, "提示", "请先选择或填写公司名称再保存 Logo。")
            return
        rec = self._db.get_by_company_name(name) or {}
        rec["公司Logo"] = path
        rec["公司名称"] = name
        for k, le in self._field_edits.items():
            rec[k] = (le.text() or "").strip()
        rec["文件模板"] = self._template_combo.currentData() or ""
        rec["颜色配置"] = getattr(self._main, "_theme_color", "") or ""
        self._db.upsert_by_company_name(name, rec)
        QMessageBox.information(self, "完成", "Logo 路径已保存到该公司配置。")

    def _on_template_management(self):
        from .file_template_dialog import FileTemplateDialog
        dlg = FileTemplateDialog(self)
        dlg.exec()
        self._refresh_template_combo()

    def _on_company_config_database(self):
        self.accept()
        if hasattr(self._main, "_show_company_config_database"):
            self._main._show_company_config_database()

    def _on_product_categories(self):
        company = (self._company_combo.currentText() or "").strip()
        if not company:
            QMessageBox.warning(self, "提示", "请先选择或输入公司名称。")
            return
        try:
            from .product_category_config_dialog import show_product_category_config
            show_product_category_config(company, self)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开产品类别设置失败：{e}")
