# -*- coding: utf-8 -*-
"""
公司配置数据库模块。
存储公司名称、颜色配置、Logo、文件模板及 MSDS 第一部分企业信息（地址、电话、Email、紧急联络信息）。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


# 默认列名（导入时映射）
COLUMN_NAMES = ["公司名称", "颜色配置", "公司Logo", "文件模板"]
EXTRA_KEYS = ["地址", "电话", "Email", "紧急联络信息"]


def _default_row() -> Dict[str, str]:
    return {
        "公司名称": "",
        "颜色配置": "",
        "公司Logo": "",
        "文件模板": "",
        "地址": "",
        "电话": "",
        "Email": "",
        "紧急联络信息": "",
    }


class CompanyConfigDatabase:
    """公司配置数据库管理器"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "company_config.json"
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        """从 JSON 加载"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("company_config.json", {"companies": []})
                self.rows = data.get("companies", []) if isinstance(data, dict) else []
                if not isinstance(self.rows, list):
                    self.rows = []
                return
        except Exception:
            pass
        if self.db_file.exists():
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.rows = data.get("companies", [])
                    if not isinstance(self.rows, list):
                        self.rows = []
            except Exception as e:
                print(f"加载公司配置数据库失败: {e}")
                self.rows = []
        else:
            self.rows = []

    def save_all(self, rows: Optional[List[Dict[str, Any]]] = None) -> None:
        """将行数据保存到文件。若传入 rows 则先替换内存再保存。"""
        if rows is not None:
            self.rows = [self._normalize_row(r) for r in rows]
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("company_config.json", {
                    "version": "1.0", "last_updated": datetime.now().isoformat(),
                    "companies": self.rows,
                })
                return
        except Exception:
            pass
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "companies": self.rows,
            }
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存公司配置数据库失败: {e}")
            raise

    def _normalize_row(self, row: Dict[str, Any]) -> Dict[str, str]:
        out = _default_row().copy()
        for k in list(out.keys()):
            if k in row and row[k] is not None:
                out[k] = str(row[k]).strip()
        return out

    def load_all(self) -> List[Dict[str, Any]]:
        """返回当前所有行（副本）"""
        self.load()
        return [self._normalize_row(r) for r in self.rows]

    def add_row(self, row: Optional[Dict[str, Any]] = None) -> None:
        """追加一行并保存"""
        self.rows.append(self._normalize_row(row or {}))
        self.save_all()

    def clear_all(self) -> None:
        """清空内存并保存"""
        self.rows = []
        self.save_all()

    def get_by_company_name(self, name: str) -> Optional[Dict[str, Any]]:
        """按公司名称取一条记录"""
        name = (name or "").strip()
        for r in self.rows:
            if (r.get("公司名称") or "").strip() == name:
                return dict(self._normalize_row(r))
        return None

    def upsert_by_company_name(self, name: str, record: Dict[str, Any]) -> None:
        """按公司名称更新或插入一条记录"""
        name = (name or "").strip()
        record = self._normalize_row(record)
        record["公司名称"] = name or record.get("公司名称", "")
        for i, r in enumerate(self.rows):
            if (r.get("公司名称") or "").strip() == name:
                self.rows[i] = record
                self.save_all()
                return
        self.rows.append(record)
        self.save_all()

    def import_from_json(self, filepath: Path) -> int:
        """从 JSON 文件导入。文件应为 list 或 { "companies": list }。"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            rows = data
        else:
            rows = data.get("companies", data.get("rows", []))
        imported = 0
        for r in rows:
            if isinstance(r, dict):
                self.rows.append(self._normalize_row(r))
                imported += 1
        if imported:
            self.save_all()
        return imported

    def import_from_csv(self, filepath: Path) -> int:
        """从 CSV 导入，首行为列名。列名映射：公司名称/颜色配置/公司Logo/文件模板 及 地址/电话/Email/紧急联络信息。"""
        imported = 0
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rec = _default_row().copy()
                for k in list(rec.keys()):
                    for col in row:
                        if col.strip() == k or col.replace(" ", "") == k.replace(" ", ""):
                            rec[k] = str(row[col]).strip()
                            break
                if (rec.get("公司名称") or "").strip():
                    self.rows.append(rec)
                    imported += 1
        if imported:
            self.save_all()
        return imported

    def import_from_excel(self, filepath: Path) -> int:
        """从 Excel 导入，列名同 CSV。"""
        try:
            import pandas as pd
            df = pd.read_excel(filepath)
        except ImportError:
            raise Exception("需要安装 pandas 和 openpyxl 才能导入 Excel")
        keys = COLUMN_NAMES + EXTRA_KEYS
        imported = 0
        for _, row in df.iterrows():
            rec = _default_row().copy()
            for k in keys:
                for col in df.columns:
                    if (str(col).strip() == k or str(col).replace(" ", "") == k.replace(" ", "")):
                        try:
                            v = row[col]
                        except Exception:
                            v = None
                        if v is not None and (str(v).strip() or k == "公司名称"):
                            rec[k] = str(v).strip()
                        break
            if (rec.get("公司名称") or "").strip():
                self.rows.append(rec)
                imported += 1
        if imported:
            self.save_all()
        return imported


def get_last_session_path() -> Path:
    """会话持久化文件路径（与项目 chemical_database 同级的 last_session.json，或用户目录）。"""
    base = Path(__file__).parent.parent
    return base / "last_session.json"
