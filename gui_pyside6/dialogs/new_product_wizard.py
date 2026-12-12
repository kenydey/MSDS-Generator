# -*- coding: utf-8 -*-
"""新建产品向导：公司 → 产品类别 → 自动编号 → 产品名称。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)


class _BasicInfoPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("基本信息")
        self.setSubTitle("选择公司、产品类别后自动分配产品编号")
        layout = QFormLayout(self)

        self._company = QComboBox()
        self._company.setEditable(True)
        try:
            from src.company_config_database import CompanyConfigDatabase

            for rec in CompanyConfigDatabase().load_all():
                name = (rec.get("公司名称") or "").strip()
                if name:
                    self._company.addItem(name)
        except Exception:
            pass
        self._company.currentTextChanged.connect(self._reload_categories)

        self._category = QComboBox()
        self._category.currentIndexChanged.connect(self._on_category_changed)

        model_row = QHBoxLayout()
        self._model = QLineEdit()
        self._model.setPlaceholderText("如 102；留空则自动分配")
        model_row.addWidget(self._model, 1)
        auto_btn = QPushButton("自动编号")
        auto_btn.clicked.connect(self._on_auto_code)
        model_row.addWidget(auto_btn)

        self._name = QLineEdit()

        layout.addRow("公司名称：", self._company)
        layout.addRow("产品类别：", self._category)
        layout.addRow("产品型号：", model_row)
        layout.addRow("产品名称：", self._name)

        self.registerField("company*", self._company)
        self.registerField("product_name*", self._name)
        self._reload_categories(self._company.currentText())

    def _configs(self) -> List[Dict[str, Any]]:
        try:
            from src.product_code_service import get_company_configs

            return get_company_configs((self._company.currentText() or "").strip())
        except Exception:
            return []

    def _reload_categories(self, _text: str = "") -> None:
        configs = self._configs()
        self._category.blockSignals(True)
        self._category.clear()
        self._category.addItem("", None)
        for cfg in configs:
            from src.product_code_service import format_config_label

            self._category.addItem(format_config_label(cfg, configs), cfg)
        if not configs:
            idx = self._category.count()
            self._category.addItem("（该公司尚未配置产品类别）", None)
            item = self._category.model().item(idx)
            if item is not None:
                item.setEnabled(False)
        self._category.blockSignals(False)
        self._category.setCurrentIndex(0)

    def _current_config(self) -> Optional[Dict[str, Any]]:
        data = self._category.currentData()
        return data if isinstance(data, dict) else None

    def _on_category_changed(self, _index: int = -1) -> None:
        self._model.clear()
        self._on_auto_code()

    def _on_auto_code(self) -> None:
        cfg = self._current_config()
        if not cfg:
            return
        try:
            from src.product_code_service import assign_new_code

            result = assign_new_code((self._company.currentText() or "").strip(), cfg)
        except Exception as e:
            QMessageBox.warning(self, "编号", str(e))
            return
        if not result.get("ok"):
            QMessageBox.warning(self, "编号", result.get("error") or "自动编号失败")
            return
        self._model.setText(result.get("core") or "")
        if not (self._name.text() or "").strip():
            self._name.setText(result.get("chinese_name") or "")

    def validatePage(self) -> bool:
        cfg = self._current_config()
        if not cfg:
            QMessageBox.warning(self, "校验", "请选择产品类别（请先在公司配置中维护）。")
            return False
        core = (self._model.text() or "").strip()
        prefix = str(cfg.get("产品编号") or "").strip()
        code = f"{prefix} {core}" if core else ""
        try:
            from src.product_code_service import (
                assign_new_code,
                validate_manual_code,
            )

            if not core:
                result = assign_new_code(
                    (self._company.currentText() or "").strip(), cfg
                )
                if not result.get("ok"):
                    QMessageBox.warning(self, "校验", result.get("error") or "编号失败")
                    return False
                self._model.setText(result.get("core") or "")
                code = result.get("code") or ""
            else:
                result = validate_manual_code(
                    (self._company.currentText() or "").strip(), cfg, code
                )
                if not result.get("ok"):
                    QMessageBox.warning(self, "校验", result.get("error") or "编号无效")
                    return False
                code = result.get("code") or code
            if not (self._name.text() or "").strip():
                self._name.setText(result.get("chinese_name") or code)
        except Exception as e:
            QMessageBox.warning(self, "校验", str(e))
            return False
        self.setProperty("resolved_code", code)
        self.setProperty("resolved_config", cfg)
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
        basic = wiz.page(0)
        cfg = basic._current_config() if basic else None
        code = f"{cfg.get('产品编号', '')} {basic._model.text().strip()}".strip() if cfg else ""
        self._label.setText(
            f"公司: {company}\n产品: {name}\n编号: {code}\n\n"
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
        cfg = self._basic._current_config()
        category = str((cfg or {}).get("产品类别") or "").strip()
        core = (self._basic._model.text() or "").strip()
        if not cfg:
            QMessageBox.warning(self, "失败", "请选择产品类别。")
            return
        prefix = str(cfg.get("产品编号") or "").strip()
        code = f"{prefix} {core}".strip()
        ingredients = self._ing.ingredients()
        try:
            from src.product_archive import ProductArchive
            from src.msds_database import MSDSDatabase, _default_record
            from src.formula_database import FormulaDatabase
            from src.product_code_service import validate_manual_code

            checked = validate_manual_code(company, cfg, code)
            if not checked.get("ok"):
                QMessageBox.warning(self, "失败", checked.get("error") or "编号无效")
                return
            name = (name or "").strip() or checked.get("chinese_name") or code
            arch = ProductArchive()
            ok, pid_or_err, rec = arch.register_product(
                company,
                category,
                code,
                display_name=name,
                english_name=checked.get("english_name") or "",
                config=cfg,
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
            msds_rec["MYH产品编号"] = checked.get("code") or code
            msds_rec["产品编号前缀"] = prefix
            msds_rec["产品型号"] = core
            msds_rec["产品英文名称"] = checked.get("english_name") or ""
            msds_rec["status"] = "draft"
            msds_db = MSDSDatabase()
            msds_db.add_record(msds_rec)
            if ingredients:
                fdb = FormulaDatabase()
                fdb.add_record({
                    "公司名称": company,
                    "产品名称": name,
                    "产品ID": product_id,
                    "产品类别": category,
                    "MYH产品编号": checked.get("code") or code,
                    "产品编号前缀": prefix,
                    "产品型号": core,
                    "产品英文名称": checked.get("english_name") or "",
                    "成分列表": ingredients,
                    "版本号": "1.0",
                })
            if self._main and hasattr(self._main, "load_msds_record"):
                rows = msds_db.get_by_product_id(product_id, company=company)
                if rows:
                    self._main.load_msds_record(rows[-1])
            QMessageBox.information(self, "成功", f"已创建产品 {product_id}")
        except Exception as e:
            QMessageBox.critical(self, "错误", str(e))


def show_new_product_wizard(parent=None) -> None:
    wiz = NewProductWizard(parent)
    wiz.exec()
