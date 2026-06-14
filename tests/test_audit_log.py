# -*- coding: utf-8 -*-
"""audit_log 单元测试"""

from src.audit_log import append_audit, read_audit_log, diff_form_data


def test_diff_form_data_detects_change():
    old = {"productName": "A", "sections": {"section1": [{"label": "公司", "value": "X"}]}}
    new = {"productName": "B", "sections": {"section1": [{"label": "公司", "value": "X"}]}}
    changes = diff_form_data(old, new)
    assert any(c["field"] == "productName" for c in changes)


def test_append_and_read(tmp_path):
    append_audit("save", "msds", "10201", "测试员", [{"field": "x", "old": "1", "new": "2"}], base=tmp_path)
    rows = read_audit_log(base=tmp_path, doc_type="msds")
    assert len(rows) >= 1
    assert rows[0]["event_type"] == "save"
