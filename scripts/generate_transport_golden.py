# -*- coding: utf-8 -*-
"""生成 P6 运输 golden 快照（生成后需人工审阅 diff）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT = ROOT / "tests" / "golden" / "transport_golden.json"


def _assessment(cls: str, h: str, props: Dict[str, Any]):
    from src.classification import assess_mixture
    ingredient = {"chinese_name": "X", "cas_number": "1", "concentration": "100"}
    per = {"raw": {"ghs_classification_list": [cls], "h_codes": [h]}}
    return assess_mixture([ingredient], [per], mixture_properties=props), [ingredient], [per]


TRANSPORT_CASES = [
    {"id": "road_solvent", "classification": "Flam. Liq. 2", "h": "H225",
     "props": {"flash_point_c": 10, "boiling_point_c": 50}, "preferred_un": "1993", "mode": "road"},
    {"id": "adr_solvent", "classification": "Flam. Liq. 2", "h": "H225",
     "props": {"flash_point_c": 10, "boiling_point_c": 50}, "preferred_un": "1993", "mode": "adr"},
    {"id": "sea_solvent", "classification": "Flam. Liq. 2", "h": "H225",
     "props": {"flash_point_c": 10, "boiling_point_c": 50}, "preferred_un": "1993", "mode": "sea"},
    {"id": "adr_corrosive", "classification": "Skin Corr. 1", "h": "H314",
     "props": {"flash_point_c": 40, "boiling_point_c": 100}, "preferred_un": "1760", "mode": "adr"},
    {"id": "adr_environment", "classification": "Aquatic Chronic 1", "h": "H410",
     "props": {}, "preferred_un": "3082", "mode": "adr"},
]
KEYS = ["运输方式代码", "状态", "UN编号", "运输名称", "运输危险类别", "包装类别", "规则完整性", "运输方式规则版本"]


def main() -> int:
    from src.transport_service import build_transport_info
    from src.un_manual_class1_rules import evaluate_test
    from src.adr_special_provisions import evaluate_special_provisions, lookup
    from src.adr_radioactive import limits_for_radionuclide, excepted_package_limit, classify_lsa, classify_sco, criticality_safety_index
    from src.multimodal_transport import build_mode_comparison

    cases = []
    for c in TRANSPORT_CASES:
        a, ing, per = _assessment(c["classification"], c["h"], c["props"])
        info = build_transport_info(a, ing, per, c["props"], preferred_un=c["preferred_un"], mode=c["mode"])
        cases.append({"kind": "transport", **c, "expected": {k: info.get(k) for k in KEYS}})

    for cid, code, obs in [
        ("class1_1a_positive", "1(A)", {"tube_completely_fragmented": True}),
        ("class1_1b_boundary", "1(B)", {"limiting_diameter_mm": 1.0}),
        ("class1_2c_time", "2(C)(I)", {"pressure_rise_time_ms": 29.9}),
        ("class1_8e", "8(E)", {"mbp_mpa": 5.59}),
    ]:
        r = evaluate_test(code, obs)
        cases.append({"kind": "class1", "id": cid, "code": code, "observations": obs,
                      "expected": {k: r.get(k) for k in ["status", "result", "paragraph", "criteria_paragraphs"]}})

    cases.append({"kind": "special", "id": "special_113", "input": "113", "expected": {
        k: evaluate_special_provisions("113").get(k) for k in ["hard_prohibited", "conditional", "missing"]}})
    cases.append({"kind": "special", "id": "special_305", "input": "305", "expected": {
        k: evaluate_special_provisions("305").get(k) for k in ["hard_prohibited", "conditional", "missing"]}})
    cases.append({"kind": "special_alias", "id": "special_640C", "input": "640C", "expected": {
        "base_id": lookup("640C").get("base_id"), "page": lookup("640C").get("page")}})

    lim = limits_for_radionuclide("Co-60")
    cases.append({"kind": "class7_excepted", "id": "class7_excepted_co60",
                  "expected": excepted_package_limit(lim, "solid", "special_form", "material")})
    cases.append({"kind": "class7_lsa", "id": "class7_lsa_ii_tritium",
                  "expected": {k: classify_lsa(tritium_tbq_per_l=0.8).get(k) for k in ["status", "group", "basis"]}})
    cases.append({"kind": "class7_sco", "id": "class7_sco_ii",
                  "expected": {k: classify_sco(300, 7e5, 7e5).get(k) for k in ["status", "group", "basis"]}})
    cases.append({"kind": "class7_csi", "id": "class7_csi_formula",
                  "expected": criticality_safety_index(10, 5)})

    a, ing, per = _assessment("Flam. Liq. 2", "H225", {"flash_point_c": 10, "boiling_point_c": 50})
    comp = build_mode_comparison(a, ing, per, {"flash_point_c": 10, "boiling_point_c": 50}, preferred_un="1993")
    cases.append({"kind": "multimodal", "id": "multimodal_solvent",
                  "expected": {
                      "modes": [m["mode"] for m in comp["modes"]],
                      "mode_status": comp["mode_status"],
                      "conflicts": comp["conflicts"],
                      "fingerprint": comp["fingerprint"],
                  }})

    payload = {"schema": "msds-transport-golden-v1", "note": "Golden snapshots; changes require manual review.",
               "cases": cases}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    OUT.write_text(raw, encoding="utf-8", newline="\n")
    import hashlib
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    OUT.with_suffix(".sha256").write_text(digest + "  transport_golden.json\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(cases)} cases), sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
