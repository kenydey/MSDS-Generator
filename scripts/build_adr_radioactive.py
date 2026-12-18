# -*- coding: utf-8 -*-
"""提取 ADR 2025 Class 7 通用 A1/A2 限值并保存基础规则参数。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_radioactive.json"


def main() -> int:
    # 来自 ADR 2025 2.2.7.2.2.1 的通用表（未列名核素/未知情况）。
    rows: List[Dict[str, Any]] = [
        {"content": "beta_gamma_only", "A1_TBq": 0.1, "A2_TBq": 0.02,
         "exempt_concentration_Bq_g": 1e1, "exempt_consignment_Bq": 1e4},
        {"content": "alpha_no_neutron", "A1_TBq": 0.2, "A2_TBq": 9e-5,
         "exempt_concentration_Bq_g": 1e-1, "exempt_consignment_Bq": 1e3},
        {"content": "neutron_or_unknown", "A1_TBq": 0.001, "A2_TBq": 9e-5,
         "exempt_concentration_Bq_g": 1e-1, "exempt_consignment_Bq": 1e3},
    ]
    data = {
        "source": "ADR 2025 2.2.7.2.2.1 generic A1/A2 values",
        "version": "ADR 2025",
        "note": "未列名核素/无相关数据时使用；具体核素仍需查 ADR 2.2.7.2.2.1 表或主管机关批准。",
        "rows": rows,
        "transport_index_rule": "TI = max dose rate at 1 m (mSv/h) × 100, rounded up to 0.1",
        "package_category_rule": {
            "I-WHITE": "TI = 0 and surface dose rate <= 0.005 mSv/h",
            "II-YELLOW": "TI <= 1 and surface dose rate <= 0.5 mSv/h",
            "III-YELLOW": "TI <= 10 and surface dose rate <= 2 mSv/h",
        },
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rows", len(rows), "written", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
