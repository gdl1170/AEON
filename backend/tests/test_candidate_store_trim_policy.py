"""Candidate store trim must never drop validated candidates (2026-11-13).

Measured on the live report: the store sat at exactly max_size (2000) with
1753 rejected candidates, while 139 KG edges carried a ``validated:<id>``
rule pointing at a candidate that no longer existed. ``_trim`` evicted the
oldest candidates by ``updated_at`` regardless of state, so the provenance of
consolidated edges was deleted while rejected noise was kept.
"""
from __future__ import annotations

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)


def _cand(i: int, state: str, ts: float) -> CandidateKnowledge:
    c = CandidateKnowledge(subject=f"S{i}", predicate="is_a", object=f"O{i}")
    c.state = state
    c.updated_at = ts
    return c


def _store(max_size: int, items):
    s = CandidateKnowledgeStore(max_size=max_size)
    for c in items:
        s._candidates[c.id] = c
    s._trim()
    return s


def _states(store):
    return sorted(c.state for c in store._candidates.values())


def test_oldest_validated_survives_when_rejected_exist():
    items = [_cand(0, STATE_VALIDATED, 1.0)] + [
        _cand(i, STATE_REJECTED, 10.0 + i) for i in range(1, 4)
    ]
    s = _store(3, items)
    assert items[0].id in s._candidates
    assert len(s._candidates) == 3


def test_rejected_go_before_pending_and_conflicting():
    items = [
        _cand(0, STATE_PENDING, 1.0),
        _cand(1, STATE_CONFLICTING, 2.0),
        _cand(2, STATE_REJECTED, 99.0),
        _cand(3, STATE_REJECTED, 98.0),
    ]
    s = _store(2, items)
    assert _states(s) == [STATE_CONFLICTING, STATE_PENDING]


def test_within_a_state_the_oldest_goes_first():
    items = [_cand(i, STATE_REJECTED, float(i)) for i in range(5)]
    s = _store(2, items)
    assert sorted(c.updated_at for c in s._candidates.values()) == [3.0, 4.0]


def test_pending_go_before_conflicting():
    items = [_cand(0, STATE_CONFLICTING, 1.0), _cand(1, STATE_PENDING, 50.0)]
    s = _store(1, items)
    assert _states(s) == [STATE_CONFLICTING]


def test_validated_are_never_evicted_even_over_capacity():
    items = [_cand(i, STATE_VALIDATED, float(i)) for i in range(5)] + [
        _cand(10, STATE_REJECTED, 100.0)
    ]
    s = _store(3, items)
    assert _states(s) == [STATE_VALIDATED] * 5


def test_add_applies_the_policy():
    s = CandidateKnowledgeStore(max_size=2)
    v = s.add(_cand(0, STATE_VALIDATED, 1.0))
    s.add(_cand(1, STATE_REJECTED, 2.0))
    s.add(_cand(2, STATE_REJECTED, 3.0))
    assert v.id in s._candidates
    assert len(s._candidates) == 2


def test_under_capacity_nothing_is_removed():
    items = [_cand(i, STATE_REJECTED, float(i)) for i in range(3)]
    s = _store(5, items)
    assert len(s._candidates) == 3
