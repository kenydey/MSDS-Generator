# -*- coding: utf-8 -*-
"""成分表管理：存储和管理 MSDS 成分信息"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, List, Dict


class IngredientManager:
    """成分表管理器"""

    def __init__(self, storage_path: Path | None = None):
        if storage_path is None:
            storage_path = Path.home() / ".msds_ingredients.json"
        self.storage_path = Path(storage_path)
        self.ingredients: List[Dict[str, Any]] = []

    def load(self) -> None:
        """从文件加载成分表"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                data = remote_backend.load_document("ingredients.json", [])
                self.ingredients = data if isinstance(data, list) else []
                return
        except Exception:
            pass
        if self.storage_path.exists():
            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.ingredients = json.load(f)
            except Exception:
                self.ingredients = []
        else:
            self.ingredients = []

    def save(self) -> None:
        """保存成分表到文件"""
        try:
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("ingredients.json", self.ingredients)
                return
        except Exception:
            pass
        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self.ingredients, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def add_ingredient(
        self,
        chinese_name: str = "",
        english_name: str = "",
        cas_number: str = "",
        concentration: str = "",
    ) -> None:
        """添加成分"""
        if not (chinese_name or english_name or cas_number):
            return
        self.ingredients.append({
            "chinese_name": chinese_name.strip(),
            "english_name": english_name.strip(),
            "cas_number": cas_number.strip(),
            "concentration": concentration.strip(),
        })
        self.save()

    def remove_ingredient(self, index: int) -> None:
        """删除成分"""
        if 0 <= index < len(self.ingredients):
            self.ingredients.pop(index)
            self.save()

    def update_ingredient(
        self,
        index: int,
        chinese_name: str = "",
        english_name: str = "",
        cas_number: str = "",
        concentration: str = "",
    ) -> None:
        """更新成分"""
        if 0 <= index < len(self.ingredients):
            self.ingredients[index] = {
                "chinese_name": chinese_name.strip(),
                "english_name": english_name.strip(),
                "cas_number": cas_number.strip(),
                "concentration": concentration.strip(),
            }
            self.save()

    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有成分"""
        return self.ingredients.copy()

    def set_all(self, ingredients: List[Dict[str, Any]]) -> None:
        """批量替换成分列表"""
        self.ingredients = [dict(i) for i in (ingredients or [])]
        self.save()

    def clear(self) -> None:
        """清空成分表"""
        self.ingredients = []
        self.save()
