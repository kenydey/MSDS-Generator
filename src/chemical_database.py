# -*- coding: utf-8 -*-
"""
危险化学品信息表管理模块
支持本地维护危险化学品信息，作为数据源第一优先级
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


class ChemicalDatabase:
    """危险化学品信息表管理器"""
    
    def __init__(self, db_folder: Optional[Path] = None):
        """
        初始化危险化学品数据库
        
        Args:
            db_folder: 数据库文件夹路径，默认为项目根目录下的 'chemical_database' 文件夹
        """
        if db_folder is None:
            # 默认数据库文件夹
            db_folder = Path(__file__).parent.parent / "chemical_database"
        
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        
        self.db_file = self.db_folder / "hazard_chemical_info.json"
        self.chemicals: List[Dict[str, Any]] = []
        self._cas_index: Dict[str, Dict[str, Any]] = {}
        self.load()
    
    def _rebuild_index(self) -> None:
        """根据 self.chemicals 重建 CAS 索引"""
        self._cas_index = {}
        for chem in self.chemicals:
            cas = (chem.get("cas_number") or "").strip()
            if cas and self._looks_like_cas(cas):
                self._cas_index[cas] = chem
    
    def load(self) -> None:
        """从文件加载危险化学品信息表"""
        if self.db_file.exists():
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.chemicals = data.get("chemicals", [])
            except Exception as e:
                print(f"加载危险化学品信息表失败: {e}")
                self.chemicals = []
        else:
            # 兼容迁移：若 hazard_chemical_info.json 不存在且 chemical_info.json 存在，则迁移
            legacy_file = self.db_folder / "chemical_info.json"
            if legacy_file.exists():
                try:
                    shutil.copy2(legacy_file, self.db_file)
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self.chemicals = data.get("chemicals", [])
                except Exception as e:
                    print(f"迁移 chemical_info.json 至 hazard_chemical_info.json 失败: {e}")
                    self.chemicals = []
            else:
                self.chemicals = []
        self._rebuild_index()
    
    def save(self) -> None:
        """保存危险化学品信息表到文件"""
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "chemicals": self.chemicals,
            }
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存危险化学品信息表失败: {e}")
            raise
    
    def add_chemical(
        self,
        chinese_name: str = "",
        alias: str = "",
        english_name: str = "",
        cas_number: str = "",
        hazard_category: str = "",
        notes: str = "",
    ) -> int:
        """
        添加化学品
        
        Returns:
            新添加的化学品序号
        """
        index = len(self.chemicals) + 1
        chemical = {
            "index": index,
            "chinese_name": chinese_name.strip(),
            "alias": alias.strip(),
            "english_name": english_name.strip(),
            "cas_number": cas_number.strip(),
            "hazard_category": hazard_category.strip(),
            "notes": notes.strip(),
        }
        self.chemicals.append(chemical)
        self.save()
        self._rebuild_index()
        return index
    
    def update_chemical(
        self,
        index: int,
        chinese_name: str = "",
        alias: str = "",
        english_name: str = "",
        cas_number: str = "",
        hazard_category: str = "",
        notes: str = "",
    ) -> bool:
        """更新化学品信息"""
        idx = index - 1  # 转换为列表索引
        if 0 <= idx < len(self.chemicals):
            self.chemicals[idx].update({
                "chinese_name": chinese_name.strip(),
                "alias": alias.strip(),
                "english_name": english_name.strip(),
                "cas_number": cas_number.strip(),
                "hazard_category": hazard_category.strip(),
                "notes": notes.strip(),
            })
            self.save()
            self._rebuild_index()
            return True
        return False
    
    def delete_chemical(self, index: int) -> bool:
        """删除化学品"""
        idx = index - 1
        if 0 <= idx < len(self.chemicals):
            self.chemicals.pop(idx)
            # 重新编号
            for i, chem in enumerate(self.chemicals):
                chem["index"] = i + 1
            self.save()
            self._rebuild_index()
            return True
        return False
    
    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有化学品"""
        return self.chemicals.copy()
    
    def search_by_cas(self, cas: str) -> Optional[Dict[str, Any]]:
        """根据CAS号查找化学品"""
        cas = cas.strip()
        for chem in self.chemicals:
            if chem.get("cas_number", "").strip() == cas:
                return chem
        return None
    
    def search_by_name(self, name: str) -> List[Dict[str, Any]]:
        """根据名称查找化学品：优先完全一致（中文名/英文名/别名），其次子串包含"""
        name = (name or "").strip().lower()
        if not name:
            return []
        exact: List[Dict[str, Any]] = []
        substring: List[Dict[str, Any]] = []
        for chem in self.chemicals:
            chinese = (chem.get("chinese_name") or "").strip().lower()
            english = (chem.get("english_name") or "").strip().lower()
            alias_str = (chem.get("alias") or "").strip().lower()
            aliases = [a.strip() for a in alias_str.replace("；", ";").replace("，", ",").split(";") if a.strip()]
            if chinese == name or english == name:
                exact.append(chem)
                continue
            if any(a == name for a in aliases):
                exact.append(chem)
                continue
            if name in chinese or name in english or name in alias_str:
                substring.append(chem)
        return exact if exact else substring
    
    def import_from_json(self, json_file: Path) -> int:
        """
        从JSON文件导入化学品
        
        Returns:
            导入的化学品数量
        """
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            imported = 0
            chemicals_list = []
            
            # 支持多种JSON格式
            if isinstance(data, list):
                chemicals_list = data
            elif isinstance(data, dict):
                chemicals_list = data.get("chemicals", [])
            
            for chem_data in chemicals_list:
                if isinstance(chem_data, dict):
                    self.add_chemical(
                        chinese_name=chem_data.get("chinese_name", ""),
                        alias=chem_data.get("alias", ""),
                        english_name=chem_data.get("english_name", ""),
                        cas_number=chem_data.get("cas_number", ""),
                        hazard_category=chem_data.get("hazard_category", ""),
                        notes=chem_data.get("notes", ""),
                    )
                    imported += 1
            
            return imported
        except Exception as e:
            raise Exception(f"导入JSON文件失败: {e}")
    
    def import_from_excel(self, excel_file: Path) -> int:
        """
        从Excel文件导入化学品
        
        Returns:
            导入的化学品数量
        """
        try:
            import pandas as pd
            
            df = pd.read_excel(excel_file)
            
            # 列名映射（支持多种列名格式）
            column_mapping = {
                "chinese_name": ["中文名称", "中文名", "名称", "chinese_name", "Chinese Name"],
                "alias": ["别名", "alias", "Alias"],
                "english_name": ["英文名称", "英文名", "english_name", "English Name"],
                "cas_number": ["CAS号", "CAS", "cas_number", "CAS Number"],
                "hazard_category": ["危险性类别", "危险类别", "hazard_category", "Hazard Category"],
                "notes": ["备注", "notes", "Notes", "说明"],
            }
            
            imported = 0
            for _, row in df.iterrows():
                chinese_name = ""
                alias = ""
                english_name = ""
                cas_number = ""
                hazard_category = ""
                notes = ""
                
                # 尝试从不同列名获取数据
                for key, possible_names in column_mapping.items():
                    for col_name in possible_names:
                        if col_name in df.columns:
                            value = str(row[col_name]) if pd.notna(row[col_name]) else ""
                            if key == "chinese_name":
                                chinese_name = value
                            elif key == "alias":
                                alias = value
                            elif key == "english_name":
                                english_name = value
                            elif key == "cas_number":
                                cas_number = value
                            elif key == "hazard_category":
                                hazard_category = value
                            elif key == "notes":
                                notes = value
                            break
                
                if chinese_name or english_name or cas_number:
                    self.add_chemical(
                        chinese_name=chinese_name,
                        alias=alias,
                        english_name=english_name,
                        cas_number=cas_number,
                        hazard_category=hazard_category,
                        notes=notes,
                    )
                    imported += 1
            
            return imported
        except ImportError:
            raise Exception("需要安装pandas和openpyxl库才能导入Excel文件")
        except Exception as e:
            raise Exception(f"导入Excel文件失败: {e}")
    
    def clear(self) -> None:
        """清空所有化学品"""
        self.chemicals = []
        self.save()
        self._rebuild_index()
    
    def lookup_chemical(self, identifier: str) -> Optional[Dict[str, Any]]:
        """
        查找化学品（优先CAS号，其次名称）
        
        Args:
            identifier: CAS号或名称
        
        Returns:
            找到的化学品信息，如果未找到返回None
        """
        identifier = identifier.strip()
        if not identifier:
            return None
        
        # 先尝试 CAS 索引（O(1)）
        if self._looks_like_cas(identifier):
            result = self._cas_index.get(identifier)
            if result is not None:
                return result
        
        # 再尝试名称
        results = self.search_by_name(identifier)
        if results:
            return results[0]  # 返回第一个匹配的
        
        return None
    
    def _looks_like_cas(self, s: str) -> bool:
        """判断是否为CAS号格式"""
        import re
        return bool(re.match(r"^\d{2,7}-\d{2}-\d$", s.strip()))
