# -*- coding: utf-8 -*-
"""
GHS 批量生成 - 批处理执行器
解析图拓扑，收集配置，调用 ReportLab 渲染
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import re


def _sanitize_filename(s: str) -> str:
    """非法字符替换为下划线"""
    return re.sub(r'[<>:"/\\|?*]', "_", (s or "").strip())


def _make_output_filename(product_name: str, version: str, date_str: str) -> str:
    """命名规则：产品名称_版本号_GHS标签_日期"""
    return f"{_sanitize_filename(product_name)}_{_sanitize_filename(version)}_GHS标签_{date_str}.pdf"


def _parse_template_id_from_combo(raw: str) -> str:
    """从下拉显示格式「名称 (id)」中解析出 template id；否则返回原串。"""
    s = (raw or "").strip()
    if not s or s == "无":
        return ""
    if " (" in s and s.endswith(")"):
        return s[s.rfind(" (") + 2 : -1].strip()
    return s


def _collect_graph_config(graph) -> Optional[Tuple[List[Dict], Dict, str, str]]:
    """
    从图中收集：records、element_config、output_dir、template_id。
    返回 (records, element_visibility, output_dir, template_id) 或 None。
    """
    try:
        nodes = graph.all_nodes()
    except Exception:
        return None

    output_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "输出配置"]
    if not output_nodes:
        return None

    out_node = output_nodes[0]
    output_dir = out_node.get_property("output_dir") or ""
    # 优先使用「模板选择」节点的模板（位于元素选择之后）；若无则用输出配置节点的模板
    template_sel_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "模板选择"]
    if template_sel_nodes:
        template_id = (template_sel_nodes[0].get_property("template_id") or "").strip()
    else:
        template_id = out_node.get_property("template_id") or ""

    if not output_dir or not Path(output_dir).is_dir():
        return None

    records: List[Dict] = []
    element_visibility: Dict[str, bool] = {}

    source_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "MSDS 数据源"]
    if source_nodes:
        try:
            import json
            from src.msds_database import MSDSDatabase
            db = MSDSDatabase()
            src = source_nodes[0]

            # 优先使用“选择 MSDS”结果
            selected_keys_json = (src.get_property("selected_keys") or "").strip()
            selected_keys = []
            if selected_keys_json:
                try:
                    selected_keys = json.loads(selected_keys_json)
                    if not isinstance(selected_keys, list):
                        selected_keys = []
                except Exception:
                    selected_keys = []

            if selected_keys:
                key_set = set()
                pid_key_set = set()
                for k in selected_keys:
                    if not isinstance(k, dict):
                        continue
                    pid = (k.get("product_id") or "").strip()
                    company = (k.get("company") or "").strip()
                    if pid:
                        # 产品 ID 按公司隔离，必须用 (公司, 产品ID) 组合键
                        pid_key_set.add((company, pid))
                    else:
                        key_set.add(
                            (
                                company,
                                (k.get("product") or "").strip(),
                                (k.get("version") or "").strip(),
                                (k.get("revision") or "").strip(),
                            )
                        )
                for r in db.rows:
                    pid = (r.get("产品ID") or "").strip()
                    company = (r.get("公司名称") or "").strip()
                    if pid and (company, pid) in pid_key_set:
                        records.append(r)
                        continue
                    tup = (
                        (r.get("公司名称") or "").strip(),
                        (r.get("产品名称") or "").strip(),
                        (r.get("版本号") or "").strip(),
                        (r.get("修订日期") or "").strip(),
                    )
                    if tup in key_set:
                        records.append(r)
            else:
                # 回退到原有过滤模式
                filter_mode = src.get_property("filter_mode") or "全部"
                company = (src.get_property("company_filter") or "").strip()
                product = (src.get_property("product_filter") or "").strip()
                if filter_mode == "指定公司" and company:
                    for cp, pr in db.get_unique_company_products():
                        if cp == company:
                            records.extend(db.get_by_company_product(cp, pr))
                elif filter_mode == "指定产品" and product:
                    for cp, pr in db.get_unique_company_products():
                        if pr == product:
                            records.extend(db.get_by_company_product(cp, pr))
                else:
                    records = list(db.rows) if hasattr(db, "rows") else []
        except Exception:
            records = []

    filter_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "筛选"]
    for fn in filter_nodes:
        inp = fn.input(0)
        if inp and inp.connected_ports():
            pass
        company = (fn.get_property("company") or "").strip()
        product = (fn.get_property("product") or "").strip()
        version = (fn.get_property("version") or "").strip()
        date_from = (fn.get_property("date_from") or "").strip()
        date_to = (fn.get_property("date_to") or "").strip()
        filtered = []
        for r in records:
            if company and (r.get("公司名称") or "").strip() != company:
                continue
            if product and (r.get("产品名称") or "").strip() != product:
                continue
            if version and (r.get("版本号") or "").strip() != version:
                continue
            rd = (r.get("修订日期") or "").strip()
            if date_from and rd < date_from:
                continue
            if date_to and rd > date_to:
                continue
            filtered.append(r)
        records = filtered

    sel_nodes = [n for n in nodes if getattr(n, "NODE_NAME", "") == "元素选择"]
    if sel_nodes:
        from .ghs_element_roles import GHS_ELEMENT_KEYS
        sn = sel_nodes[0]
        element_visibility = {key: sn.get_property(key) is not False for key in GHS_ELEMENT_KEYS}

    return (records, element_visibility, output_dir, template_id)


def run_batch(graph) -> Optional[Tuple[bool, str]]:
    """
    执行批量生成。返回 (success, message) 或 None。
    """
    config = _collect_graph_config(graph)
    if config is None:
        return (False, "请添加并连接：MSDS 数据源 → 筛选 → 元素选择 → 输出配置，并设置输出目录。")

    records, element_visibility, output_dir, template_id = config

    if not records:
        return (False, "没有符合条件的 MSDS 记录。请检查数据源或筛选条件。")

    try:
        from src.msds_database import record_to_form_data
        from src.label_database import LabelDatabase
        from src.ghs_batch_exporter import render_ghs_label_pdf_for_msds
    except ImportError as e:
        return (False, f"导入失败：{e}")

    tid = _parse_template_id_from_combo(template_id or "")
    if not tid:
        try:
            from gui_pyside6.label_designer.template_manager import get_default_template_id
            tid = get_default_template_id() or ""
        except Exception:
            pass

    label_db = LabelDatabase()
    success_count = 0
    label_db_count = 0
    template_count = 0
    failed: List[str] = []
    date_str = datetime.now().strftime("%Y%m%d")

    for rec in records:
        try:
            form_data = record_to_form_data(rec)
            product_name = form_data.get("productName") or "未命名"
            version = form_data.get("version") or "1.0"
            filename = _make_output_filename(product_name, version, date_str)
            out_path = str(Path(output_dir) / filename)
            ok, source = render_ghs_label_pdf_for_msds(
                rec,
                out_path,
                template_id=tid,
                element_visibility=element_visibility,
                label_db=label_db,
            )
            if ok:
                success_count += 1
                if source == "label_db":
                    label_db_count += 1
                else:
                    template_count += 1
            else:
                failed.append(f"{product_name} {version}")
        except Exception as e:
            failed.append(f"{rec.get('产品名称','?')}: {e}")

    if failed:
        return (
            True,
            f"完成。成功 {success_count} 个（标签库 {label_db_count}，模板 {template_count}），"
            f"失败 {len(failed)} 个。\n失败：{failed[:5]}{'...' if len(failed)>5 else ''}",
        )
    return (True, f"成功生成 {success_count} 个 GHS 标签（标签库 {label_db_count}，模板 {template_count}）。")
