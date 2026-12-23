# -*- coding: utf-8 -*-
"""
配方管理数据库模块。
存储公司名称、产品名称、版本号、修订日期、成分列表、理化性质。
同一公司+产品支持多版本历史。
"""

from __future__ import annotations

import csv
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
        "成分列表": [],
        "理化性质": [],
        "生产工艺": "",
        "混合物试验数据": {},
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
    ingredients = rec.get("成分列表")
    if isinstance(ingredients, list):
        out["成分列表"] = []
        for i in ingredients:
            if not isinstance(i, dict):
                continue
            # 保留原始扩展字段（如 hazard_reason），仅规范化已知字段。
            item = dict(i)
            for key in ("chinese_name", "english_name", "cas_number", "concentration", "hazard_status", "hazard_reason"):
                item[key] = str(i.get(key, "") or "").strip()
            out["成分列表"].append(item)
    else:
        out["成分列表"] = []
    phys = rec.get("理化性质")
    if isinstance(phys, list):
        out["理化性质"] = []
        for p in phys:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out["理化性质"].append([str(p[0]).strip(), str(p[1]).strip()])
            elif isinstance(p, dict):
                lbl = str(p.get("label", p.get("label_text", "")) or "").strip()
                val = str(p.get("value", "") or "").strip()
                if lbl or val:
                    out["理化性质"].append([lbl, val])
    else:
        out["理化性质"] = []
    out["生产工艺"] = str(rec.get("生产工艺") or "").strip()
    mix = rec.get("混合物试验数据")
    out["混合物试验数据"] = dict(mix) if isinstance(mix, dict) else {}
    return out


class FormulaDatabase:
    """配方管理数据库管理器"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "formula_config.json"
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        """从 JSON 加载"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("formula_config.json", {"formulas": []})
                self.rows = data.get("formulas", []) if isinstance(data, dict) else []
                if not isinstance(self.rows, list):
                    self.rows = []
                return
        except Exception:
            pass
        try:
            from src.json_store import load_json_with_recovery
            data = load_json_with_recovery(self.db_file, default={"formulas": []})
            self.rows = data.get("formulas", [])
            if not isinstance(self.rows, list):
                self.rows = []
        except ImportError:
            if self.db_file.exists():
                try:
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.rows = data.get("formulas", [])
                        if not isinstance(self.rows, list):
                            self.rows = []
                except Exception as e:
                    print(f"加载配方数据库失败: {e}")
                    self.rows = []
            else:
                self.rows = []

    def save_all(self, rows: Optional[List[Dict[str, Any]]] = None) -> None:
        """将行数据保存到文件。若传入 rows 则先替换内存再保存。"""
        if rows is not None:
            self.rows = [_normalize_record(r) for r in rows]
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("formula_config.json", {
                    "version": "1.0", "last_updated": datetime.now().isoformat(),
                    "formulas": self.rows,
                })
                return
        except Exception:
            pass
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "formulas": self.rows,
            }
            try:
                from src.json_store import atomic_save_json
                atomic_save_json(self.db_file, data)
            except ImportError:
                with open(self.db_file, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存配方数据库失败: {e}")
            raise

    def load_all(self) -> List[Dict[str, Any]]:
        """返回当前所有记录（副本）"""
        self.load()
        return [_normalize_record(r) for r in self.rows]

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

    def remove_by_index(self, index: int) -> None:
        """按行索引删除一条记录"""
        if 0 <= index < len(self.rows):
            self.rows.pop(index)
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
        """从 JSON 导入。支持 list 或 { "formulas": list }。"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            rows = data
        else:
            rows = data.get("formulas", data.get("rows", []))
        imported = 0
        for r in rows:
            if isinstance(r, dict):
                self.rows.append(_normalize_record(r))
                imported += 1
        if imported:
            self.save_all()
        return imported

    def import_from_csv(self, filepath: Path) -> int:
        """从 CSV 导入。首行列名：公司名称、产品名称、版本号、修订日期。成分列表、理化性质为 JSON 字符串。"""
        imported = 0
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rec = _default_record().copy()
                for k in [
                    "公司名称",
                    "产品名称",
                    "产品英文名称",
                    "产品编号前缀",
                    "产品型号",
                    "版本后缀",
                    "版本号",
                    "修订日期",
                    "生产工艺",
                ]:
                    for col in row:
                        if col.strip() == k:
                            rec[k] = str(row[col]).strip()
                            break
                for k in ["成分列表", "理化性质"]:
                    for col in row:
                        if col.strip() == k:
                            try:
                                val = json.loads(row[col] or "[]")
                                if k == "成分列表" and isinstance(val, list):
                                    rec[k] = val
                                elif k == "理化性质" and isinstance(val, list):
                                    rec[k] = val
                            except Exception:
                                pass
                            break
                if (rec.get("公司名称") or rec.get("产品名称") or "").strip():
                    self.rows.append(_normalize_record(rec))
                    imported += 1
        if imported:
            self.save_all()
        return imported

    def import_from_excel(self, filepath: Path) -> int:
        """从 Excel 导入。"""
        try:
            import pandas as pd
            df = pd.read_excel(filepath)
        except ImportError:
            raise Exception("需要安装 pandas 和 openpyxl 才能导入 Excel")
        keys = [
            "公司名称",
            "产品名称",
            "产品英文名称",
            "产品编号前缀",
            "产品型号",
            "版本后缀",
            "版本号",
            "修订日期",
            "成分列表",
            "理化性质",
            "生产工艺",
        ]
        imported = 0
        for _, row in df.iterrows():
            rec = _default_record().copy()
            for k in keys:
                for col in df.columns:
                    if str(col).strip() == k:
                        try:
                            v = row[col]
                        except Exception:
                            v = None
                        if v is not None:
                            if k in ("成分列表", "理化性质"):
                                if isinstance(v, str):
                                    try:
                                        v = json.loads(v)
                                    except Exception:
                                        v = [] if k == "成分列表" else []
                                rec[k] = v if isinstance(v, list) else []
                            else:
                                rec[k] = str(v).strip()
                        break
            if (rec.get("公司名称") or rec.get("产品名称") or "").strip():
                self.rows.append(_normalize_record(rec))
                imported += 1
        if imported:
            self.save_all()
        return imported
