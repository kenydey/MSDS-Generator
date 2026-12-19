# -*- coding: utf-8 -*-
"""P6 运输 golden 回归：锁定已审阅的运输/判据输出。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "golden" / "transport_golden.json"


def _load():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _assessment(cls, h, props):
    from src.classification import assess_mixture
    ingredient = {"chinese_name": "X", "cas_number": "1", "concentration": "100"}
    per = {"raw": {"ghs_classification_list": [cls], "h_codes": [h]}}
    return assess_mixture([ingredient], [per], mixture_properties=props), [ingredient], [per]


def test_golden_snapshot_integrity_and_schema():
    data = _load()
    raw = GOLDEN.read_bytes()
    digest_file = GOLDEN.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]
    assert hashlib.sha256(raw).hexdigest() == digest_file
    assert data["schema"] == "msds-transport-golden-v1"
    assert len(data["cases"]) == 17
    assert len({c["id"] for c in data["cases"]}) == 17


def test_transport_golden_cases():
    from src.transport_service import build_transport_info
    data = _load()
    for case in data["cases"]:
        if case["kind"] != "transport":
            continue
        a, ing, per = _assessment(case["classification"], case["h"], case["props"])
        info = build_transport_info(a, ing, per, case["props"], preferred_un=case["preferred_un"], mode=case["mode"])
        for key, expected in case["expected"].items():
            assert info.get(key) == expected, f"{case['id']} {key}"


def test_class1_golden_cases():
    from src.un_manual_class1_rules import evaluate_test
    for case in _load()["cases"]:
        if case["kind"] != "class1":
            continue
        r = evaluate_test(case["code"], case["observations"])
        for key, expected in case["expected"].items():
            assert r.get(key) == expected, f"{case['id']} {key}"


def test_special_provision_golden_cases():
    from src.adr_special_provisions import evaluate_special_provisions, lookup
    for case in _load()["cases"]:
        if case["kind"] == "special":
            r = evaluate_special_provisions(case["input"])
            for key, expected in case["expected"].items():
                assert r.get(key) == expected, f"{case['id']} {key}"
        elif case["kind"] == "special_alias":
            item = lookup(case["input"])
            for key, expected in case["expected"].items():
                assert item.get(key) == expected, f"{case['id']} {key}"


def test_class7_golden_cases():
    from src.adr_radioactive import (
        limits_for_radionuclide, excepted_package_limit, classify_lsa,
        classify_sco, criticality_safety_index,
    )
    for case in _load()["cases"]:
        if case["kind"] == "class7_excepted":
            lim = limits_for_radionuclide("Co-60")
            actual = excepted_package_limit(lim, "solid", "special_form", "material")
        elif case["kind"] == "class7_lsa":
            actual = classify_lsa(tritium_tbq_per_l=0.8)
        elif case["kind"] == "class7_sco":
            actual = classify_sco(300, 7e5, 7e5)
        elif case["kind"] == "class7_csi":
            actual = criticality_safety_index(10, 5)
        else:
            continue
        if case["kind"] == "class7_excepted":
            assert actual == case["expected"], case["id"]
        else:
            for key, expected in case["expected"].items():
                assert actual.get(key) == expected, f"{case['id']} {key}"


def test_multimodal_golden_case():
    from src.multimodal_transport import build_mode_comparison
    case = next(c for c in _load()["cases"] if c["kind"] == "multimodal")
    a, ing, per = _assessment("Flam. Liq. 2", "H225", {"flash_point_c": 10, "boiling_point_c": 50})
    comp = build_mode_comparison(a, ing, per, {"flash_point_c": 10, "boiling_point_c": 50}, preferred_un="1993")
    assert [m["mode"] for m in comp["modes"]] == case["expected"]["modes"]
    assert comp["mode_status"] == case["expected"]["mode_status"]
    assert comp["conflicts"] == case["expected"]["conflicts"]
    assert comp["fingerprint"] == case["expected"]["fingerprint"]


def test_transport_audit_records_are_stable():
    from src.transport_audit import transport_audit_record, multimodal_audit_record
    info = {"运输方式代码": "adr", "运输方式": "ADR", "状态": "matched", "UN编号": "UN 1090",
            "运输名称": "x", "运输危险类别": "3", "包装类别": "II", "规则完整性": "r",
            "假设": ["a"]}
    r1 = transport_audit_record(info)
    r2 = transport_audit_record(dict(info))
    assert r1["fingerprint"] == r2["fingerprint"]
    assert r1["assumption_count"] == 1
    assert multimodal_audit_record({"fingerprint": "abc", "modes": [{"mode": "road"}], "conflicts": []})["record_fingerprint"]
