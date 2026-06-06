# -*- coding: utf-8 -*-
"""
防范说明数据库管理模块
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime


class PrecautionStatementDatabase:
    """防范说明数据库管理器"""
    
    def __init__(self, db_folder: Optional[Path] = None):
        """
        初始化防范说明数据库
        
        Args:
            db_folder: 数据库文件夹路径，默认为项目根目录下的 'chemical_database' 文件夹
        """
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        
        self.db_file = self.db_folder / "precaution_statements.json"
        self.statements: List[Dict[str, Any]] = []
        self.load()
    
    def load(self) -> None:
        """从文件加载防范说明数据"""
        if self.db_file.exists():
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.statements = data.get("statements", [])
            except Exception as e:
                print(f"加载防范说明数据库失败: {e}")
                self.statements = []
        else:
            self.statements = []
    
    def save(self) -> None:
        """保存防范说明数据到文件"""
        try:
            data = {
                "version": "1.0",
                "last_updated": datetime.now().isoformat(),
                "statements": self.statements,
            }
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存防范说明数据库失败: {e}")
            raise
    
    def add_statement(
        self,
        precaution_category: str = "",
        code: str = "",
        statement: str = "",
        hazard_type: str = "",
        hazard_category: str = "",
        usage_condition: str = "",
    ) -> int:
        """添加防范说明"""
        index = len(self.statements) + 1
        stmt = {
            "index": index,
            "precaution_category": precaution_category.strip(),
            "code": code.strip(),
            "statement": statement.strip(),
            "hazard_type": hazard_type.strip(),
            "hazard_category": hazard_category.strip(),
            "usage_condition": usage_condition.strip(),
        }
        self.statements.append(stmt)
        self.save()
        return index
    
    def update_statement(
        self,
        index: int,
        precaution_category: str = "",
        code: str = "",
        statement: str = "",
        hazard_type: str = "",
        hazard_category: str = "",
        usage_condition: str = "",
    ) -> None:
        """更新防范说明"""
        for stmt in self.statements:
            if stmt.get("index") == index:
                if precaution_category:
                    stmt["precaution_category"] = precaution_category.strip()
                if code:
                    stmt["code"] = code.strip()
                if statement:
                    stmt["statement"] = statement.strip()
                if hazard_type:
                    stmt["hazard_type"] = hazard_type.strip()
                if hazard_category:
                    stmt["hazard_category"] = hazard_category.strip()
                if usage_condition:
                    stmt["usage_condition"] = usage_condition.strip()
                self.save()
                return
        raise ValueError(f"未找到索引为 {index} 的防范说明")
    
    def delete_statement(self, index: int) -> None:
        """删除防范说明"""
        self.statements = [s for s in self.statements if s.get("index") != index]
        # 重新编号
        for i, stmt in enumerate(self.statements, 1):
            stmt["index"] = i
        self.save()
    
    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有防范说明"""
        return self.statements.copy()
    
    def clear(self) -> None:
        """清空所有数据"""
        self.statements = []
        self.save()
    
    def import_from_excel(self, excel_file: Path) -> int:
        """从Excel文件导入"""
        try:
            import pandas as pd
            
            df = pd.read_excel(excel_file)
            
            # 列名映射
            column_mapping = {
                "precaution_category": ["防范类别", "precaution_category", "Precaution Category", "类别"],
                "code": ["代码", "code", "Code", "P代码", "p_code"],
                "statement": ["防范说明", "statement", "Statement", "说明", "描述"],
                "hazard_type": ["危险种类", "hazard_type", "Hazard Type", "种类", "类型"],
                "hazard_category": ["危险类别", "hazard_category", "Hazard Category", "类别", "分类"],
                "usage_condition": ["使用条件", "usage_condition", "Usage Condition", "条件", "使用"],
            }
            
            imported = 0
            for _, row in df.iterrows():
                precaution_category = ""
                code = ""
                statement = ""
                hazard_type = ""
                hazard_category = ""
                usage_condition = ""
                
                # 尝试从不同列名获取数据（空值保持为空）
                for key, possible_names in column_mapping.items():
                    for col_name in possible_names:
                        if col_name in df.columns:
                            value = row[col_name]
                            if pd.notna(value):
                                value_str = str(value).strip()
                                if key == "precaution_category":
                                    precaution_category = value_str
                                elif key == "code":
                                    code = value_str
                                elif key == "statement":
                                    statement = value_str
                                elif key == "hazard_type":
                                    hazard_type = value_str
                                elif key == "hazard_category":
                                    hazard_category = value_str
                                elif key == "usage_condition":
                                    usage_condition = value_str
                            break
                
                if code or statement:
                    self.add_statement(
                        precaution_category, code, statement,
                        hazard_type, hazard_category, usage_condition
                    )
                    imported += 1
            
            return imported
        except ImportError:
            raise Exception("需要安装pandas和openpyxl库才能导入Excel文件")
        except Exception as e:
            raise Exception(f"导入Excel文件失败: {e}")
