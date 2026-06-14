# -*- coding: utf-8 -*-
"""health_check 单元测试"""

from src.health_check import run_health_check, has_errors, format_report_text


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
