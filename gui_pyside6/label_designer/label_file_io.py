# -*- coding: utf-8 -*-
"""GHS 标签 JSON 文件导入导出（与标签数据库单条记录结构一致）。"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from src.label_database import _company_from_form_data, _normalize_record


def default_assets_rel_for_json(json_path: Path) -> str:
    return f"{json_path.stem}_assets"


def resolve_assets_dir(json_path: Path, record: Dict[str, Any]) -> Path:
    rel = str(record.get("assets_rel") or "").strip()
    if not rel:
        rel = default_assets_rel_for_json(json_path)
    return json_path.parent / rel


def export_label_record_to_path(
    scene: Any,
    form_data: Dict[str, Any],
    json_path: str | Path,
    *,
    label_name: str = "",
    record_id: Optional[str] = None,
) -> Path:
    """导出标签 JSON + 同名资源目录 {stem}_assets/。"""
    from gui_pyside6.label_designer.template_serializer import save_scene_to_dict

    json_path = Path(json_path)
    if json_path.suffix.lower() != ".json":
        json_path = json_path.with_suffix(".json")

    assets_rel = default_assets_rel_for_json(json_path)
    assets_dir = json_path.parent / assets_rel
    assets_dir.mkdir(parents=True, exist_ok=True)

    scene_data = save_scene_to_dict(scene, images_base=assets_dir)
    company = _company_from_form_data(form_data or {})
    product = str((form_data or {}).get("productName") or "").strip()
    now = datetime.now().isoformat(timespec="seconds")

    record = _normalize_record({
        "id": record_id or str(uuid.uuid4()),
        "公司名称": company,
        "产品名称": product,
        "产品ID": str((form_data or {}).get("产品ID") or (form_data or {}).get("product_id") or "").strip(),
        "产品类别": str((form_data or {}).get("产品类别") or "").strip(),
        "MYH产品编号": str((form_data or {}).get("MYH产品编号") or "").strip(),
        "产品编号前缀": str((form_data or {}).get("产品编号前缀") or "").strip(),
        "产品型号": str((form_data or {}).get("产品型号") or "").strip(),
        "版本后缀": str((form_data or {}).get("版本后缀") or "").strip(),
        "产品英文名称": str((form_data or {}).get("产品英文名称") or (form_data or {}).get("productNameEn") or "").strip(),
        "版本号": str((form_data or {}).get("version") or "1.0").strip(),
        "修订日期": str((form_data or {}).get("revisionDate") or "").strip(),
        "label_name": label_name or product or "标签",
        "saved_at": now,
        "scene": scene_data,
    })
    record["assets_rel"] = assets_rel

    payload = {k: v for k, v in record.items() if not str(k).startswith("_")}
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return json_path


def load_label_record_from_path(json_path: str | Path) -> Dict[str, Any]:
    """从 JSON 文件加载标签记录，附带 _resolved_assets_dir。"""
    json_path = Path(json_path)
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = data.get("label_list", [])
        if not rows and "scene" in data:
            rows = [data]
    else:
        rows = []

    if not rows or not isinstance(rows[0], dict):
        raise ValueError("JSON 中未找到有效的标签记录")

    raw = rows[0]
    assets_rel = str(raw.get("assets_rel") or "").strip()
    record = _normalize_record(raw)
    if assets_rel:
        record["assets_rel"] = assets_rel
    assets_dir = resolve_assets_dir(json_path, record)
    record["_resolved_assets_dir"] = str(assets_dir)
    record["_source_json_path"] = str(json_path.resolve())
    return record
