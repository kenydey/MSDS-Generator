# -*- coding: utf-8 -*-
"""手动运行 OSHA Annotated PEL Tables 抓取与入库。

示例：
    python scripts/update_osha_oel.py
    python scripts/update_osha_oel.py --sqlite chemical_database/oel_osha_annotated.sqlite3
    python scripts/update_osha_oel.py --postgres-url postgresql+psycopg2://user:pass@host/db
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.osha_oel_sync import DEFAULT_SQLITE, sync  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取 OSHA Annotated PEL Tables Z-1/Z-2/Z-3 并写入 SQLite/PostgreSQL")
    parser.add_argument("--sqlite", default=str(DEFAULT_SQLITE), help="SQLite 文件路径")
    parser.add_argument("--no-sqlite", action="store_true", help="不写 SQLite")
    parser.add_argument("--postgres-url", default="", help="可选 PostgreSQL SQLAlchemy URL")
    parser.add_argument("--timeout", type=int, default=90, help="HTTP 超时秒数")
    args = parser.parse_args()
    summary = sync(
        sqlite_path=Path(args.sqlite),
        postgres_url=args.postgres_url or None,
        timeout=args.timeout,
        write_sqlite_flag=not args.no_sqlite,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
