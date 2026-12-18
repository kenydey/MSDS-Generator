# -*- coding: utf-8 -*-
"""提取 ADR 2025 Class 8 Figure 2.2.8.1.6.3 的流程图节点/边。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "chemical_database" / "adr_2025_class8_flow.json"


def main() -> int:
    data = {
        "source": "ADR 2025 Figure 2.2.8.1.6.3 (PDF page 254)",
        "version": "ADR 2025",
        "page": 254,
        "note": "流程图原始节点/边；阈值按图面文本保存，未把图的百分比简化为已证明的公式。",
        "nodes": [
            {"id": "start", "type": "start", "text": "Mixture containing Class 8 substances"},
            {"id": "d1", "type": "decision", "text": "ΣPGI ≥ 1%"},
            {"id": "d2", "type": "decision", "text": "ΣPGI ≥ 5%"},
            {"id": "d3", "type": "decision", "text": "ΣPGI + ΣPGII ≥ 5%"},
            {"id": "d4", "type": "decision", "text": "ΣPGI + ΣPGII + ΣPGIII ≥ 5%"},
            {"id": "pg1", "type": "result", "text": "Class 8, Packing group I"},
            {"id": "pg2", "type": "result", "text": "Class 8, Packing group II"},
            {"id": "pg3", "type": "result", "text": "Class 8, Packing group III"},
            {"id": "na", "type": "result", "text": "Class 8 not applicable"},
        ],
        "edges": [
            {"from": "start", "to": "d1", "label": ""},
            {"from": "d1", "to": "d2", "label": "Yes"},
            {"from": "d1", "to": "d3", "label": "No"},
            {"from": "d2", "to": "pg1", "label": "Yes"},
            {"from": "d2", "to": "pg2", "label": "No"},
            {"from": "d3", "to": "pg2", "label": "Yes"},
            {"from": "d3", "to": "d4", "label": "No"},
            {"from": "d4", "to": "pg3", "label": "Yes"},
            {"from": "d4", "to": "na", "label": "No"},
        ],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("nodes", len(data["nodes"]), "edges", len(data["edges"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
