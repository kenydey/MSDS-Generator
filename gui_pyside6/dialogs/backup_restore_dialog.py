# -*- coding: utf-8 -*-
"""备份与还原对话框：左侧分类，右侧勾选项目，支持 ZIP 备份与一键还原。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.backup_catalog import (
    API_ITEM_ID,
    CATEGORY_DESCRIPTIONS,
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    BackupItem,
    api_key_label,
    api_selection_id,
    build_catalog,
    format_size,
    measure_item,
    normalize_home,
    normalize_root,
)
from src.backup_service import (
    BackupCancelled,
    BackupManifest,
    BackupPasswordRequired,
    BackupResult,
    RestoreResult,
    create_backup,
    inspect_backup,
    restore_backup,
)

try:  # 密码保护为可选依赖
    import pyzipper  # type: ignore
except ImportError:  # pragma: no cover
    pyzipper = None


class BackupWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(bool, object, str)

    def __init__(
        self,
        item_ids: List[str],
        output_path: Path,
        *,
        project_root: Path,
        home: Path,
        include_bak: bool,
        password: Optional[str],
    ):
        super().__init__()
        self._item_ids = item_ids
        self._output_path = output_path
        self._root = project_root
        self._home = home
        self._include_bak = include_bak
        self._password = password
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            result = create_backup(
                self._item_ids,
                self._output_path,
                project_root=self._root,
                home=self._home,
                include_bak=self._include_bak,
                password=self._password,
                progress=self.progress.emit,
                cancel=lambda: self._cancel,
            )
        except BackupCancelled:
            self.done.emit(False, None, "已取消")
        except Exception as e:
            self.done.emit(False, None, str(e))
        else:
            self.done.emit(True, result, "")


class RestoreWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(bool, object, str)

    def __init__(
        self,
        backup_path: Path,
        selected_ids: List[str],
        *,
        project_root: Path,
        home: Path,
        password: Optional[str],
        clean_dirs: bool,
    ):
        super().__init__()
        self._backup_path = backup_path
        self._selected_ids = selected_ids
        self._root = project_root
        self._home = home
        self._password = password
        self._clean_dirs = clean_dirs
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            result = restore_backup(
                self._backup_path,
                self._selected_ids,
                project_root=self._root,
                home=self._home,
                password=self._password,
                clean_dirs=self._clean_dirs,
                safety_backup=True,
                progress=self.progress.emit,
                cancel=lambda: self._cancel,
            )
        except BackupCancelled:
            self.done.emit(False, None, "已取消")
        except Exception as e:
            self.done.emit(False, None, str(e))
        else:
            self.done.emit(True, result, "")


class BackupRestoreDialog(QDialog):
    """备份与还原主对话框。"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        project_root: Optional[Path] = None,
        home: Optional[Path] = None,
    ):
        super().__init__(parent)
        self._root = normalize_root(project_root)
        self._home = normalize_home(home)
        self._catalog: List[BackupItem] = build_catalog(self._root, self._home)
        self._stats: Dict[str, Any] = {}
        self._checked: Set[str] = set()
        self._restore_checked: Set[str] = set()
        self._mode = "backup"
        self._restore_manifest: Optional[BackupManifest] = None
        self._worker: Optional[QThread] = None
        self._progress_dialog: Optional[QProgressDialog] = None
        self._last_backup_dir: Optional[Path] = None
        self._build_ui()
        self._refresh_stats()
        self._reset_defaults()
        self._load_category(0)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.setWindowTitle("备份与还原")
        self.setMinimumSize(980, 620)
        self.resize(1120, 700)
        root = QVBoxLayout(self)
        root.setSpacing(10)

        title = QLabel("备份与还原")
        title.setStyleSheet("font-weight: bold; font-size: 14pt;")
        root.addWidget(title)

        body = QHBoxLayout()
        root.addLayout(body, 1)

        self._nav = QListWidget()
        self._nav.setFixedWidth(170)
        self._nav.currentRowChanged.connect(self._on_category_changed)
        body.addWidget(self._nav)

        right = QVBoxLayout()
        body.addLayout(right, 1)

        self._banner = QLabel("")
        self._banner.setWordWrap(True)
        self._banner.setStyleSheet(
            "background: #eff6ff; border: 1px solid #bfdbfe; padding: 8px; font-size: 9pt;"
        )
        right.addWidget(self._banner)

        self._hint = QLabel("")
        self._hint.setWordWrap(True)
        self._hint.setStyleSheet("color: #6b7280; font-size: 8pt;")
        right.addWidget(self._hint)

        toolbar = QHBoxLayout()
        self._select_all_btn = QPushButton("全选")
        self._select_none_btn = QPushButton("全不选")
        self._default_btn = QPushButton("恢复默认")
        for btn in (self._select_all_btn, self._select_none_btn, self._default_btn):
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(self._on_selection_button)
            toolbar.addWidget(btn)
        toolbar.addStretch()
        self._size_label = QLabel("")
        self._size_label.setStyleSheet("font-weight: bold; color: #2563eb;")
        toolbar.addWidget(self._size_label)
        right.addLayout(toolbar)

        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(["选择", "项目", "路径/说明", "大小", "状态"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.itemChanged.connect(self._on_item_changed)
        right.addWidget(self._table, 1)

        options = QHBoxLayout()
        self._include_bak = QCheckBox("包含自动备份文件（.bak）")
        self._clean_dirs = QCheckBox("清理当前目录中多余文件")
        self._encrypt = QCheckBox("密码保护（可选）")
        self._password_edit = QLineEdit()
        self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._password_edit.setPlaceholderText("密码")
        self._password_confirm = QLineEdit()
        self._password_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self._password_confirm.setPlaceholderText("确认密码")
        self._password_edit.setMaximumWidth(130)
        self._password_confirm.setMaximumWidth(130)
        self._encrypt.toggled.connect(self._on_encrypt_toggled)
        options.addWidget(self._include_bak)
        options.addWidget(self._clean_dirs)
        options.addWidget(self._encrypt)
        options.addWidget(self._password_edit)
        options.addWidget(self._password_confirm)
        options.addStretch()
        right.addLayout(options)

        buttons = QHBoxLayout()
        self._backup_btn = QPushButton("备份选中项…")
        self._backup_btn.setStyleSheet(
            "background: #2563eb; color: white; border: none; padding: 9px 18px;"
        )
        self._backup_btn.clicked.connect(self._on_backup)
        self._open_btn = QPushButton("从备份还原…")
        self._open_btn.setStyleSheet(
            "background: #0d9488; color: white; border: none; padding: 9px 18px;"
        )
        self._open_btn.clicked.connect(self._on_open_backup)
        self._restore_btn = QPushButton("还原选中项")
        self._restore_btn.setStyleSheet(
            "background: #dc2626; color: white; border: none; padding: 9px 18px;"
        )
        self._restore_btn.clicked.connect(self._on_restore)
        self._restore_all_btn = QPushButton("一键还原全部")
        self._restore_all_btn.setStyleSheet(
            "background: #b91c1c; color: white; border: none; padding: 9px 18px;"
        )
        self._restore_all_btn.clicked.connect(self._on_restore_all)
        self._exit_restore_btn = QPushButton("退出还原")
        self._exit_restore_btn.setStyleSheet(
            "background: #64748b; color: white; border: none; padding: 9px 18px;"
        )
        self._exit_restore_btn.clicked.connect(self._on_exit_restore)
        self._close_btn = QPushButton("关闭")
        self._close_btn.setStyleSheet(
            "background: #6b7280; color: white; border: none; padding: 9px 18px;"
        )
        self._close_btn.clicked.connect(self.accept)
        for btn in (
            self._backup_btn,
            self._open_btn,
            self._restore_btn,
            self._restore_all_btn,
            self._exit_restore_btn,
            self._close_btn,
        ):
            btn.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(btn)
        buttons.addStretch()
        right.addLayout(buttons)

        self._update_mode_ui()

    def _refresh_stats(self) -> None:
        self._stats = {
            item.id: measure_item(item, self._root, self._home)
            for item in self._catalog
        }
        self._rebuild_nav()

    def _rebuild_nav(self) -> None:
        current = self._nav.currentRow()
        self._nav.blockSignals(True)
        self._nav.clear()
        for category in CATEGORY_ORDER:
            items = [i for i in self._catalog if i.category == category]
            if category == "api":
                item = next((i for i in items if i.id == API_ITEM_ID), None)
                count = len(item.keys) if item else 0
            elif self._mode == "restore" and self._restore_manifest:
                if category == "api":
                    count = sum(
                        len(e.keys)
                        for e in self._restore_manifest.entries
                        if e.category == category
                    )
                else:
                    count = len(
                        [e for e in self._restore_manifest.entries if e.category == category]
                    )
            else:
                count = len(items)
            self._nav.addItem(f"{CATEGORY_LABELS[category]}  ({count})")
        if 0 <= current < self._nav.count():
            self._nav.setCurrentRow(current)
        elif self._nav.count():
            self._nav.setCurrentRow(0)
        self._nav.blockSignals(False)

    def _current_category(self) -> str:
        row = self._nav.currentRow()
        if row < 0 or row >= len(CATEGORY_ORDER):
            return CATEGORY_ORDER[0]
        return CATEGORY_ORDER[row]

    def _load_category(self, index: int) -> None:
        if index < 0:
            return
        self._refresh_table()
        self._update_mode_ui()

    def _on_category_changed(self, index: int) -> None:
        self._load_category(index)

    def _refresh_table(self) -> None:
        category = self._current_category()
        self._table.blockSignals(True)
        self._table.setRowCount(0)
        rows: List[Dict[str, Any]] = []
        if self._mode == "restore" and self._restore_manifest:
            rows = self._restore_rows(category)
        else:
            rows = self._backup_rows(category)
        if not rows:
            placeholder = (
                "该分类下没有可还原项目"
                if self._mode == "restore"
                else "该分类下没有可备份项目"
            )
            self._table.setRowCount(1)
            item = QTableWidgetItem("")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._table.setItem(0, 0, item)
            self._table.setItem(0, 1, QTableWidgetItem(placeholder))
            self._table.setItem(0, 2, QTableWidgetItem(""))
            self._table.setItem(0, 3, QTableWidgetItem(""))
            self._table.setItem(0, 4, QTableWidgetItem(""))
        else:
            self._table.setRowCount(len(rows))
            for row, data in enumerate(rows):
                sid = data["id"]
                check_item = QTableWidgetItem("")
                selected = sid in (self._restore_checked if self._mode == "restore" else self._checked)
                if data.get("selectable", True):
                    check_item.setFlags(
                        Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
                    )
                    check_item.setCheckState(
                        Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked
                    )
                else:
                    check_item.setFlags(Qt.ItemFlag.NoItemFlags)
                check_item.setData(Qt.ItemDataRole.UserRole, sid)
                self._table.setItem(row, 0, check_item)
                for col, key in enumerate(("label", "path", "size", "status"), start=1):
                    value = str(data.get(key) or "")
                    item = QTableWidgetItem(value)
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    if col == 3:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self._table.setItem(row, col, item)
        self._table.blockSignals(False)
        self._update_size_label()

    def _backup_rows(self, category: str) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for item in self._catalog:
            if item.category != category:
                continue
            if item.kind == "env":
                keys = item.keys
                if not keys:
                    rows.append({
                        "id": item.id,
                        "label": item.label,
                        "path": ".env（未配置任何 Key）",
                        "size": "—",
                        "status": "未配置",
                        "selectable": False,
                    })
                    continue
                for key in keys:
                    sid = api_selection_id(key)
                    rows.append({
                        "id": sid,
                        "label": api_key_label(key),
                        "path": ".env",
                        "size": "—",
                        "status": "已配置",
                        "selectable": True,
                    })
                continue
            stat = self._stats.get(item.id)
            exists = bool(stat and stat.exists)
            if item.kind == "dir":
                size = format_size(stat.size) if exists else "—"
                count = f"{stat.file_count} 个文件" if exists else "不存在"
                status = "目录" if exists else "不存在"
            else:
                size = format_size(stat.size) if exists else "—"
                count = ""
                status = "存在" if exists else "不存在"
            path_text = item.relative_path
            if count:
                path_text += f"（{count}）"
            if item.note:
                path_text += f"（{item.note}）"
            rows.append({
                "id": item.id,
                "label": item.label,
                "path": path_text,
                "size": size,
                "status": status,
                "selectable": exists,
            })
        return rows

    def _restore_rows(self, category: str) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        if not self._restore_manifest:
            return rows
        for entry in self._restore_manifest.entries:
            if entry.category != category:
                continue
            if entry.id == API_ITEM_ID:
                for key in entry.keys:
                    rows.append({
                        "id": api_selection_id(key),
                        "label": api_key_label(key),
                        "path": ".env",
                        "size": "—",
                        "status": "备份中有",
                        "selectable": True,
                    })
                continue
            rows.append({
                "id": entry.id,
                "label": entry.label,
                "path": entry.relative_path,
                "size": format_size(entry.size),
                "status": "备份中存在",
                "selectable": True,
            })
        return rows

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        if not sid:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        target = self._restore_checked if self._mode == "restore" else self._checked
        if checked:
            target.add(str(sid))
        else:
            target.discard(str(sid))
        self._update_size_label()

    def _on_selection_button(self) -> None:
        sender = self.sender()
        if sender is self._select_all_btn:
            self._set_visible_check(True)
        elif sender is self._select_none_btn:
            self._set_visible_check(False)
        else:
            self._reset_defaults()
            self._refresh_table()

    def _set_visible_check(self, checked: bool) -> None:
        target = self._restore_checked if self._mode == "restore" else self._checked
        self._table.blockSignals(True)
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if not item or not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                continue
            sid = item.data(Qt.ItemDataRole.UserRole)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            if sid:
                if checked:
                    target.add(str(sid))
                else:
                    target.discard(str(sid))
        self._table.blockSignals(False)
        self._update_size_label()

    def _reset_defaults(self) -> None:
        self._checked.clear()
        for item in self._catalog:
            if item.kind == "env":
                if item.default_selected:
                    for key in item.keys:
                        self._checked.add(api_selection_id(key))
            elif item.default_selected:
                stat = self._stats.get(item.id)
                if stat and stat.exists:
                    self._checked.add(item.id)

    def _update_size_label(self) -> None:
        if self._mode == "restore" and self._restore_manifest:
            ids = self._restore_checked
            total = 0
            count = 0
            for entry in self._restore_manifest.entries:
                if entry.id == API_ITEM_ID:
                    keys = [k for k in entry.keys if api_selection_id(k) in ids]
                    if keys:
                        total += entry.size
                        count += len(keys)
                elif entry.id in ids:
                    total += entry.size
                    count += 1
            self._size_label.setText(f"已选 {count} 项，约 {format_size(total)}")
            return
        total = 0
        count = 0
        for item in self._catalog:
            if item.kind == "env":
                keys = [k for k in item.keys if api_selection_id(k) in self._checked]
                if keys:
                    stat = self._stats.get(item.id)
                    total += stat.size if stat else 0
                    count += len(keys)
            elif item.id in self._checked:
                stat = self._stats.get(item.id)
                if stat and stat.exists:
                    total += stat.size
                    count += 1
        self._size_label.setText(f"已选 {count} 项，约 {format_size(total)}")

    def _update_mode_ui(self) -> None:
        category = self._current_category()
        self._hint.setText(CATEGORY_DESCRIPTIONS.get(category, ""))
        if self._mode == "restore" and self._restore_manifest:
            m = self._restore_manifest
            self._banner.setText(
                f"还原模式：{m.path.name}　创建时间：{m.created_at or '未知'}　"
                f"共 {len(m.entries)} 项　约 {format_size(m.total_size)}"
            )
            self._backup_btn.setVisible(False)
            self._open_btn.setVisible(False)
            self._restore_btn.setVisible(True)
            self._restore_all_btn.setVisible(True)
            self._exit_restore_btn.setVisible(True)
            self._include_bak.setVisible(False)
            self._clean_dirs.setVisible(True)
            self._encrypt.setVisible(False)
            self._password_edit.setVisible(False)
            self._password_confirm.setVisible(False)
        else:
            self._banner.setText(
                "备份模式：勾选需要备份的项目，生成 ZIP 备份文件；还原时选择备份文件即可。"
            )
            self._backup_btn.setVisible(True)
            self._open_btn.setVisible(True)
            self._restore_btn.setVisible(False)
            self._restore_all_btn.setVisible(False)
            self._exit_restore_btn.setVisible(False)
            self._include_bak.setVisible(True)
            self._clean_dirs.setVisible(False)
            self._encrypt.setVisible(True)
            on = self._encrypt.isChecked()
            self._password_edit.setVisible(on)
            self._password_confirm.setVisible(on)
        self._rebuild_nav()

    def _on_encrypt_toggled(self, checked: bool) -> None:
        self._password_edit.setVisible(checked)
        self._password_confirm.setVisible(checked)

    # ------------------------------------------------------------------
    # 备份
    # ------------------------------------------------------------------
    def _on_backup(self) -> None:
        if not self._checked:
            QMessageBox.warning(self, "提示", "请先勾选需要备份的项目。")
            return
        default_dir = self._last_backup_dir or self._default_backup_dir()
        default_name = f"MSDS_Backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "保存备份文件",
            str(Path(default_dir) / default_name),
            "ZIP 备份 (*.zip);;All (*.*)",
        )
        if not path:
            return
        output = Path(path)
        if output.suffix.lower() != ".zip":
            output = output.with_suffix(".zip")
        self._last_backup_dir = output.parent

        password: Optional[str] = None
        if self._encrypt.isChecked():
            pwd = self._password_edit.text()
            confirm = self._password_confirm.text()
            if not pwd:
                QMessageBox.warning(self, "提示", "请输入密码。")
                return
            if pwd != confirm:
                QMessageBox.warning(self, "提示", "两次输入的密码不一致。")
                return
            if pyzipper is None:
                QMessageBox.warning(
                    self,
                    "缺少依赖",
                    "密码保护需要 pyzipper。\n请运行：pip install pyzipper",
                )
                return
            password = pwd

        self._start_worker(
            BackupWorker(
                list(self._checked),
                output,
                project_root=self._root,
                home=self._home,
                include_bak=self._include_bak.isChecked(),
                password=password,
            ),
            "正在备份...",
            self._on_backup_done,
        )

    def _on_backup_done(self, ok: bool, payload: Any, error: str) -> None:
        if not ok:
            if error != "已取消":
                QMessageBox.critical(self, "备份失败", error)
            return
        result: BackupResult = payload
        msg = (
            f"备份完成。\n\n文件：{result.path}\n"
            f"项目：{result.item_count} 项　文件：{result.file_count} 个\n"
            f"大小：{format_size(result.total_size)}"
        )
        if result.encrypted:
            msg += "\n\n已启用密码保护。"
        if result.warnings:
            msg += "\n\n注意：\n" + "\n".join(result.warnings[:8])
        QMessageBox.information(self, "备份完成", msg)
        self._refresh_stats()
        self._refresh_table()

    # ------------------------------------------------------------------
    # 还原
    # ------------------------------------------------------------------
    def _on_open_backup(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择备份文件",
            str(self._last_backup_dir or self._default_backup_dir()),
            "ZIP 备份 (*.zip);;All (*.*)",
        )
        if not path:
            return
        backup_path = Path(path)
        password: Optional[str] = None
        manifest: Optional[BackupManifest] = None
        for _attempt in range(3):
            try:
                manifest = inspect_backup(backup_path, password=password)
                break
            except BackupPasswordRequired:
                pwd, ok = QInputDialog.getText(
                    self, "需要密码", "该备份已加密，请输入密码：", QLineEdit.EchoMode.Password
                )
                if not ok:
                    return
                password = pwd
            except Exception as e:
                if "pyzipper" in str(e):
                    QMessageBox.warning(
                        self,
                        "缺少依赖",
                        "该备份已加密，需要 pyzipper 才能读取。\n"
                        "请运行：pip install pyzipper",
                    )
                    return
                if password and "密码" in str(e):
                    QMessageBox.warning(self, "密码错误", "密码不正确，请重新输入。")
                    password = None
                    continue
                QMessageBox.critical(self, "无法读取备份", str(e))
                return
        if manifest is None:
            QMessageBox.critical(self, "无法读取备份", "密码错误或备份文件损坏。")
            return
        self._restore_manifest = manifest
        self._restore_password = password
        self._last_backup_dir = backup_path.parent
        self._restore_checked = set()
        for entry in manifest.entries:
            if entry.id == API_ITEM_ID:
                for key in entry.keys:
                    self._restore_checked.add(api_selection_id(key))
            else:
                self._restore_checked.add(entry.id)
        self._mode = "restore"
        self._refresh_stats()
        self._update_mode_ui()
        self._refresh_table()

    def _on_restore(self) -> None:
        if not self._restore_manifest or not self._restore_checked:
            QMessageBox.warning(self, "提示", "请先勾选需要还原的项目。")
            return
        self._confirm_and_restore(list(self._restore_checked))

    def _on_restore_all(self) -> None:
        if not self._restore_manifest:
            return
        ids: List[str] = []
        for entry in self._restore_manifest.entries:
            if entry.id == API_ITEM_ID:
                ids.extend(api_selection_id(k) for k in entry.keys)
            else:
                ids.append(entry.id)
        self._restore_checked = set(ids)
        self._refresh_table()
        self._confirm_and_restore(ids)

    def _confirm_and_restore(self, ids: List[str]) -> None:
        reply = QMessageBox.question(
            self,
            "确认还原",
            f"将还原 {len(ids)} 个选中项。\n\n"
            "还原前会自动备份当前数据；还原完成后建议重启应用。\n"
            f"{'目录将清理当前多余文件。' if self._clean_dirs.isChecked() else '目录采用合并覆盖，保留当前多余文件。'}\n\n"
            "确定继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._start_worker(
            RestoreWorker(
                self._restore_manifest.path,
                ids,
                project_root=self._root,
                home=self._home,
                password=getattr(self, "_restore_password", None),
                clean_dirs=self._clean_dirs.isChecked(),
            ),
            "正在还原...",
            self._on_restore_done,
        )

    def _on_restore_done(self, ok: bool, payload: Any, error: str) -> None:
        if not ok:
            if error != "已取消":
                QMessageBox.critical(self, "还原失败", error)
            return
        result: RestoreResult = payload
        msg = f"还原完成，已还原 {len(result.restored_ids)} 项。"
        if result.restored_keys:
            msg += f"\n已更新 API Key：{', '.join(result.restored_keys)}"
        if result.safety_backup:
            msg += f"\n\n还原前安全备份：{result.safety_backup}"
        if result.warnings:
            msg += "\n\n注意：\n" + "\n".join(result.warnings[:8])
        msg += "\n\n建议重启应用，使所有数据库重新加载。"
        QMessageBox.information(self, "还原完成", msg)
        self._refresh_stats()
        self._refresh_table()

    def _on_exit_restore(self) -> None:
        self._mode = "backup"
        self._restore_manifest = None
        self._restore_password = None
        self._restore_checked.clear()
        self._refresh_stats()
        self._update_mode_ui()
        self._refresh_table()

    # ------------------------------------------------------------------
    # 公共
    # ------------------------------------------------------------------
    def _default_backup_dir(self) -> Path:
        docs = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        base = Path(docs) if docs else Path.home()
        target = base / "MSDS备份"
        try:
            target.mkdir(parents=True, exist_ok=True)
        except Exception:
            target = Path.home() / "MSDS备份"
            target.mkdir(parents=True, exist_ok=True)
        return target

    def _start_worker(self, worker: QThread, title: str, done_callback) -> None:
        if self._worker is not None:
            QMessageBox.information(self, "提示", "已有备份/还原任务正在进行。")
            return
        self._worker = worker
        self._done_callback = done_callback
        self._set_busy(True)
        self._progress_dialog = QProgressDialog(title, "取消", 0, 0, self)
        self._progress_dialog.setWindowTitle("请稍候")
        self._progress_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._progress_dialog.setMinimumDuration(0)
        self._progress_dialog.canceled.connect(worker.cancel)
        worker.progress.connect(self._on_progress)
        worker.done.connect(self._on_worker_done)
        self._progress_dialog.show()
        worker.start()

    def _on_progress(self, done: int, total: int, name: str) -> None:
        if self._progress_dialog:
            if total > 0:
                self._progress_dialog.setMaximum(total)
            self._progress_dialog.setValue(done)
            self._progress_dialog.setLabelText(f"{name}\n{done}/{total}")

    def _on_worker_done(self, ok: bool, payload: Any, error: str) -> None:
        if self._progress_dialog:
            self._progress_dialog.close()
            self._progress_dialog = None
        worker = self._worker
        self._worker = None
        self._set_busy(False)
        if worker:
            worker.wait(1000)
            worker.deleteLater()
        callback = getattr(self, "_done_callback", None)
        if callback:
            callback(ok, payload, error)

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self._nav,
            self._table,
            self._backup_btn,
            self._open_btn,
            self._restore_btn,
            self._restore_all_btn,
            self._exit_restore_btn,
            self._close_btn,
            self._select_all_btn,
            self._select_none_btn,
            self._default_btn,
            self._include_bak,
            self._clean_dirs,
            self._encrypt,
            self._password_edit,
            self._password_confirm,
        ):
            widget.setEnabled(not busy)

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            QMessageBox.information(self, "提示", "备份/还原任务进行中，请等待完成或取消。")
            event.ignore()
            return
        super().closeEvent(event)
