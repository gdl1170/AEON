"""Reorder cluster fix (owner decision 2026-12-18, "neutrals don't dilute").

A neutral outcome (same confidence as the previous answer) is no evidence
either way: it counts as a use but stays out of the preference mean. Before,
each neutral added 0.5 to the mean, so a strategy repeating a correct answer
drifted back under the reorder gate and could never hold it.

Also pinned here:
- entries saved before the split are rebuilt from the event log only when it
  holds every use; otherwise they keep the legacy formula (nothing estimated);
- the longitudinal structural gate counts a reorder only while in force AND
  after it made an answer choose differently;
- DOMAIN_COMPOSITION never leads with a concept profile on a why/how question.
"""
from __future__ import annotations

import json
import os

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    DOMAIN_COMPOSITION,
    MIN_EVIDENCE_DELTA,
    ReasoningPolicyStore,
    outcome_quality,
)
from core.evolutionary_continuity import EvolutionContinuityStore
from core.knowledge_intent_classifier import _is_mechanism_question

GATE = 0.5 + MIN_EVIDENCE_DELTA
CTX = "ultimate raspberry"


def _record(store, sign, before=0.5, after=0.5):
    q = outcome_quality(sign, before, after)
    store.record_outcome(CTX, DOMAIN_COMPOSITION, sign=sign, quality=q)
    return q


def _dc(store):
    return store.context_evidence(CTX)[DOMAIN_COMPOSITION]


def test_neutrals_do_not_dilute_a_measured_success(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    q = _record(store, "success", 0.5, 0.58)
    for _ in range(6):
        _record(store, "neutral")
    st = _dc(store)
    assert abs(st["preference"] - q) < 1e-4
    assert st["preference"] > GATE
    assert st["uses"] == 7 and st["neutrals"] == 6
    assert st["measured_quality_n"] == 1


def test_failures_still_lower_the_preference(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    _record(store, "success", 0.5, 0.58)
    _record(store, "failure", 0.58, 0.4)
    st = _dc(store)
    mean = st["measured_quality_sum"] / 2
    assert abs(st["preference"] - (mean - 0.35 * 0.5)) < 1e-4
    assert st["preference"] < GATE


def test_only_neutrals_give_a_neutral_preference(tmp_path):
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    for _ in range(3):
        _record(store, "neutral")
    assert _dc(store)["preference"] == 0.5


def _legacy_file(tmp_path, events):
    policy = {"context": CTX, "strategy": DOMAIN_COMPOSITION,
              "uses": 3, "successes": 1, "failures": 0, "neutrals": 2,
              "quality_sum": 1.89, "evidence": 0.78, "preference": 0.63}
    with open(os.path.join(str(tmp_path), "reasoning_policy.json"), "w") as f:
        json.dump({"policies": {f"{CTX}|{DOMAIN_COMPOSITION}": policy},
                   "events": events}, f)


def _event(sign, quality):
    return {"event_type": "reasoning.outcome", "context": CTX,
            "strategy": DOMAIN_COMPOSITION, "sign": sign, "quality": quality}


def test_legacy_entry_is_rebuilt_from_a_complete_event_log(tmp_path):
    _legacy_file(tmp_path, [_event("success", 0.89), _event("neutral", 0.5),
                            _event("neutral", 0.5)])
    st = _dc(ReasoningPolicyStore(data_dir=str(tmp_path)))
    assert st["measured_quality_n"] == 1
    assert abs(st["preference"] - 0.89) < 1e-4


def test_legacy_entry_with_incomplete_log_keeps_the_old_formula(tmp_path):
    _legacy_file(tmp_path, [_event("success", 0.89)])
    store = ReasoningPolicyStore(data_dir=str(tmp_path))
    assert "measured_quality_sum" not in _dc(store)
    _record(store, "neutral")
    st = _dc(store)
    assert "measured_quality_sum" not in st
    assert abs(st["preference"] - round(2.39 / 4, 4)) < 1e-4


class _Policy:
    def __init__(self, order):
        self._order = list(order)

    def preferred_order(self, concept):
        return list(self._order)


class _Behavioral:
    def __init__(self, n):
        self._n = n

    def behavior_changes(self, concept):
        return [{}] * self._n

    def meta_decisions(self, concept):
        return []


def test_structural_gate_needs_order_in_force_and_a_behavior_change(tmp_path):
    reordered = [DOMAIN_COMPOSITION] + [s for s in DEFAULT_STRATEGY_ORDER
                                        if s != DOMAIN_COMPOSITION]
    cases = [
        (list(DEFAULT_STRATEGY_ORDER), 1, False),  # reorder undone
        (reordered, 0, False),                     # in force, no answer changed
        (reordered, 1, True),
    ]
    for order, changes, expected in cases:
        store = EvolutionContinuityStore(data_dir=str(tmp_path))
        store._policy = _Policy(order)
        store._behavioral = _Behavioral(changes)
        store._structural = {"UR": {"persisted": True}}
        gate = store.longitudinal_verdict("UR")["gates"]["structural"]
        assert gate["ok"] is expected, (order[0], changes)


def test_mechanism_questions_are_recognised():
    assert _is_mechanism_question("Perché Ultimate Raspberry usa Linux?")
    assert _is_mechanism_question("Come funziona Ultimate Raspberry?")
    assert not _is_mechanism_question("Che cos'è Ultimate Raspberry?")
