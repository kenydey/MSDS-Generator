# -*- coding: utf-8 -*-
"""
TDS（产品使用说明书）数据库管理模块。
存储公司名称、产品名称、版本号、修订日期、9 部分完整数据。
同一公司+产品支持多版本历史。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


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
    }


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
        out["sections"] = dict(sections)
    else:
        out["sections"] = {}
    out["logo_path"] = str(rec.get("logo_path") or "").strip()
    return out


def normalize_product_name(name: str) -> str:
    """归一化产品名称用于模糊比较"""
    text = (name or "").strip()
    text = text.replace("\u3000", " ")
    text = re.sub(r"[\s\-_]+", "", text)
    return text


def _alphanumeric_suffix(name: str, min_len: int = 4) -> str:
    """提取归一化名称末尾的字母数字段（常见型号，如 MAO502）"""
    norm = normalize_product_name(name)
    m = re.search(rf"[A-Za-z0-9]{{{min_len},}}$", norm)
    return m.group().upper() if m else ""


def product_names_match(query: str, candidate: str) -> bool:
    """模糊匹配产品名称：归一化相等、互为包含，或共享末尾型号段"""
    q = normalize_product_name(query)
    c = normalize_product_name(candidate)
    if not q or not c:
        return False
    if q == c:
        return True
    shorter, longer = (q, c) if len(q) <= len(c) else (c, q)
    if len(shorter) >= 4 and shorter in longer:
        return True
    q_suffix = _alphanumeric_suffix(query)
    c_suffix = _alphanumeric_suffix(candidate)
    if q_suffix and q_suffix == c_suffix:
        return True
    return False


def record_to_form_data(rec: Dict[str, Any]) -> Dict[str, Any]:
    """将数据库记录转换为 TDS 窗口 load_form_data 所需格式"""
    rec = _normalize_record(rec)
    return {
        "companyName": rec.get("公司名称") or "",
        "productName": rec.get("产品名称") or "",
        "productNameEn": rec.get("产品英文名称") or "",
        "version": rec.get("版本号") or "1.0",
        "revisionDate": rec.get("修订日期") or "",
        "sections": rec.get("sections") or {},
        "logo_path": rec.get("logo_path") or None,
    }


def form_data_to_record(form_data: Dict[str, Any]) -> Dict[str, Any]:
    """将 collect_tds_form_data 输出转换为数据库记录格式"""
    company_name = (form_data.get("companyName") or "").strip()
    if not company_name:
        company_name = (form_data.get("公司名称") or "").strip()
    return _normalize_record({
        "公司名称": company_name,
        "产品名称": form_data.get("productName") or "",
        "产品英文名称": form_data.get("productNameEn") or "",
        "版本号": form_data.get("version") or "1.0",
        "修订日期": form_data.get("revisionDate") or "",
        "sections": form_data.get("sections") or {},
        "logo_path": form_data.get("logo_path") or "",
    })


class TDSDatabase:
    """TDS 数据库管理器（多版本 JSON 存储）"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "tds_config.json"
        self.default_file = self.db_folder / "tds_default.json"
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        """从 JSON 加载"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("tds_config.json", {"tds_list": []})
                self.rows = data.get("tds_list", []) if isinstance(data, dict) else []
                if not isinstance(self.rows, list):
                    self.rows = []
                self.rows = [_normalize_record(r) for r in self.rows]
                return
        except Exception:
            pass
        try:
            from src.json_store import load_json_with_recovery
            data = load_json_with_recovery(self.db_file, default={"tds_list": []})
            self.rows = data.get("tds_list", [])
            if not isinstance(self.rows, list):
                self.rows = []
        except ImportError:
            if self.db_file.exists():
                try:
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.rows = data.get("tds_list", [])
                        if not isinstance(self.rows, list):
                            self.rows = []
                except Exception as e:
                    print(f"加载 TDS 数据库失败: {e}")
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
                remote_backend.save_document("tds_config.json", {
                    "version": "1.0", "last_updated": datetime.now().isoformat(),
                    "tds_list": self.rows,
                })
                return
        except Exception:
            pass
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "tds_list": self.rows,
            }
            try:
                from src.json_store import atomic_save_json
                atomic_save_json(self.db_file, data)
            except ImportError:
                with open(self.db_file, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存 TDS 数据库失败: {e}")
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
        matches.sort(
            key=lambda x: (x.get("修订日期") or "", x.get("版本号") or ""),
            reverse=True,
        )
        return matches

    def get_records_by_product_name(self, product: str) -> List[Dict[str, Any]]:
        """按产品名称模糊匹配返回所有版本记录"""
        product = (product or "").strip()
        if not product:
            return []
        matches = [
            _normalize_record(r)
            for r in self.rows
            if product_names_match(product, (r.get("产品名称") or "").strip())
        ]
        matches.sort(
            key=lambda x: (x.get("修订日期") or "", x.get("版本号") or ""),
            reverse=True,
        )
        return matches

    def get_latest_by_product_name(self, product: str) -> Optional[Dict[str, Any]]:
        """按产品名称模糊匹配，返回修订日期最新的一条记录"""
        matches = self.get_records_by_product_name(product)
        return matches[0] if matches else None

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
        matches.sort(
            key=lambda x: (x.get("修订日期") or "", x.get("版本号") or ""),
            reverse=True,
        )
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
        """删除指定公司+产品下与 record 匹配的第一条记录"""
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
        """返回 (公司名称, 产品名称) 去重列表"""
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
        """从 JSON 导入"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        imported = 0
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get("tds_list", data.get("rows", []))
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

    def save_default(self, form_data: Dict[str, Any]) -> None:
        """保存默认模板"""
        with open(self.default_file, "w", encoding="utf-8") as f:
            json.dump(form_data, f, ensure_ascii=False, indent=2)

    def load_default(self) -> Optional[Dict[str, Any]]:
        """加载默认模板"""
        if not self.default_file.exists():
            return None
        try:
            with open(self.default_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception:
            return None
