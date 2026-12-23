# -*- coding: utf-8 -*-
"""
GHS 标签数据库管理模块。
按公司+产品+版本存储完整标签画布（scene v2 + 图片资源）。
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _default_record() -> Dict[str, Any]:
    return {
        "id": "",
        "公司名称": "",
        "产品名称": "",
        "产品ID": "",
        "产品类别": "",
        "MYH产品编号": "",
        "产品编号前缀": "",
        "产品型号": "",
        "版本后缀": "",
        "产品英文名称": "",
        "版本号": "",
        "修订日期": "",
        "label_name": "",
        "saved_at": "",
        "scene": {},
    }


def _normalize_record(rec: Dict[str, Any]) -> Dict[str, Any]:
    out = _default_record().copy()
    out["id"] = str(rec.get("id") or "").strip() or str(uuid.uuid4())
    out["公司名称"] = str(rec.get("公司名称") or "").strip()
    out["产品名称"] = str(rec.get("产品名称") or "").strip()
    out["产品ID"] = str(rec.get("产品ID") or "").strip()
    out["产品类别"] = str(rec.get("产品类别") or "").strip()
    out["MYH产品编号"] = str(rec.get("MYH产品编号") or "").strip()
    out["产品编号前缀"] = str(rec.get("产品编号前缀") or "").strip()
    out["产品型号"] = str(rec.get("产品型号") or "").strip()
    out["版本后缀"] = str(rec.get("版本后缀") or "").strip()
    out["产品英文名称"] = str(rec.get("产品英文名称") or "").strip()
    out["版本号"] = str(rec.get("版本号") or "").strip()
    out["修订日期"] = str(rec.get("修订日期") or "").strip()
    out["label_name"] = str(rec.get("label_name") or "").strip()
    out["saved_at"] = str(rec.get("saved_at") or "").strip()
    scene = rec.get("scene")
    out["scene"] = dict(scene) if isinstance(scene, dict) else {}
    return out


def _company_from_form_data(form_data: Dict[str, Any]) -> str:
    for item in (form_data.get("sections") or {}).get("section1") or []:
        label = (item.get("label") or "").strip().replace("：", "").replace(":", "")
        if label in ("公司", "公司名称") and item.get("value"):
            return (item.get("value") or "").strip()
    return ""


def build_label_record_from_scene(
    scene: Any,
    form_data: Dict[str, Any],
    *,
    label_name: str = "",
    record_id: Optional[str] = None,
    db_folder: Optional[Path] = None,
) -> Dict[str, Any]:
    """从当前画布构建标签库记录（含 scene 与图片资源目录）。"""
    from gui_pyside6.label_designer.template_serializer import save_scene_to_dict

    if db_folder is None:
        db_folder = Path(__file__).parent.parent / "chemical_database"
    assets_root = Path(db_folder) / "label_assets"
    record_id = record_id or str(uuid.uuid4())
    assets_dir = assets_root / record_id
    assets_dir.mkdir(parents=True, exist_ok=True)

    scene_data = save_scene_to_dict(scene, images_base=assets_dir)
    company = _company_from_form_data(form_data)
    product = str(form_data.get("productName") or "").strip()
    now = datetime.now().isoformat(timespec="seconds")

    return _normalize_record({
        "id": record_id,
        "公司名称": company,
        "产品名称": product,
        "产品ID": str(form_data.get("产品ID") or form_data.get("product_id") or "").strip(),
        "产品类别": str(form_data.get("产品类别") or "").strip(),
        "MYH产品编号": str(form_data.get("MYH产品编号") or "").strip(),
        "产品编号前缀": str(form_data.get("产品编号前缀") or "").strip(),
        "产品型号": str(form_data.get("产品型号") or "").strip(),
        "版本后缀": str(form_data.get("版本后缀") or "").strip(),
        "产品英文名称": str(form_data.get("产品英文名称") or form_data.get("productNameEn") or "").strip(),
        "版本号": str(form_data.get("version") or "1.0").strip(),
        "修订日期": str(form_data.get("revisionDate") or "").strip(),
        "label_name": label_name or f"{product or '标签'}",
        "saved_at": now,
        "scene": scene_data,
        "_assets_dir": str(assets_dir),
    })


def label_record_assets_dir(record: Dict[str, Any], db_folder: Optional[Path] = None) -> Path:
    """返回记录关联的图片资源目录。"""
    if db_folder is None:
        db_folder = Path(__file__).parent.parent / "chemical_database"
    rid = str(record.get("id") or "").strip()
    return Path(db_folder) / "label_assets" / rid


def _pick_latest_label(candidates: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """从候选标签中取最新一条（须含有效 scene）。"""
    valid = [
        _normalize_record(r)
        for r in candidates
        if isinstance(r.get("scene"), dict) and r.get("scene")
    ]
    if not valid:
        return None
    valid.sort(
        key=lambda x: (x.get("saved_at") or "", x.get("修订日期") or "", x.get("版本号") or ""),
        reverse=True,
    )
    return valid[0]


def resolve_latest_label_for_msds(
    msds_rec: Dict[str, Any],
    db: "LabelDatabase",
) -> Optional[Dict[str, Any]]:
    """
    为 MSDS 记录查找标签库中最新保存的标签。
    优先按产品ID，回退到公司+产品；忽略 MSDS 版本差异。
    """
    rec = msds_rec or {}
    pid = str(rec.get("产品ID") or "").strip()
    company = str(rec.get("公司名称") or "").strip()
    if pid:
        by_pid = db.get_by_product_id(pid, company=company)
        picked = _pick_latest_label(by_pid)
        if picked:
            return picked

    product = str(rec.get("产品名称") or "").strip()
    if not company or not product:
        try:
            from src.msds_database import record_to_form_data

            fd = record_to_form_data(rec)
            if not company:
                company = _company_from_form_data(fd)
            if not product:
                product = str(fd.get("productName") or "").strip()
        except Exception:
            pass

    if company and product:
        by_cp = db.get_by_company_product(company, product)
        return _pick_latest_label(by_cp)
    return None


class LabelDatabase:
    """GHS 标签数据库（多版本 JSON 存储）"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "label_config.json"
        self.assets_root = self.db_folder / "label_assets"
        self.assets_root.mkdir(parents=True, exist_ok=True)
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("label_config.json", {"label_list": []})
                self.rows = data.get("label_list", []) if isinstance(data, dict) else []
                if not isinstance(self.rows, list):
                    self.rows = []
                self.rows = [_normalize_record(r) for r in self.rows]
                return
        except Exception:
            pass
        try:
            from src.json_store import load_json_with_recovery

            data = load_json_with_recovery(self.db_file, default={"label_list": []})
            self.rows = data.get("label_list", [])
            if not isinstance(self.rows, list):
                self.rows = []
        except ImportError:
            if self.db_file.exists():
                try:
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.rows = data.get("label_list", [])
                        if not isinstance(self.rows, list):
                            self.rows = []
                except Exception as e:
                    print(f"加载标签数据库失败: {e}")
                    self.rows = []
            else:
                self.rows = []
        self.rows = [_normalize_record(r) for r in self.rows]

    def save_all(self, rows: Optional[List[Dict[str, Any]]] = None) -> None:
        if rows is not None:
            self.rows = [_normalize_record(r) for r in rows]
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("label_config.json", {
                    "version": "1.0", "last_updated": datetime.now().isoformat(),
                    "label_list": [{k: v for k, v in r.items() if not str(k).startswith("_")} for r in self.rows],
                })
                return
        except Exception:
            pass
        data = {
            "version": "1.0",
            "last_updated": datetime.now().isoformat(),
            "label_list": [{k: v for k, v in r.items() if not str(k).startswith("_")} for r in self.rows],
        }
        try:
            from src.json_store import atomic_save_json

            atomic_save_json(self.db_file, data)
        except ImportError:
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    def add_record(self, record: Dict[str, Any]) -> str:
        rec = _normalize_record(record)
        self.rows.append(rec)
        self.save_all()
        return rec["id"]

    def get_by_company_product(self, company: str, product: str) -> List[Dict[str, Any]]:
        company = (company or "").strip()
        product = (product or "").strip()
        matches = [
            _normalize_record(r)
            for r in self.rows
            if (r.get("公司名称") or "").strip() == company
            and (r.get("产品名称") or "").strip() == product
        ]
        matches.sort(
            key=lambda x: (x.get("修订日期") or "", x.get("saved_at") or "", x.get("版本号") or ""),
            reverse=True,
        )
        return matches

    def get_by_product_id(
        self, product_id: str, company: str = ""
    ) -> List[Dict[str, Any]]:
        pid = (product_id or "").strip()
        company = (company or "").strip()
        if not pid:
            return []
        matches = [
            _normalize_record(r)
            for r in self.rows
            if (r.get("产品ID") or "").strip() == pid
            and (not company or (r.get("公司名称") or "").strip() == company)
        ]
        matches.sort(
            key=lambda x: (x.get("修订日期") or "", x.get("saved_at") or ""),
            reverse=True,
        )
        return matches

    def remove_by_company_product(self, company: str, product: str) -> None:
        company = (company or "").strip()
        product = (product or "").strip()
        to_remove = [
            r for r in self.rows
            if (r.get("公司名称") or "").strip() == company
            and (r.get("产品名称") or "").strip() == product
        ]
        self.rows = [
            r for r in self.rows
            if (r.get("公司名称") or "").strip() != company
            or (r.get("产品名称") or "").strip() != product
        ]
        self.save_all()
        for r in to_remove:
            self._remove_assets(r.get("id"))

    def remove_one_record(self, company: str, product: str, record: Dict[str, Any]) -> bool:
        company = (company or "").strip()
        product = (product or "").strip()
        target = _normalize_record(record or {})
        for i, r in enumerate(list(self.rows)):
            if (r.get("公司名称") or "").strip() != company:
                continue
            if (r.get("产品名称") or "").strip() != product:
                continue
            if _normalize_record(r) == target:
                rid = r.get("id")
                self.rows.pop(i)
                self.save_all()
                if rid:
                    self._remove_assets(rid)
                return True
        return False

    def _remove_assets(self, record_id: Optional[str]) -> None:
        rid = str(record_id or "").strip()
        if not rid:
            return
        assets = self.assets_root / rid
        if assets.exists():
            try:
                shutil.rmtree(assets)
            except Exception:
                pass

    def clear_all(self) -> None:
        for r in self.rows:
            self._remove_assets(r.get("id"))
        self.rows = []
        self.save_all()

    def get_unique_company_products(self) -> List[Tuple[str, str]]:
        seen = set()
        result = []
        for r in self.rows:
            c = (r.get("公司名称") or "").strip()
            p = (r.get("产品名称") or "").strip()
            if (c, p) not in seen and (c or p):
                seen.add((c, p))
                result.append((c, p))
        return result

    def import_from_json(self, filepath: Path) -> int:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        imported = 0
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get("label_list", data.get("rows", []))
            if not rows and "scene" in data:
                rows = [data]
        else:
            rows = []
        for r in rows:
            if isinstance(r, dict):
                self.rows.append(_normalize_record(r))
                imported += 1
        if imported:
            self.save_all()
        return imported
