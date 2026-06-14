# -*- coding: utf-8 -*-
"""批量将 tds_config.json 中 section4/5 预格式化文本迁移为 type=table"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.tds_table_parser import try_migrate_text_field_to_table

_DEFAULT_CONFIG = _PROJECT_ROOT / "chemical_database" / "tds_config.json"


def migrate_config(path: Path, *, dry_run: bool = False) -> tuple[int, int]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    converted = 0
    skipped = 0
    for product in data.get("tds_list", []):
        sections = product.get("sections") or {}
        for key in ("section4",):
            fields = sections.get(key) or []
            new_fields = []
            for item in fields:
                if not isinstance(item, dict):
                    new_fields.append(item)
                    continue
                if item.get("type") == "table":
                    new_fields.append(item)
                    skipped += 1
                    continue
                migrated = try_migrate_text_field_to_table(item, section_key=key)
                if migrated:
                    new_fields.append(migrated)
                    converted += 1
                else:
                    new_fields.append(item)
                    skipped += 1
            sections[key] = new_fields
        product["sections"] = sections

    if not dry_run and converted:
        backup = path.with_suffix(
            f".backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        shutil.copy2(path, backup)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"已备份: {backup}")

    return converted, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="迁移 TDS 参数表为结构化 JSON")
    parser.add_argument(
        "--config",
        type=Path,
        default=_DEFAULT_CONFIG,
        help="tds_config.json 路径",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅统计，不写回文件")
    args = parser.parse_args()

    converted, skipped = migrate_config(args.config, dry_run=args.dry_run)
    mode = "（预览）" if args.dry_run else ""
    print(f"迁移完成{mode}: 转换 {converted} 个字段, 跳过 {skipped} 个")


if __name__ == "__main__":
    main()
