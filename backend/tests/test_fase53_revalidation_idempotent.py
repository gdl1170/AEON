"""FASE 5.3.C — Candidate migration safety audit.

`revalidate_historical_candidates()` must be safe to run repeatedly:
  * no overwrite of historical records;
  * no deletion of rejected candidates;
  * `validation_history` is append-only;
  * running twice is idempotent (second run does not corrupt or duplicate
    events beyond the expected one new run per eligible candidate).
"""
from __future__ import annotations

from core.candidate_knowledge import (
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.fase52 import revalidate_historical_candidates
from core.knowledge_facts import Provenance


def _candidate(store, subj, pred, obj, state=STATE_REJECTED, provenance=True,
               source="file:doc.py", source_reliability=0.9, **kw):
    c = CandidateKnowledge(
        subject=subj, predicate=pred, object=obj,
        source=source, state=state, source_reliability=source_reliability,
        extraction_confidence=0.9,
    )
    if provenance:
        c.provenance = [Provenance(source=source, excerpt="evidence")]
    for k, v in kw.items():
        setattr(c, k, v)
    store._candidates[c.id] = c
    return c


def test_two_runs_append_one_run_per_eligible_candidate():
    store = CandidateKnowledgeStore()
    c1 = _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    c2 = _candidate(store, "Py", "is_a", "lingua", state=STATE_REJECTED)
    store._candidates[c1.id] = c1
    store._candidates[c2.id] = c2

    r1 = revalidate_historical_candidates(store)
    r2 = revalidate_historical_candidates(store)

    assert r1["eligible"] == 2
    assert r2["eligible"] == 2
    # Exactly one new run appended per candidate per execution.
    assert len(c1.validation_history) == 2
    assert len(c2.validation_history) == 2
    # Histories are append-only: all runs preserved, none rewritten.
    assert r1["scanned_at"] <= r2["scanned_at"]


def test_rejected_candidates_never_deleted():
    store = CandidateKnowledgeStore()
    _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    before = store.total()
    revalidate_historical_candidates(store)
    revalidate_historical_candidates(store)
    assert store.total() == before


def test_no_overwrite_of_previous_validation_history():
    store = CandidateKnowledgeStore()
    c = _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    # Simulate a previous real validation run recorded before this phase.
    c.validation_history.append({
        "ts": 1000.0, "outcome": "rejected",
        "reason": "historical pipeline", "confidence": 0.0,
    })
    r = revalidate_historical_candidates(store)
    runs = c.validation_history
    assert len(runs) == 2
    # The historical entry is untouched and comes first.
    assert runs[0]["outcome"] == "rejected"
    assert runs[0]["ts"] == 1000.0
    assert runs[1]["outcome"] == "rechecked"


def test_state_not_promoted_without_real_validation_engine():
    """Without a revalidation engine, a rejected candidate must NOT silently
    flip to validated: only an audit 'rechecked' run is appended."""
    store = CandidateKnowledgeStore()
    c = _candidate(store, "Roma", "is_a", "citta", state=STATE_REJECTED)
    revalidate_historical_candidates(store)
    assert c.state == STATE_REJECTED
    assert len(c.validation_history) == 1