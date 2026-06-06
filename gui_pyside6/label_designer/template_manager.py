# -*- coding: utf-8 -*-
"""
GHS 标签设计器 - 模板管理
模板 CRUD、存储、缩略图、导出/导入
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .canvas import LabelScene
from .template_serializer import save_scene_to_dict, load_scene_from_dict
from .exporter import LabelExporter
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _templates_dir() -> Path:
    return _project_root() / "ghs_templates"


def _ensure_templates_dir() -> Path:
    d = _templates_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get_index_path() -> Path:
    return _templates_dir() / "index.json"


def _load_index() -> Dict:
    p = _get_index_path()
    if not p.exists():
        return {"templates": []}
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"templates": []}


def _save_index(index: Dict) -> None:
    _ensure_templates_dir()
    with open(_get_index_path(), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)


def list_templates() -> List[Dict]:
    """返回模板列表 [{id, name, desc, created_at, updated_at, thumbnail_path}, ...]"""
    index = _load_index()
    return index.get("templates") or []


def save_template(name: str, scene: LabelScene, desc: str = "") -> str:
    """
    保存模板。返回 template_id。
    若画布无元素则抛出 ValueError。
    """
    from .items import GHSBorderItem
    items = [i for i in scene.items() if not isinstance(i, GHSBorderItem)]
    if not items:
        raise ValueError("画布至少需要保留一个元素（除边框外）")

    template_id = str(uuid.uuid4())[:8]
    base = _ensure_templates_dir()
    template_dir = base / template_id
    template_dir.mkdir(parents=True, exist_ok=True)

    data = save_scene_to_dict(scene, images_base=template_dir)
    template_json = template_dir / "template.json"
    with open(template_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    exporter = LabelExporter()
    thumb_img = exporter._render_to_image(scene, dpi=96)
    thumb_small = thumb_img.scaled(
        80, 80,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    thumb_path = template_dir / "thumbnail.png"
    thumb_small.save(str(thumb_path))

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = {
        "id": template_id,
        "name": name or "未命名模板",
        "desc": desc or "",
        "created_at": now,
        "updated_at": now,
        "thumbnail_path": "thumbnail.png",
    }

    index = _load_index()
    templates = index.get("templates") or []
    templates.append(entry)
    index["templates"] = templates
    _save_index(index)

    return template_id


def load_template(template_id: str) -> Dict:
    """加载模板数据。返回 {canvas_data, items_data, template_dir, meta}"""
    base = _templates_dir()
    template_dir = base / template_id
    if not template_dir.exists():
        raise FileNotFoundError(f"模板不存在: {template_id}")

    template_json = template_dir / "template.json"
    if not template_json.exists():
        raise FileNotFoundError(f"模板数据文件不存在: {template_id}")

    with open(template_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    index = _load_index()
    meta = None
    for t in (index.get("templates") or []):
        if t.get("id") == template_id:
            meta = t
            break

    return {
        "data": data,
        "template_dir": template_dir,
        "meta": meta or {},
    }


def delete_template(template_id: str) -> None:
    """删除模板"""
    base = _templates_dir()
    template_dir = base / template_id
    if template_dir.exists():
        shutil.rmtree(template_dir, ignore_errors=True)

    index = _load_index()
    templates = [t for t in (index.get("templates") or []) if t.get("id") != template_id]
    index["templates"] = templates
    _save_index(index)


def rename_template(template_id: str, new_name: str) -> None:
    """重命名模板"""
    index = _load_index()
    templates = index.get("templates") or []
    for t in templates:
        if t.get("id") == template_id:
            t["name"] = new_name or t.get("name", "未命名")
            t["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            break
    index["templates"] = templates
    _save_index(index)


def export_template(template_id: str, path: str) -> None:
    """导出模板为 .ghst 文件（zip 格式）"""
    import zipfile
    base = _templates_dir()
    template_dir = base / template_id
    if not template_dir.exists():
        raise FileNotFoundError(f"模板不存在: {template_id}")

    index = _load_index()
    meta = None
    for t in (index.get("templates") or []):
        if t.get("id") == template_id:
            meta = t
            break

    out_path = Path(path)
    if out_path.suffix.lower() != ".ghst":
        out_path = out_path.with_suffix(".ghst")

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in template_dir.rglob("*"):
            if f.is_file():
                arcname = str(f.relative_to(template_dir))
                zf.write(f, f"{template_id}/{arcname}")
        if meta:
            zf.writestr(f"{template_id}/meta.json", json.dumps(meta, ensure_ascii=False, indent=2))


def import_template(path: str) -> str:
    """从 .ghst 文件导入模板。返回新 template_id。"""
    import zipfile
    base = _ensure_templates_dir()
    template_id = str(uuid.uuid4())[:8]
    template_dir = base / template_id
    template_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        prefix = ""
        for n in names:
            parts = n.split("/")
            if len(parts) >= 2 and not n.endswith("/"):
                prefix = parts[0] + "/"
                break
        for name in names:
            if name.endswith("/"):
                continue
            rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
            target = template_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src:
                with open(target, "wb") as dst:
                    dst.write(src.read())

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    meta = {"id": template_id, "name": "导入的模板", "desc": "", "created_at": now, "updated_at": now, "thumbnail_path": "thumbnail.png"}
    meta_path = template_dir / "meta.json"
    if meta_path.exists():
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                imported = json.load(f)
            meta["name"] = imported.get("name", meta["name"])
            meta["desc"] = imported.get("desc", "")
        except Exception:
            pass

    index = _load_index()
    templates = index.get("templates") or []
    templates.append(meta)
    index["templates"] = templates
    _save_index(index)

    return template_id


def get_default_template_id() -> Optional[str]:
    """获取默认模板 ID"""
    config_path = _project_root() / ".ghs_default_template"
    if config_path.exists():
        try:
            return config_path.read_text(encoding="utf-8").strip() or None
        except Exception:
            pass
    return None


def set_default_template_id(template_id: Optional[str]) -> None:
    """设置默认模板 ID"""
    config_path = _project_root() / ".ghs_default_template"
    if template_id:
        config_path.write_text(template_id, encoding="utf-8")
    elif config_path.exists():
        config_path.unlink()
