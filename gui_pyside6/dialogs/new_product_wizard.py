# -*- coding: utf-8 -*-
"""新建产品向导。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWizard,
    QWizardPage,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QLabel,
    QTextEdit,
    QMessageBox,
)


class _BasicInfoPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("基本信息")
        self.setSubTitle("填写产品名称、类别与 MYH 产品编号")
        layout = QFormLayout(self)
        self._company = QLineEdit()
        self._name = QLineEdit()
        self._category = QComboBox()
        self._myh = QLineEdit()
        self._myh.setPlaceholderText("如 MAO 692 E1")
        try:
            from src.product_id_generator import CATEGORY_NAMES
            self._category.addItems(CATEGORY_NAMES)
        except ImportError:
            self._category.addItem("添加剂")
        layout.addRow("公司名称：", self._company)
        layout.addRow("产品名称：", self._name)
        layout.addRow("产品类别：", self._category)
        layout.addRow("MYH 产品编号：", self._myh)
        self.registerField("company*", self._company)
        self.registerField("product_name*", self._name)
        self.registerField("myh_code*", self._myh)

    def validatePage(self) -> bool:
        try:
            from src.product_id_generator import validate_category_match, parse_myh_code
            cat = self._category.currentText()
            code = self._myh.text().strip()
            parsed = parse_myh_code(code)
            if not parsed:
                QMessageBox.warning(self, "校验", "MYH 产品编号格式无效。")
                return False
            ok, err = validate_category_match(cat, parsed.number_core)
            if not ok:
                QMessageBox.warning(self, "校验", err)
                return False
        except ImportError:
            pass
        return True


class _IngredientsPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("成分表（可选）")
        self.setSubTitle("粘贴 TSV/CSV：中文名\\t英文名\\tCAS\\t浓度")
        layout = QVBoxLayout(self)
        self._text = QTextEdit()
        self._text.setPlaceholderText("留空则跳过；每行一个成分")
        layout.addWidget(self._text)

    def ingredients(self) -> List[Dict[str, Any]]:
        rows = []
        for line in self._text.toPlainText().splitlines():
            parts = [p.strip() for p in line.replace(",", "\t").split("\t")]
            if len(parts) < 2:
                continue
            rows.append({
                "chinese_name": parts[0],
                "english_name": parts[1] if len(parts) > 1 else "",
                "cas_number": parts[2] if len(parts) > 2 else "",
                "concentration": parts[3] if len(parts) > 3 else "",
            })
        return rows


class _OptionsPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("自动选项")
        layout = QVBoxLayout(self)
        self._auto_hazard = QCheckBox("自动检索危害数据")
        self._auto_hazard.setChecked(True)
        self._create_tds = QCheckBox("同时创建空 TDS 记录")
        layout.addWidget(self._auto_hazard)
        layout.addWidget(self._create_tds)


class _ConfirmPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("确认")
        self._label = QLabel("将创建产品档案与 MSDS 草稿。")
        self._label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self._label)

    def initializePage(self):
        wiz = self.wizard()
        if not wiz:
            return
        company = wiz.field("company")
        name = wiz.field("product_name")
        myh = wiz.field("myh_code")
        self._label.setText(
            f"公司: {company}\n产品: {name}\n编号: {myh}\n\n"
            "点击「完成」将注册产品档案并创建 MSDS 草稿。"
        )


class NewProductWizard(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("新建产品向导")
        self._main = parent
        self._basic = _BasicInfoPage()
        self._ing = _IngredientsPage()
        self._opt = _OptionsPage()
        self._confirm = _ConfirmPage()
        self.addPage(self._basic)
        self.addPage(self._ing)
        self.addPage(self._opt)
        self.addPage(self._confirm)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.finished.connect(self._on_finished)

    def _on_finished(self, result: int):
        from PySide6.QtWidgets import QDialog
        if result != int(QDialog.DialogCode.Accepted):
            return
        company = self.field("company")
        name = self.field("product_name")
        myh = self.field("myh_code")
        category = self._basic._category.currentText()
        ingredients = self._ing.ingredients()
        try:
            from src.product_archive import ProductArchive
            from src.msds_database import MSDSDatabase, _default_record
            from src.formula_database import FormulaDatabase
            arch = ProductArchive()
            ok, pid_or_err, rec = arch.register_product(
                company, category, myh, display_name=name,
            )
            if not ok:
                QMessageBox.warning(self, "失败", pid_or_err)
                return
            product_id = pid_or_err
            msds_rec = _default_record()
            msds_rec["公司名称"] = company
            msds_rec["产品名称"] = name
            msds_rec["产品ID"] = product_id
            msds_rec["产品类别"] = category
            msds_rec["MYH产品编号"] = myh
            msds_rec["status"] = "draft"
            msds_db = MSDSDatabase()
            msds_db.add_record(msds_rec)
            if ingredients:
                fdb = FormulaDatabase()
                fdb.add_record({
                    "公司名称": company,
                    "产品名称": name,
                    "产品ID": product_id,
                    "成分列表": ingredients,
                    "版本号": "1.0",
                })
            if self._main and hasattr(self._main, "load_msds_record"):
                rows = msds_db.get_by_product_id(product_id)
                if rows:
                    self._main.load_msds_record(rows[-1])
            QMessageBox.information(self, "成功", f"已创建产品 {product_id}")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))


def show_new_product_wizard(parent=None) -> None:
    wiz = NewProductWizard(parent)
    wiz.exec()
