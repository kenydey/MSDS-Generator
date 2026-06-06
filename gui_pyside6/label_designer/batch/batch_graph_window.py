# -*- coding: utf-8 -*-
"""
GHS 批量生成 - NodeGraphQt 配置窗口
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QMessageBox,
    QFileDialog,
    QWidget,
    QLabel,
    QFrame,
    QProgressDialog,
)
from PySide6.QtCore import Qt, QThread, Signal

# 节点类型标识（与 register_nodes 的类对应）；模板选择在元素选择之后
NODE_TYPES = [
    ("ghs_batch.nodes.MSDSSourceNode", "MSDS 数据源"),
    ("ghs_batch.nodes.FilterNode", "筛选"),
    ("ghs_batch.nodes.ElementSelectorNode", "元素选择"),
    ("ghs_batch.nodes.TemplateSelectorNode", "模板选择"),
    ("ghs_batch.nodes.OutputConfigNode", "输出配置"),
]


def _create_graph_dialog(parent: Optional[QWidget] = None) -> Optional[QDialog]:
    """创建 NodeGraphQt 图窗口。若 NodeGraphQt 未安装则返回 None。"""
    try:
        from NodeGraphQt import NodeGraph
    except ImportError:
        return None

    from .nodes import (
        MSDSSourceNode,
        FilterNode,
        ElementSelectorNode,
        TemplateSelectorNode,
        BranchNode,
        OutputConfigNode,
    )

    dlg = QDialog(parent)
    dlg.setWindowTitle("GHS 批量生成 - 流水线配置")
    dlg.setMinimumSize(1000, 700)
    dlg.resize(1200, 800)

    layout = QVBoxLayout(dlg)

    graph = NodeGraph()
    graph.register_nodes(
        [
            MSDSSourceNode,
            FilterNode,
            ElementSelectorNode,
            TemplateSelectorNode,
            BranchNode,
            OutputConfigNode,
        ]
    )

    # 顶部：添加节点工具栏
    tool_frame = QFrame()
    tool_layout = QHBoxLayout(tool_frame)
    tool_layout.addWidget(QLabel("添加节点："))
    _node_x = [0]

    def _add_node(node_type: str, label: str):
        try:
            pos = (_node_x[0], 0)
            _node_x[0] += 280
            graph.create_node(node_type, name=label, pos=pos)
        except Exception as e:
            QMessageBox.critical(dlg, "错误", f"添加节点失败：{e}")

    for node_type, label in NODE_TYPES:
        btn = QPushButton(f"添加 {label}")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        # clicked 发出 clicked(bool)：必须吸收 checked，否则会覆盖冻结的首参导致 create_node(False)
        btn.clicked.connect(
            lambda _checked=False, nt=node_type, lb=label: _add_node(nt, lb)
        )
        tool_layout.addWidget(btn)

    def _add_pipeline():
        try:
            positions = [(0, 0), (240, 0), (480, 0), (720, 0), (960, 0)]
            nodes = []
            for i, (node_type, label) in enumerate(NODE_TYPES):
                n = graph.create_node(node_type, name=label, pos=positions[i])
                nodes.append(n)
            # 连线：数据源→筛选→元素选择→模板选择→输出配置；数据源→输出(records)
            try:
                out_src = nodes[0].output(0)
                out_filt = nodes[1].output(0)
                out_sel = nodes[2].output(0)
                out_tpl = nodes[3].output(0)
                in_filt = nodes[1].input(0)
                in_sel = nodes[2].input(0)
                in_tpl = nodes[3].input(0)
                in_out0 = nodes[4].input(0)
                in_out1 = nodes[4].input(1)
                if out_src and in_filt:
                    out_src.connect_to(in_filt)
                if out_filt and in_sel:
                    out_filt.connect_to(in_sel)
                if out_sel and in_tpl:
                    out_sel.connect_to(in_tpl)
                if out_tpl and in_out1:
                    out_tpl.connect_to(in_out1)
                if out_src and in_out0:
                    out_src.connect_to(in_out0)
            except Exception:
                pass
            QMessageBox.information(dlg, "完成", "已添加流水线（数据源→筛选→元素选择→模板选择→输出配置）。请设置输出目录并选择 MSDS。")
        except Exception as e:
            QMessageBox.critical(dlg, "错误", f"一键添加流水线失败：{e}")

    pipeline_btn = QPushButton("一键添加流水线")
    pipeline_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    pipeline_btn.setStyleSheet("font-weight: bold;")
    pipeline_btn.clicked.connect(_add_pipeline)
    tool_layout.addWidget(pipeline_btn)
    tool_layout.addStretch()
    tool_layout.addWidget(QLabel("（无节点时请先点击「一键添加流水线」或上方按钮添加节点）"))
    layout.addWidget(tool_frame)

    graph_widget = graph.widget
    layout.addWidget(graph_widget)

    btn_layout = QHBoxLayout()
    btn_layout.addStretch()

    select_msds_btn = QPushButton("选择 MSDS")
    select_msds_btn.setCursor(Qt.CursorShape.PointingHandCursor)

    select_output_dir_btn = QPushButton("选择输出目录")
    select_output_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)

    exec_btn = QPushButton("执行批量生成")
    exec_btn.setStyleSheet("background: #059669; color: white; padding: 8px 24px;")
    exec_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel_btn = QPushButton("关闭")
    cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel_btn.clicked.connect(dlg.reject)

    def _on_select_msds():
        """打开 MSDS 选择器，将结果写入第一个 MSDS 数据源节点。"""
        from .msds_selector_dialog import show_msds_selector

        keys = show_msds_selector(dlg)
        if not keys:
            QMessageBox.information(dlg, "提示", "未选择任何 MSDS 记录。")
            return
        try:
            import json

            nodes = graph.all_nodes()
            src_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "MSDS 数据源"]
            if not src_nodes:
                QMessageBox.warning(dlg, "提示", "请先在图中添加一个“MSDS 数据源”节点。")
                return
            node = src_nodes[0]
            node.set_property("selected_keys", json.dumps(keys, ensure_ascii=False))
            node.set_property("selected_count", str(len(keys)))
            QMessageBox.information(dlg, "完成", f"已选择 {len(keys)} 条 MSDS 记录。")
        except Exception as e:
            QMessageBox.critical(dlg, "错误", f"写入 MSDS 选择结果失败：{e}")

    def _on_select_output_dir():
        """打开文件夹选择对话框，写入第一个输出配置节点的 output_dir。"""
        try:
            nodes = graph.all_nodes()
            out_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "输出配置"]
            if not out_nodes:
                QMessageBox.warning(dlg, "提示", "请先添加一个“输出配置”节点。")
                return
            node = out_nodes[0]
            start = node.get_property("output_dir") or ""
            path = QFileDialog.getExistingDirectory(dlg, "选择输出目录", start)
            if path:
                node.set_property("output_dir", path)
                QMessageBox.information(dlg, "完成", "已设置输出目录。")
        except Exception as e:
            QMessageBox.critical(dlg, "错误", f"设置输出目录失败：{e}")

    def _on_execute():
        from .batch_runner import run_batch

        class BatchWorker(QThread):
            finished_signal = Signal(bool, str)

            def run(self):
                result = run_batch(graph)
                if result is not None:
                    self.finished_signal.emit(result[0], result[1])
                else:
                    self.finished_signal.emit(False, "配置不完整，无法执行。")

        progress = QProgressDialog("正在生成 GHS 标签，请稍候…", None, 0, 0, dlg)
        progress.setWindowTitle("批量生成")
        progress.setMinimumDuration(0)
        progress.setModal(True)

        worker = BatchWorker(dlg)

        def _on_batch_done(ok: bool, msg: str):
            progress.close()
            if ok:
                QMessageBox.information(dlg, "完成", msg)
            else:
                QMessageBox.critical(dlg, "错误", msg)

        worker.finished_signal.connect(_on_batch_done)
        worker.start()
        progress.exec()

    select_msds_btn.clicked.connect(_on_select_msds)
    select_output_dir_btn.clicked.connect(_on_select_output_dir)
    exec_btn.clicked.connect(_on_execute)
    btn_layout.addWidget(select_msds_btn)
    btn_layout.addWidget(select_output_dir_btn)
    btn_layout.addWidget(exec_btn)
    btn_layout.addWidget(cancel_btn)
    layout.addLayout(btn_layout)

    dlg._graph = graph
    return dlg


class BatchGraphWindow:
    """批量生成配置窗口入口。"""

    @staticmethod
    def show(parent: Optional[QWidget] = None) -> bool:
        """显示 NodeGraphQt 配置窗口。返回 True 表示已打开，False 表示需安装依赖。"""
        dlg = _create_graph_dialog(parent)
        if dlg is None:
            QMessageBox.warning(
                parent,
                "依赖缺失",
                "请安装 NodeGraphQt-PySide6：\npip install NodeGraphQt-PySide6\n\n"
                "或从 GitHub 安装：\npip install git+https://github.com/C3RV1/NodeGraphQt-PySide6.git",
            )
            return False
        dlg.exec()
        return True
