# -*- coding: utf-8 -*-
"""Windows 客户端：服务器连接、远程状态和离线冲突处理对话框。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTextEdit, QVBoxLayout,
)


class ServerConnectionDialog(QDialog):
    def __init__(self, main_window=None, parent=None):
        super().__init__(parent if parent is not None else main_window)
        self._main = main_window
        self.setWindowTitle("服务器连接与远程状态")
        self.resize(620, 520)
        root = QVBoxLayout(self)

        form_box = QGroupBox("服务器连接（HTTPS API）")
        form = QFormLayout(form_box)
        self._server_edit = QLineEdit()
        self._server_edit.setPlaceholderText("https://msds.example.com:18443")
        self._user_edit = QLineEdit()
        self._password_edit = QLineEdit()
        self._password_edit.setEchoMode(QLineEdit.Password)
        self._verify_cb = QCheckBox("校验 HTTPS 证书（生产环境请保持勾选）")
        self._verify_cb.setChecked(True)
        form.addRow("服务器地址", self._server_edit)
        form.addRow("用户名", self._user_edit)
        form.addRow("密码", self._password_edit)
        form.addRow("", self._verify_cb)
        self._connect_btn = QPushButton("测试并连接")
        self._connect_btn.clicked.connect(self._on_connect)
        self._disconnect_btn = QPushButton("断开服务器（切换本地模式）")
        self._disconnect_btn.clicked.connect(self._on_disconnect)
        btn_row = QHBoxLayout()
        btn_row.addWidget(self._connect_btn)
        btn_row.addWidget(self._disconnect_btn)
        form.addRow("", btn_row)
        root.addWidget(form_box)

        status_box = QGroupBox("远程状态")
        sl = QVBoxLayout(status_box)
        self._status_label = QLabel()
        self._status_label.setWordWrap(True)
        sl.addWidget(self._status_label)
        self._refresh_btn = QPushButton("刷新状态")
        self._refresh_btn.clicked.connect(self._refresh_status)
        sl.addWidget(self._refresh_btn)
        root.addWidget(status_box)

        conflict_box = QGroupBox("离线/冲突队列")
        cl = QVBoxLayout(conflict_box)
        cl.addWidget(QLabel("以下文档在本地有未同步或冲突版本；不会覆盖服务器，请选择处理方式。"))
        self._conflict_combo = QComboBox()
        cl.addWidget(self._conflict_combo)
        row = QHBoxLayout()
        self._pull_btn = QPushButton("采用服务器版本（放弃本地更改）")
        self._pull_btn.clicked.connect(lambda: self._resolve("pull"))
        self._push_btn = QPushButton("用本地版本覆盖服务器")
        self._push_btn.clicked.connect(lambda: self._resolve("push"))
        row.addWidget(self._pull_btn)
        row.addWidget(self._push_btn)
        cl.addLayout(row)
        root.addWidget(conflict_box)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        root.addWidget(close_btn)
        self._load_config()
        self._refresh_status()

    def _load_config(self):
        from src import remote_backend
        cfg = remote_backend.get_connection_config()
        self._server_edit.setText(str(cfg.get("server") or ""))
        self._user_edit.setText(str(cfg.get("username") or ""))
        self._verify_cb.setChecked(bool(cfg.get("verify", True)))

    def _refresh_status(self):
        from src import remote_backend
        st = remote_backend.get_status()
        if st["enabled"]:
            text = f"远程模式：{st['username']} @ {st['server']}\n"
            text += "网络状态：在线" if st["online"] else "网络状态：离线（使用本地缓存）"
            if st["last_error"]:
                text += f"\n最近信息：{st['last_error']}"
        else:
            text = "当前为本地模式：读写本地 JSON 文件。配置服务器连接后，原有数据窗口将自动使用远程文档 API。"
        self._status_label.setText(text)
        self._conflict_combo.clear()
        for name in st.get("pending_conflicts", []):
            self._conflict_combo.addItem(name)
        has = self._conflict_combo.count() > 0
        self._pull_btn.setEnabled(has)
        self._push_btn.setEnabled(has)
        self._disconnect_btn.setEnabled(st["enabled"])
        if self._main is not None and hasattr(self._main, "_update_remote_status"):
            self._main._update_remote_status()

    def _on_connect(self):
        from src import remote_backend
        from src.remote_api_client import RemoteAPIError, RemoteMSDSClient
        server = self._server_edit.text().strip()
        username = self._user_edit.text().strip()
        password = self._password_edit.text()
        if not server or not username or not password:
            QMessageBox.warning(self, "提示", "请填写服务器地址、用户名和密码。")
            return
        verify = self._verify_cb.isChecked()
        try:
            client = RemoteMSDSClient(server, verify=verify, timeout=20)
            data = client.login(username, password)
        except Exception as exc:
            QMessageBox.critical(self, "连接失败", f"无法连接服务器：{exc}")
            return
        remote_backend.save_connection(server, client.token, data["user"]["username"], verify=verify)
        # 清空旧密码；让下一次数据访问从服务器加载
        self._password_edit.clear()
        QMessageBox.information(self, "连接成功", "已保存服务器连接。重新打开各数据窗口后将使用远程数据。")
        self._refresh_status()

    def _on_disconnect(self):
        if QMessageBox.question(self, "断开服务器", "确认切换为本地模式？未同步的冲突版本会保留在本地缓存中。") != QMessageBox.Yes:
            return
        from src import remote_backend
        remote_backend.clear_connection()
        self._refresh_status()

    def _resolve(self, strategy: str):
        name = self._conflict_combo.currentText()
        if not name:
            return
        if strategy == "push":
            if QMessageBox.question(
                self, "覆盖确认",
                f"确认用本地待提交版本覆盖服务器上的 {name}？此操作会覆盖服务器当前内容。",
            ) != QMessageBox.Yes:
                return
        try:
            from src import remote_backend
            result = remote_backend.resolve_conflict(name, strategy)
            QMessageBox.information(self, "处理完成", f"{name} 已采用{'服务器' if strategy == 'pull' else '本地'}版本（revision {result['revision']}）。")
        except Exception as exc:
            QMessageBox.critical(self, "处理失败", str(exc))
        self._refresh_status()
