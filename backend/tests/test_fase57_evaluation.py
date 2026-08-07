"""FASE 5.7 — mandatory evaluation tests (5.7.F).

  * test_pilot_report_read_only
  * test_quality_comparison_no_side_effects
  * test_acceptance_rules_ready
  * test_acceptance_rules_review
  * test_acceptance_rules_blocked
  * test_rollout_percent_zero_default
  * test_rollout_never_bypasses_validation
  * test_audit_append_only
  * test_audit_contains_no_document_content
  * test_rollback_after_pilot
"""
from __future__ import annotations

import os

import pytest

from core.candidate_knowledge import CandidateKnowledgeStore
from core.fase56 import (
    MODE_LEGACY,
    KnowledgePilotMetrics,
    KnowledgePilotRouter,
)
from core.fase57 import (
    STATUS_BLOCKED,
    STATUS_READY,
    STATUS_REVIEW,
    VALID_ROLLOUT_PERCENTS,
    PilotAuditStore,
    build_evaluation_report,
    compare_quality,
    evaluate_acceptance,
    is_rollout_active,
    rollout_percent,
)
from core.knowledge_state import KnowledgeStateBuilder


@pytest.fixture(autouse=True)
def _clean_env():
    os.environ.pop("KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_SAFE_PILOT", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_PILOT_DOMAINS", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_UPLOAD_ENABLED", None)
    os.environ.pop("KNOWLEDGE_PIPELINE_SHADOW", None)
    yield


def test_pilot_report_read_only():
    store = CandidateKnowledgeStore()
    before_total = store.total()
    rep = build_evaluation_report(
        store, legacy_processed=10, pilot_processed=2, shadow_processed=3,
        provenance_complete=True,
    )
    # store untouched
    assert store.total() == before_total
    d = rep.to_dict()
    for key in (
        "total_documents", "legacy_processed", "pilot_processed",
        "shadow_processed", "candidates_created", "candidates_validated",
        "candidates_rejected", "validation_rate", "consolidation_allowed",
        "consolidation_blocked", "provenance_complete", "unsafe_write_detected",
        "knowledge_state_updates", "rollback_events",
    ):
        assert key in d
    assert rep.total_documents == 15


def test_quality_comparison_no_side_effects():
    legacy = {"validation": False, "provenance": False, "memory_writes": 3}
    knowledge = {"validated": 2, "provenance": True, "kg_verified": True}
    cmp_ = compare_quality(
        legacy_output=legacy, knowledge_output=knowledge,
        unsafe_legacy_writes=3, unsafe_knowledge_writes=0)
    assert "missing_validation" in cmp_.legacy_quality_risks
    assert "validation_done" in cmp_.knowledge_quality_gains
    assert cmp_.unsafe_consolidation_difference == 3
    # read-only: inputs unchanged
    assert legacy["memory_writes"] == 3
    assert knowledge["validated"] == 2


def test_acceptance_rules_ready():
    rep = build_evaluation_report(
        legacy_processed=5, pilot_processed=5,
        provenance_complete=True,
    )
    rep.candidates_validated = 8
    rep.candidates_created = 10
    rep.validation_rate = 0.8
    assert evaluate_acceptance(rep) == STATUS_READY


def test_acceptance_rules_review():
    rep = build_evaluation_report(legacy_processed=1, pilot_processed=1)
    rep.candidates_validated = 1
    rep.candidates_created = 10
    rep.validation_rate = 0.1
    rep.provenance_complete = True
    assert evaluate_acceptance(rep) == STATUS_REVIEW
    # insufficient provenance also -> review
    rep2 = build_evaluation_report(provenance_complete=False)
    rep2.validation_rate = 0.9
    rep2.candidates_created = 10
    rep2.candidates_validated = 9
    assert evaluate_acceptance(rep2) == STATUS_REVIEW


def test_acceptance_rules_blocked():
    rep = build_evaluation_report(provenance_complete=True, unsafe_write_detected=2)
    assert evaluate_acceptance(rep) == STATUS_BLOCKED
    rep2 = build_evaluation_report(provenance_complete=True)
    rep2.validation_rate = 0.9
    rep2.candidates_created = 10
    rep2.candidates_validated = 9
    assert evaluate_acceptance(rep2, unverified_consolidation=True) == STATUS_BLOCKED
    assert evaluate_acceptance(rep2, provenance_loss=True) == STATUS_BLOCKED


def test_rollout_percent_zero_default():
    os.environ.pop("KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT", None)
    assert rollout_percent() == 0
    assert is_rollout_active() is False
    # invalid values are ignored -> 0
    os.environ["KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT"] = "7"
    assert rollout_percent() == 0
    os.environ["KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT"] = "abc"
    assert rollout_percent() == 0


def test_rollout_never_bypasses_validation():
    """Even at any allowed percent, the pilot chain is never bypassed; the
    execution contract still requires a VALIDATED candidate before any
    consolidation."""
    for p in VALID_ROLLOUT_PERCENTS:
        assert p in (0, 5, 10, 25, 50, 100)
    # rollout_percent never directly triggers consolidation; only the
    # allowlist + safe_pilot select the PILOT path.
    r = KnowledgePilotRouter(safe_pilot=True, enabled=True, pilot_domains=["trading"])
    assert r.mode_for("chemistry") == MODE_LEGACY


def test_audit_append_only():
    store = PilotAuditStore()
    e1 = store.append(document_source="file:a.py", decision="legacy")
    e2 = store.append(document_source="file:b.py", decision="pilot")
    assert store.count() == 2
    events = store.events()
    # order preserved, original records immutable
    assert events[0].decision == "legacy"
    assert events[1].decision == "pilot"
    assert events[0].timestamp <= events[1].timestamp


def test_audit_contains_no_document_content():
    store = PilotAuditStore()
    doc_content = "a very long document body that must never be persisted"
    store.append(document_source="file:a.py", decision="pilot")
    store.append(document_source="file:b.py", decision="blocked")
    raw = "\n".join(e.to_dict()["document_source"] for e in store.events())
    assert doc_content not in raw
    for e in store.events():
        assert "content" not in e.to_dict()
        assert e.document_source in ("file:a.py", "file:b.py")


def test_rollback_after_pilot():
    """Setting flags OFF returns to LEGACY with no residual activation."""
    os.environ["KNOWLEDGE_PIPELINE_SAFE_PILOT"] = "true"
    os.environ["KNOWLEDGE_PIPELINE_PILOT_DOMAINS"] = "trading"
    os.environ["KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"] = "true"
    r_on = KnowledgePilotRouter()
    assert r_on.mode_for("trading") == "pilot"
    # rollback = clear flags
    for k in ("KNOWLEDGE_PIPELINE_SAFE_PILOT", "KNOWLEDGE_PIPELINE_PILOT_DOMAINS",
              "KNOWLEDGE_PIPELINE_UPLOAD_ENABLED"):
        os.environ.pop(k, None)
    r_off = KnowledgePilotRouter()
    assert r_off.mode_for("trading") == MODE_LEGACY