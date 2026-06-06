# -*- coding: utf-8 -*-
"""
常见化学品CAS号列表管理模块
支持维护常见化学品的CAS号、中英文名称和分子式
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


class CommonChemicalDatabase:
    """常见化学品CAS号列表管理器"""
    
    def __init__(self, db_folder: Optional[Path] = None, auto_load: bool = True):
        """
        初始化常见化学品数据库
        
        Args:
            db_folder: 数据库文件夹路径，默认为项目根目录下的 'chemical_database' 文件夹
            auto_load: 是否在初始化时自动从文件加载；设为 False 时可配合 load_from_list 由后台加载
        """
        if db_folder is None:
            # 默认数据库文件夹
            db_folder = Path(__file__).parent.parent / "chemical_database"
        
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        
        self.db_file = self.db_folder / "common_chemicals.json"
        self.chemicals: List[Dict[str, Any]] = []
        if auto_load:
            self.load()
    
    def load(self) -> None:
        """从文件加载常见化学品列表"""
        if self.db_file.exists():
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.chemicals = data.get("chemicals", [])
            except Exception as e:
                print(f"加载常见化学品列表失败: {e}")
                self.chemicals = []
        else:
            self.chemicals = []

    def load_from_list(self, chemicals: List[Dict[str, Any]]) -> None:
        """将后台加载的化学品列表写入内存，用于异步加载场景。"""
        self.chemicals = list(chemicals) if chemicals else []
    
    def save(self) -> None:
        """保存常见化学品列表到文件"""
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "chemicals": self.chemicals,
            }
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存常见化学品列表失败: {e}")
            raise
    
    def save_all(self, chemicals_list: List[Dict[str, Any]]) -> None:
        """
        保存所有化学品（替换现有数据）
        
        Args:
            chemicals_list: 化学品列表
        """
        self.chemicals = chemicals_list
        self.save()
    
    def add_chemical(
        self,
        cas_number: str = "",
        chinese_name: str = "",
        english_name: str = "",
        mf: str = "",
    ) -> int:
        """
        添加化学品
        
        Returns:
            新添加的化学品序号
        """
        index = len(self.chemicals) + 1
        chemical = {
            "index": index,
            "cas_number": cas_number.strip(),
            "chinese_name": chinese_name.strip(),
            "english_name": english_name.strip(),
            "mf": mf.strip(),
        }
        self.chemicals.append(chemical)
        self.save()
        return index
    
    def update_chemical(
        self,
        index: int,
        cas_number: str = "",
        chinese_name: str = "",
        english_name: str = "",
        mf: str = "",
    ) -> bool:
        """更新化学品信息"""
        idx = index - 1  # 转换为列表索引
        if 0 <= idx < len(self.chemicals):
            self.chemicals[idx].update({
                "cas_number": cas_number.strip(),
                "chinese_name": chinese_name.strip(),
                "english_name": english_name.strip(),
                "mf": mf.strip(),
            })
            self.save()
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
        """根据名称查找化学品（支持中文名、英文名）"""
        name = name.strip().lower()
        results = []
        for chem in self.chemicals:
            chinese = chem.get("chinese_name", "").lower()
            english = chem.get("english_name", "").lower()
            if name in chinese or name in english:
                results.append(chem)
        return results

    def _relevance_score(self, chem: Dict[str, Any], query: str) -> tuple:
        """计算单条结果与查询的匹配度，返回 (score, len_matched)。完全匹配100，前缀70，包含40；同分数时较短优先。"""
        q = query.strip().lower()
        ch = (chem.get("chinese_name") or "").lower()
        en = (chem.get("english_name") or "").lower()
        best = (0, 9999)
        for s in [ch, en]:
            if not s or q not in s:
                continue
            if q == s:
                return (100, len(s))
            if s.startswith(q):
                cand = (70, len(s))
            else:
                cand = (40, len(s))
            if cand[0] > best[0] or (cand[0] == best[0] and cand[1] < best[1]):
                best = cand
        return best

    def sort_by_relevance(self, results: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
        """按匹配度排序 search_by_name 的结果：完全匹配 > 前缀匹配 > 包含匹配，同分数时较短名称优先。"""
        def sort_key(c: Dict[str, Any]) -> tuple:
            score, length = self._relevance_score(c, query)
            return (-score, length)
        return sorted(results, key=sort_key)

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
                        cas_number=chem_data.get("cas_number", chem_data.get("CAS No.", chem_data.get("CAS", ""))),
                        chinese_name=chem_data.get("chinese_name", chem_data.get("中文名称", "")),
                        english_name=chem_data.get("english_name", chem_data.get("英文名称", "")),
                        mf=chem_data.get("mf", chem_data.get("MF", chem_data.get("分子式", ""))),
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
                "cas_number": ["CAS No.", "CAS号", "CAS", "cas_number", "CAS Number"],
                "chinese_name": ["中文名称", "中文名", "名称", "chinese_name", "Chinese Name", "中文"],
                "english_name": ["英文名称", "英文名", "english_name", "English Name", "英文"],
                "mf": ["MF", "分子式", "molecular_formula", "Molecular Formula", "化学式"],
            }
            
            imported = 0
            for _, row in df.iterrows():
                cas_number = ""
                chinese_name = ""
                english_name = ""
                mf = ""
                
                # 尝试从不同列名获取数据
                for key, possible_names in column_mapping.items():
                    for col_name in possible_names:
                        if col_name in df.columns:
                            value = str(row[col_name]) if pd.notna(row[col_name]) else ""
                            if key == "cas_number":
                                cas_number = value
                            elif key == "chinese_name":
                                chinese_name = value
                            elif key == "english_name":
                                english_name = value
                            elif key == "mf":
                                mf = value
                            break
                
                if cas_number or chinese_name or english_name:
                    self.add_chemical(
                        cas_number=cas_number,
                        chinese_name=chinese_name,
                        english_name=english_name,
                        mf=mf,
                    )
                    imported += 1
            
            return imported
        except ImportError:
            raise Exception("需要安装pandas和openpyxl库才能导入Excel文件")
        except Exception as e:
            raise Exception(f"导入Excel文件失败: {e}")
    
    def import_from_csv(self, csv_file: Path) -> int:
        """
        从CSV文件导入化学品
        
        Returns:
            导入的化学品数量
        """
        try:
            # 列名映射（支持多种列名格式）
            column_mapping = {
                "cas_number": ["CAS No.", "CAS号", "CAS", "cas_number", "CAS Number"],
                "chinese_name": ["中文名称", "中文名", "名称", "chinese_name", "Chinese Name", "中文"],
                "english_name": ["英文名称", "英文名", "english_name", "English Name", "英文"],
                "mf": ["MF", "分子式", "molecular_formula", "Molecular Formula", "化学式"],
            }
            
            imported = 0
            with open(csv_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames or []
                
                for row in reader:
                    cas_number = ""
                    chinese_name = ""
                    english_name = ""
                    mf = ""
                    
                    # 尝试从不同列名获取数据
                    for key, possible_names in column_mapping.items():
                        for col_name in possible_names:
                            if col_name in fieldnames and row.get(col_name):
                                value = row[col_name].strip()
                                if key == "cas_number":
                                    cas_number = value
                                elif key == "chinese_name":
                                    chinese_name = value
                                elif key == "english_name":
                                    english_name = value
                                elif key == "mf":
                                    mf = value
                                break
                    
                    if cas_number or chinese_name or english_name:
                        self.add_chemical(
                            cas_number=cas_number,
                            chinese_name=chinese_name,
                            english_name=english_name,
                            mf=mf,
                        )
                        imported += 1
            
            return imported
        except Exception as e:
            raise Exception(f"导入CSV文件失败: {e}")
    
    def clear(self) -> None:
        """清空所有化学品"""
        self.chemicals = []
        self.save()
    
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
        
        # 先尝试CAS号
        if self._looks_like_cas(identifier):
            result = self.search_by_cas(identifier)
            if result:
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
