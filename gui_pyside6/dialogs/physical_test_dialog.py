# -*- coding: utf-8 -*-
"""混合物物理试验数据录入对话框。

这些字段不是 MSDS 第 9 节的常规物性描述，而是用于 GB 30000 物理危险
分类的混合物试验/实测输入。缺少试验数据时，分类引擎会保留为待确认，
不会根据成分类别并集自动生成物理危害。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


class PhysicalTestDialog(QDialog):
    def __init__(
        self,
        data: Optional[Dict[str, Any]] = None,
        product_name: str = "",
        parent: Optional[QWidget] = None,
        embedded: bool = False,
    ):
        super().__init__(parent)
        self._embedded = bool(embedded)
        if self._embedded:
            self.setWindowFlags(Qt.Widget)
            self.setModal(False)
        else:
            self.setWindowTitle("混合物试验数据（物理/毒理/生态）")
            self.resize(760, 760)
        self._data = dict(data or {})
        self._widgets: Dict[str, QWidget] = {}
        self._build_ui()
        self._load_data()

    # ------------------------------------------------------------------
    # widgets
    # ------------------------------------------------------------------
    def _line(self, key: str, placeholder: str = "") -> QLineEdit:
        w = QLineEdit()
        w.setPlaceholderText(placeholder)
        self._widgets[key] = w
        return w

    def _combo(self, key: str, items: List[Tuple[str, str]]) -> QComboBox:
        w = QComboBox()
        for label, value in items:
            w.addItem(label, value)
        self._widgets[key] = w
        return w

    def _check(self, key: str) -> QCheckBox:
        w = QCheckBox("是（有对应试验数据）")
        self._widgets[key] = w
        return w

    def _build_ui(self) -> None:
        main = QVBoxLayout(self)
        title = QLabel("混合物物理、毒理与生态试验数据")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        main.addWidget(title)
        hint = QLabel(
            "仅填写有试验或实测依据的项目；未填写不会被自动推断为“无危害”。"
            "混合物实测毒理/生态端点会优先于成分加和结果；闪点/初沸点也可从第 9 节读取，但本页填写值优先。"
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b;")
        main.addWidget(hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        form.setLabelAlignment(Qt.AlignRight)

        def add_group(title: str) -> QFormLayout:
            box = QGroupBox(title)
            lay = QFormLayout(box)
            form.addRow(box)
            return lay

        g = add_group("易燃性 / 加压气体")
        g.addRow("闪点 (℃)", self._line("flash_point_c", "例如 12"))
        g.addRow("初始沸点 (℃)", self._line("initial_boiling_point_c", "例如 78"))
        g.addRow("易燃气体类别", self._combo("flammable_gas_category", [("未填", ""), ("类别 1", "1"), ("类别 2", "2")]))
        g.addRow("爆炸下限 LFL (%)", self._line("lower_flame_limit", "可选；用于类别判断"))
        g.addRow("爆炸上限 UFL (%)", self._line("upper_flame_limit", "可选"))
        g.addRow("易燃固体类别", self._combo("flammable_solid_category", [("未填", ""), ("类别 1", "1"), ("类别 2", "2")]))
        g.addRow("气溶胶类别", self._combo("aerosol_category", [("未填", ""), ("类别 1", "1"), ("类别 2", "2"), ("类别 3", "3")]))
        g.addRow("加压气体状态", self._combo("gas_under_pressure", [
            ("未填", ""), ("压缩气体", "compressed"), ("液化气体", "liquefied"),
            ("溶解气体", "dissolved"), ("冷冻液化气体", "refrigerated"),
        ]))

        g = add_group("爆炸物 / 自反应 / 有机过氧化物")
        g.addRow("爆炸物项别", self._combo("explosive_division", [
            ("未填", ""), ("不稳定爆炸物", "unstable"),
            ("1.1", "1.1"), ("1.2", "1.2"), ("1.3", "1.3"),
            ("1.4", "1.4"), ("1.5", "1.5"), ("1.6", "1.6"),
        ]))
        g.addRow("爆炸物配装组", self._line("explosive_compatibility_group", "A–G；可选"))
        g.addRow("退敏爆炸物类别", self._combo("desensitized_explosive_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"), ("类别 3", "3"), ("类别 4", "4"),
        ]))
        g.addRow("自反应物质类别", self._combo("self_reactive_category", [
            ("未填", ""), ("A 型", "A"), ("B 型", "B"), ("C 型", "C"), ("D 型", "D"),
            ("E 型", "E"), ("F 型", "F"), ("G 型", "G"),
        ]))
        g.addRow("有机过氧化物类别", self._combo("organic_peroxide_category", [
            ("未填", ""), ("A 型", "A"), ("B 型", "B"), ("C 型", "C"), ("D 型", "D"),
            ("E 型", "E"), ("F 型", "F"), ("G 型", "G"),
        ]))

        g = add_group("氧化性 / 自燃 / 自热 / 遇水 / 金属腐蚀")
        g.addRow("氧化性形态", self._combo("oxidizing_form", [
            ("未填", ""), ("气体", "gas"), ("液体", "liquid"), ("固体", "solid"),
        ]))
        g.addRow("氧化性类别", self._combo("oxidizing_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"), ("类别 3", "3"),
        ]))
        g.addRow("自燃液体", self._check("pyrophoric_liquid"))
        g.addRow("自燃固体", self._check("pyrophoric_solid"))
        g.addRow("自热物质类别", self._combo("self_heating_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"),
        ]))
        g.addRow("遇水放出易燃气体类别", self._combo("water_reactive_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"), ("类别 3", "3"),
        ]))
        g.addRow("可能腐蚀金属", self._check("corrosive_to_metals"))

        g = add_group("混合物急性毒理 / 生态毒性实测")
        g.addRow("经口 LD50", self._line("mixture_ld50_oral", "例如 300 mg/kg"))
        g.addRow("经皮 LD50", self._line("mixture_ld50_dermal", "例如 1000 mg/kg"))
        g.addRow("吸入 LC50", self._line("mixture_lc50_inhalation", "例如 500 ppmV 或 2 mg/L"))
        g.addRow("吸入形态", self._combo("mixture_inhalation_form", [
            ("未填", ""), ("气体", "gas"), ("蒸气", "vapor"), ("粉尘/烟雾", "dust_mist"),
        ]))
        g.addRow("急性水生 EC50", self._line("mixture_ec50_acute", "例如 0.5 mg/L"))
        g.addRow("慢性水生 NOEC", self._line("mixture_noec_chronic", "例如 0.2 mg/L"))

        g = add_group("皮肤 / 眼试验")
        g.addRow("皮肤腐蚀类别", self._combo("mixture_skin_corr_category", [
            ("未填", ""), ("1A", "1A"), ("1B", "1B"), ("1C", "1C"),
        ]))
        g.addRow("皮肤刺激类别", self._combo("mixture_skin_irrit_category", [
            ("未填", ""), ("类别 2", "2"),
        ]))
        g.addRow("眼损伤类别", self._combo("mixture_eye_dam_category", [
            ("未填", ""), ("类别 1", "1"),
        ]))
        g.addRow("眼刺激类别", self._combo("mixture_eye_irrit_category", [
            ("未填", ""), ("类别 2", "2"),
        ]))

        g = add_group("其他健康危害试验")
        g.addRow("STOT SE 类别", self._combo("mixture_stot_se_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"), ("类别 3", "3"),
        ]))
        g.addRow("STOT RE 类别", self._combo("mixture_stot_re_category", [
            ("未填", ""), ("类别 1", "1"), ("类别 2", "2"),
        ]))
        g.addRow("皮肤致敏类别", self._combo("mixture_skin_sens_category", [
            ("未填", ""), ("1", "1"), ("1A", "1A"), ("1B", "1B"),
        ]))
        g.addRow("呼吸致敏类别", self._combo("mixture_resp_sens_category", [
            ("未填", ""), ("1", "1"), ("1A", "1A"), ("1B", "1B"),
        ]))
        g.addRow("致癌性类别", self._combo("mixture_carc_category", [
            ("未填", ""), ("1A", "1A"), ("1B", "1B"), ("2", "2"),
        ]))
        g.addRow("致突变性类别", self._combo("mixture_muta_category", [
            ("未填", ""), ("1A", "1A"), ("1B", "1B"), ("2", "2"),
        ]))
        g.addRow("生殖毒性类别", self._combo("mixture_repr_category", [
            ("未填", ""), ("1A", "1A"), ("1B", "1B"), ("2", "2"),
        ]))
        g.addRow("吸入危害类别", self._combo("mixture_aspiration_category", [
            ("未填", ""), ("类别 1", "1"),
        ]))

        g = add_group("数据来源与证据链")
        g.addRow("数据来源", self._line("source", "例如 混合物试验报告/实验室"))
        g.addRow("试验方法/标准", self._line("method", "例如 GB/T 21622"))
        g.addRow("试验日期", self._line("test_date", "YYYY-MM-DD；可选"))
        g.addRow("试验报告编号", self._line("report_id", "报告编号；可选"))
        g.addRow("实验室", self._line("laboratory", "实验室/检测机构；可选"))
        g.addRow("附件/报告路径", self._line("attachment_path", "本地 PDF/报告路径；可选"))
        g.addRow("备注", self._line("notes", "可选"))

        scroll.setWidget(content)
        main.addWidget(scroll, 1)

        if not self._embedded:
            self._buttons_container = QWidget()
            buttons = QHBoxLayout(self._buttons_container)
            buttons.setContentsMargins(0, 0, 0, 0)
            clear_btn = QPushButton("清空本页")
            clear_btn.clicked.connect(self._clear)
            buttons.addWidget(clear_btn)
            buttons.addStretch()
            box = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
            )
            box.button(QDialogButtonBox.StandardButton.Save).setText("保存到当前产品")
            box.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
            box.accepted.connect(self._on_save)
            box.rejected.connect(self.reject)
            buttons.addWidget(box)
            main.addWidget(self._buttons_container)

    # ------------------------------------------------------------------
    # load / save
    # ------------------------------------------------------------------
    def _load_data(self) -> None:
        for key, widget in self._widgets.items():
            value = self._data.get(key)
            if isinstance(widget, QLineEdit):
                widget.setText("" if value is None else str(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value) if value not in (None, "", 0, "0", "false", "False") else False)
            elif isinstance(widget, QComboBox):
                idx = widget.findData("" if value is None else str(value))
                widget.setCurrentIndex(idx if idx >= 0 else 0)

    def _clear(self) -> None:
        for key, widget in self._widgets.items():
            if isinstance(widget, QLineEdit):
                widget.clear()
            elif isinstance(widget, QCheckBox):
                widget.setChecked(False)
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(0)

    def _collect(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for key, widget in self._widgets.items():
            if isinstance(widget, QLineEdit):
                text = widget.text().strip()
                if text:
                    out[key] = text
            elif isinstance(widget, QCheckBox):
                if widget.isChecked():
                    out[key] = True
            elif isinstance(widget, QComboBox):
                val = str(widget.currentData() or "").strip()
                if val:
                    out[key] = val
        return out

    def _validate(self, data: Dict[str, Any]) -> Optional[str]:
        for key, label in (
            ("flash_point_c", "闪点"),
            ("initial_boiling_point_c", "初始沸点"),
            ("lower_flame_limit", "爆炸下限"),
            ("upper_flame_limit", "爆炸上限"),
        ):
            val = str(data.get(key) or "").strip()
            if not val:
                continue
            try:
                float(val.replace("℃", "").replace("°C", "").strip())
            except ValueError:
                return f"{label}必须是数字：{val}"
        compat = str(data.get("explosive_compatibility_group") or "").strip().upper()
        if compat and not re.fullmatch(r"[A-G]", compat):
            return "爆炸物配装组必须是 A–G 的单个字母，或留空"
        form = str(data.get("oxidizing_form") or "")
        cat = str(data.get("oxidizing_category") or "")
        if form and not cat:
            return "已选择氧化性形态，请同时选择氧化性类别"
        if cat and not form:
            return "已选择氧化性类别，请同时选择氧化性形态"
        lfl = str(data.get("lower_flame_limit") or "").strip()
        ufl = str(data.get("upper_flame_limit") or "").strip()
        if lfl and ufl:
            try:
                if float(lfl) > float(ufl):
                    return "爆炸下限不能大于爆炸上限"
            except ValueError:
                pass
        return None

    def collect_validated_data(self) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        data = self._collect()
        err = self._validate(data)
        if err:
            return None, err
        self._data = data
        return data, None

    def set_data(self, data: Optional[Dict[str, Any]]) -> None:
        self._data = dict(data or {})
        self._load_data()

    def _on_save(self) -> None:
        data = self._collect()
        err = self._validate(data)
        if err:
            QMessageBox.warning(self, "物理试验数据", err)
            return
        self._data = data
        self.accept()

    def get_data(self) -> Dict[str, Any]:
        return dict(self._data)


__all__ = ["PhysicalTestDialog"]
