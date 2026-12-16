# -*- coding: utf-8 -*-
"""
MSDS / TDS 批量导出与客户交付包对话框。
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from gui_pyside6.dialogs.record_selector_dialog import show_record_selector
from src.batch_document_export import (
    BatchExportOptions,
    BatchExportResult,
    run_batch_export,
    run_delivery_package,
)

ModeType = Literal["flat", "delivery"]


class _ExportWorker(QThread):
    finished_signal = Signal(object, str)

    def __init__(
        self,
        keys: List[dict],
        options: BatchExportOptions,
        *,
        delivery: bool,
        default_source: str,
    ):
        super().__init__()
        self._keys = keys
        self._options = options
        self._delivery = delivery
        self._default_source = default_source

    def run(self) -> None:
        try:
            if self._delivery:
                result = run_delivery_package(
                    self._keys,
                    self._options,
                    default_source=self._default_source,  # type: ignore[arg-type]
                )
            else:
                result = run_batch_export(
                    self._keys,
                    self._options,
                    default_source=self._default_source,  # type: ignore[arg-type]
                )
            self.finished_signal.emit(result, "")
        except Exception as e:
            self.finished_signal.emit(None, str(e))


class BatchExportDialog(QDialog):
    """批量导出 / 客户交付包配置对话框。"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        mode: ModeType = "flat",
        default_source: str = "msds",
    ):
        super().__init__(parent)
        self._mode: ModeType = mode
        self._source = default_source
        self._selected_keys: List[dict] = []

        title = "批量导出" if mode == "flat" else "生成客户交付包"
        self.setWindowTitle(title)
        self.resize(560, 520)

        layout = QVBoxLayout(self)

        src_group = QGroupBox("记录来源")
        src_layout = QHBoxLayout(src_group)
        self._src_msds = QRadioButton("MSDS 库")
        self._src_tds = QRadioButton("TDS 库")
        if default_source == "tds":
            self._src_tds.setChecked(True)
        else:
            self._src_msds.setChecked(True)
        self._src_msds.toggled.connect(self._on_source_changed)
        self._src_tds.toggled.connect(self._on_source_changed)
        src_layout.addWidget(self._src_msds)
        src_layout.addWidget(self._src_tds)
        self._select_btn = QPushButton("选择记录…")
        self._select_btn.clicked.connect(self._pick_records)
        src_layout.addWidget(self._select_btn)
        self._count_label = QLabel("已选 0 条")
        src_layout.addWidget(self._count_label)
        src_layout.addStretch()
        layout.addWidget(src_group)

        type_group = QGroupBox("交付文件类型")
        type_layout = QVBoxLayout(type_group)
        row = QHBoxLayout()
        self._chk_msds = QCheckBox("MSDS")
        self._chk_tds = QCheckBox("TDS")
        self._chk_ghs = QCheckBox("GHS 标签 PDF")
        self._select_all_types = QPushButton("全选")
        self._select_all_types.clicked.connect(self._select_all_file_types)
        row.addWidget(self._chk_msds)
        row.addWidget(self._chk_tds)
        row.addWidget(self._chk_ghs)
        row.addWidget(self._select_all_types)
        row.addStretch()
        type_layout.addLayout(row)
        layout.addWidget(type_group)

        fmt_group = QGroupBox("导出格式（平铺模式）")
        fmt_layout = QHBoxLayout(fmt_group)
        self._chk_pdf = QCheckBox("PDF")
        self._chk_docx = QCheckBox("Word")
        self._chk_pdf.setChecked(True)
        fmt_layout.addWidget(self._chk_pdf)
        fmt_layout.addWidget(self._chk_docx)
        fmt_layout.addStretch()
        layout.addWidget(fmt_group)
        self._fmt_group = fmt_group

        ghs_group = QGroupBox("GHS 模板")
        ghs_layout = QHBoxLayout(ghs_group)
        ghs_layout.addWidget(QLabel("模板:"))
        self._template_combo = QComboBox()
        self._populate_templates()
        ghs_layout.addWidget(self._template_combo, 1)
        layout.addWidget(ghs_group)
        self._ghs_group = ghs_group

        out_group = QGroupBox("输出")
        out_layout = QVBoxLayout(out_group)
        dir_row = QHBoxLayout()
        self._out_edit = QLineEdit()
        browse = QPushButton("浏览…")
        browse.clicked.connect(self._browse_output)
        dir_row.addWidget(QLabel("目录:"))
        dir_row.addWidget(self._out_edit, 1)
        dir_row.addWidget(browse)
        out_layout.addLayout(dir_row)

        if mode == "delivery":
            pack_row = QHBoxLayout()
            self._pack_files = QRadioButton("文件夹")
            self._pack_zip = QRadioButton("ZIP 压缩包")
            self._pack_files.setChecked(True)
            pack_row.addWidget(QLabel("交付形式:"))
            pack_row.addWidget(self._pack_files)
            pack_row.addWidget(self._pack_zip)
            pack_row.addStretch()
            out_layout.addLayout(pack_row)
            self._chk_manifest = QCheckBox("生成封面清单 PDF")
            self._chk_manifest.setChecked(True)
            out_layout.addWidget(self._chk_manifest)
        else:
            self._pack_files = None
            self._pack_zip = None
            self._chk_manifest = None

        layout.addWidget(out_group)

        self._hint = QLabel("")
        self._hint.setStyleSheet("color: #64748b;")
        layout.addWidget(self._hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._run_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._run_btn.setText("开始导出")
        buttons.accepted.connect(self._run_export)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._chk_msds.toggled.connect(lambda _: self._update_type_state())
        self._chk_tds.toggled.connect(lambda _: self._update_type_state())
        self._chk_ghs.toggled.connect(self._on_ghs_toggled)

        self._apply_mode_defaults()
        self._update_type_state()

    def _on_ghs_toggled(self, _checked: bool) -> None:
        is_msds = self._source == "msds"
        self._ghs_group.setEnabled(is_msds and self._chk_ghs.isChecked())
        self._update_type_state()

    def _populate_templates(self) -> None:
        self._template_combo.clear()
        self._template_combo.addItem("（使用默认模板）", "")
        try:
            from gui_pyside6.label_designer.template_manager import list_templates

            for t in list_templates():
                tid = (t.get("id") or "").strip()
                name = (t.get("name") or tid).strip()
                if tid:
                    self._template_combo.addItem(f"{name} ({tid})", tid)
        except Exception:
            pass

    def _apply_mode_defaults(self) -> None:
        if self._mode == "delivery":
            self._fmt_group.setEnabled(False)
            self._chk_pdf.setChecked(True)
            self._chk_docx.setChecked(False)
        if self._source == "tds":
            self._chk_tds.setChecked(True)
            self._chk_msds.setChecked(False)
            self._chk_ghs.setChecked(False)
        elif self._mode == "delivery":
            self._chk_msds.setChecked(True)
            self._chk_tds.setChecked(True)
            self._chk_ghs.setChecked(True)
        else:
            self._chk_msds.setChecked(True)

    def _on_source_changed(self) -> None:
        self._source = "tds" if self._src_tds.isChecked() else "msds"
        self._update_type_state()

    def _update_type_state(self) -> None:
        is_msds = self._source == "msds"
        self._chk_msds.setEnabled(is_msds)
        self._chk_ghs.setEnabled(is_msds)
        self._ghs_group.setEnabled(is_msds and self._chk_ghs.isChecked())

        if not is_msds:
            self._chk_msds.setChecked(False)
            self._chk_ghs.setChecked(False)
            if not self._chk_tds.isChecked():
                self._chk_tds.setChecked(True)

        any_type = self._chk_msds.isChecked() or self._chk_tds.isChecked() or self._chk_ghs.isChecked()
        self._run_btn.setEnabled(any_type and bool(self._selected_keys))
        if not any_type:
            self._hint.setText("请至少选择一种交付文件类型。")
        elif not self._selected_keys:
            self._hint.setText("请先选择要导出的记录。")
        else:
            self._hint.setText("")

    def _select_all_file_types(self) -> None:
        if self._source == "msds":
            self._chk_msds.setChecked(True)
            self._chk_tds.setChecked(True)
            self._chk_ghs.setChecked(True)
        else:
            self._chk_tds.setChecked(True)
        self._update_type_state()

    def _pick_records(self) -> None:
        source = "tds" if self._src_tds.isChecked() else "msds"
        keys = show_record_selector(self, source=source)
        if keys is not None:
            self._selected_keys = keys
            self._count_label.setText(f"已选 {len(keys)} 条")
            self._update_type_state()

    def _browse_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if path:
            self._out_edit.setText(path)

    def _build_options(self) -> BatchExportOptions:
        formats = set()
        if self._chk_pdf.isChecked():
            formats.add("pdf")
        if self._chk_docx.isChecked():
            formats.add("docx")
        if not formats:
            formats.add("pdf")

        delivery_mode = "files"
        if self._pack_zip is not None and self._pack_zip.isChecked():
            delivery_mode = "zip"

        return BatchExportOptions(
            output_dir=Path(self._out_edit.text().strip()),
            formats=formats,
            include_msds=self._chk_msds.isChecked(),
            include_tds=self._chk_tds.isChecked(),
            include_ghs=self._chk_ghs.isChecked(),
            ghs_template_id=self._template_combo.currentData() or None,
            delivery_mode=delivery_mode,
            include_manifest=bool(self._chk_manifest.isChecked()) if self._chk_manifest else True,
            flat_mode=self._mode == "flat",
        )

    def _preflight_msds_validation(self) -> int:
        """批量导出前 MSDS 校验。返回 warn 数；-1 表示有 error 且用户取消。"""
        try:
            from src.msds_database import MSDSDatabase, record_to_form_data
            from src.msds_export_validator import validate_msds_for_export
        except ImportError:
            return 0
        db = MSDSDatabase()
        errors = 0
        warns = 0
        lines: List[str] = []
        review_errors = 0
        for key in self._selected_keys:
            pid = (key.get("product_id") or key.get("产品ID") or "").strip()
            company = (key.get("company") or key.get("公司名称") or "").strip()
            rows = db.get_by_product_id(pid, company=company) if pid else []
            if not rows:
                product = (key.get("product") or key.get("产品名称") or "").strip()
                rows = db.get_by_company_product(company, product)
            if not rows:
                continue
            fd = record_to_form_data(rows[0])
            from src.classification.models import MixtureAssessment
            snapshot = fd.get("assessment_snapshot") or {}
            assessment = MixtureAssessment.from_dict(snapshot) if isinstance(snapshot, dict) and snapshot else None
            vr = validate_msds_for_export(
                fd, fd.get("ingredients") or [],
                assessment=assessment,
                review_ack=fd.get("review_approval") or None,
            )
            errors += len(vr.errors)
            review_errors += sum(1 for i in vr.errors if i.field in ("签核", "阻塞项", "审核"))
            warns += len(vr.warnings)
            if vr.issues:
                name = fd.get("productName") or pid
                lines.append(f"{name}: {len(vr.errors)} 错误, {len(vr.warnings)} 警告")
        if not lines:
            return 0
        summary = "导出预检：\n" + "\n".join(lines[:10])
        if review_errors:
            summary += f"\n\n共 {review_errors} 项审核/签核错误，必须先完成审核确认，不能继续批量导出。"
            QMessageBox.critical(self, "导出预检", summary)
            return -1
        if errors:
            summary += f"\n\n共 {errors} 项错误。"
            if QMessageBox.question(
                self, "导出预检", summary + "\n\n存在错误，是否仍继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            ) != QMessageBox.Yes:
                return -1
        elif warns:
            self._hint.setText(summary.replace("\n", " | "))
        return warns

    def _run_export(self) -> None:
        out = self._out_edit.text().strip()
        if not out:
            QMessageBox.warning(self, "提示", "请选择输出目录。")
            return
        if not self._selected_keys:
            QMessageBox.warning(self, "提示", "请先选择记录。")
            return
        if not (self._chk_msds.isChecked() or self._chk_tds.isChecked() or self._chk_ghs.isChecked()):
            QMessageBox.warning(self, "提示", "请至少选择一种交付文件类型。")
            return

        if self._source == "msds" and self._chk_msds.isChecked():
            warn_count = self._preflight_msds_validation()
            if warn_count < 0:
                return

        options = self._build_options()
        progress = QProgressDialog("正在导出，请稍候…", None, 0, 0, self)
        progress.setWindowTitle(self.windowTitle())
        progress.setMinimumDuration(0)
        progress.setModal(True)

        worker = _ExportWorker(
            self._selected_keys,
            options,
            delivery=self._mode == "delivery",
            default_source=self._source,
        )

        def _done(result: Optional[BatchExportResult], err: str) -> None:
            progress.close()
            if err:
                QMessageBox.critical(self, "错误", f"导出失败：{err}")
                return
            if result is None:
                QMessageBox.critical(self, "错误", "导出失败。")
                return
            msg = f"完成。成功 {result.success} 条。"
            if result.failed:
                preview = result.failed[:5]
                lines = "\n".join(f"· {p}: {e}" for p, e in preview)
                if len(result.failed) > 5:
                    lines += f"\n… 共 {len(result.failed)} 条失败"
                msg += f"\n\n失败记录：\n{lines}"
            QMessageBox.information(self, "完成", msg)
            self.accept()

        worker.finished_signal.connect(_done)
        worker.start()
        progress.exec()


def show_batch_export_dialog(
    parent: Optional[QWidget] = None,
    *,
    mode: ModeType = "flat",
    default_source: str = "msds",
) -> bool:
    dlg = BatchExportDialog(parent, mode=mode, default_source=default_source)
    return dlg.exec() == QDialog.DialogCode.Accepted
