# -*- coding: utf-8 -*-
"""
职业接触限值 EH40 数据库管理模块
存储：中文名称、英文名称、CAS No.、长期接触限值(8h TWA)(ppm/mg/m³)、短期接触限值(15min)(ppm/mg/m³)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


class OelEh40Database:
    """职业接触限值 EH40 数据库管理器"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "oel_eh40.json"
        self.records: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        """从 JSON 加载"""
        if self.db_file.exists():
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.records = data.get("records", [])
            except Exception as e:
                print(f"加载 EH40 职业接触限值数据库失败: {e}")
                self.records = []
        else:
            self.records = []

    def save(self) -> None:
        """保存到 JSON"""
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "records": self.records,
            }
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存 EH40 职业接触限值数据库失败: {e}")
            raise

    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有记录"""
        return self.records.copy()

    def add_record(
        self,
        name_cn: str = "",
        name_en: str = "",
        cas_number: str = "",
        oel_8h_ppm: str = "",
        oel_8h_mg_m3: str = "",
        oel_15m_ppm: str = "",
        oel_15m_mg_m3: str = "",
    ) -> int:
        """添加一条记录"""
        index = len(self.records) + 1
        rec = {
            "index": index,
            "name_cn": (name_cn or "").strip(),
            "name_en": (name_en or "").strip(),
            "cas_number": (cas_number or "").strip(),
            "oel_8h_ppm": (oel_8h_ppm or "").strip(),
            "oel_8h_mg_m3": (oel_8h_mg_m3 or "").strip(),
            "oel_15m_ppm": (oel_15m_ppm or "").strip(),
            "oel_15m_mg_m3": (oel_15m_mg_m3 or "").strip(),
        }
        self.records.append(rec)
        self.save()
        return index

    def update_record(
        self,
        index: int,
        name_cn: str = "",
        name_en: str = "",
        cas_number: str = "",
        oel_8h_ppm: str = "",
        oel_8h_mg_m3: str = "",
        oel_15m_ppm: str = "",
        oel_15m_mg_m3: str = "",
    ) -> None:
        """按 index 更新记录"""
        for rec in self.records:
            if rec.get("index") == index:
                if name_cn is not None:
                    rec["name_cn"] = (name_cn or "").strip()
                if name_en is not None:
                    rec["name_en"] = (name_en or "").strip()
                if cas_number is not None:
                    rec["cas_number"] = (cas_number or "").strip()
                if oel_8h_ppm is not None:
                    rec["oel_8h_ppm"] = (oel_8h_ppm or "").strip()
                if oel_8h_mg_m3 is not None:
                    rec["oel_8h_mg_m3"] = (oel_8h_mg_m3 or "").strip()
                if oel_15m_ppm is not None:
                    rec["oel_15m_ppm"] = (oel_15m_ppm or "").strip()
                if oel_15m_mg_m3 is not None:
                    rec["oel_15m_mg_m3"] = (oel_15m_mg_m3 or "").strip()
                self.save()
                return
        raise ValueError(f"未找到索引为 {index} 的记录")

    def delete_record(self, index: int) -> None:
        """按 index 删除记录并重新编号"""
        self.records = [r for r in self.records if r.get("index") != index]
        for i, rec in enumerate(self.records, 1):
            rec["index"] = i
        self.save()

    def clear_all(self) -> None:
        """清空所有记录"""
        self.records = []
        self.save()

    def get_oel_rows_by_cas(
        self, cas: str, component_name: str = ""
    ) -> List[Dict[str, str]]:
        """按 CAS 查表，返回标准化 OEL 行列表（8h TWA / 15min STEL 各占一行）。"""
        out: List[Dict[str, str]] = []
        cas_norm = (cas or "").strip().lower().replace(" ", "")
        name_norm = (component_name or "").strip().lower().replace(" ", "")
        looks_like_cas = bool(re.match(r"^\d{2,7}-\d{2}-\d$", cas_norm)) if cas_norm else False
        if not cas_norm and not name_norm:
            return out
        for rec in self.records:
            rec_cas = (rec.get("cas_number") or "").strip().lower().replace(" ", "")
            rec_names = {
                (rec.get("name_cn") or "").strip().lower().replace(" ", ""),
                (rec.get("name_en") or "").strip().lower().replace(" ", ""),
            }
            matched = bool(cas_norm and rec_cas == cas_norm)
            if not matched and (not looks_like_cas):
                matched = bool(name_norm and name_norm in rec_names)
            if not matched:
                continue
            name = (
                (component_name or "").strip()
                or (rec.get("name_cn") or "").strip()
                or (rec.get("name_en") or "").strip()
            )
            display_cas = (rec.get("cas_number") or cas or "").strip() if not looks_like_cas else (cas or "").strip()
            base = {
                "组分名称": name or component_name or "",
                "CAS No.": display_cas,
                "标准来源": "EH40 (UK)",
                "临界效应": "",
                "备注": "",
            }
            v8p = (rec.get("oel_8h_ppm") or "").strip()
            if v8p:
                out.append({**base, "限值": f"{v8p} ppm", "类型": "TWA"})
            v8m = (rec.get("oel_8h_mg_m3") or "").strip()
            if v8m:
                out.append({**base, "限值": f"{v8m} mg/m³", "类型": "TWA"})
            v15p = (rec.get("oel_15m_ppm") or "").strip()
            if v15p:
                out.append({**base, "限值": f"{v15p} ppm", "类型": "STEL"})
            v15m = (rec.get("oel_15m_mg_m3") or "").strip()
            if v15m:
                out.append({**base, "限值": f"{v15m} mg/m³", "类型": "STEL"})
        return out
