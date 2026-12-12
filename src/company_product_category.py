# -*- coding: utf-8 -*-
"""公司级产品类别配置。

每家公司维护自己的产品类别，以及该类别对应的中文名称、英文名称、
产品编号前缀、识别码、型号位数和起始序号。编号规则完全由配置驱动，
代码中不内置任何公司或业务类别的硬编码。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MAX_PREFIX_LEN = 16
VALID_WIDTHS = (3, 4, 5)
CONFIG_FILENAME = "company_product_categories.json"

_STRING_KEYS = ("公司名称", "产品类别", "中文名称", "英文名称", "产品编号", "识别码", "备注")


def _default_row() -> Dict[str, Any]:
    return {
        "公司名称": "",
        "产品类别": "",
        "中文名称": "",
        "英文名称": "",
        "产品编号": "",
        "识别码": "",
        "型号位数": 3,
        "起始序号": 1,
        "排序": 0,
        "备注": "",
    }


def normalize_prefix(value: Any) -> str:
    """产品编号前缀：保留大小写，去掉首尾空白。"""
    return str(value or "").strip()


def validate_prefix(prefix: Any) -> Tuple[bool, str]:
    p = normalize_prefix(prefix)
    if not p:
        return False, "产品编号不能为空"
    if len(p) > MAX_PREFIX_LEN:
        return False, f"产品编号不能超过 {MAX_PREFIX_LEN} 个字符"
    if any(ch.isspace() for ch in p):
        return False, "产品编号不能包含空白字符"
    if "/" in p:
        return False, "产品编号不能包含 /（/ 用于版本后缀）"
    return True, ""


def validate_identification(identification: Any, width: Any) -> Tuple[bool, str]:
    ident = str(identification or "").strip()
    try:
        w = int(width)
    except (TypeError, ValueError):
        return False, "型号位数必须是 3、4 或 5"
    if not ident:
        return False, "识别码不能为空"
    if not ident.isdigit():
        return False, "识别码必须是数字"
    if len(ident) >= w:
        return False, "识别码长度必须小于型号位数"
    return True, ""


def config_key(row: Dict[str, Any]) -> Tuple[str, str, str, int]:
    """配置唯一键：(公司, 类别, 前缀大小写不敏感, 型号位数)。"""
    try:
        width = int(row.get("型号位数") or 3)
    except (TypeError, ValueError):
        width = 3
    return (
        str(row.get("公司名称") or "").strip(),
        str(row.get("产品类别") or "").strip(),
        normalize_prefix(row.get("产品编号")).casefold(),
        width,
    )


def _normalize_row(row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = _default_row()
    src = row or {}
    for key in _STRING_KEYS:
        out[key] = str(src.get(key) or "").strip()
    try:
        out["型号位数"] = int(src.get("型号位数") or 3)
    except (TypeError, ValueError):
        out["型号位数"] = 3
    try:
        out["起始序号"] = max(1, int(src.get("起始序号") or 1))
    except (TypeError, ValueError):
        out["起始序号"] = 1
    try:
        out["排序"] = int(src.get("排序") or 0)
    except (TypeError, ValueError):
        out["排序"] = 0
    return out


class CompanyProductCategoryDatabase:
    """公司产品类别配置的 JSON 存储。"""

    def __init__(self, db_folder: Optional[Path] = None):
        if db_folder is None:
            db_folder = Path(__file__).parent.parent / "chemical_database"
        self.db_folder = Path(db_folder)
        self.db_folder.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_folder / CONFIG_FILENAME
        self.rows: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        if not self.db_file.exists():
            self.rows = []
            return
        try:
            from src.json_store import load_json_with_recovery

            data = load_json_with_recovery(self.db_file, default={"categories": []})
        except ImportError:
            try:
                with open(self.db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                print(f"加载公司产品类别配置失败: {e}")
                self.rows = []
                return
        rows = data.get("categories", []) if isinstance(data, dict) else []
        self.rows = [_normalize_row(r) for r in rows if isinstance(r, dict)]

    def save_all(self, rows: Optional[List[Dict[str, Any]]] = None) -> None:
        if rows is not None:
            self.rows = [_normalize_row(r) for r in rows]
        data = {
            "version": "1.0",
            "last_updated": datetime.now().isoformat(),
            "categories": self.rows,
        }
        try:
            from src.json_store import atomic_save_json

            atomic_save_json(self.db_file, data)
        except ImportError:
            with open(self.db_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    def load_all(self) -> List[Dict[str, Any]]:
        self.load()
        return [dict(r) for r in self.rows]

    def get_for_company(self, company: str) -> List[Dict[str, Any]]:
        company = (company or "").strip()
        rows = [dict(r) for r in self.rows if (r.get("公司名称") or "").strip() == company]
        rows.sort(key=lambda r: (int(r.get("排序") or 0), str(r.get("产品类别") or "")))
        return rows

    def get_rows(self, company: str, category: str) -> List[Dict[str, Any]]:
        company = (company or "").strip()
        category = (category or "").strip()
        rows = [
            dict(r)
            for r in self.rows
            if (r.get("公司名称") or "").strip() == company
            and (r.get("产品类别") or "").strip() == category
        ]
        rows.sort(key=lambda r: int(r.get("排序") or 0))
        return rows

    def find_by_prefix(self, company: str, prefix: str) -> List[Dict[str, Any]]:
        company = (company or "").strip()
        key = normalize_prefix(prefix).casefold()
        return [
            dict(r)
            for r in self.rows
            if (r.get("公司名称") or "").strip() == company
            and normalize_prefix(r.get("产品编号")).casefold() == key
        ]

    def find_config(
        self, company: str, category: str = "", code: str = ""
    ) -> Optional[Dict[str, Any]]:
        """按类别或完整编号定位唯一配置；多义时返回 None（由上层提示选择）。"""
        from src.product_id_generator import parse_myh_code

        company = (company or "").strip()
        if category:
            rows = self.get_rows(company, category)
            if len(rows) == 1:
                return rows[0]
        if code:
            parsed = parse_myh_code(code)
            if parsed:
                for r in self.find_by_prefix(company, parsed.prefix):
                    if int(r.get("型号位数") or 0) == len(parsed.core):
                        return r
        return None

    def validate_rows(
        self, rows: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """返回全部校验错误；空列表表示通过。"""
        items = [_normalize_row(r) for r in (rows if rows is not None else self.rows)]
        errors: List[str] = []
        seen: Dict[Tuple[str, str, str, int], int] = {}
        ident_by_prefix: Dict[Tuple[str, str, int], str] = {}
        for idx, row in enumerate(items, start=1):
            company = row["公司名称"]
            category = row["产品类别"]
            prefix = row["产品编号"]
            width = row["型号位数"]
            if not company:
                errors.append(f"第 {idx} 行：公司名称不能为空")
            if not category:
                errors.append(f"第 {idx} 行：产品类别不能为空")
            ok, err = validate_prefix(prefix)
            if not ok:
                errors.append(f"第 {idx} 行：{err}")
            if width not in VALID_WIDTHS:
                errors.append(f"第 {idx} 行：型号位数必须是 3、4 或 5")
            ok, err = validate_identification(row["识别码"], width)
            if not ok:
                errors.append(f"第 {idx} 行：{err}")
            key = config_key(row)
            if key in seen:
                errors.append(
                    f"第 {idx} 行：与第 {seen[key]} 行重复（同公司、同类别、同编号、同位数）"
                )
            else:
                seen[key] = idx
            pkey = (company, normalize_prefix(prefix).casefold(), width)
            ident = str(row["识别码"]).strip()
            if pkey in ident_by_prefix and ident_by_prefix[pkey] != ident:
                errors.append(
                    f"第 {idx} 行：同公司同编号同位数（{prefix} / {width}位）的识别码"
                    f"必须一致，前面为 {ident_by_prefix[pkey]!r}，当前为 {ident!r}"
                )
            else:
                ident_by_prefix[pkey] = ident
        return errors

    def upsert(self, row: Dict[str, Any]) -> Tuple[bool, str]:
        candidate = _normalize_row(row)
        key = config_key(candidate)
        rows = [dict(r) for r in self.rows]
        for i, existing in enumerate(rows):
            if config_key(existing) == key:
                rows[i] = candidate
                break
        else:
            rows.append(candidate)
        errors = self.validate_rows(rows)
        if errors:
            return False, "\n".join(errors)
        self.save_all(rows)
        return True, ""

    def delete(self, row: Dict[str, Any]) -> None:
        key = config_key(row)
        self.save_all([r for r in self.rows if config_key(r) != key])

    def replace_company_rows(
        self, company: str, rows: List[Dict[str, Any]]
    ) -> Tuple[bool, List[str]]:
        """只替换某家公司的配置，保留其他公司。返回 (success, errors)。"""
        company = (company or "").strip()
        self.load()
        candidates = [_normalize_row(r) for r in rows]
        for row in candidates:
            row["公司名称"] = company
        merged = [
            dict(r)
            for r in self.rows
            if (r.get("公司名称") or "").strip() != company
        ] + candidates
        errors = self.validate_rows(merged)
        if errors:
            return False, errors
        self.save_all(merged)
        return True, []

    def seed_from_archive(
        self, archive: Any, company: str = ""
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """从现有产品档案反向生成配置（只读，不自动保存）。"""
        from src.product_id_generator import parse_myh_code

        company = (company or "").strip()
        grouped: Dict[Tuple[str, str, str, int], Dict[str, Any]] = {}
        report: List[str] = []
        for product in getattr(archive, "products", []):
            if company and (product.get("公司名称") or "").strip() != company:
                continue
            company_name = (product.get("公司名称") or "").strip()
            category = (product.get("产品类别") or "").strip()
            code = (product.get("MYH产品编号") or "").strip()
            parsed = parse_myh_code(code)
            if not company_name or not category or not parsed:
                report.append(
                    f"跳过：公司={company_name or '(空)'} 类别={category or '(空)'} "
                    f"编号={code or '(空)'}（信息不完整或无法解析）"
                )
                continue
            width = len(parsed.core)
            if width not in VALID_WIDTHS:
                report.append(f"跳过：{code} 的型号位数 {width} 不受支持")
                continue
            key = (company_name, category, parsed.prefix.casefold(), width)
            entry = grouped.setdefault(
                key,
                {
                    "公司名称": company_name,
                    "产品类别": category,
                    "中文名称": "",
                    "英文名称": "",
                    "产品编号": parsed.prefix,
                    "识别码": parsed.core[0],
                    "型号位数": width,
                    "起始序号": 1,
                    "排序": len(grouped) + 1,
                    "备注": "",
                    "_names": [],
                    "_identifications": [],
                },
            )
            entry["_identifications"].append(parsed.core[0])
            name = (product.get("标准产品名称") or "").strip()
            if name:
                entry["_names"].append(name.replace(parsed.normalized, "").replace(code, "").strip())
        rows: List[Dict[str, Any]] = []
        for entry in grouped.values():
            idents = set(entry.pop("_identifications"))
            if len(idents) > 1:
                report.append(
                    f"冲突：{entry['公司名称']} / {entry['产品类别']} / {entry['产品编号']} "
                    f"存在多个识别码 {sorted(idents)}，已取首个"
                )
            if idents:
                entry["识别码"] = sorted(idents)[0]
            names = [n for n in entry.pop("_names") if n]
            entry["中文名称"] = names[0] if names else entry["产品类别"]
            rows.append(entry)
        errors = self.validate_rows(rows)
        report.extend(errors)
        return rows, report
