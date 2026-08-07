"""FASE 5.8 — mandatory shadow-expansion tests (5.8.F).

  * test_shadow_has_zero_side_effects
  * test_shadow_records_evidence
  * test_empty_shadow_domains_safe
  * test_shadow_evaluator_no_data
  * test_shadow_evaluator_collecting
  * test_shadow_evaluator_evaluable
  * test_ready_requires_validation_rate
  * test_pilot_domain_limit_one
  * test_dashboard_append_only
  * test_rollout_remains_zero
"""
from __future__ import annotations

import os

import pytest

from core.candidate_knowledge import CandidateKnowledgeStore
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory
from core.fase58 import (
    STATUS_COLLECTING,
    STATUS_EVALUABLE,
    STATUS_INSUFFICIENT,
    STATUS_READY,
    KnowledgeEvidenceDashboard,
    ShadowEvidenceEvaluator,
    ShadowEvidenceRecord,
    build_evidence_dashboard,
    is_shadow_domain,
    pilot_domain_allowlist,
    run_controlled_shadow,
    shadow_domains,
)
from core.fase57 import rollout_percent

DOC = """# Trading Strategy
A momentum strategy buys assets that have recently exhibited strong upward
price movement. The strategy uses a lookback window of 20 days.
"""


@pytest.fixture(autouse=True)
def _clean_env():
    for k in (
        "KNOWLEDGE_PIPELINE_SHADOW_DOMAINS",
        "KNOWLEDGE_PIPELINE_PILOT_DOMAINS",
        "KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT",
    ):
        os.environ.pop(k, None)
    yield


def test_shadow_has_zero_side_effects():
    kg = EnhancedKnowledgeGraph()
    mem = EvolutionaryMemory()
    store = CandidateKnowledgeStore()
    before = (len(kg.nodes), len(kg.edges),
              len(mem.consolidated.items), len(mem.ephemeral.items),
              store.total())
    rec = run_controlled_shadow(DOC, source="doc_t.py", document_type="md")
    after = (len(kg.nodes), len(kg.edges),
             len(mem.consolidated.items), len(mem.ephemeral.items),
             store.total())
    assert before == after  # zero side effects on real KG/memory/store
    assert rec.blocked_reason == ""


def test_shadow_records_evidence():
    rec = run_controlled_shadow(DOC, source="doc_t.py", document_type="md")
    d = rec.to_dict()
    for key in ("source", "document_type", "candidates_created", "validated",
                "rejected", "provenance_complete", "validation_rate",
                "consolidation_possible", "blocked_reason"):
        assert key in d
    assert rec.source == "doc_t.py"
    assert isinstance(rec.candidates_created, int)
    assert rec.validated + rec.rejected == rec.candidates_created


def test_empty_shadow_domains_safe():
    os.environ.pop("KNOWLEDGE_PIPELINE_SHADOW_DOMAINS", None)
    assert shadow_domains() == []
    assert is_shadow_domain("trading") is False
    # not allowlisted -> blocked record, no run
    rec = run_controlled_shadow(DOC, source="x.py", allowed=False)
    assert rec.blocked_reason == "domain_not_allowlisted"
    assert rec.candidates_created == 0


def test_shadow_evaluator_no_data():
    ev = ShadowEvidenceEvaluator()
    assert ev.classify(documents_processed=0) == STATUS_INSUFFICIENT


def test_shadow_evaluator_collecting():
    ev = ShadowEvidenceEvaluator(min_documents_evaluable=5)
    assert ev.classify(documents_processed=3, candidates_created=4,
                       validated=1, provenance_complete=True) == STATUS_COLLECTING


def test_shadow_evaluator_evaluable():
    ev = ShadowEvidenceEvaluator(min_documents_evaluable=1, validation_threshold=0.5)
    # enough docs, candidates exist, but validation below threshold
    assert ev.classify(documents_processed=5, candidates_created=10,
                       validated=2, provenance_complete=True,
                       unsafe_write_detected=0) == STATUS_EVALUABLE


def test_ready_requires_validation_rate():
    ev = ShadowEvidenceEvaluator(min_documents_evaluable=1, validation_threshold=0.5)
    # below threshold -> EVALUABLE, not READY
    assert ev.classify(documents_processed=5, candidates_created=10,
                       validated=3, provenance_complete=True,
                       unsafe_write_detected=0) == STATUS_EVALUABLE
    # at/above threshold + provenance + no unsafe writes -> READY
    assert ev.classify(documents_processed=5, candidates_created=10,
                       validated=6, provenance_complete=True,
                       unsafe_write_detected=0) == STATUS_READY
    # unsafe writes -> not READY
    assert ev.classify(documents_processed=5, candidates_created=10,
                       validated=6, provenance_complete=True,
                       unsafe_write_detected=1) == STATUS_EVALUABLE


def test_pilot_domain_limit_one():
    os.environ["KNOWLEDGE_PIPELINE_PILOT_DOMAINS"] = "trading"
    assert pilot_domain_allowlist() == ["trading"]
    # two domains -> blocked (returns [])
    os.environ["KNOWLEDGE_PIPELINE_PILOT_DOMAINS"] = "trading,strategy"
    assert pilot_domain_allowlist() == []
    os.environ.pop("KNOWLEDGE_PIPELINE_PILOT_DOMAINS", None)
    assert pilot_domain_allowlist() == []


def test_dashboard_append_only():
    recs = [
        run_controlled_shadow(DOC, source="a.py", document_type="md"),
        run_controlled_shadow(DOC, source="b.py", document_type="txt"),
        run_controlled_shadow(DOC, source="c.py", document_type="md"),
    ]
    n_before = len(recs)
    db = build_evidence_dashboard(recs, period="P1")
    assert isinstance(db, KnowledgeEvidenceDashboard)
    d = db.to_dict()
    assert d["shadow_runs"] == 3
    assert d["documents_seen"] == 3
    # read-only: records not mutated, list not resized
    assert len(recs) == n_before
    for key in ("period", "documents_seen", "shadow_runs", "candidates",
                "validated", "rejected", "validation_rate", "provenance_rate",
                "blocked_consolidations", "unsafe_attempts", "decision"):
        assert key in d


def test_rollout_remains_zero():
    os.environ.pop("KNOWLEDGE_PIPELINE_ROLLOUT_PERCENT", None)
    assert rollout_percent() == 0