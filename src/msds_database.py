# -*- coding: utf-8 -*-
"""
MSDS数据库管理模块。
存储公司名称、产品名称、版本号、修订日期、16部分完整数据。
同一公司+产品支持多版本历史。
"""

from __future__ import annotations

import json
from pathlib import Path
from src.version_sort import record_recency_key
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime


def _default_record() -> Dict[str, Any]:
    return {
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
        "sections": {},
        "logo_path": "",
        "ingredients": [],
        "net_weight": "",
        "gross_weight": "",
        "production_date": "",
        "production_batch": "",
        "physical_test_data": {},
        "assessment_snapshot": {},
        "review_approval": {},
        "status": "draft",
        "workflow_log": [],
    }


def _normalize_section_items(items: Any) -> List[Dict[str, Any]]:
    """字段别名归一、空值补占位、12268 引用升级。"""
    if not isinstance(items, list):
        return []
    try:
        from src.pdf_import_constants import (
            NO_DATA_PLACEHOLDER,
            alias_to_canonical_map,
        )
    except ImportError:
        return list(items)

    canon_map = alias_to_canonical_map()
    out: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        label = (item.get("label") or "").strip()
        if not label:
            continue
        canonical = canon_map.get(label, label)
        value = item.get("value")
        if isinstance(value, str):
            if not value.strip():
                value = NO_DATA_PLACEHOLDER
            elif "12268-2012" in value:
                value = value.replace("12268-2012", "12268-2025")
        out.append({"label": canonical, "value": value})
    return out


def _normalize_sections(sections: Any) -> Dict[str, Any]:
    if not isinstance(sections, dict):
        return {}
    out: Dict[str, Any] = {}
    for key, items in sections.items():
        if isinstance(key, str) and key.startswith("section"):
            out[key] = _normalize_section_items(items)
        else:
            out[key] = items
    return out


def _normalize_record(rec: Dict[str, Any]) -> Dict[str, Any]:
    out = _default_record().copy()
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
    sections = rec.get("sections")
    if isinstance(sections, dict):
        out["sections"] = _normalize_sections(sections)
    else:
        out["sections"] = {}
    out["logo_path"] = str(rec.get("logo_path") or "").strip()
    out["net_weight"] = str(rec.get("net_weight") or "").strip()
    out["gross_weight"] = str(rec.get("gross_weight") or "").strip()
    out["production_date"] = str(rec.get("production_date") or "").strip()
    out["production_batch"] = str(rec.get("production_batch") or "").strip()
    phys = rec.get("physical_test_data")
    out["physical_test_data"] = dict(phys) if isinstance(phys, dict) else {}
    snapshot = rec.get("assessment_snapshot")
    out["assessment_snapshot"] = dict(snapshot) if isinstance(snapshot, dict) else {}
    approval = rec.get("review_approval")
    out["review_approval"] = dict(approval) if isinstance(approval, dict) else {}
    ingredients = rec.get("ingredients")
    if isinstance(ingredients, list):
        out["ingredients"] = list(ingredients)
    else:
        out["ingredients"] = []
    out["status"] = str(rec.get("status") or "draft").strip()
    wlog = rec.get("workflow_log")
    out["workflow_log"] = list(wlog) if isinstance(wlog, list) else []
    return out


def record_to_form_data(rec: Dict[str, Any]) -> Dict[str, Any]:
    """将数据库记录转换为 load_form_data 所需格式"""
    rec = _normalize_record(rec)
    return {
        "version": rec.get("版本号") or "1.0",
        "revisionDate": rec.get("修订日期") or "",
        "productName": rec.get("产品名称") or "",
        "productNameEn": rec.get("产品英文名称") or "",
        "sections": rec.get("sections") or {},
        "logo_path": rec.get("logo_path") or None,
        "ingredients": rec.get("ingredients") or [],
        "net_weight": rec.get("net_weight") or "",
        "gross_weight": rec.get("gross_weight") or "",
        "production_date": rec.get("production_date") or "",
        "production_batch": rec.get("production_batch") or "",
        "physical_test_data": rec.get("physical_test_data") or {},
        "assessment_snapshot": rec.get("assessment_snapshot") or {},
        "review_approval": rec.get("review_approval") or {},
    }


def form_data_to_record(form_data: Dict[str, Any]) -> Dict[str, Any]:
    """将 collect_form_data 输出转换为数据库记录格式"""
    company_name = ""
    for item in (form_data.get("sections") or {}).get("section1") or []:
        if (item.get("label") or "").strip() == "公司" and item.get("value"):
            company_name = (item.get("value") or "").strip()
            break
    return _normalize_record({
        "公司名称": company_name,
        "产品名称": form_data.get("productName") or "",
        "产品英文名称": form_data.get("productNameEn") or "",
        "版本号": form_data.get("version") or "1.0",
        "修订日期": form_data.get("revisionDate") or "",
        "sections": form_data.get("sections") or {},
        "logo_path": form_data.get("logo_path") or "",
        "ingredients": form_data.get("ingredients") or [],
        "net_weight": form_data.get("net_weight") or "",
        "gross_weight": form_data.get("gross_weight") or "",
        "production_date": form_data.get("production_date") or "",
        "production_batch": form_data.get("production_batch") or "",
        "physical_test_data": form_data.get("physical_test_data") or {},
        "assessment_snapshot": form_data.get("assessment_snapshot") or {},
        "review_approval": form_data.get("review_approval") or {},
    })


class MSDSDatabase:
    """MSDS数据库管理器（多版本 JSON 存储）"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "msds_config.json"
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        """从 JSON 加载"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("msds_config.json", {"msds_list": []})
                self.rows = data.get("msds_list", []) if isinstance(data, dict) else []
                if not isinstance(self.rows, list):
                    self.rows = []
                self.rows = [_normalize_record(r) for r in self.rows]
                return
        except Exception:
            pass
        try:
            from src.json_store import load_json_with_recovery
            data = load_json_with_recovery(self.db_file, default={"msds_list": []})
            self.rows = data.get("msds_list", [])
            if not isinstance(self.rows, list):
                self.rows = []
        except ImportError:
            if self.db_file.exists():
                try:
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.rows = data.get("msds_list", [])
                        if not isinstance(self.rows, list):
                            self.rows = []
                except Exception as e:
                    print(f"加载 MSDS 数据库失败: {e}")
                    self.rows = []
            else:
                self.rows = []

    def save_all(self, rows: Optional[List[Dict[str, Any]]] = None) -> None:
        """将行数据保存到文件"""
        if rows is not None:
            self.rows = [_normalize_record(r) for r in rows]
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("msds_config.json", {
                    "version": "1.0", "last_updated": datetime.now().isoformat(),
                    "msds_list": self.rows,
                })
                return
        except Exception:
            pass
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "msds_list": self.rows,
            }
            try:
                from src.json_store import atomic_save_json
                atomic_save_json(self.db_file, data)
            except ImportError:
                with open(self.db_file, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存 MSDS 数据库失败: {e}")
            raise

    def add_record(self, record: Dict[str, Any]) -> None:
        """追加一条记录（支持多版本，不做去重）"""
        self.rows.append(_normalize_record(record))
        self.save_all()

    def get_by_company_product(
        self, company: str, product: str
    ) -> List[Dict[str, Any]]:
        """返回该公司+产品的所有版本，按修订日期倒序"""
        company = (company or "").strip()
        product = (product or "").strip()
        matches = [
            _normalize_record(r)
            for r in self.rows
            if (r.get("公司名称") or "").strip() == company
            and (r.get("产品名称") or "").strip() == product
        ]
        matches.sort(key=record_recency_key, reverse=True)
        return matches

    def get_by_product_id(
        self, product_id: str, company: str = ""
    ) -> List[Dict[str, Any]]:
        """按 (公司, 产品ID) 返回所有版本，按修订日期倒序"""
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
        matches.sort(key=record_recency_key, reverse=True)
        return matches

    def get_latest_by_product_id(
        self, product_id: str, company: str = ""
    ) -> Optional[Dict[str, Any]]:
        matches = self.get_by_product_id(product_id, company=company)
        return matches[0] if matches else None

    def remove_by_company_product(self, company: str, product: str) -> None:
        """删除该公司+产品的所有版本"""
        company = (company or "").strip()
        product = (product or "").strip()
        self.rows = [
            r
            for r in self.rows
            if (r.get("公司名称") or "").strip() != company
            or (r.get("产品名称") or "").strip() != product
        ]
        self.save_all()

    def remove_one_record(self, company: str, product: str, record: Dict[str, Any]) -> bool:
        """
        删除指定公司+产品下，与 record 内容匹配的第一条记录（只删一条）。
        返回是否删除成功。
        """
        company = (company or "").strip()
        product = (product or "").strip()
        target = _normalize_record(record or {})
        for i, r in enumerate(list(self.rows)):
            if (r.get("公司名称") or "").strip() != company:
                continue
            if (r.get("产品名称") or "").strip() != product:
                continue
            if _normalize_record(r) == target:
                self.rows.pop(i)
                self.save_all()
                return True
        return False

    def clear_all(self) -> None:
        """清空并保存"""
        self.rows = []
        self.save_all()

    def get_unique_company_products(self) -> List[Tuple[str, str]]:
        """返回 (公司名称, 产品名称) 去重列表，用于表格显示"""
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
        """从 JSON 导入。支持 collect_form_data 格式或 { "msds_list": [...] } 格式"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        imported = 0
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get("msds_list", data.get("rows", []))
            if not rows and ("sections" in data or "productName" in data):
                rows = [data]
        else:
            rows = []
        for r in rows:
            if isinstance(r, dict):
                if "sections" in r and ("公司名称" not in r or "productName" in r):
                    rec = form_data_to_record(r)
                else:
                    rec = _normalize_record(r)
                self.rows.append(rec)
                imported += 1
        if imported:
            self.save_all()
        return imported

    def load_form_data_from_record(self, rec: Dict[str, Any]) -> Dict[str, Any]:
        """从单条记录还原为 load_form_data 所需格式（兼容旧 load_msds 语义）"""
        return record_to_form_data(rec)
