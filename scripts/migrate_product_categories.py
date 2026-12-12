# -*- coding: utf-8 -*-
"""从现有产品档案生成公司产品类别配置。

用法：
    python scripts/migrate_product_categories.py --dry-run
    python scripts/migrate_product_categories.py --apply
    python scripts/migrate_product_categories.py --apply --replace
    python scripts/migrate_product_categories.py --company "某公司" --dry-run

默认 dry-run，只打印将生成的配置；--apply 才写入
chemical_database/company_product_categories.json，并在写入前自动备份。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.company_product_category import (  # noqa: E402
    CompanyProductCategoryDatabase,
    config_key,
)
from src.product_archive import ProductArchive  # noqa: E402


def _backup(path: Path) -> Path:
    if not path.exists():
        return path
    n = 1
    while True:
        candidate = path.with_name(f"{path.name}.bak.{n}")
        if not candidate.exists():
            break
        n += 1
    shutil.copy2(path, candidate)
    return candidate


def _print_rows(rows: List[Dict[str, Any]]) -> None:
    if not rows:
        print("  （无）")
        return
    headers = ["公司名称", "产品类别", "产品编号", "识别码", "型号位数", "中文名称", "英文名称"]
    for row in rows:
        print("  " + " | ".join(str(row.get(h) or "") for h in headers))


def main() -> int:
    parser = argparse.ArgumentParser(description="从产品档案生成公司产品类别配置")
    parser.add_argument("--company", default="", help="只处理指定公司")
    parser.add_argument("--dry-run", action="store_true", help="仅预览（默认）")
    parser.add_argument("--apply", action="store_true", help="写入配置文件")
    parser.add_argument("--replace", action="store_true", help="覆盖已有配置，而不是合并")
    args = parser.parse_args()
    dry_run = not args.apply

    db_folder = ROOT / "chemical_database"
    db = CompanyProductCategoryDatabase(db_folder)
    archive = ProductArchive(db_folder)

    companies = sorted({
        (p.get("公司名称") or "").strip()
        for p in archive.products
        if (p.get("公司名称") or "").strip()
    })
    if args.company:
        companies = [args.company.strip()]

    generated: List[Dict[str, Any]] = []
    any_conflict = False
    for company in companies:
        if not company:
            continue
        rows, report = db.seed_from_archive(archive, company)
        print(f"\n[{company}] 生成 {len(rows)} 条配置")
        _print_rows(rows)
        if report:
            any_conflict = True
            print("  需要注意：")
            for line in report:
                print(f"    - {line}")
        generated.extend(rows)

    if not generated:
        print("\n没有可生成的配置。")
        return 1

    existing = db.load_all()
    if existing and not args.replace:
        existing_keys = {config_key(r) for r in existing}
        merged = list(existing) + [
            r for r in generated if config_key(r) not in existing_keys
        ]
        print(f"\n合并模式：已有 {len(existing)} 条，新增 {len(merged) - len(existing)} 条")
    else:
        merged = generated

    errors = db.validate_rows(merged)
    if errors:
        print("\n校验未通过：")
        for line in errors:
            print(f"  - {line}")
        return 1

    if dry_run:
        print("\n[dry-run] 未写入文件；确认无误后加 --apply 执行。")
        return 0

    backup_path = _backup(db.db_file)
    if backup_path != db.db_file:
        print(f"\n已备份原配置到：{backup_path}")
    db.save_all(merged)
    print(f"已写入 {db.db_file}（共 {len(merged)} 条）")
    if any_conflict:
        print("注意：存在冲突项，请到「公司配置 → 产品类别设置」中人工核对。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
