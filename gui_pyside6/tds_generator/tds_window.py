# -*- coding: utf-8 -*-
"""TDS 产品使用说明书生成器主窗口"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QLineEdit,
    QScrollArea,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QFileDialog,
    QDateEdit,
    QDialog,
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QPixmap

from .constants import TDS_SECTION_TITLES, empty_form_data
from .section_widget import TDSSectionWidget

if TYPE_CHECKING:
    from ..main_window import MSDSMainWindow

_instance: Optional["TDSGeneratorWindow"] = None


class TDSGeneratorWindow(QMainWindow):
    """TDS 生成器独立窗口"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(None)
        self._msds_main: Optional["MSDSMainWindow"] = None
        self._section_widgets: List[TDSSectionWidget] = []
        self._logo_path: Optional[str] = None
        self._logo_manual_override: bool = False
        self.setWindowTitle("TDS 产品使用说明书生成工具 - 专业版")
        self.setMinimumSize(1000, 700)
        self.resize(1200, 850)
        self._build_ui()
        self.load_form_data(empty_form_data())
        self.destroyed.connect(self._on_destroyed)

    @staticmethod
    def _resolve_msds_main(parent: Optional[QWidget]) -> Optional["MSDSMainWindow"]:
        from ..main_window import MSDSMainWindow
        w: Optional[QWidget] = parent
        while w is not None:
            if isinstance(w, MSDSMainWindow):
                return w
            w = w.parent()
        return None

    @staticmethod
    def _instance_is_alive(inst: Optional["TDSGeneratorWindow"]) -> bool:
        if inst is None:
            return False
        try:
            from shiboken6 import isValid
            return bool(isValid(inst))
        except ImportError:
            return True

    def _on_destroyed(self, *_args) -> None:
        global _instance
        if _instance is self:
            _instance = None

    @classmethod
    def show_window(
        cls,
        parent: Optional[QWidget] = None,
        initial_data: Optional[Dict[str, Any]] = None,
    ) -> "TDSGeneratorWindow":
        global _instance
        msds_main = cls._resolve_msds_main(parent)
        if not cls._instance_is_alive(_instance):
            _instance = None
        if _instance is None or not _instance.isVisible():
            _instance = cls()
            _instance._msds_main = msds_main
        elif msds_main:
            _instance._msds_main = msds_main
        if initial_data:
            _instance.load_form_data(initial_data)
        elif msds_main is not None:
            refresh = cls.build_initial_data_from_msds(msds_main)
            if refresh.get("companyName") or refresh.get("logo_path"):
                _instance.load_form_data(refresh)
        _instance.show()
        _instance.raise_()
        _instance.activateWindow()
        return _instance

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #7c3aed, stop:1 #6d28d9);")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)

        title = QLabel("TDS 产品使用说明书生成工具 - 专业版")
        title.setStyleSheet("color: white; font-size: 16pt; font-weight: bold;")
        header_layout.addWidget(title)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(10)
        meta_row.addWidget(self._meta_label("版本号"))
        self._version_edit = QLineEdit("1.0")
        self._version_edit.setFixedWidth(80)
        self._style_input(self._version_edit)
        meta_row.addWidget(self._version_edit)

        meta_row.addWidget(self._meta_label("修订日期"))
        self._date_edit = QDateEdit()
        self._date_edit.setCalendarPopup(True)
        self._date_edit.setDisplayFormat("yyyy-MM-dd")
        self._date_edit.setDate(QDate.currentDate())
        self._date_edit.setFixedWidth(130)
        self._style_input(self._date_edit)
        meta_row.addWidget(self._date_edit)

        meta_row.addWidget(self._meta_label("公司名称"))
        self._company_edit = QLineEdit()
        self._company_edit.setPlaceholderText("公司名称")
        self._company_edit.setMinimumWidth(160)
        self._style_input(self._company_edit)
        self._company_edit.editingFinished.connect(self._on_company_name_changed)
        meta_row.addWidget(self._company_edit)

        meta_row.addWidget(self._meta_label("产品名称"))
        self._product_edit = QLineEdit("产品名称")
        self._product_edit.setMinimumWidth(160)
        self._style_input(self._product_edit)
        meta_row.addWidget(self._product_edit)

        update_btn = QPushButton("更新标题")
        update_btn.setStyleSheet(
            "background: #64748b; color: white; border: none; padding: 6px 14px; border-radius: 4px;"
        )
        update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        update_btn.clicked.connect(self._sync_header_from_msds)
        meta_row.addWidget(update_btn)
        meta_row.addStretch()
        header_layout.addLayout(meta_row)
        root.addWidget(header)

        toolbar = QWidget()
        toolbar.setStyleSheet("background: #f1f5f9; border-bottom: 1px solid #e2e8f0;")
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(12, 8, 12, 8)
        tb.setSpacing(8)

        btn_specs = [
            ("从文件导入", self._import_from_file, "#6366f1"),
            ("保存为默认", self._save_as_default, "#10b981"),
            ("加载默认", self._load_default, "#2563eb"),
            ("保存至本地", self._save_to_database, "#059669"),
            ("导出Word", self._export_word, "#ea580c"),
            ("导出PDF", self._export_pdf, "#dc2626"),
            ("批量导出TDS", self._batch_export_tds, "#9333ea"),
            ("Logo管理", self._manage_logo, "#0ea5e9"),
            ("产品说明书数据库", self._show_tds_database, "#7c3aed"),
        ]
        for text, slot, color in btn_specs:
            btn = QPushButton(text)
            btn.setStyleSheet(
                f"background: {color}; color: white; border: none; "
                "padding: 6px 12px; border-radius: 4px; font-size: 9pt;"
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            tb.addWidget(btn)
        tb.addStretch()
        root.addWidget(toolbar)

        content_row = QWidget()
        row_layout = QHBoxLayout(content_row)
        row_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: #f3f4f6; border: none; }")

        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.setContentsMargins(24, 16, 24, 24)
        form_layout.setSpacing(12)

        cover = QFrame()
        cover.setObjectName("section-header")
        cover.setStyleSheet(
            "QFrame { background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 24px; }"
        )
        cover_layout = QVBoxLayout(cover)
        doc_title = QLabel("产品使用说明书 (TDS)")
        doc_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        doc_title.setStyleSheet("font-size: 18pt; font-weight: bold; color: #1e293b;")
        cover_layout.addWidget(doc_title)
        self._cover_product_label = QLabel("产品名称")
        self._cover_product_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._cover_product_label.setStyleSheet("font-size: 14pt; font-weight: bold; color: #334155; margin-top: 8px;")
        cover_layout.addWidget(self._cover_product_label)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        self._logo_label = QLabel()
        self._logo_label.setFixedSize(80, 80)
        self._logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._logo_label.setStyleSheet("border: 1px dashed #cbd5e1; background: #f8fafc;")
        logo_row.addWidget(self._logo_label)
        cover_layout.addLayout(logo_row)
        form_layout.addWidget(cover)

        for i in range(1, 10):
            sw = TDSSectionWidget(i)
            sw.content_changed.connect(self._update_nav_progress)
            self._section_widgets.append(sw)
            form_layout.addWidget(sw)

        hint = QLabel("* 表示必填项目  提示信息")
        hint.setStyleSheet("color: #94a3b8; font-size: 8pt;")
        form_layout.addWidget(hint)
        form_layout.addStretch()

        scroll.setWidget(form_widget)
        row_layout.addWidget(scroll, 1)

        nav_frame = QFrame()
        nav_frame.setFixedWidth(180)
        nav_frame.setStyleSheet("background: #f8fafc; border-left: 1px solid #e2e8f0; padding: 8px;")
        nav_layout = QVBoxLayout(nav_frame)
        nav_title = QLabel("快速导航")
        nav_title.setStyleSheet("font-weight: bold; font-size: 11pt; color: #334155;")
        nav_layout.addWidget(nav_title)

        self._nav_list = QListWidget()
        self._nav_list.setStyleSheet("font-size: 9pt; border: none; background: transparent;")
        for i, title in enumerate(TDS_SECTION_TITLES):
            item = QListWidgetItem(f"  {title}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            self._nav_list.addItem(item)
        self._nav_list.currentRowChanged.connect(self._on_nav_click)
        nav_layout.addWidget(self._nav_list)
        row_layout.addWidget(nav_frame)

        root.addWidget(content_row, 1)

    @staticmethod
    def _meta_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: white; font-size: 9pt;")
        return lbl

    @staticmethod
    def _style_input(widget):
        widget.setStyleSheet(
            "background: white; border: 1px solid #cbd5e1; border-radius: 4px; padding: 4px 8px; font-size: 9pt;"
        )

    def _on_nav_click(self, row: int):
        if row < 0 or row >= len(self._section_widgets):
            return
        widget = self._section_widgets[row]
        scroll = self.centralWidget().findChild(QScrollArea)
        if scroll:
            scroll.ensureWidgetVisible(widget, 50, 50)

    def _update_nav_progress(self):
        colors = {"empty": "#94a3b8", "partial": "#f59e0b", "complete": "#10b981"}
        for i, sw in enumerate(self._section_widgets):
            if i >= self._nav_list.count():
                break
            status = sw.completion_status()
            item = self._nav_list.item(i)
            if item:
                prefix = {"empty": "○", "partial": "◐", "complete": "●"}.get(status, "○")
                item.setText(f"{prefix} {TDS_SECTION_TITLES[i]}")
                item.setForeground(Qt.GlobalColor.black)
                from PySide6.QtGui import QColor
                item.setForeground(QColor(colors.get(status, "#94a3b8")))

    def _update_cover_title(self):
        name = (self._product_edit.text() or "").strip() or "产品名称"
        self._cover_product_label.setText(name)

    def _sync_header_from_msds(self):
        """从 MSDS 主窗口同步版本号、修订日期、公司名称、产品名称（不改 sections）"""
        if not self._msds_main:
            QMessageBox.warning(self, "提示", "请从 MSDS 主窗口打开 TDS 生成器。")
            return
        header = self.build_initial_data_from_msds(self._msds_main)
        self._version_edit.setText(str(header.get("version") or "1.0"))
        rev = str(header.get("revisionDate") or "")
        if rev:
            d = QDate.fromString(rev, "yyyy-MM-dd")
            if d.isValid():
                self._date_edit.setDate(d)
        self._company_edit.blockSignals(True)
        self._company_edit.setText(str(header.get("companyName") or ""))
        self._company_edit.blockSignals(False)
        self._product_edit.setText(str(header.get("productName") or "产品名称"))
        self._update_cover_title()
        if not self._logo_manual_override:
            self._sync_logo_from_company(silent=True)

    def _show_tds_database(self):
        try:
            from ..dialogs.tds_db_dialog import show_tds_db_dialog
            show_tds_db_dialog(self)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"产品说明书数据库不可用：{e}")

    def _update_logo_display(self):
        if self._logo_path and Path(self._logo_path).exists():
            pix = QPixmap(self._logo_path)
            if not pix.isNull():
                self._logo_label.setPixmap(
                    pix.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
                return
        self._logo_label.clear()
        self._logo_label.setText("Logo")

    def collect_form_data(self) -> Dict[str, Any]:
        sections = {}
        for sw in self._section_widgets:
            sections[sw._section_key] = sw.get_data()
        return {
            "companyName": (self._company_edit.text() or "").strip(),
            "productName": (self._product_edit.text() or "").strip(),
            "version": (self._version_edit.text() or "").strip() or "1.0",
            "revisionDate": self._date_edit.date().toString("yyyy-MM-dd"),
            "logo_path": self._logo_path,
            "sections": sections,
        }

    def load_form_data(self, data: Dict[str, Any]):
        if not data:
            return
        self._version_edit.setText(str(data.get("version") or "1.0"))
        rev = str(data.get("revisionDate") or "")
        if rev:
            d = QDate.fromString(rev, "yyyy-MM-dd")
            if d.isValid():
                self._date_edit.setDate(d)
        self._company_edit.blockSignals(True)
        self._company_edit.setText(str(data.get("companyName") or data.get("公司名称") or ""))
        self._company_edit.blockSignals(False)
        self._product_edit.setText(str(data.get("productName") or "产品名称"))
        self._update_cover_title()

        logo = data.get("logo_path")
        if logo and Path(str(logo)).exists():
            self._logo_path = str(logo)
            self._logo_manual_override = False
            self._update_logo_display()
        else:
            self._logo_path = None
            company = (data.get("companyName") or data.get("公司名称") or "").strip()
            if company:
                self._sync_logo_from_company(silent=True)
            else:
                self._update_logo_display()

        sections = data.get("sections") or {}
        for sw in self._section_widgets:
            key = sw._section_key
            sw.set_data(sections.get(key) or [])
        self._update_nav_progress()

    def _resolve_company_name(self) -> str:
        """公司名称：TDS 输入框优先，否则 MSDS 主表单 section1"""
        name = (self._company_edit.text() or "").strip()
        if name:
            return name
        if self._msds_main and hasattr(self._msds_main, "collect_form_data"):
            try:
                from src.company_logo_helper import extract_company_name_from_msds_sections
                msds = self._msds_main.collect_form_data()
                return extract_company_name_from_msds_sections(msds.get("sections"))
            except Exception:
                pass
        return ""

    def _get_msds_preferred_logo(self) -> Optional[str]:
        """MSDS 主窗口当前 Logo 路径（若有效）"""
        if not self._msds_main:
            return None
        preferred = getattr(self._msds_main, "_form_data", {}).get("logo_path")
        if preferred and Path(str(preferred)).exists():
            return str(preferred)
        if hasattr(self._msds_main, "collect_form_data"):
            try:
                msds = self._msds_main.collect_form_data()
                lp = msds.get("logo_path")
                if lp and Path(str(lp)).exists():
                    return str(lp)
            except Exception:
                pass
        return None

    def _sync_logo_from_company(self, *, silent: bool = False) -> bool:
        """按当前公司名称解析并加载 Logo。返回是否成功。"""
        if self._logo_manual_override:
            return bool(self._logo_path)
        try:
            from src.company_logo_helper import resolve_company_logo_path
        except ImportError:
            return False

        company = self._resolve_company_name()
        preferred = self._get_msds_preferred_logo()
        path = resolve_company_logo_path(company, preferred_path=preferred)
        if path:
            self._logo_path = path
            self._update_logo_display()
            return True
        if not silent and company:
            QMessageBox.warning(
                self,
                "提示",
                f"未找到「{company}」的 Logo。\n请在「数据库 → 公司配置数据库」中维护，或手动上传。",
            )
        elif not silent and not company:
            QMessageBox.warning(self, "提示", "请先填写公司名称。")
        self._logo_path = None
        self._update_logo_display()
        return False

    def _on_company_name_changed(self):
        if not self._logo_manual_override:
            self._sync_logo_from_company(silent=True)

    def _form_has_section_content(self) -> bool:
        data = self.collect_form_data()
        for key, fields in (data.get("sections") or {}).items():
            for f in fields or []:
                if isinstance(f, dict) and (f.get("value") or "").strip():
                    return True
        return False

    def _import_from_file(self):
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "从文件导入 TDS",
            last_dir or "",
            "Word (*.docx *.doc);;PDF (*.pdf);;All (*.*)",
        )
        if not path:
            return
        try:
            from src.tds_importer import parse_tds_file, merge_import_into_form_data
            from .import_preview_dialog import TdsImportPreviewDialog
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"导入模块不可用：{e}")
            return

        result = parse_tds_file(path)
        if not result.success:
            QMessageBox.warning(self, "导入失败", result.message or "无法解析文件。")
            return

        dlg = TdsImportPreviewDialog(self, result)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        overwrite = False
        if self._form_has_section_content():
            reply = QMessageBox.question(
                self,
                "确认覆盖",
                "当前表单已有内容，是否覆盖已选章节的对应字段？\n\n"
                "「是」= 覆盖；「否」= 仅填充空白字段。",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            overwrite = reply == QMessageBox.StandardButton.Yes

        current = self.collect_form_data()
        merged = merge_import_into_form_data(
            current,
            result,
            overwrite=overwrite,
            selected_section_keys=dlg.selected_section_keys,
        )
        self.load_form_data(merged)
        self._update_cover_title()
        self._update_nav_progress()
        set_last_file_dir(path)
        QMessageBox.information(
            self,
            "成功",
            f"已导入 {len(dlg.selected_section_keys)} 个章节。",
        )

    def _save_as_default(self):
        try:
            from src.tds_database import TDSDatabase
            db = TDSDatabase()
            db.save_default(self.collect_form_data())
            QMessageBox.information(self, "成功", "已保存为默认配置。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _load_default(self):
        try:
            from src.tds_database import TDSDatabase
            db = TDSDatabase()
            data = db.load_default()
            if not data:
                QMessageBox.warning(self, "提示", "未找到默认配置文件。")
                return
            self.load_form_data(data)
            QMessageBox.information(self, "成功", "已加载默认配置。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载失败：{e}")

    def _save_to_database(self):
        try:
            from src.tds_database import TDSDatabase, form_data_to_record
        except ImportError:
            QMessageBox.critical(self, "错误", "TDS 数据库模块不可用。")
            return
        data = self.collect_form_data()
        company = (data.get("companyName") or "").strip()
        product = (data.get("productName") or "").strip()
        if not company and not product:
            QMessageBox.warning(self, "提示", "请先填写公司名称和产品名称后再保存。")
            return
        if not product:
            QMessageBox.warning(self, "提示", "请先填写产品名称后再保存。")
            return
        try:
            from src.product_linkage import ensure_product_id_on_save
            ok, product_id, err = ensure_product_id_on_save(company, product)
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
                    info = arch.get_by_id(product_id, company=company)
                    if info:
                        rec["产品类别"] = info.get("产品类别") or ""
                        rec["MYH产品编号"] = info.get("MYH产品编号") or ""
                        rec["产品编号前缀"] = info.get("产品编号前缀") or ""
                        rec["产品型号"] = info.get("产品型号") or ""
                        rec["版本后缀"] = info.get("版本后缀") or ""
                        rec["产品英文名称"] = info.get("产品英文名称") or ""
                except ImportError:
                    pass
            db = TDSDatabase()
            db.add_record(rec)
            QMessageBox.information(self, "成功", "已保存到产品说明书数据库。")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败：{e}")

    def _get_default_filename(self, extension: str) -> Optional[str]:
        try:
            from src.msds_filename_helper import get_tds_filename
        except ImportError:
            return ""
        data = self.collect_form_data()
        filename, err = get_tds_filename(
            data.get("productName") or "",
            data.get("version") or "",
            data.get("revisionDate") or "",
            extension,
        )
        if err:
            QMessageBox.warning(self, "提示", err)
            return None
        return filename

    def _export_word(self):
        default_name = self._get_default_filename(".docx")
        if default_name is None:
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else default_name
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Word", initial, "Word (*.docx);;All (*.*)"
        )
        if not path:
            return
        try:
            from src.tds_export_helper import export_tds_word_from_form_data

            export_tds_word_from_form_data(self.collect_form_data(), path, logo_path=self._logo_path)
            set_last_file_dir(path)
            QMessageBox.information(self, "成功", f"已导出 Word：{path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败：{e}")

    def _export_pdf(self):
        default_name = self._get_default_filename(".pdf")
        if default_name is None:
            return
        try:
            from src.last_path_helper import get_last_file_dir, set_last_file_dir
        except ImportError:
            get_last_file_dir = lambda: ""
            set_last_file_dir = lambda _: None
        last_dir = get_last_file_dir()
        initial = str(Path(last_dir) / default_name) if last_dir else default_name
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 PDF", initial, "PDF (*.pdf);;All (*.*)"
        )
        if not path:
            return
        try:
            from src.tds_export_helper import export_tds_pdf_from_form_data

            export_tds_pdf_from_form_data(
                self.collect_form_data(), path, logo_path=self._logo_path
            )
            set_last_file_dir(path)
            QMessageBox.information(self, "成功", f"已导出 PDF：{path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败：{e}")

    def _batch_export_tds(self):
        try:
            from gui_pyside6.dialogs.batch_export_dialog import show_batch_export_dialog
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"批量导出模块不可用：{e}")
            return
        show_batch_export_dialog(self, mode="flat", default_source="tds")

    def _manage_logo(self):
        from .logo_dialog import TDSLogoDialog

        def _load_from_config() -> Optional[str]:
            if self._sync_logo_from_company(silent=True):
                return self._logo_path
            return None

        dlg = TDSLogoDialog(
            self,
            logo_path=self._logo_path,
            company_name=self._resolve_company_name(),
            on_load_from_config=_load_from_config,
        )
        if dlg.exec():
            prev_override = self._logo_manual_override
            new_path = dlg.logo_path
            if new_path != self._logo_path:
                if dlg.manual_override:
                    self._logo_manual_override = True
                elif dlg.cleared:
                    self._logo_manual_override = False
                elif dlg.loaded_from_config:
                    self._logo_manual_override = False
                else:
                    self._logo_manual_override = prev_override
            self._logo_path = new_path
            self._update_logo_display()

    @staticmethod
    def build_open_data_from_msds(main_window: "MSDSMainWindow") -> Dict[str, Any]:
        """从 MSDS 打开 TDS：优先按 product_id 加载，否则按产品名模糊检索"""
        if not main_window or not hasattr(main_window, "collect_form_data"):
            return empty_form_data()
        msds = main_window.collect_form_data()
        product_name = (msds.get("productName") or "").strip()
        if not product_name or product_name == "产品名称":
            return empty_form_data()

        company_name = ""
        for item in (msds.get("sections") or {}).get("section1") or []:
            label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
            if label in ("公司", "公司名称") and item.get("value"):
                company_name = (item.get("value") or "").strip()
                break

        product_id = ""
        try:
            from src.product_linkage import ensure_product_id_on_save, check_version_alignment
            from src.tds_database import TDSDatabase, record_to_form_data
            ok, product_id, err = ensure_product_id_on_save(company_name, product_name)
            if not ok:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(
                    main_window,
                    "产品 ID",
                    f"{err}\n将仅预填 TDS 表头信息。",
                )
                return TDSGeneratorWindow.build_initial_data_from_msds(main_window)

            latest = TDSDatabase().get_latest_by_product_id(product_id, company=company_name)
        except ImportError:
            try:
                from src.tds_database import TDSDatabase, record_to_form_data
                latest = TDSDatabase().get_latest_by_product_name(product_name)
            except ImportError:
                return empty_form_data()
            check_version_alignment = None

        if not latest:
            initial = TDSGeneratorWindow.build_initial_data_from_msds(main_window)
            if product_id:
                initial["product_id"] = product_id
            return initial

        data = record_to_form_data(latest)
        if check_version_alignment:
            msds_rec = {
                "版本号": msds.get("version") or "",
                "修订日期": msds.get("revisionDate") or "",
            }
            aligned, msg = check_version_alignment(msds_rec, latest)
            if not aligned and msg:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(main_window, "版本不一致", msg)

        logo_path = data.get("logo_path")
        if not logo_path or not Path(str(logo_path)).exists():
            try:
                from src.company_logo_helper import resolve_company_logo_path
                preferred = msds.get("logo_path")
                if not preferred or not Path(str(preferred)).exists():
                    preferred = getattr(main_window, "_form_data", {}).get("logo_path")
                logo = resolve_company_logo_path(data.get("companyName") or "", preferred_path=preferred)
                if logo:
                    data["logo_path"] = logo
            except ImportError:
                pass
        data["product_id"] = product_id or (latest.get("产品ID") or "")
        return data

    @staticmethod
    def build_initial_data_from_msds(main_window: "MSDSMainWindow") -> Dict[str, Any]:
        """从 MSDS 主窗口预填 TDS 数据"""
        data = empty_form_data()
        if not main_window or not hasattr(main_window, "collect_form_data"):
            return data
        msds = main_window.collect_form_data()
        data["productName"] = (msds.get("productName") or "").strip() or "产品名称"
        data["version"] = (msds.get("version") or "1.0").strip()
        data["revisionDate"] = (msds.get("revisionDate") or "").strip()
        if not data["revisionDate"]:
            data["revisionDate"] = date.today().isoformat()

        try:
            from src.company_logo_helper import (
                extract_company_name_from_msds_sections,
                resolve_company_logo_path,
            )
            data["companyName"] = extract_company_name_from_msds_sections(msds.get("sections"))
            preferred = msds.get("logo_path")
            if not preferred or not Path(str(preferred)).exists():
                preferred = getattr(main_window, "_form_data", {}).get("logo_path")
            logo = resolve_company_logo_path(data["companyName"], preferred_path=preferred)
            if logo:
                data["logo_path"] = logo
        except ImportError:
            for item in (msds.get("sections") or {}).get("section1") or []:
                label = (item.get("label") or "").strip()
                if label in ("公司", "公司名称") and item.get("value"):
                    data["companyName"] = (item.get("value") or "").strip()
                    break
        return data
