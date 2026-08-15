# -*- coding: utf-8 -*-
"""数据库管理主弹窗：选择要管理的数据库（8 个入口）"""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QMessageBox,
    QWidget,
)
from PySide6.QtCore import Qt


class DatabaseManagementDialog(QDialog):
    """数据库管理：8 个按钮分别打开常见化学品、危险化学品信息表、危险性说明、防范说明、OEL EH40、OEL GBZ、MSDS 数据库、公司配置数据库"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("数据库管理")
        self.setMinimumSize(500, 780)
        self.resize(720, 820)
        self._build_ui()
        self._check_availability()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("数据库管理")
        title.setStyleSheet("font-weight: bold; font-size: 14pt; color: #333;")
        layout.addWidget(title, 0, Qt.AlignCenter)

        info = QLabel("选择要管理的数据库")
        info.setStyleSheet("color: #6b7280; font-size: 8pt;")
        layout.addWidget(info, 0, Qt.AlignCenter)

        btn_style = "border: none; padding: 12px 24px; font-size: 9pt; color: white; min-width: 280px;"
        cursor = Qt.PointingHandCursor

        self._btn_common = QPushButton("常见化学品CAS号列表")
        self._btn_common.setStyleSheet(btn_style + " background: #059669;")
        self._btn_common.setCursor(cursor)
        self._btn_common.clicked.connect(self._on_common_chemicals)
        layout.addWidget(self._btn_common, 0, Qt.AlignCenter)

        self._btn_chemical = QPushButton("危险化学品信息表")
        self._btn_chemical.setStyleSheet(btn_style + " background: #64748b;")
        self._btn_chemical.setCursor(cursor)
        self._btn_chemical.clicked.connect(self._on_chemical_database)
        layout.addWidget(self._btn_chemical, 0, Qt.AlignCenter)

        self._btn_hazard = QPushButton("危险化学品分类信息 - 危险性说明")
        self._btn_hazard.setStyleSheet(btn_style + " background: #f59e0b;")
        self._btn_hazard.setCursor(cursor)
        self._btn_hazard.clicked.connect(self._on_hazard_statement)
        layout.addWidget(self._btn_hazard, 0, Qt.AlignCenter)

        self._btn_precaution = QPushButton("危险化学品分类信息 - 防范说明")
        self._btn_precaution.setStyleSheet(btn_style + " background: #8b5cf6;")
        self._btn_precaution.setCursor(cursor)
        self._btn_precaution.clicked.connect(self._on_precaution_statement)
        layout.addWidget(self._btn_precaution, 0, Qt.AlignCenter)

        self._btn_oel_eh40 = QPushButton("职业接触限值 - EH40")
        self._btn_oel_eh40.setStyleSheet(btn_style + " background: #0d9488;")
        self._btn_oel_eh40.setCursor(cursor)
        self._btn_oel_eh40.clicked.connect(self._on_oel_eh40)
        layout.addWidget(self._btn_oel_eh40, 0, Qt.AlignCenter)

        self._btn_oel_gbz = QPushButton("职业接触限值 - GBZ2.1-2019")
        self._btn_oel_gbz.setStyleSheet(btn_style + " background: #0891b2;")
        self._btn_oel_gbz.setCursor(cursor)
        self._btn_oel_gbz.clicked.connect(self._on_oel_gbz)
        layout.addWidget(self._btn_oel_gbz, 0, Qt.AlignCenter)

        self._btn_msds = QPushButton("安全技术说明书数据库")
        self._btn_msds.setStyleSheet(btn_style + " background: #64748b;")
        self._btn_msds.setCursor(cursor)
        self._btn_msds.clicked.connect(self._on_msds_database)
        layout.addWidget(self._btn_msds, 0, Qt.AlignCenter)

        self._btn_label = QPushButton("标签数据库")
        self._btn_label.setStyleSheet(btn_style + " background: #ea580c;")
        self._btn_label.setCursor(cursor)
        self._btn_label.clicked.connect(self._on_label_database)
        layout.addWidget(self._btn_label, 0, Qt.AlignCenter)

        self._btn_tds = QPushButton("产品说明书数据库")
        self._btn_tds.setStyleSheet(btn_style + " background: #0d9488;")
        self._btn_tds.setCursor(cursor)
        self._btn_tds.clicked.connect(self._on_tds_database)
        layout.addWidget(self._btn_tds, 0, Qt.AlignCenter)

        self._btn_formula = QPushButton("配方管理数据库")
        self._btn_formula.setStyleSheet(btn_style + " background: #be185d;")
        self._btn_formula.setCursor(cursor)
        self._btn_formula.clicked.connect(self._on_formula_database)
        layout.addWidget(self._btn_formula, 0, Qt.AlignCenter)

        self._btn_archive = QPushButton("产品档案")
        self._btn_archive.setStyleSheet(btn_style + " background: #2563eb;")
        self._btn_archive.setCursor(cursor)
        self._btn_archive.clicked.connect(self._on_product_archive)
        layout.addWidget(self._btn_archive, 0, Qt.AlignCenter)

        self._btn_company = QPushButton("公司配置数据库")
        self._btn_company.setStyleSheet(btn_style + " background: #7c3aed;")
        self._btn_company.setCursor(cursor)
        self._btn_company.clicked.connect(self._on_company_config)
        layout.addWidget(self._btn_company, 0, Qt.AlignCenter)

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("background: #6b7280; color: white; border: none; padding: 10px 30px;")
        close_btn.setCursor(cursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignCenter)

    def _check_availability(self):
        """根据后端模块是否可用禁用对应按钮（可选）；这里不禁用，点击时再提示"""
        pass

    def _on_common_chemicals(self):
        try:
            from .common_chemicals_db_dialog import CommonChemicalsDbDialog
            dlg = CommonChemicalsDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"常见化学品数据库不可用：{e}")

    def _on_chemical_database(self):
        try:
            from .chemical_db_dialog import ChemicalDbDialog
            dlg = ChemicalDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"危险化学品信息表不可用：{e}")

    def _on_hazard_statement(self):
        try:
            from .hazard_statement_db_dialog import HazardStatementDbDialog
            dlg = HazardStatementDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"危险性说明数据库不可用：{e}")

    def _on_precaution_statement(self):
        try:
            from .precaution_statement_db_dialog import PrecautionStatementDbDialog
            dlg = PrecautionStatementDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"防范说明数据库不可用：{e}")

    def _on_oel_eh40(self):
        try:
            from .oel_eh40_db_dialog import OelEh40DbDialog
            dlg = OelEh40DbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"职业接触限值 EH40 数据库不可用：{e}")

    def _on_oel_gbz(self):
        try:
            from .oel_gbz_db_dialog import OelGbzDbDialog
            dlg = OelGbzDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"职业接触限值 GBZ2.1-2019 数据库不可用：{e}")

    def _on_msds_database(self):
        try:
            from .msds_db_dialog import MsdsDbDialog
            main_win = self.parent()
            dlg = MsdsDbDialog(self, main_window=main_win)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"安全技术说明书数据库不可用：{e}")

    def _on_label_database(self):
        try:
            from .label_db_dialog import LabelDbDialog
            main_win = self.parent()
            editor = getattr(main_win, "_label_designer_window", None) if main_win else None
            dlg = LabelDbDialog(self, main_window=main_win, label_editor=editor)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"标签数据库不可用：{e}")

    def _on_tds_database(self):
        try:
            from .tds_db_dialog import show_tds_db_dialog
            show_tds_db_dialog(self)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"产品说明书数据库不可用：{e}")

    def _on_company_config(self):
        try:
            from .company_config_db_dialog import CompanyConfigDbDialog
            dlg = CompanyConfigDbDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"公司配置数据库不可用：{e}")

    def _on_formula_database(self):
        try:
            from .formula_db_dialog import FormulaDbDialog
            main_win = self.parent()
            dlg = FormulaDbDialog(self, main_window=main_win)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"配方管理数据库不可用：{e}")

    def _on_product_archive(self):
        try:
            from .product_archive_dialog import ProductArchiveDialog
            dlg = ProductArchiveDialog(self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"产品档案不可用：{e}")
