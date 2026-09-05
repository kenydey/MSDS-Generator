# -*- coding: utf-8 -*-
"""health_check 单元测试"""

import pytest

from src.health_check import run_health_check, has_errors, format_report_text, _PROJECT_ROOT


def test_run_health_check_returns_items():
    report = run_health_check()
    assert len(report.items) >= 5
    assert "ok" in report.summary


def test_format_report_text():
    report = run_health_check()
    text = format_report_text(report)
    assert "MSDS 系统诊断报告" in text


def test_has_errors_without_crashing():
    report = run_health_check()
    _ = has_errors(report)


def test_ghs_templates_uses_project_root():
    ghs_root = _PROJECT_ROOT / "ghs_templates"
    if not ghs_root.is_dir() or not (ghs_root / "index.json").exists():
        pytest.skip("本地无 ghs_templates 样例目录")
    report = run_health_check()
    ghs_items = [i for i in report.items if i.id == "ghs_templates"]
    assert ghs_items, "报告应包含 ghs_templates 检查项"
    assert ghs_items[0].status == "ok", ghs_items[0].message
