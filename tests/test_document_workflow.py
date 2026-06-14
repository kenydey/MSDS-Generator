# -*- coding: utf-8 -*-
"""document_workflow 单元测试"""

import pytest

from src.document_workflow import transition, get_record_status, available_actions


def test_default_status_draft():
    assert get_record_status({}) == "draft"


def test_submit_and_approve():
    rec = {"status": "draft", "workflow_log": []}
    rec, _ = transition(rec, "submit_review", "测试员")
    assert rec["status"] == "in_review"
    rec, _ = transition(rec, "approve", "审核员")
    assert rec["status"] == "published"


def test_reject_from_review():
    rec = {"status": "in_review", "workflow_log": []}
    rec, _ = transition(rec, "reject", "审核员")
    assert rec["status"] == "draft"


def test_invalid_transition_raises():
    rec = {"status": "draft", "workflow_log": []}
    with pytest.raises(ValueError):
        transition(rec, "approve", "审核员")


def test_available_actions_draft():
    assert "submit_review" in available_actions("draft")
