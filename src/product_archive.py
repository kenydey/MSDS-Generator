# -*- coding: utf-8 -*-
"""产品档案主表：产品 ID 按公司隔离，唯一性为 (公司名称, 产品ID)。"""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.company_product_category import CompanyProductCategoryDatabase
from src.product_id_generator import (
    generate_product_id,
    parse_myh_code,
)
from src.tds_database import normalize_product_name


def _default_archive() -> Dict[str, Any]:
    return {
        "version": "1.0",
        "suffix_registry": {},
        "products": [],
    }


class ProductArchive:
    """产品档案读写与建档。"""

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
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                raw = remote_backend.load_document("product_archive.json", _default_archive())
                if isinstance(raw, dict):
                    self.data = _default_archive()
                    self.data.update(raw)
                    if not isinstance(self.data.get("products"), list):
                        self.data["products"] = []
                    if not isinstance(self.data.get("suffix_registry"), dict):
                        self.data["suffix_registry"] = {}
                else:
                    self.data = _default_archive()
                return
        except Exception:
            pass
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
            from src import remote_backend
            if remote_backend.is_remote_enabled():
                remote_backend.save_document("product_archive.json", self.data)
                return
        except Exception:
            pass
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

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------
    def _company_prefixes(self, company: str) -> List[str]:
        try:
            db = CompanyProductCategoryDatabase(self.db_folder)
            return [str(r.get("产品编号") or "") for r in db.get_for_company(company)]
        except Exception:
            return []

    def _parse_code(self, company: str, code: str):
        return parse_myh_code(code, self._company_prefixes(company))

    def get_by_product_id(
        self, product_id: str, company: str = ""
    ) -> Optional[Dict[str, Any]]:
        """按产品 ID 查找档案；提供公司时按 (公司, 产品ID) 精确定位。"""
        pid = (product_id or "").strip()
        company = (company or "").strip()
        for p in self.products:
            if (p.get("产品ID") or "").strip() != pid:
                continue
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            return deepcopy(p)
        return None

    def get_by_id(self, product_id: str, company: str = "") -> Optional[Dict[str, Any]]:
        return self.get_by_product_id(product_id, company)

    def _same_code(self, company: str, code_a: str, code_b: str) -> bool:
        pa = self._parse_code(company, code_a)
        pb = self._parse_code(company, code_b)
        if not pa or not pb:
            return (code_a or "").strip() == (code_b or "").strip()
        return pa.code_key == pb.code_key

    def _find_by_myh(self, company: str, myh_code: str) -> Optional[Dict[str, Any]]:
        company = (company or "").strip()
        target = self._parse_code(company, myh_code)
        if not target:
            return None
        for p in self.products:
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            existing = self._parse_code(company, (p.get("MYH产品编号") or "").strip())
            if existing and existing.code_key == target.code_key:
                return p
        return None

    def resolve_id(
        self,
        company: str = "",
        product_name: str = "",
        myh_code: str = "",
    ) -> Optional[str]:
        """标准名/别名/MYH 编号 → 产品ID（公司内）。"""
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

            extracted = extract_myh_from_product_name(
                product_name, self._company_prefixes(company)
            )
            if extracted:
                found = self._find_by_myh(company, extracted)
                if found:
                    return (found.get("产品ID") or "").strip()
        return None

    def is_id_in_archive(
        self, product_id: str, company: str = "", exclude_id: str = ""
    ) -> bool:
        pid = (product_id or "").strip()
        company = (company or "").strip()
        ex = (exclude_id or "").strip()
        for p in self.products:
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            cur = (p.get("产品ID") or "").strip()
            if cur == pid and cur != ex:
                return True
        return False

    def is_id_taken_in_databases(
        self, product_id: str, company: str = "", db_folder: Optional[Path] = None
    ) -> bool:
        """检查三库/标签库中是否已有该 (公司, 产品ID)。"""
        pid = (product_id or "").strip()
        company = (company or "").strip()
        if not pid:
            return False
        folder = db_folder or self.db_folder
        for mod_name, list_key in [
            ("msds_database", "msds_list"),
            ("tds_database", "tds_list"),
            ("formula_database", "formulas"),
            ("label_database", "label_list"),
        ]:
            fname = {
                "msds_database": "msds_config.json",
                "tds_database": "tds_config.json",
                "formula_database": "formula_config.json",
                "label_database": "label_config.json",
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
                        if not isinstance(r, dict):
                            continue
                        if (r.get("产品ID") or "").strip() != pid:
                            continue
                        if company and (r.get("公司名称") or "").strip() != company:
                            continue
                        return True
            except Exception:
                pass
        return False

    def is_id_taken(
        self,
        product_id: str,
        company: str = "",
        owner_product_id: str = "",
    ) -> bool:
        """产品 ID 是否已被该公司其他产品占用。"""
        pid = (product_id or "").strip()
        company = (company or "").strip()
        owner = (owner_product_id or "").strip()
        for p in self.products:
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            cur = (p.get("产品ID") or "").strip()
            if cur == pid:
                if owner and cur == owner:
                    return False
                return True
        if owner and pid == owner:
            return False
        return self.is_id_taken_in_databases(pid, company=company)

    def is_id_taken_by_other_code(
        self,
        product_id: str,
        normalized_code: str,
        company: str = "",
        owner_product_id: str = "",
    ) -> Tuple[bool, str]:
        """若 product_id 已被该公司其他编号变体占用，返回 (True, 占用者编号)。"""
        pid = (product_id or "").strip()
        company = (company or "").strip()
        owner = (owner_product_id or "").strip()
        existing = self.get_by_product_id(pid, company=company)
        if existing:
            ex_id = (existing.get("产品ID") or "").strip()
            if owner and ex_id == owner:
                return False, ""
            ex_code = (existing.get("MYH产品编号") or "").strip()
            if not self._same_code(company, ex_code, normalized_code):
                return True, ex_code
        return False, ""

    # ------------------------------------------------------------------
    # 建档
    # ------------------------------------------------------------------
    def _resolve_config(
        self, company: str, category: str, myh_code: str, config: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        if config:
            return config
        try:
            db = CompanyProductCategoryDatabase(self.db_folder)
            return db.find_config(company, category, myh_code)
        except Exception:
            return None

    def register_product(
        self,
        company: str,
        category: str,
        myh_code: str,
        display_name: str = "",
        aliases: Optional[List[str]] = None,
        *,
        allow_existing: bool = False,
        english_name: str = "",
        config: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """建档并分配产品 ID。返回 (success, product_id_or_error, record)。"""
        company = (company or "").strip()
        category = (category or "").strip()
        myh_code = (myh_code or "").strip()
        if not company:
            return False, "公司名称不能为空", None
        if not category:
            return False, "产品类别不能为空", None
        if not myh_code:
            return False, "产品编号不能为空", None

        config = self._resolve_config(company, category, myh_code, config)
        existing = self._find_by_myh(company, myh_code)
        if existing and not allow_existing:
            # 同一编号视为同一产品：更新展示信息，不重复建档
            updated = deepcopy(existing)
            parsed_existing = self._parse_code(
                company, (existing.get("MYH产品编号") or "").strip()
            )
            if parsed_existing:
                if not updated.get("产品编号前缀"):
                    updated["产品编号前缀"] = parsed_existing.prefix
                if not updated.get("产品型号"):
                    updated["产品型号"] = parsed_existing.core
                if not updated.get("版本后缀"):
                    updated["版本后缀"] = parsed_existing.suffix
            if display_name:
                updated["标准产品名称"] = display_name.strip()
            if english_name:
                updated["产品英文名称"] = english_name.strip()
            for i, p in enumerate(self.data["products"]):
                if (
                    (p.get("产品ID") or "").strip()
                    == (existing.get("产品ID") or "").strip()
                    and (p.get("公司名称") or "").strip() == company
                ):
                    self.data["products"][i] = updated
                    break
            self.save()
            return True, (existing.get("产品ID") or "").strip(), deepcopy(updated)

        # 事务化版本登记：先在副本上计算，全部检查通过后再提交
        reg = deepcopy(self.suffix_registry)
        result = generate_product_id(myh_code, config, reg, mutate_registry=True)
        if not result.ok:
            return False, result.error, None

        product_id = result.product_id
        parsed = result.parsed
        norm_code = parsed.normalized
        conflict, occupier = self.is_id_taken_by_other_code(
            product_id, norm_code, company=company
        )
        if conflict:
            return False, f"产品 ID {product_id} 已被「{occupier}」占用", None
        if not existing and self.is_id_taken_in_databases(product_id, company=company):
            return (
                False,
                f"产品 ID {product_id} 已在该公司的 MSDS/TDS/配方/标签库中使用，请检查编号或后缀",
                None,
            )

        # 名称：优先使用传入名称，其次按配置生成
        if not display_name:
            try:
                from src.product_code_service import compose_names

                if config:
                    display_name, default_en = compose_names(config, norm_code)
                    english_name = english_name or default_en
            except Exception:
                display_name = ""
        if not english_name and config:
            try:
                from src.product_code_service import compose_names

                _, english_name = compose_names(config, norm_code)
            except Exception:
                pass
        display_name = (display_name or "").strip() or norm_code
        english_name = (english_name or "").strip()

        alias_list = list(aliases or [])
        norm_std = normalize_product_name(display_name)
        if display_name and all(
            normalize_product_name(a) != norm_std for a in alias_list
        ):
            alias_list.append(display_name.replace(" ", ""))

        record = {
            "产品ID": product_id,
            "公司名称": company,
            "产品类别": category,
            "MYH产品编号": norm_code,
            "产品编号前缀": parsed.prefix,
            "产品型号": parsed.core,
            "版本后缀": parsed.suffix,
            "产品英文名称": english_name,
            "标准产品名称": display_name,
            "别名": alias_list,
            "默认Logo": "",
            "备注": "",
            "created_at": datetime.now().isoformat(),
        }

        if existing:
            for i, p in enumerate(self.data["products"]):
                if (
                    (p.get("产品ID") or "").strip()
                    == (existing.get("产品ID") or "").strip()
                    and (p.get("公司名称") or "").strip() == company
                ):
                    record["created_at"] = p.get("created_at") or record["created_at"]
                    self.data["products"][i] = record
                    break
        else:
            self.data["products"].append(record)

        self.data["suffix_registry"] = reg
        self.save()
        return True, product_id, deepcopy(record)

    def add_alias(self, product_id: str, alias: str, company: str = "") -> bool:
        pid = (product_id or "").strip()
        alias = (alias or "").strip()
        company = (company or "").strip()
        if not pid or not alias:
            return False
        for p in self.data["products"]:
            if (p.get("产品ID") or "").strip() != pid:
                continue
            if company and (p.get("公司名称") or "").strip() != company:
                continue
            aliases = p.get("别名") or []
            if not isinstance(aliases, list):
                aliases = []
            if alias not in aliases:
                aliases.append(alias)
            p["别名"] = aliases
            self.save()
            return True
        return False

    def count_versions_by_id(
        self, product_id: str, company: str = ""
    ) -> Dict[str, int]:
        """统计三库中该 (公司, 产品ID) 的版本数。"""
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
                counts[key] = len(db.get_by_product_id(pid, company=company))
        except Exception:
            pass
        return counts
