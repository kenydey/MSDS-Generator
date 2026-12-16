# -*- coding: utf-8 -*-
"""企业级审核中心：记录列表、签核状态、版本差异和一致性检查。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QTextEdit, QMessageBox, QHeaderView, QSplitter, QWidget,
)

from src.review_center import (
    sorted_records, versions_for, approval_summary, compare_records,
)


class ReviewCenterDialog(QDialog):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent or main_window)
        self._main = main_window
        self.setWindowTitle("审核中心 / 版本差异")
        self.resize(1200, 760)
        self._db = None
        self._records: List[Dict[str, Any]] = []
        self._selected: Optional[Dict[str, Any]] = None
        self._build_ui()
        self._reload()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        tip = QLabel("按产品/版本查看签核状态，检查跨章节一致性，并比较历史版本。")
        root.addWidget(tip)

        self._table = QTableWidget(0, 7)
        self._table.setHorizontalHeaderLabels(["产品", "公司", "版本", "状态", "审核", "修订日期", "版本ID"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setSelectionMode(QTableWidget.SingleSelection)
        self._table.itemSelectionChanged.connect(self._on_selection)

        self._details = QTextEdit()
        self._details.setReadOnly(True)
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._table)
        splitter.addWidget(self._details)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, 1)

        row = QHBoxLayout()
        for text, slot in (
            ("刷新", self._reload),
            ("打开表单", self._open_selected),
            ("一致性检查", self._consistency_selected),
            ("与上一版本比较", self._compare_selected),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch()
        for text, action in (
            ("提交审核", "submit_review"),
            ("批准发布", "approve"),
            ("退回草稿", "reject"),
            ("标记废止", "obsolete"),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(lambda checked=False, a=action: self._workflow_selected(a))
            row.addWidget(btn)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        root.addLayout(row)

    def _reload(self) -> None:
        try:
            from src.msds_database import MSDSDatabase
            self._db = MSDSDatabase()
            self._records = sorted_records(list(self._db.rows))
        except Exception as exc:
            self._records = []
            QMessageBox.critical(self, "错误", f"加载数据库失败：{exc}")
        self._table.setRowCount(len(self._records))
        for i, rec in enumerate(self._records):
            values = [
                str(rec.get("产品名称") or rec.get("product_name") or rec.get("productName") or ""),
                str(rec.get("公司名称") or rec.get("company_name") or rec.get("company") or ""),
                str(rec.get("版本号") or rec.get("version") or ""),
                str(rec.get("status") or "draft"),
                approval_summary(rec),
                str(rec.get("修订日期") or rec.get("revision_date") or rec.get("revisionDate") or ""),
                str(rec.get("record_id") or rec.get("id") or ""),
            ]
            for c, value in enumerate(values):
                self._table.setItem(i, c, QTableWidgetItem(value))
        self._table.resizeColumnsToContents()
        if self._records:
            self._table.selectRow(0)
        else:
            self._details.setPlainText("数据库中没有 MSDS 记录。")

    def _on_selection(self) -> None:
        idx = self._table.currentRow()
        self._selected = self._records[idx] if 0 <= idx < len(self._records) else None
        self._show_details()

    def _show_details(self) -> None:
        rec = self._selected
        if not rec:
            return
        try:
            from src.msds_database import record_to_form_data
            from src.classification.models import MixtureAssessment
            fd = record_to_form_data(rec)
            snap = rec.get("assessment_snapshot") or {}
            a = MixtureAssessment.from_dict(snap) if isinstance(snap, dict) and snap else None
            lines = [
                f"产品：{fd.get('productName') or ''}",
                f"公司：{fd.get('companyName') or ''}",
                f"版本：{fd.get('version') or ''}   状态：{rec.get('status') or 'draft'}",
                f"审核：{approval_summary(rec)}",
                f"修订日期：{fd.get('revisionDate') or ''}",
                "",
            ]
            if a is not None:
                lines.append("H 代码：" + " ".join(a.label.h_codes or []))
                lines.append("P 代码：" + " ".join(a.label.p_codes or []))
                lines.append("信号词：" + (a.label.signal_word or "无"))
                lines.append("运输状态：" + str((a.transport or {}).get("状态") or "未评估"))
                lines.append("警告：" + "；".join(a.warnings[:8]))
            else:
                lines.append("当前记录没有评估快照。")
            self._details.setPlainText("\n".join(lines))
        except Exception as exc:
            self._details.setPlainText(f"读取详情失败：{exc}")

    def _open_selected(self) -> None:
        if not self._selected or not self._main:
            return
        try:
            self._main.load_msds_record(self._selected)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"打开记录失败：{exc}")

    def _consistency_selected(self) -> None:
        if not self._selected:
            return
        try:
            from src.msds_database import record_to_form_data
            from src.classification.models import MixtureAssessment
            from src.sds_consistency import build_consistency_report
            fd = record_to_form_data(self._selected)
            snap = self._selected.get("assessment_snapshot") or {}
            a = MixtureAssessment.from_dict(snap) if isinstance(snap, dict) and snap else None
            report = build_consistency_report(fd, a, fd.get("ingredients") or [])
            QMessageBox.information(self, "一致性检查", report.summary_text())
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"一致性检查失败：{exc}")

    def _compare_selected(self) -> None:
        rec = self._selected
        if not rec:
            return
        company = str(rec.get("公司名称") or rec.get("company_name") or rec.get("company") or "")
        product = str(rec.get("产品名称") or rec.get("product_name") or rec.get("productName") or "")
        versions = versions_for(self._records, company, product)
        try:
            pos = next(i for i, r in enumerate(versions) if r is rec)
        except StopIteration:
            pos = -1
        if pos < 0 or pos + 1 >= len(versions):
            QMessageBox.information(self, "版本差异", "没有更早的同产品版本可比较。")
            return
        old_rec = versions[pos + 1]
        try:
            diff = compare_records(old_rec, rec)
        except Exception as exc:
            QMessageBox.critical(self, "错误", f"版本比较失败：{exc}")
            return
        lines = [
            f"旧版本：{old_rec.get('版本号') or old_rec.get('version') or ''} ({old_rec.get('修订日期') or old_rec.get('revision_date') or old_rec.get('revisionDate') or ''})",
            f"新版本：{rec.get('版本号') or rec.get('version') or ''} ({rec.get('修订日期') or rec.get('revision_date') or rec.get('revisionDate') or ''})",
            "",
            "表单变化：",
        ]
        changes = diff.get("form_changes") or []
        lines += [f"- {c.get('field')}: {c.get('old')} -> {c.get('new')}" for c in changes[:40]]
        if not changes:
            lines.append("- 无")
        lines.append("")
        lines.append("评估变化：")
        ac = diff.get("assessment_changes") or {}
        for key, value in ac.items():
            lines.append(f"- {key}: {value.get('old')} -> {value.get('new')}")
        if not ac:
            lines.append("- 无")
        self._details.setPlainText("\n".join(lines))

    def _workflow_selected(self, action: str) -> None:
        rec = self._selected
        if not rec or self._db is None:
            return
        try:
            from src.document_workflow import transition
            updated, desc = transition(rec, action, "审核中心")
            # 保持数据库记录对象身份，后续保存不丢失其他行。
            rec.update(updated)
            self._db.save_all(list(self._db.rows))
            QMessageBox.information(self, "工作流", f"已{desc}。")
            self._reload()
        except Exception as exc:
            QMessageBox.warning(self, "工作流", str(exc))


def show_review_center(main_window=None) -> None:
    dlg = ReviewCenterDialog(main_window, parent=main_window)
    dlg.exec()


__all__ = ["ReviewCenterDialog", "show_review_center"]
