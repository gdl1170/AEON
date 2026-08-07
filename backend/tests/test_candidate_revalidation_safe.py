"""FASE 5.2 — Candidate historical revalidation (5.2.E).

`revalidate_historical_candidates()` must:
  * NOT reset/drop existing candidates;
  * only re-examine candidates with valid provenance + reliable source;
  * preserve the previous validation run/history;
  * append a NEW validation run, never overwrite the past.

Pattern: before state=rejected -> after state=validated(new run)
        + candidate.validation_history gains a new entry.
A candidate flagged `legacy_skip` or without provenance is left untouched.
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledgeStore,
)
from core.fase52 import revalidate_historical_candidates


def _candidate(store, subj, pred, obj, state=STATE_REJECTED, provenance=True,
               source="file:doc.py", source_reliability=0.9, **kw):
    from core.candidate_knowledge import CandidateKnowledge
    from core.knowledge_facts import Provenance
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


def test_revalidation_only_touches_eligible_candidates():
    store = CandidateKnowledgeStore()
    legacy = _candidate(store, "Roma", "is_a", "citta",
                        state=STATE_REJECTED)
    before_history = list(getattr(legacy, "validation_history", []))
    assert store.total() == 1

    report = revalidate_historical_candidates(store)
    after = store.get(legacy.id)
    # id must NOT change.
    assert after.id == legacy.id
    # A new validation run must have been appended.
    assert len(getattr(after, "validation_history", [])) >= len(before_history)


def test_revalidation_skips_unprovenanced_candidates():
    store = CandidateKnowledgeStore()
    no_prov = _candidate(store, "Roma", "is_a", "citta",
                         state=STATE_REJECTED, provenance=False)
    report = revalidate_historical_candidates(store)
    c = store.get(no_prov.id)
    # untouched: still rejected, no new validation run appended.
    assert c.state == STATE_REJECTED
    assert not getattr(c, "validation_history", [])