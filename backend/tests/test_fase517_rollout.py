"""FASE 5.17 — Controlled Production Rollout & Release Readiness tests.

First operational rollout of the new Knowledge Pipeline using ONLY the
infrastructure built in FASE 5.11–5.16. This phase:

  * never advances automatically (every mode change is explicit);
  * default mode is ALWAYS LEGACY;
  * rollback only changes the mode (no data loss, no KG / memory change);
  * audit is append-only and stores only hashes / metrics snapshots;
  * release_ready requires coverage 100, unsafe 0, unknown 0, rollback +
    regression + pilot + shadow + authority verified.

Under test: KnowledgeRolloutController, KnowledgeRolloutState,
KnowledgeRolloutDecision, KnowledgeRollbackController,
KnowledgeProductionMetrics, KnowledgeProductionAuditEvent/Log,
KnowledgeReleaseReadinessReport, decide_release, feature flags under control.
"""
from __future__ import annotations

import copy
import dataclasses
import pathlib

import pytest

from core import fase516 as f16
from core import fase517 as f

# ── helpers ────────────────────────────────────────────────────────────────


def _write(root: pathlib.Path, name: str, content: str) -> pathlib.Path:
    (root / name).write_text(content, encoding="utf-8")
    return root


def _green_controller() -> f.KnowledgeRolloutController:
    c = f.KnowledgeRolloutController()
    for _ in range(10):
        c.metrics.record_processed()
        c.metrics.record_validated()
    return c


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.A — Rollout Controller: modes
# ═════════════════════════════════════════════════════════════════════════════

def test_default_mode_is_legacy():
    c = f.KnowledgeRolloutController()
    assert c.mode == f.MODE_LEGACY
    assert c.state.current_mode == f.MODE_LEGACY
    assert c.state.rollout_percent == 0


def test_all_modes_are_defined():
    assert f.MODE_LEGACY in f.ALL_ROLLOUT_MODES
    for m in ("SHADOW", "PILOT", "ROLLOUT_5", "ROLLOUT_10", "ROLLOUT_25",
              "ROLLOUT_50", "ROLLOUT_100"):
        assert m in f.ALL_ROLLOUT_MODES


def test_explicit_transition_to_shadow():
    c = f.KnowledgeRolloutController()
    assert c.transition_to(f.MODE_SHADOW) is True
    assert c.mode == f.MODE_SHADOW


def test_explicit_transition_to_pilot():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_PILOT)
    assert c.mode == f.MODE_PILOT


def test_transition_to_5_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_5)
    assert c.mode == f.MODE_ROLLOUT_5
    assert c.state.rollout_percent == 5


def test_transition_to_10_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_10)
    assert c.state.rollout_percent == 10


def test_transition_to_25_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_25)
    assert c.state.rollout_percent == 25


def test_transition_to_50_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    assert c.state.rollout_percent == 50


def test_transition_to_100_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_100)
    assert c.state.rollout_percent == 100


def test_rollout_100_is_never_default():
    assert f.MODE_ROLLOUT_100 != f._DEFAULT_MODE
    c = f.KnowledgeRolloutController()
    assert c.mode != f.MODE_ROLLOUT_100


def test_transition_unknown_mode_refused():
    c = f.KnowledgeRolloutController()
    assert c.transition_to("ROLLOUT_7") is False
    assert c.mode == f.MODE_LEGACY


def test_transition_same_mode_refused():
    c = f.KnowledgeRolloutController()
    assert c.transition_to(f.MODE_LEGACY) is False


def test_request_applies_valid_mode():
    c = f.KnowledgeRolloutController()
    assert c.request(f.MODE_SHADOW) == f.MODE_SHADOW


def test_request_refuses_unknown_mode():
    c = f.KnowledgeRolloutController()
    assert c.request("ROLLOUT_99") == f.MODE_LEGACY


def test_request_refuses_same_mode():
    c = f.KnowledgeRolloutController()
    assert c.request(f.MODE_LEGACY) == f.MODE_LEGACY


def test_never_advances_automatically_on_decide():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_PILOT)
    for _ in range(10):
        c.metrics.record_processed()
        c.metrics.record_validated()
    d = c.decide()
    assert d == f.DECISION_READY_NEXT_STAGE
    assert c.mode == f.MODE_PILOT


def test_last_transition_updated():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_SHADOW)
    assert c.state.last_transition > 0


def test_pilot_domains_stored():
    c = f.KnowledgeRolloutController(pilot_domains=["finance", "legal"])
    assert c.state.pilot_domains == ["finance", "legal"]


def test_state_to_dict_has_all_fields():
    c = f.KnowledgeRolloutController()
    d = c.state.to_dict()
    for key in ("current_mode", "rollout_percent", "pilot_domains",
                "documents_processed", "documents_validated", "documents_rejected",
                "validation_rate", "provenance_rate", "unsafe_operations",
                "rollback_available", "last_transition"):
        assert key in d


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.C — Decision engine
# ═════════════════════════════════════════════════════════════════════════════

def test_decision_continue_in_legacy():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_LEGACY) == f.DECISION_CONTINUE


def test_decision_continue_in_shadow():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_SHADOW) == f.DECISION_CONTINUE


def test_decision_ready_next_stage_in_pilot():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_PILOT) == f.DECISION_READY_NEXT_STAGE


def test_decision_ready_next_stage_in_rollout5():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_ROLLOUT_5) == f.DECISION_READY_NEXT_STAGE


def test_decision_ready_next_stage_in_rollout100():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_ROLLOUT_100) == f.DECISION_READY_NEXT_STAGE


def test_decision_rollback_on_unsafe():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(unsafe_operations=1) == f.DECISION_ROLLBACK


def test_decision_rollback_on_provenance_below_1():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(provenance_rate=0.5) == f.DECISION_ROLLBACK


def test_decision_rollback_on_validation_worsened():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(validation_rate=0.4,
                    previous_validation_rate=0.9) == f.DECISION_ROLLBACK


def test_decision_rollback_on_rollback_unavailable():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(rollback_available=False) == f.DECISION_ROLLBACK


def test_decision_rollback_reason_unsafe():
    d = f.KnowledgeRolloutDecision()
    d.decide(unsafe_operations=2)
    assert "unsafe_operations_present" in d.reasons


def test_decision_rollback_reason_provenance():
    d = f.KnowledgeRolloutDecision()
    d.decide(provenance_rate=0.9)
    assert "provenance_rate_below_1" in d.reasons


def test_decision_rollback_reason_validation():
    d = f.KnowledgeRolloutDecision()
    d.decide(validation_rate=0.3, previous_validation_rate=0.8)
    assert "validation_rate_worsened" in d.reasons


def test_decision_blocked_on_coverage_below_100():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(coverage_percent=99.9) == f.DECISION_BLOCKED


def test_decision_blocked_on_unknown_paths():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(unknown_paths=1) == f.DECISION_BLOCKED


def test_decision_hold_on_dirty_audit():
    d = f.KnowledgeRolloutDecision()
    assert d.decide(mode=f.MODE_PILOT, audit_clean=False) == f.DECISION_HOLD


def test_decision_does_not_mutate_mode():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_PILOT)
    c.decide()
    assert c.mode == f.MODE_PILOT


def test_decision_records_evaluation():
    d = f.KnowledgeRolloutDecision()
    d.decide(mode=f.MODE_PILOT)
    assert len(d.evaluations) == 1
    assert d.evaluations[0]["decision"] == f.DECISION_READY_NEXT_STAGE


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.D — Rollback
# ═════════════════════════════════════════════════════════════════════════════

def test_rollback_to_legacy():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    rc = f.KnowledgeRollbackController()
    assert rc.rollback_to_legacy(c) is True
    assert c.mode == f.MODE_LEGACY
    assert c.state.rollout_percent == 0


def test_rollback_to_shadow():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_10)
    f.KnowledgeRollbackController().rollback_to_shadow(c)
    assert c.mode == f.MODE_SHADOW


def test_rollback_to_pilot():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_25)
    f.KnowledgeRollbackController().rollback_to_pilot(c)
    assert c.mode == f.MODE_PILOT


def test_rollback_to_rollout_percent():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    f.KnowledgeRollbackController().rollback_to_rollout(c, 10)
    assert c.mode == f.MODE_ROLLOUT_10


def test_rollback_invalid_percent_refused():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    rc = f.KnowledgeRollbackController()
    assert rc.rollback_to_rollout(c, 7) is False
    assert c.mode == f.MODE_ROLLOUT_50


def test_rollback_increments_rollback_count():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    assert c.metrics.rollback_count == 1


def test_rollback_preserves_documents_processed():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    c.metrics.record_processed(5)
    before = c.metrics.documents_processed
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    assert c.metrics.documents_processed == before


def test_rollback_preserves_candidates():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    c.metrics.record_candidate(3)
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    assert c.metrics.candidate_count == 3


def test_rollback_does_not_touch_kg():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    c.metrics.record_kg_update(2)
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    assert c.metrics.kg_updates == 2


def test_rollback_does_not_touch_memory():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    c.metrics.record_memory_promotion(1)
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    assert c.metrics.memory_promotions == 1


def test_rollback_only_changes_mode():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_50)
    before = c.metrics.to_dict()
    f.KnowledgeRollbackController().rollback_to_legacy(c)
    after = c.metrics.to_dict()
    for key in before:
        if key == "rollback_count":
            assert after[key] == before[key] + 1
        else:
            assert after[key] == before[key], key
    assert c.mode == f.MODE_LEGACY


def test_rollback_operations_recorded():
    rc = f.KnowledgeRollbackController()
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_25)
    rc.rollback_to_legacy(c)
    assert rc.count() == 1
    assert rc.operations()[0]["to"] == f.MODE_LEGACY


def test_rollout_mode_for_percent():
    assert f.rollout_mode_for_percent(5) == f.MODE_ROLLOUT_5
    assert f.rollout_mode_for_percent(100) == f.MODE_ROLLOUT_100
    assert f.rollout_mode_for_percent(7) is None


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.E — Production metrics
# ═════════════════════════════════════════════════════════════════════════════

def test_metrics_validation_rate():
    m = f.KnowledgeProductionMetrics()
    m.record_processed(10)
    m.record_validated(8)
    assert m.validation_rate == 0.8


def test_metrics_provenance_rate():
    m = f.KnowledgeProductionMetrics()
    m.record_processed(10)
    m.record_processed(1, provenance=False)
    assert m.provenance_rate == pytest.approx(10 / 11, abs=1e-3)


def test_metrics_rejected():
    m = f.KnowledgeProductionMetrics()
    m.record_rejected(3)
    assert m.documents_rejected == 3


def test_metrics_average_latency():
    m = f.KnowledgeProductionMetrics()
    m.record_latency(10.0)
    m.record_latency(20.0)
    assert m.average_latency == 15.0


def test_metrics_unsafe_and_blocked():
    m = f.KnowledgeProductionMetrics()
    m.record_unsafe()
    m.record_blocked(2)
    assert m.unsafe_operations == 1
    assert m.blocked_operations == 2


def test_metrics_counters():
    m = f.KnowledgeProductionMetrics()
    m.record_seen(4)
    m.record_candidate()
    m.record_validated_item()
    m.record_kg_update()
    m.record_knowledge_state_update()
    m.record_memory_promotion()
    assert m.documents_seen == 4
    assert m.candidate_count == 1
    assert m.validated_count == 1
    assert m.kg_updates == 1
    assert m.knowledge_state_updates == 1
    assert m.memory_promotions == 1


def test_metrics_to_dict_complete():
    m = f.KnowledgeProductionMetrics()
    d = m.to_dict()
    for key in ("documents_seen", "documents_processed", "documents_validated",
                "documents_rejected", "candidate_count", "validated_count",
                "kg_updates", "knowledge_state_updates", "memory_promotions",
                "blocked_operations", "unsafe_operations", "rollback_count",
                "validation_rate", "provenance_rate", "average_latency"):
        assert key in d


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.F — Production audit (append-only, hash only)
# ═════════════════════════════════════════════════════════════════════════════

def test_audit_append_only_order_preserved():
    log = f.KnowledgeProductionAuditLog()
    log.record(decision=f.DECISION_CONTINUE)
    log.record(decision=f.DECISION_HOLD)
    assert log.count() == 2
    assert [e.decision for e in log.events()] == [f.DECISION_CONTINUE, f.DECISION_HOLD]


def test_audit_never_stores_document_content():
    log = f.KnowledgeProductionAuditLog()
    e = log.record(document="secret document payload")
    assert "secret" not in str(e.to_dict())
    assert e.document_hash != ""


def test_audit_never_stores_payload():
    log = f.KnowledgeProductionAuditLog()
    e = log.record(document={"content": "top-secret", "payload": [1, 2, 3]})
    d = str(e.to_dict())
    assert "top-secret" not in d
    assert "[1, 2, 3]" not in d
    assert e.document_hash != ""


def test_audit_stores_metrics_snapshot():
    m = f.KnowledgeProductionMetrics()
    m.record_processed(5)
    log = f.KnowledgeProductionAuditLog()
    e = log.record(metrics=m)
    assert e.metrics_snapshot["documents_processed"] == 5


def test_audit_event_fields():
    log = f.KnowledgeProductionAuditLog()
    e = log.record(mode=f.MODE_PILOT, decision=f.DECISION_READY_NEXT_STAGE,
                   reason="stage ok")
    d = e.to_dict()
    for key in ("timestamp", "mode", "decision", "reason",
                "metrics_snapshot", "document_hash"):
        assert key in d


def test_audit_clean_when_no_rollback():
    log = f.KnowledgeProductionAuditLog()
    log.record(decision=f.DECISION_CONTINUE)
    assert log.clean() is True


def test_audit_dirty_on_rollback():
    log = f.KnowledgeProductionAuditLog()
    log.record(decision=f.DECISION_ROLLBACK)
    assert log.clean() is False


def test_audit_dirty_on_blocked():
    log = f.KnowledgeProductionAuditLog()
    log.record(decision=f.DECISION_BLOCKED)
    assert log.clean() is False


def test_audit_is_immutable_after_append():
    log = f.KnowledgeProductionAuditLog()
    log.record(decision=f.DECISION_CONTINUE)
    snapshot = copy.deepcopy(log.as_dicts())
    log.record(decision=f.DECISION_HOLD)
    assert log.as_dicts()[0] == snapshot[0]


def test_controller_audits_decisions():
    c = f.KnowledgeRolloutController()
    c.audit_decision(f.DECISION_CONTINUE, reason="healthy")
    assert c.audit.count() == 1
    assert c.audit.events()[0].reason == "healthy"


# ═════════════════════════════════════════════════════════════════════════════
# 5.17.G — Release readiness report
# ═════════════════════════════════════════════════════════════════════════════

def test_release_ready_false_by_default():
    r = f.KnowledgeReleaseReadinessReport()
    assert r.evaluate() is False
    assert r.release_ready is False


def test_release_ready_true_with_all_requirements():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is True


def test_release_ready_false_when_coverage_missing():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=99.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False
    assert "coverage_not_100" in r.missing_requirements()


def test_release_ready_false_when_unsafe():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=1,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False


def test_release_ready_false_when_unknown():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=1, regression_ok=True)
    assert r.release_ready is False


def test_release_ready_false_when_rollback_unverified():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=False, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False


def test_release_ready_false_when_regression_fails():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=False)
    assert r.release_ready is False


def test_release_ready_false_when_pilot_unverified():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=True,
        pilot_verified=False, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False


def test_release_ready_false_when_shadow_unverified():
    r = f.build_release_readiness_report(
        authority_verified=True, rollback_verified=True, shadow_verified=False,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False


def test_release_ready_false_when_authority_unverified():
    r = f.build_release_readiness_report(
        authority_verified=False, rollback_verified=True, shadow_verified=True,
        pilot_verified=True, coverage_percent=100.0, unsafe_paths=0,
        unknown_paths=0, regression_ok=True)
    assert r.release_ready is False


def test_release_report_to_dict():
    r = f.build_release_readiness_report()
    d = r.to_dict()
    for key in ("architecture_verified", "repository_verified", "authority_verified",
                "memory_verified", "kg_verified", "knowledge_state_verified",
                "rollback_verified", "shadow_verified", "pilot_verified",
                "coverage_percent", "unsafe_paths", "unknown_paths",
                "regression_ok", "release_ready", "missing_requirements"):
        assert key in d


# ═════════════════════════════════════════════════════════════════════════════
# Final decision
# ═════════════════════════════════════════════════════════════════════════════

def test_decide_release_ready_with_all_conditions():
    assert f.decide_release(
        True, zero_new_failures=True, rollback_verified=True, audit_clean=True,
        coverage_percent=100.0, unsafe_paths=0, unknown_paths=0,
        flags_under_control=True) == f.RELEASE_READY


def test_decide_release_hold_when_new_failures():
    assert f.decide_release(
        True, zero_new_failures=False, rollback_verified=True, audit_clean=True,
        coverage_percent=100.0, unsafe_paths=0, unknown_paths=0,
        flags_under_control=True) == f.RELEASE_HOLD


def test_decide_release_hold_when_audit_dirty():
    assert f.decide_release(
        True, zero_new_failures=True, rollback_verified=True, audit_clean=False,
        coverage_percent=100.0, unsafe_paths=0, unknown_paths=0,
        flags_under_control=True) == f.RELEASE_HOLD


def test_decide_release_hold_when_flags_active():
    assert f.decide_release(
        True, zero_new_failures=True, rollback_verified=True, audit_clean=True,
        coverage_percent=100.0, unsafe_paths=0, unknown_paths=0,
        flags_under_control=False) == f.RELEASE_HOLD


def test_decide_release_blocked_when_not_ready_and_unsafe():
    assert f.decide_release(False, unsafe_paths=1) == f.RELEASE_BLOCKED


def test_decide_release_blocked_when_unknown():
    assert f.decide_release(False, unknown_paths=2) == f.RELEASE_BLOCKED


def test_decide_release_hold_when_rollback_unverified():
    assert f.decide_release(False, rollback_verified=False) == f.RELEASE_HOLD


def test_decide_release_continue_when_not_ready_otherwise():
    assert f.decide_release(False, rollback_verified=True,
                            audit_clean=True) == f.RELEASE_CONTINUE


# ═════════════════════════════════════════════════════════════════════════════
# Feature flags under control
# ═════════════════════════════════════════════════════════════════════════════

def test_feature_flags_default_under_control():
    assert f.feature_flags_under_control() is True


# ═════════════════════════════════════════════════════════════════════════════
# Full controlled-rollout report
# ═════════════════════════════════════════════════════════════════════════════

def test_controlled_rollout_report_shape():
    report = f.build_controlled_rollout_report()
    assert "version" in report
    assert "controller" in report
    assert "release_readiness" in report
    assert "feature_flags_under_control" in report
    assert "audit_clean" in report
    assert "decision" in report
    assert report["decision"] in f.ALL_RELEASE_DECISIONS


def test_controlled_rollout_report_reads_516_authority():
    report = f.build_controlled_rollout_report()
    rr = report["release_readiness"]
    assert rr["coverage_percent"] >= 100.0
    assert rr["unsafe_paths"] == 0
    assert rr["unknown_paths"] == 0
    assert rr["release_ready"] is True


def test_controlled_rollout_report_decision_ready():
    report = f.build_controlled_rollout_report()
    assert report["decision"] == f.RELEASE_READY


# ═════════════════════════════════════════════════════════════════════════════
# Integration with 5.16 proof
# ═════════════════════════════════════════════════════════════════════════════

def test_516_report_still_ready_for_cutover():
    report = f16.build_final_authority_report()
    assert report["coverage"]["coverage_percent"] == 100.0
    assert report["coverage"]["unsafe_paths"] == 0
    assert report["coverage"]["unknown_paths"] == 0
    assert report["rollback_proven"] is True
    assert report["gate"]["mode"] == "VERIFIED"


def test_516_and_517_versions():
    assert f16.SCANNER_VERSION == "5.16"
    assert f.ROLLOUT_VERSION == "5.17"


# ═════════════════════════════════════════════════════════════════════════════
# Dataclass immutability / serialization safety
# ═════════════════════════════════════════════════════════════════════════════

def test_state_is_a_dataclass():
    assert dataclasses.is_dataclass(f.KnowledgeRolloutState)


def test_audit_event_is_a_dataclass():
    assert dataclasses.is_dataclass(f.KnowledgeProductionAuditEvent)


def test_release_report_is_a_dataclass():
    assert dataclasses.is_dataclass(f.KnowledgeReleaseReadinessReport)


def test_metrics_is_a_dataclass():
    assert dataclasses.is_dataclass(f.KnowledgeProductionMetrics)


def test_decision_is_a_dataclass():
    assert dataclasses.is_dataclass(f.KnowledgeRolloutDecision)


def test_snapshot_contains_state_metrics_decision():
    c = f.KnowledgeRolloutController()
    s = c.snapshot()
    for key in ("version", "state", "metrics", "decision", "audit_events"):
        assert key in s


def test_snapshot_audit_events_count():
    c = f.KnowledgeRolloutController()
    c.audit_decision(f.DECISION_CONTINUE)
    assert c.snapshot()["audit_events"] == 1


def test_all_decisions_defined():
    for d in ("CONTINUE", "HOLD", "ROLLBACK", "READY_NEXT_STAGE", "BLOCKED"):
        assert d in f.ALL_DECISIONS


def test_all_release_decisions_defined():
    for d in ("CONTINUE", "HOLD", "ROLLBACK", "READY_FOR_RELEASE", "BLOCKED"):
        assert d in f.ALL_RELEASE_DECISIONS


# ═════════════════════════════════════════════════════════════════════════════
# Safety: protected files untouched by 5.17
# ═════════════════════════════════════════════════════════════════════════════

def test_protected_files_not_modified_by_517(tmp_path):
    protected = [
        "web_files.py", "cognitive_memory_controller.py", "conversation_learning.py",
        "semantic_learning_layer.py", "cognitive_learning_controller.py",
        "evolutionary_memory.py", "candidate_knowledge.py", "validation_pipeline.py",
        "knowledge_acquisition_engine.py", "knowledge_state.py", "persistence.py",
    ]
    repo = pathlib.Path(__file__).resolve().parents[2]
    for name in protected:
        path = repo / "backend" / "core" / name
        if path.exists():
            assert "fase517" not in path.read_text(encoding="utf-8"), name


def test_rollout_percent_mapping_complete():
    for mode, percent in f._ROLLOUT_PERCENT.items():
        assert mode in f.ALL_ROLLOUT_MODES
        if mode.startswith("ROLLOUT_"):
            assert percent in (5, 10, 25, 50, 100)


def test_rollout_100_requires_explicit_transition():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_SHADOW)
    c.transition_to(f.MODE_PILOT)
    c.transition_to(f.MODE_ROLLOUT_5)
    c.transition_to(f.MODE_ROLLOUT_100)
    assert c.mode == f.MODE_ROLLOUT_100
    assert c.state.rollout_percent == 100


def test_controller_does_not_touch_kg_or_memory():
    c = f.KnowledgeRolloutController()
    c.transition_to(f.MODE_ROLLOUT_100)
    before = c.metrics.to_dict()
    c.decide()
    c.audit_decision(f.DECISION_CONTINUE)
    assert c.metrics.to_dict() == before
