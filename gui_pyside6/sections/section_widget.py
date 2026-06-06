# -*- coding: utf-8 -*-
"""通用 MSDS 部分 Widget：标题 + 字段行 + 添加字段"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFrame,
    QScrollArea,
    QFileDialog,
    QMessageBox,
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont, QPixmap, QImage, QPainter

from ..widgets import AutoResizingTextEdit

# MSDS 各节默认字段定义
DEFAULT_FIELDS: Dict[int, List[str]] = {
    1: ["产品名称", "公司", "地址", "电话", "Email", "紧急联络信息"],
    2: ["紧急情况概述", "GHS危险性类别", "信号词", "标签要素", "GHS象形图", "危险性说明", "防范说明", "分类依据说明"],
    3: ["物质/混合物", "CAS号", "浓度", "成分信息"],
    4: ["吸入", "皮肤接触", "眼睛接触", "食入", "对保护施救者的忠告", "对医生的特别提示"],
    5: ["灭火方法和灭火剂", "特别危险性", "特殊灭火方法", "保护消防人员特殊的防护装备"],
    6: ["作业人员防护措施、防护装备和应急处置程序", "环境保护措施、泄露处置方法", "防止发生次生危害的预防措施"],
    7: ["操作处置", "储存"],
    8: ["工程控制", "职业接触限值", "个体防护设备", "呼吸系统防护", "眼睛防护", "手防护", "皮肤和身体防护", "特殊条件下的特殊防护措施"],
    9: ["外观", "气味", "pH值", "熔点", "沸点", "闪点", "密度", "溶解性"],
    10: ["稳定性", "危险反应性", "应避免的条件", "不相容的物质", "危险的分解产物"],
    11: [
        "急性毒性",
        "皮肤刺激或腐蚀",
        "眼睛刺激或腐蚀",
        "呼吸或皮肤过敏",
        "生殖细胞突变性",
        "致癌性",
        "生殖毒性",
        "特异性靶器官系统毒性一次接触",
        "特异性靶器官系统毒性反复接触",
        "吸入危害",
    ],
    12: ["生态毒性", "持久性和降解性", "生物累积性", "土壤中的迁移性"],
    13: ["废弃处置前应参阅法规", "废弃物的性质", "残余废弃物", "受污染的容器和包装"],
    14: [
        "UN编号",
        "运输名称",
        "运输危险类别",
        "包装类别",
        "包装标志",
        "IATA包装说明",
        "IMDG信息",
        "环境危害与海洋污染物",
        "运输注意事项",
        "运输分类",
        "包装组",
    ],
    15: ["适用法规"],
    16: ["参考文献", "编写和修订信息", "缩略语和首字母缩写", "免责申明"],
}


def get_default_fields(section_num: int) -> List[str]:
    return DEFAULT_FIELDS.get(section_num, [])


def _pixmap_from_pictogram_path(path: str, size: int = 48) -> Optional[QPixmap]:
    """从象形图路径（.svg 或 .png）加载为 QPixmap，供第二部分 GHS 象形图显示。"""
    p = Path(path)
    if not p.exists():
        return None
    if p.suffix.lower() == ".svg":
        try:
            from PySide6.QtSvg import QSvgRenderer
            r = QSvgRenderer(str(p))
            if not r.isValid():
                return None
            sz = r.defaultSize()
            if not sz.isValid():
                sz = QSize(200, 200)
            img = QImage(sz.width(), sz.height(), QImage.Format.Format_ARGB32)
            img.fill(0)
            painter = QPainter(img)
            r.render(painter)
            painter.end()
            pm = QPixmap.fromImage(img)
        except Exception:
            return None
    else:
        pm = QPixmap(str(p))
    if pm.isNull():
        return None
    return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def append_pictogram_cell(
    pictogram_container: QFrame,
    path: str,
    paths_list: List[str],
    thumb_size: int = 48,
) -> None:
    """
    在 GHS 象形图容器中追加「缩略图 + 删除」单元，并在 paths_list 末尾追加 path（仅当缩略图可加载时）。
    paths_list 通常即 pictogram_container.pictogram_paths（同一引用）。
    """
    path = (path or "").strip()
    if not path:
        return
    pix = _pixmap_from_pictogram_path(path, thumb_size)
    if pix is None or pix.isNull():
        return

    layout = pictogram_container.layout()
    if layout is None:
        layout = QHBoxLayout(pictogram_container)
        layout.setContentsMargins(0, 4, 0, 4)

    row = QWidget(pictogram_container)
    row_layout = QHBoxLayout(row)
    row_layout.setContentsMargins(0, 0, 6, 0)
    row_layout.setSpacing(4)

    lbl = QLabel(row)
    lbl.setPixmap(pix)
    row_layout.addWidget(lbl, 0)

    del_btn = QPushButton("删除", row)
    del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 2px 8px; font-size: 8pt;")
    del_btn.setCursor(Qt.PointingHandCursor)
    del_btn.setMaximumWidth(52)
    del_btn.setMaximumHeight(thumb_size + 4)
    row_layout.addWidget(del_btn, 0)

    setattr(row, "_pictogram_path", path)
    paths_list.append(path)

    def _on_delete() -> None:
        base = Path(getattr(row, "_pictogram_path", path) or "").name or (getattr(row, "_pictogram_path", path) or "")
        reply = QMessageBox.question(
            pictogram_container,
            "确认删除",
            f"确定要删除该 GHS 象形图吗？\n\n文件：{base}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        lay = pictogram_container.layout()
        if lay is None:
            return
        idx = -1
        for i in range(lay.count()):
            it = lay.itemAt(i)
            w = it.widget() if it else None
            if w is row:
                idx = i
                break
        if idx < 0:
            return
        p = str(getattr(row, "_pictogram_path", path) or "").strip()
        if idx < len(paths_list) and paths_list[idx] == p:
            paths_list.pop(idx)
        elif p in paths_list:
            paths_list.remove(p)
        lay.removeWidget(row)
        row.deleteLater()

    del_btn.clicked.connect(_on_delete)
    layout.addWidget(row)


class SectionWidget(QFrame):
    """通用部分：标题 + 字段列表（标签 + 输入 + 删除）+ 添加字段按钮"""

    def __init__(self, section_num: int, title: str, product_name: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.section_num = section_num
        self.title = title
        self.product_name = product_name
        self._fields: List[Dict[str, Any]] = []  # {"label": QLabel, "value": QLineEdit or QTextEdit, "row": QWidget}
        self.setObjectName(f"section_{section_num}")
        self._build_ui()

    def _build_ui(self):
        self.setStyleSheet("SectionWidget { background: white; border: 1px solid #e5e7eb; border-radius: 4px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)

        # 第一部分：标题行 + 右上角公司 Logo（与 GHS 标签设计器共用）
        self._logo_label: Optional[QLabel] = None
        if self.section_num == 1:
            header_row = QHBoxLayout()
            left_col = QVBoxLayout()
            main_title = QLabel("安全技术说明书")
            main_title.setStyleSheet("font-weight: bold; font-size: 14pt; color: #333;")
            left_col.addWidget(main_title)
            self._product_label = QLabel(self.product_name or "产品名称")
            self._product_label.setStyleSheet("font-size: 11pt; color: #333;")
            self._product_label.setAlignment(Qt.AlignCenter)
            left_col.addWidget(self._product_label)
            header_row.addLayout(left_col)
            header_row.addStretch()
            self._logo_label = QLabel()
            self._logo_label.setFixedSize(64, 48)
            self._logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._logo_label.setStyleSheet("background: #f1f5f9; border: 1px dashed #cbd5e1; border-radius: 4px;")
            self._logo_label.setText("(无)")
            header_row.addWidget(self._logo_label)
            layout.addLayout(header_row)
        else:
            main_title = QLabel("安全技术说明书")
            main_title.setStyleSheet("font-weight: bold; font-size: 14pt; color: #333;")
            layout.addWidget(main_title)
            self._product_label = QLabel(self.product_name or "产品名称")
            self._product_label.setStyleSheet("font-size: 11pt; color: #333;")
            self._product_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(self._product_label)

        # 部分标题（可由主窗口 _apply_theme_color 更新颜色）
        self._section_title = QLabel(self.title)
        self._section_title.setStyleSheet("font-weight: bold; font-size: 9pt; color: #333; margin-top: 10px;")
        layout.addWidget(self._section_title)

        # 字段区域（行 + 添加字段按钮）
        self._fields_layout = QVBoxLayout()
        self._fields_layout.setSpacing(8)
        layout.addLayout(self._fields_layout)

        # 添加默认字段
        for label_text in get_default_fields(self.section_num):
            self._add_field_row(label_text)

        # 添加字段按钮（始终在最后）
        self._add_btn = QPushButton("添加字段")
        self._add_btn.setStyleSheet(
            "background: #5D5CDE; color: white; border: none; padding: 8px 20px; border-radius: 4px; font-size: 9pt;"
        )
        self._add_btn.setCursor(Qt.PointingHandCursor)
        self._add_btn.clicked.connect(self._on_add_field)
        self._fields_layout.addWidget(self._add_btn)

    def set_product_name(self, name: str):
        self._product_label.setText(name or "产品名称")

    def set_logo_path(self, path: str) -> None:
        """更新第一部分右上角公司 Logo（与 GHS 标签设计器共用）。"""
        if not getattr(self, "_logo_label", None):
            return
        path = (path or "").strip()
        if not path or not Path(path).exists():
            self._logo_label.clear()
            self._logo_label.setText("(无)")
            self._logo_label.setStyleSheet("background: #f1f5f9; border: 1px dashed #cbd5e1; border-radius: 4px;")
            return
        try:
            pm = QPixmap(path)
            if pm.isNull():
                self._logo_label.setText("(无效)")
                return
            scaled = pm.scaled(60, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self._logo_label.setPixmap(scaled)
            self._logo_label.setText("")
            self._logo_label.setStyleSheet("")
        except Exception:
            self._logo_label.setText("(无效)")

    def set_theme_color(self, color_hex: str) -> None:
        """由主窗口颜色管理调用，更新部分标题颜色"""
        if hasattr(self, "_section_title") and self._section_title:
            self._section_title.setStyleSheet(
                "font-weight: bold; font-size: 9pt; color: %s; margin-top: 10px;" % (color_hex or "#333")
            )

    def _on_add_field(self):
        self._add_field_row("字段名称")

    def _add_field_row(self, label_text: str, insert_index: Optional[int] = None):
        row = QFrame()
        row.setStyleSheet("background: white;")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 4, 0, 4)

        pictogram_container = None
        # 第二部分 GHS象形图：图片占位容器（供主窗口 _fill_section2_pictograms 填充象形图），标签保持只读
        if self.section_num == 2 and (label_text == "GHS象形图" or label_text.replace("：", "").strip() == "GHS象形图"):
            label = QLabel(label_text + "：")
            label.setStyleSheet("font-weight: bold; font-size: 9pt; color: #374151; min-width: 120px;")
            label.setWordWrap(True)
            row_layout.addWidget(label)
            pictogram_container = QFrame()
            pictogram_container.setStyleSheet("background: white; min-height: 60px;")
            pictogram_container.pictogram_paths = []
            pic_layout = QHBoxLayout(pictogram_container)
            pic_layout.setContentsMargins(0, 4, 0, 4)
            row_layout.addWidget(pictogram_container, 1)
            add_btn = QPushButton("+")
            add_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 4px 8px; font-size: 8pt;")
            add_btn.setCursor(Qt.PointingHandCursor)
            add_btn.setToolTip("添加象形图")
            add_btn.clicked.connect(lambda: self._on_add_pictograms(pictogram_container))
            row_layout.addWidget(add_btn)
            value_widget = None  # 该行无文本输入，仅象形图
        else:
            # 其余字段：标签可编辑（QLineEdit）+ 冒号
            label = QLineEdit()
            label.setText(label_text)
            label.setPlaceholderText("字段名称")
            label.setStyleSheet("font-weight: bold; font-size: 9pt; color: #374151; min-width: 120px; padding: 2px;")
            row_layout.addWidget(label)
            row_layout.addWidget(QLabel("："))
            # 单行或多行文本框（use_multiline 时全部用 AutoResizingTextEdit，支持长文本自动增高）
            use_multiline = self.section_num not in (2,) or (self.section_num == 2 and "GHS象形图" not in label_text)
            if use_multiline:
                value_widget = AutoResizingTextEdit()
                value_widget.setPlaceholderText("请输入")
            else:
                value_widget = QLineEdit()
                value_widget.setPlaceholderText("请输入")
            value_widget.setStyleSheet("font-size: 9pt; padding: 4px;")
            row_layout.addWidget(value_widget, 1)

        up_btn = QPushButton("↑")
        up_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 4px 8px; font-size: 8pt;")
        up_btn.setCursor(Qt.PointingHandCursor)
        up_btn.setToolTip("上移")
        up_btn.clicked.connect(lambda: self._move_row_up(row))
        row_layout.addWidget(up_btn)
        down_btn = QPushButton("↓")
        down_btn.setStyleSheet("background: #64748b; color: white; border: none; padding: 4px 8px; font-size: 8pt;")
        down_btn.setCursor(Qt.PointingHandCursor)
        down_btn.setToolTip("下移")
        down_btn.clicked.connect(lambda: self._move_row_down(row))
        row_layout.addWidget(down_btn)
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("background: #dc2626; color: white; border: none; padding: 4px 10px; font-size: 8pt;")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self._remove_row(row))
        row_layout.addWidget(del_btn)

        pos = self._fields_layout.count() - 1 if insert_index is None else insert_index
        self._fields_layout.insertWidget(pos, row)  # 插入到“添加字段”按钮前或指定位置
        field_entry = {"label": label, "value": value_widget if pictogram_container is None else None, "row": row}
        if pictogram_container is not None:
            field_entry["pictogram_container"] = pictogram_container
        if insert_index is not None:
            self._fields.insert(insert_index, field_entry)
        else:
            self._fields.append(field_entry)

    def _on_add_pictograms(self, pictogram_container: QFrame) -> None:
        """打开文件对话框多选 PNG/SVG，追加到象形图容器并维护 pictogram_paths。"""
        project_root = Path(__file__).resolve().parent.parent.parent
        initial_dir = str(project_root / "pictograms") if (project_root / "pictograms").exists() else str(project_root)
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "选择象形图",
            initial_dir,
            "PNG/SVG (*.png *.svg);;PNG (*.png);;SVG (*.svg);;All (*.*)",
        )
        paths = [p for p in paths if p and Path(p).exists()]
        paths_list = getattr(pictogram_container, "pictogram_paths", None)
        if paths_list is None:
            pictogram_container.pictogram_paths = []
            paths_list = pictogram_container.pictogram_paths
        layout = pictogram_container.layout()
        if layout is None:
            layout = QHBoxLayout(pictogram_container)
            layout.setContentsMargins(0, 4, 0, 4)
        for path in paths:
            if len(paths_list) >= 12:
                break
            if path in paths_list:
                continue
            append_pictogram_cell(pictogram_container, path, paths_list, 48)

    def _remove_row(self, row: QFrame):
        for i, f in enumerate(self._fields):
            if f.get("row") == row:
                self._fields.pop(i)
                break
        self._fields_layout.removeWidget(row)
        row.deleteLater()

    def _move_row_up(self, row: QFrame):
        idx = next((i for i, f in enumerate(self._fields) if f.get("row") == row), -1)
        if idx <= 0:
            return
        self._fields[idx], self._fields[idx - 1] = self._fields[idx - 1], self._fields[idx]
        self._fields_layout.removeWidget(row)
        self._fields_layout.insertWidget(idx - 1, row)

    def _move_row_down(self, row: QFrame):
        idx = next((i for i, f in enumerate(self._fields) if f.get("row") == row), -1)
        if idx < 0 or idx >= len(self._fields) - 1:
            return
        self._fields[idx], self._fields[idx + 1] = self._fields[idx + 1], self._fields[idx]
        self._fields_layout.removeWidget(row)
        self._fields_layout.insertWidget(idx + 1, row)

    def collect_section_data(self) -> List[Dict[str, str]]:
        out = []
        for f in self._fields:
            w = f.get("value")
            if w is None:
                if self.section_num == 2 and f.get("pictogram_container"):
                    container = f["pictogram_container"]
                    paths = getattr(container, "pictogram_paths", []) or []
                    out.append({"label": "GHS象形图", "value": "\n".join(paths)})
                continue
            label_text = (f["label"].text() or "").replace("：", "").replace(":", "").strip()
            if isinstance(w, QLineEdit):
                value = w.text().strip()
            else:
                value = w.toPlainText().strip()
            if label_text and value:
                out.append({"label": label_text, "value": value})
        return out

    def load_section_data(self, section_data: List[Dict[str, str]]):
        # 清空现有字段行（保留“添加字段”按钮）
        while self._fields:
            f = self._fields.pop(0)
            self._fields_layout.removeWidget(f["row"])
            f["row"].deleteLater()
        # 按数据重建
        for item in section_data:
            label_text = item.get("label", "")
            value = item.get("value", "")
            self._add_field_row(label_text)
            if self._fields:
                f = self._fields[-1]
                w = f.get("value")
                if w is not None:
                    if isinstance(w, QLineEdit):
                        w.setText(value)
                    else:
                        w.setPlainText(value)
                elif self.section_num == 2 and f.get("pictogram_container") and (value or "").strip():
                    container = f["pictogram_container"]
                    raw_paths = [p.strip() for p in value.split("\n") if p.strip()]
                    layout = container.layout()
                    if layout is None:
                        layout = QHBoxLayout(container)
                        layout.setContentsMargins(0, 4, 0, 4)
                    loaded: List[str] = []
                    for path in raw_paths:
                        if not Path(path).exists():
                            continue
                        append_pictogram_cell(container, path, loaded, 48)
                    container.pictogram_paths = loaded
        # 若为空则恢复默认字段
        if not section_data:
            for label_text in get_default_fields(self.section_num):
                self._add_field_row(label_text)
        # 第二部分：确保 GHS象形图 行存在（供自动填写时显示象形图）
        if self.section_num == 2:
            has_pictogram = any(f.get("pictogram_container") for f in self._fields)
            if not has_pictogram:
                insert_idx = None
                for i, f in enumerate(self._fields):
                    lab = f.get("label")
                    txt = (lab.text() if hasattr(lab, "text") else "") or ""
                    if "标签要素" in txt.replace("：", "").replace(":", "").strip():
                        insert_idx = i + 1
                        break
                self._add_field_row("GHS象形图", insert_index=insert_idx)
