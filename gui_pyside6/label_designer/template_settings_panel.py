# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 模板设置面板
内嵌模板列表、默认模板下拉、导入、打开目录
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QLabel,
    QPushButton,
    QGroupBox,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QInputDialog,
    QMenu,
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon

from .template_manager import (
    list_templates,
    delete_template,
    rename_template,
    export_template,
    import_template,
    get_default_template_id,
    set_default_template_id,
)


def _templates_base() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "ghs_templates"


class TemplateSettingsPanel(QWidget):
    """模板设置面板：内嵌列表、默认下拉、操作按钮"""

    def __init__(self, parent: Optional[QWidget] = None, on_load: Optional[Callable[[str], None]] = None):
        super().__init__(parent)
        self._on_load = on_load

        layout = QVBoxLayout(self)

        # 管理模板
        manage_grp = QGroupBox("管理模板")
        manage_layout = QVBoxLayout(manage_grp)
        self._list = QListWidget()
        self._list.setIconSize(QSize(64, 64))
        self._list.setMovement(QListWidget.Movement.Static)
        self._list.itemDoubleClicked.connect(self._on_double_click)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._on_context_menu)
        manage_layout.addWidget(self._list)
        self._count_label = QLabel("共 0 个模板")
        self._count_label.setStyleSheet("color: #666; font-size: 11px;")
        manage_layout.addWidget(self._count_label)
        layout.addWidget(manage_grp)

        # 默认模板
        default_grp = QGroupBox("默认模板")
        default_layout = QVBoxLayout(default_grp)
        self._default_combo = QComboBox()
        self._default_combo.currentIndexChanged.connect(self._on_default_changed)
        default_layout.addWidget(self._default_combo)
        layout.addWidget(default_grp)

        # 操作
        op_grp = QGroupBox("操作")
        op_layout = QHBoxLayout(op_grp)
        import_btn = QPushButton("导入模板")
        import_btn.clicked.connect(self._on_import)
        op_layout.addWidget(import_btn)
        open_dir_btn = QPushButton("打开模板目录")
        open_dir_btn.clicked.connect(self._on_open_dir)
        op_layout.addWidget(open_dir_btn)
        layout.addWidget(op_grp)

        layout.addStretch()
        self._refresh()

    def refresh(self) -> None:
        """刷新列表和默认下拉"""
        self._refresh()

    def _refresh(self) -> None:
        self._refresh_list()
        self._refresh_default_combo()

    def _refresh_list(self) -> None:
        self._list.clear()
        templates = list_templates()
        base = _templates_base()
        default_id = get_default_template_id()

        for t in templates:
            tid = t.get("id") or ""
            name = t.get("name") or "未命名"
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, {"id": tid, "name": name})

            thumb_path = base / tid / (t.get("thumbnail_path") or "thumbnail.png")
            if thumb_path.exists():
                pm = QPixmap(str(thumb_path))
                if not pm.isNull():
                    scaled = pm.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    item.setIcon(QIcon(scaled))

            if default_id and tid == default_id:
                item.setText(f"[默认] {name}")

            self._list.addItem(item)

        self._count_label.setText(f"共 {len(templates)} 个模板")

    def _refresh_default_combo(self) -> None:
        self._default_combo.blockSignals(True)
        self._default_combo.clear()
        self._default_combo.addItem("无", None)
        templates = list_templates()
        default_id = get_default_template_id()
        sel_idx = 0
        for i, t in enumerate(templates):
            tid = t.get("id") or ""
            name = t.get("name") or "未命名"
            self._default_combo.addItem(name, tid)
            if tid == default_id:
                sel_idx = i + 1
        self._default_combo.setCurrentIndex(sel_idx)
        self._default_combo.blockSignals(False)

    def _on_double_click(self, list_item: QListWidgetItem) -> None:
        data = list_item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        tid = data.get("id")
        if tid and self._on_load:
            self._on_load(tid)

    def _on_context_menu(self, pos) -> None:
        item = self._list.itemAt(pos)
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        tid = data.get("id")
        if not tid:
            return

        menu = QMenu(self)
        load_act = menu.addAction("加载到画布")
        load_act.triggered.connect(lambda: self._do_load(tid))

        default_id = get_default_template_id()
        if tid == default_id:
            unset_act = menu.addAction("取消默认模板")
            unset_act.triggered.connect(lambda: self._do_set_default(None))
        else:
            set_default_act = menu.addAction("设为默认模板")
            set_default_act.triggered.connect(lambda: self._do_set_default(tid))

        menu.addSeparator()
        rename_act = menu.addAction("重命名")
        rename_act.triggered.connect(lambda: self._do_rename(tid, item))
        export_act = menu.addAction("导出...")
        export_act.triggered.connect(lambda: self._do_export(tid))
        menu.addSeparator()
        delete_act = menu.addAction("删除")
        delete_act.triggered.connect(lambda: self._do_delete(tid, item))

        menu.exec(self._list.mapToGlobal(pos))

    def _do_load(self, tid: str) -> None:
        if self._on_load:
            self._on_load(tid)

    def _on_default_changed(self, index: int) -> None:
        tid = self._default_combo.currentData()
        set_default_template_id(tid)

    def _do_set_default(self, tid: Optional[str]) -> None:
        set_default_template_id(tid)
        self._refresh()

    def _do_rename(self, tid: str, list_item: QListWidgetItem) -> None:
        name, ok = QInputDialog.getText(self, "重命名", "模板名称:", text=list_item.text().replace("[默认] ", ""))
        if ok and name.strip():
            rename_template(tid, name.strip())
            self._refresh()

    def _do_export(self, tid: str) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出模板", "", "GHS 模板 (*.ghst);;All (*.*)")
        if not path:
            return
        try:
            export_template(tid, path)
            QMessageBox.information(self, "成功", f"已导出到：{path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败：{e}")

    def _do_delete(self, tid: str, list_item: QListWidgetItem) -> None:
        if QMessageBox.question(self, "确认", "确定要删除该模板吗？", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            delete_template(tid)
            self._list.takeItem(self._list.row(list_item))
            self._refresh_default_combo()
            self._count_label.setText(f"共 {len(list_templates())} 个模板")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"删除失败：{e}")

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入模板", "", "GHS 模板 (*.ghst);;All (*.*)")
        if not path:
            return
        try:
            import_template(path)
            self._refresh()
            QMessageBox.information(self, "成功", "模板已导入")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导入失败：{e}")

    def _on_open_dir(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        base = _templates_base()
        base.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(base)))
