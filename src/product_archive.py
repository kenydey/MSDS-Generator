# -*- coding: utf-8 -*-
"""
产品档案主表：语义化产品 ID，全局唯一。
"""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.product_id_generator import (
    generate_product_id,
    parse_myh_code,
    suggest_display_name,
)
from src.tds_database import normalize_product_name


def _default_archive() -> Dict[str, Any]:
    return {
        "version": "1.0",
        "suffix_registry": {},
        "products": [],
    }


class ProductArchive:
    """产品档案读写与建档"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / "product_archive.json"
        self.data: Dict[str, Any] = _default_archive()
        self.load()

    def load(self) -> None:
        try:
            from src.json_store import load_json_with_recovery
            raw = load_json_with_recovery(self.db_file, default=_default_archive())
        except ImportError:
            raw = _default_archive()
            if self.db_file.exists():
                try:
                    with open(self.db_file, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                except Exception as e:
                    print(f"加载产品档案失败: {e}")
        if isinstance(raw, dict):
            self.data = _default_archive()
            self.data.update(raw)
            if not isinstance(self.data.get("products"), list):
                self.data["products"] = []
            if not isinstance(self.data.get("suffix_registry"), dict):
                self.data["suffix_registry"] = {}
        else:
            self.data = _default_archive()

    def save(self) -> None:
        try:
            try:
                from src.json_store import atomic_save_json
                atomic_save_json(self.db_file, self.data)
            except ImportError:
                with open(self.db_file, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存产品档案失败: {e}")
            raise

    @property
    def suffix_registry(self) -> Dict[str, Dict[str, str]]:
        reg = self.data.get("suffix_registry")
        return reg if isinstance(reg, dict) else {}

    @property
    def products(self) -> List[Dict[str, Any]]:
        rows = self.data.get("products")
        return rows if isinstance(rows, list) else []

    def get_by_product_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        """按产品 ID 查找档案记录。"""
        pid = (product_id or "").strip()
        for p in self.products:
            if (p.get("产品ID") or "").strip() == pid:
                return deepcopy(p)
        return None

    def _normalized_code_for_record(self, rec: Dict[str, Any]) -> str:
        code = (rec.get("MYH产品编号") or "").strip()
        parsed = parse_myh_code(code)
        return parsed.normalized if parsed else code

    def is_id_taken_by_other_code(
        self, product_id: str, normalized_code: str, owner_product_id: str = ""
    ) -> Tuple[bool, str]:
        """若 product_id 已被其他编号变体占用，返回 (True, 占用者编号)。"""
        pid = (product_id or "").strip()
        owner = (owner_product_id or "").strip()
        norm = (normalized_code or "").strip()
        existing = self.get_by_product_id(pid)
        if existing:
            ex_id = (existing.get("产品ID") or "").strip()
            if owner and ex_id == owner:
                return False, ""
            ex_norm = self._normalized_code_for_record(existing)
            if ex_norm != norm:
                return True, ex_norm
        return False, ""

    def get_by_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        """get_by_product_id 别名。"""
        return self.get_by_product_id(product_id)

    def _find_by_myh(self, company: str, myh_code: str) -> Optional[Dict[str, Any]]:
        company = (company or "").strip()
        parsed = parse_myh_code(myh_code)
        if not parsed:
            return None
        norm_myh = parsed.normalized
        for p in self.products:
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            existing = (p.get("MYH产品编号") or "").strip()
            ep = parse_myh_code(existing)
            if ep and ep.normalized == norm_myh:
                return p
        return None

    def resolve_id(
        self,
        company: str = "",
        product_name: str = "",
        myh_code: str = "",
    ) -> Optional[str]:
        """标准名/别名/MYH 编号 → 产品ID"""
        company = (company or "").strip()
        product_name = (product_name or "").strip()
        myh_code = (myh_code or "").strip()

        if myh_code:
            found = self._find_by_myh(company, myh_code)
            if found:
                return (found.get("产品ID") or "").strip()

        norm_name = normalize_product_name(product_name)
        for p in self.products:
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            std = normalize_product_name(p.get("标准产品名称") or "")
            if std and std == norm_name:
                return (p.get("产品ID") or "").strip()
            aliases = p.get("别名") or []
            if isinstance(aliases, list):
                for a in aliases:
                    if normalize_product_name(str(a)) == norm_name:
                        return (p.get("产品ID") or "").strip()

        if product_name and not myh_code:
            from src.product_id_generator import extract_myh_from_product_name
            extracted = extract_myh_from_product_name(product_name)
            if extracted:
                found = self._find_by_myh(company, extracted)
                if found:
                    return (found.get("产品ID") or "").strip()
        return None

    def is_id_in_archive(self, product_id: str, exclude_id: str = "") -> bool:
        pid = (product_id or "").strip()
        ex = (exclude_id or "").strip()
        for p in self.products:
            cur = (p.get("产品ID") or "").strip()
            if cur == pid and cur != ex:
                return True
        return False

    def is_id_taken_in_databases(
        self, product_id: str, db_folder: Optional[Path] = None
    ) -> bool:
        """检查三库中是否已有该 product_id（孤儿记录）"""
        pid = (product_id or "").strip()
        if not pid:
            return False
        folder = db_folder or self.db_folder
        for mod_name, list_key in [
            ("msds_database", "msds_list"),
            ("tds_database", "tds_list"),
            ("formula_database", "formulas"),
        ]:
            fname = {
                "msds_database": "msds_config.json",
                "tds_database": "tds_config.json",
                "formula_database": "formula_config.json",
            }[mod_name]
            fp = folder / fname
            if not fp.exists():
                continue
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                rows = data.get(list_key, [])
                if isinstance(rows, list):
                    for r in rows:
                        if isinstance(r, dict) and (r.get("产品ID") or "").strip() == pid:
                            return True
            except Exception:
                pass
        return False

    def is_id_taken(self, product_id: str, owner_product_id: str = "") -> bool:
        pid = (product_id or "").strip()
        owner = (owner_product_id or "").strip()
        for p in self.products:
            cur = (p.get("产品ID") or "").strip()
            if cur == pid:
                if owner and cur == owner:
                    return False
                return True
        if owner and pid == owner:
            return False
        return self.is_id_taken_in_databases(product_id)

    def register_product(
        self,
        company: str,
        category: str,
        myh_code: str,
        display_name: str = "",
        aliases: Optional[List[str]] = None,
        *,
        allow_existing: bool = False,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        建档并分配产品 ID。
        返回 (success, product_id_or_error_message, record)
        """
        company = (company or "").strip()
        category = (category or "").strip()
        myh_code = (myh_code or "").strip()
        if not company:
            return False, "公司名称不能为空", None
        if not category:
            return False, "产品类别不能为空", None
        if not myh_code:
            return False, "产品编号不能为空", None

        existing = self._find_by_myh(company, myh_code)
        if existing and not allow_existing:
            pid = (existing.get("产品ID") or "").strip()
            return True, pid, deepcopy(existing)

        reg = self.suffix_registry
        result = generate_product_id(
            myh_code, category, reg, mutate_registry=True
        )
        if not result.ok:
            return False, result.error, None

        product_id = result.product_id
        parsed = result.parsed
        norm_code = parsed.normalized
        conflict, occupier = self.is_id_taken_by_other_code(product_id, norm_code)
        if conflict:
            return False, f"产品 ID {product_id} 已被「{occupier}」占用", None
        if self.is_id_taken_in_databases(product_id) and not existing:
            in_archive = any(
                (p.get("产品ID") or "").strip() == product_id for p in self.products
            )
            if not in_archive:
                return False, f"产品 ID {product_id} 已在三库中使用，请检查产品编号或后缀", None

        std_name = (display_name or "").strip() or suggest_display_name(category, myh_code)
        alias_list = list(aliases or [])
        norm_std = normalize_product_name(std_name)
        for a in alias_list:
            if normalize_product_name(a) == norm_std:
                break
        else:
            if std_name:
                alias_list.append(std_name.replace(" ", ""))

        record = {
            "产品ID": product_id,
            "公司名称": company,
            "产品类别": category,
            "MYH产品编号": parsed.normalized,
            "标准产品名称": std_name,
            "别名": alias_list,
            "默认Logo": "",
            "备注": "",
            "created_at": datetime.now().isoformat(),
        }

        if existing:
            for i, p in enumerate(self.data["products"]):
                if (p.get("产品ID") or "").strip() == (existing.get("产品ID") or "").strip():
                    record["created_at"] = p.get("created_at") or record["created_at"]
                    self.data["products"][i] = record
                    break
        else:
            self.data["products"].append(record)

        self.data["suffix_registry"] = reg
        self.save()
        return True, product_id, deepcopy(record)

    def add_alias(self, product_id: str, alias: str) -> bool:
        pid = (product_id or "").strip()
        alias = (alias or "").strip()
        if not pid or not alias:
            return False
        for p in self.data["products"]:
            if (p.get("产品ID") or "").strip() == pid:
                aliases = p.get("别名") or []
                if not isinstance(aliases, list):
                    aliases = []
                if alias not in aliases:
                    aliases.append(alias)
                p["别名"] = aliases
                self.save()
                return True
        return False

    def count_versions_by_id(self, product_id: str) -> Dict[str, int]:
        """统计三库中该 product_id 的版本数"""
        pid = (product_id or "").strip()
        counts = {"msds": 0, "tds": 0, "formula": 0}
        if not pid:
            return counts
        try:
            from src.msds_database import MSDSDatabase
            from src.tds_database import TDSDatabase
            from src.formula_database import FormulaDatabase

            for db, key in [
                (MSDSDatabase(self.db_folder), "msds"),
                (TDSDatabase(self.db_folder), "tds"),
                (FormulaDatabase(self.db_folder), "formula"),
            ]:
                matches = db.get_by_product_id(pid)
                counts[key] = len(matches)
        except Exception:
            pass
        return counts
