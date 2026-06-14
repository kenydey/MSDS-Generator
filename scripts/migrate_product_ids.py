# -*- coding: utf-8 -*-
"""
存量数据迁移 / 重算产品 ID。

用法:
  python scripts/migrate_product_ids.py --dry-run
  python scripts/migrate_product_ids.py --apply
  python scripts/migrate_product_ids.py --reassign --dry-run
  python scripts/migrate_product_ids.py --reassign --apply
"""

from __future__ import annotations

import argparse
import csv
import copy
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.product_archive import ProductArchive
from src.product_id_generator import (
    extract_myh_from_product_name,
    generate_product_id,
    infer_category_from_product_name,
    parse_myh_code,
)
from src.msds_database import MSDSDatabase
from src.tds_database import TDSDatabase
from src.formula_database import FormulaDatabase


def _collect_unique_products(db_folder: Path) -> List[Dict[str, str]]:
    seen: Set[Tuple[str, str]] = set()
    rows: List[Dict[str, str]] = []
    for db in (
        MSDSDatabase(db_folder),
        TDSDatabase(db_folder),
        FormulaDatabase(db_folder),
    ):
        for r in db.rows:
            c = (r.get("公司名称") or "").strip()
            p = (r.get("产品名称") or "").strip()
            if not p or (c, p) in seen:
                continue
            seen.add((c, p))
            rows.append({
                "公司名称": c,
                "产品名称": p,
                "产品ID": (r.get("产品ID") or "").strip(),
                "MYH产品编号": (r.get("MYH产品编号") or "").strip(),
                "产品类别": (r.get("产品类别") or "").strip(),
            })
    return rows


def _entry_key(company: str, normalized: str) -> Tuple[str, str]:
    return (company, normalized)


def migrate(dry_run: bool = True) -> int:
    db_folder = ROOT / "chemical_database"
    products = _collect_unique_products(db_folder)
    arch = ProductArchive(db_folder)
    manual: List[Dict[str, str]] = []
    assigned = 0
    errors: List[str] = []

    for item in products:
        company = item["公司名称"]
        product_name = item["产品名称"]
        myh = item["MYH产品编号"] or extract_myh_from_product_name(product_name) or ""
        category = item["产品类别"] or infer_category_from_product_name(product_name, myh)
        if not myh:
            manual.append({
                "公司名称": company,
                "产品名称": product_name,
                "原因": "无法提取产品编号",
            })
            continue
        if not category:
            manual.append({
                "公司名称": company,
                "产品名称": product_name,
                "MYH产品编号": myh,
                "原因": "无法推断产品类别",
            })
            continue
        result = generate_product_id(myh, category, arch.suffix_registry, mutate_registry=False)
        if not result.ok:
            errors.append(f"{company} / {product_name}: {result.error}")
            continue
        pid = result.product_id
        existing = arch._find_by_myh(company, myh)
        if existing and (existing.get("产品ID") or "").strip() == pid:
            pass
        elif arch.is_id_taken_by_other_code(pid, result.parsed.normalized)[0]:
            occupier = arch.is_id_taken_by_other_code(pid, result.parsed.normalized)[1]
            errors.append(f"ID 冲突 {pid}: {myh} vs {occupier}")
            continue

        if not dry_run:
            ok, _pid, _ = arch.register_product(
                company, category, myh, product_name, [product_name.replace(" ", "")]
            )
            if not ok:
                errors.append(f"建档失败 {product_name}: {_pid}")
                continue
            pid = _pid

        for db in (MSDSDatabase(db_folder), TDSDatabase(db_folder), FormulaDatabase(db_folder)):
            changed = False
            for r in db.rows:
                if (r.get("公司名称") or "").strip() != company:
                    continue
                if (r.get("产品名称") or "").strip() != product_name:
                    continue
                r["产品ID"] = pid
                r["产品类别"] = category
                r["MYH产品编号"] = result.parsed.normalized
                changed = True
            if changed and not dry_run:
                db.save_all()

        assigned += 1
        print(f"{'[dry-run] ' if dry_run else ''}{product_name} -> {pid} ({category}, {myh})")

    _write_manual(db_folder, manual)
    _print_errors(errors)
    print(f"完成: {'预览' if dry_run else '已应用'} {assigned} 个产品")
    return assigned


def reassign(dry_run: bool = True) -> int:
    """按最新规则重算全部产品 ID（修复 E1/E2 等同 ID 冲突）。"""
    db_folder = ROOT / "chemical_database"
    arch = ProductArchive(db_folder)
    entries: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for p in arch.products:
        company = (p.get("公司名称") or "").strip()
        myh = (p.get("MYH产品编号") or "").strip()
        name = (p.get("标准产品名称") or "").strip()
        if not myh and name:
            myh = extract_myh_from_product_name(name) or ""
        parsed = parse_myh_code(myh)
        if not parsed:
            continue
        key = _entry_key(company, parsed.normalized)
        entries[key] = {
            "公司名称": company,
            "产品名称": name or myh,
            "MYH产品编号": myh,
            "产品类别": (p.get("产品类别") or "").strip(),
            "旧产品ID": (p.get("产品ID") or "").strip(),
        }

    for item in _collect_unique_products(db_folder):
        company = item["公司名称"]
        product_name = item["产品名称"]
        myh = item["MYH产品编号"] or extract_myh_from_product_name(product_name) or ""
        parsed = parse_myh_code(myh)
        if not parsed:
            continue
        key = _entry_key(company, parsed.normalized)
        if key not in entries:
            entries[key] = {
                "公司名称": company,
                "产品名称": product_name,
                "MYH产品编号": myh,
                "产品类别": item["产品类别"],
                "旧产品ID": item["产品ID"],
            }

    registry: Dict[str, Dict[str, str]] = {}
    id_by_key: Dict[Tuple[str, str], str] = {}
    meta_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    errors: List[str] = []
    changes: List[str] = []

    for key in sorted(entries.keys()):
        entry = entries[key]
        company, norm = key
        myh = entry["MYH产品编号"] or norm
        category = entry["产品类别"] or infer_category_from_product_name(entry["产品名称"], myh)
        if not category:
            errors.append(f"无法推断类别: {entry['产品名称']}")
            continue
        result = generate_product_id(myh, category, registry, mutate_registry=True)
        if not result.ok:
            errors.append(f"{entry['产品名称']}: {result.error}")
            continue
        new_id = result.product_id
        if new_id in {v for k, v in id_by_key.items() if k != key}:
            errors.append(f"ID {new_id} 重复分配: {norm}")
            continue
        id_by_key[key] = new_id
        meta_by_key[key] = {
            **entry,
            "产品类别": category,
            "MYH产品编号": result.parsed.normalized,
            "新产品ID": new_id,
        }
        old_id = entry.get("旧产品ID") or ""
        if old_id != new_id:
            changes.append(f"{entry['产品名称']}: {old_id or '(无)'} -> {new_id} ({result.parsed.normalized})")
        print(f"{'[dry-run] ' if dry_run else ''}{entry['产品名称']}: {old_id or '-'} -> {new_id}")

    if changes:
        print(f"\n共 {len(changes)} 条 ID 将变更")
        for line in changes:
            print(f"  {line}")

    if not dry_run and not errors:
        from datetime import datetime

        new_products = []
        for key in sorted(meta_by_key.keys()):
            m = meta_by_key[key]
            new_products.append({
                "产品ID": m["新产品ID"],
                "公司名称": m["公司名称"],
                "产品类别": m["产品类别"],
                "MYH产品编号": m["MYH产品编号"],
                "标准产品名称": m["产品名称"],
                "别名": [m["产品名称"].replace(" ", "")],
                "默认Logo": "",
                "备注": "",
                "created_at": datetime.now().isoformat(),
            })
        arch.data["products"] = new_products
        arch.data["suffix_registry"] = registry
        arch.save()

        old_to_new: Dict[str, str] = {}
        for m in meta_by_key.values():
            old = (m.get("旧产品ID") or "").strip()
            new = m["新产品ID"]
            if old:
                old_to_new[old] = new

        for db in (MSDSDatabase(db_folder), TDSDatabase(db_folder), FormulaDatabase(db_folder)):
            changed = False
            for r in db.rows:
                company = (r.get("公司名称") or "").strip()
                pname = (r.get("产品名称") or "").strip()
                myh = (r.get("MYH产品编号") or "").strip() or extract_myh_from_product_name(pname) or ""
                parsed = parse_myh_code(myh)
                if not parsed:
                    old_pid = (r.get("产品ID") or "").strip()
                    if old_pid in old_to_new:
                        r["产品ID"] = old_to_new[old_pid]
                        changed = True
                    continue
                key = _entry_key(company, parsed.normalized)
                if key in meta_by_key:
                    m = meta_by_key[key]
                    r["产品ID"] = m["新产品ID"]
                    r["产品类别"] = m["产品类别"]
                    r["MYH产品编号"] = m["MYH产品编号"]
                    changed = True
            if changed:
                db.save_all()

    _print_errors(errors)
    print(f"重算完成: {'预览' if dry_run else '已应用'} {len(id_by_key)} 个产品")
    return len(id_by_key)


def _write_manual(db_folder: Path, manual: List[Dict[str, str]]) -> None:
    if not manual:
        return
    manual_path = db_folder / "migration_manual.csv"
    with open(manual_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["公司名称", "产品名称", "MYH产品编号", "原因"])
        writer.writeheader()
        for row in manual:
            writer.writerow(row)
    print(f"需人工处理: {len(manual)} 条 -> {manual_path}")


def _print_errors(errors: List[str]) -> None:
    if errors:
        print("错误:")
        for e in errors:
            print(f"  - {e}")


def main():
    parser = argparse.ArgumentParser(description="迁移 / 重算产品 ID")
    parser.add_argument(
        "--reassign",
        action="store_true",
        help="按最新规则重算已有档案与三库 ID",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="仅预览，不写库")
    group.add_argument("--apply", action="store_true", help="写入 product_archive 与三库")
    args = parser.parse_args()
    dry_run = not args.apply
    if args.reassign:
        reassign(dry_run=dry_run)
    else:
        migrate(dry_run=dry_run)


if __name__ == "__main__":
    main()
