"""Concept decay history must record decay EPISODES, not clock ticks.

Root cause (measured on the live canonical state, 2026-11-14): the runtime
calls ``ConceptFormationEngine.evolve_concepts`` about once a minute, and the
old code appended a ``{"reason": "decay"}`` version to every concept whose
confidence was below 0.15 on EVERY call. Confidence has a floor of 0.1, so a
decayed concept stayed below the threshold forever and gained one entry per
minute. 135 concepts carried ~6845 identical entries each: 51 MB of a 111 MB
``state.json`` that the live writer rewrites every 30 seconds.

A version entry is a record of a change. A tick on which nothing changed is
not a version.
"""
from __future__ import annotations

import time

import numpy as np

from core.concept_formation_engine import (
    MAX_HISTORICAL_VERSIONS,
    ConceptFormationEngine,
    FormedConcept,
)


def _concept(cid: str, confidence: float, *, history=None,
             last_updated: float = 0.0, experience_count: int = 1) -> FormedConcept:
    return FormedConcept(
        id=cid, label=cid, embedding=np.ones(8) / np.sqrt(8.0), properties={},
        relations=[], origin_events=[], confidence=confidence, stability=0.5,
        age=0.0, language_labels={}, historical_versions=list(history or []),
        formed_at=last_updated, last_updated=last_updated,
        experience_count=experience_count,
    )


def _engine(*concepts: FormedConcept) -> ConceptFormationEngine:
    eng = ConceptFormationEngine(embed_fn=lambda x: np.zeros(8))
    for c in concepts:
        eng.concepts[c.id] = c
    return eng


def _decays(c: FormedConcept):
    return [h for h in c.historical_versions if h.get("reason") == "decay"]


def test_a_decayed_concept_records_one_entry_however_many_ticks_pass():
    c = _concept("c1", 0.1)
    eng = _engine(c)
    now = time.time()
    for i in range(500):
        eng.evolve_concepts(now + 60.0 * i)
    assert len(_decays(c)) == 1
    assert len(c.historical_versions) == 1


def test_the_tick_that_takes_a_concept_below_the_threshold_is_recorded():
    now = time.time()
    # old, single-experience concept just above the threshold: this tick decays it
    c = _concept("c1", 0.155, last_updated=now - 2 * 86400)
    eng = _engine(c)
    assert eng.evolve_concepts(now) == 1
    assert c.confidence < 0.15
    assert len(_decays(c)) == 1
    assert _decays(c)[0]["time"] == now
    # later ticks change nothing and record nothing
    assert eng.evolve_concepts(now + 60) == 0
    assert len(_decays(c)) == 1


def test_a_second_decay_episode_after_recovery_is_recorded():
    now = time.time()
    c = _concept("c1", 0.1)
    eng = _engine(c)
    eng.evolve_concepts(now)
    assert len(_decays(c)) == 1
    # the concept recovers through real experience, then goes stale again
    c.confidence = 0.155
    c.last_updated = now
    c.experience_count = 1
    eng.evolve_concepts(now + 60)            # not old enough: no decay
    assert len(_decays(c)) == 1
    eng.evolve_concepts(now + 2 * 86400)     # decays below the threshold again
    assert c.confidence < 0.15
    assert len(_decays(c)) == 2
    assert [h["version"] for h in c.historical_versions] == [1, 2]


def test_a_healthy_concept_records_nothing():
    c = _concept("c1", 0.8, last_updated=time.time())
    eng = _engine(c)
    for i in range(50):
        assert eng.evolve_concepts(time.time() + i) == 0
    assert c.historical_versions == []


def test_legacy_tick_entries_are_collapsed_without_losing_their_span():
    legacy = [{"version": i + 1, "time": 1000.0 + 60.0 * i, "reason": "decay"}
              for i in range(6846)]
    c = _concept("c1", 0.1, history=legacy)
    eng = _engine(c)
    eng.evolve_concepts(2_000_000.0)
    assert len(c.historical_versions) == 1
    entry = c.historical_versions[0]
    assert entry["reason"] == "decay"
    assert entry["time"] == 1000.0                      # first tick kept
    assert entry["last_time"] == 1000.0 + 60.0 * 6845   # last tick kept
    assert entry["collapsed_ticks"] == 6846             # count kept
    # idempotent
    eng.evolve_concepts(2_000_060.0)
    assert c.historical_versions == [entry]


def test_collapse_keeps_real_versions_and_their_order():
    emb = [0.1] * 8
    history = (
        [{"version": 1, "time": 10.0, "reason": "decay"},
         {"version": 2, "time": 70.0, "reason": "decay"},
         {"version": 3, "time": 100.0, "reason": "contradiction_detected",
          "previous_embedding": emb},
         {"version": 4, "time": 130.0, "reason": "decay"},
         {"version": 5, "time": 190.0, "reason": "decay"},
         {"version": 6, "time": 250.0, "reason": "decay"}]
    )
    c = _concept("c1", 0.1, history=history)
    _engine(c).evolve_concepts(1000.0)
    reasons = [h["reason"] for h in c.historical_versions]
    assert reasons == ["decay", "contradiction_detected", "decay"]
    assert c.historical_versions[0]["collapsed_ticks"] == 2
    assert c.historical_versions[1]["previous_embedding"] == emb
    assert c.historical_versions[2]["collapsed_ticks"] == 3
    assert c.historical_versions[2]["last_time"] == 250.0


def test_history_is_bounded_and_the_dropped_count_is_kept():
    c = _concept("c1", 0.9, last_updated=time.time())
    eng = _engine(c)
    opposite = -c.embedding
    for _ in range(MAX_HISTORICAL_VERSIONS + 40):
        assert eng.detect_contradiction("c1", opposite)[0] is True
    assert len(c.historical_versions) == MAX_HISTORICAL_VERSIONS
    assert c.properties["historical_versions_dropped"] == 40
    # version numbers keep counting past the dropped entries
    assert c.historical_versions[-1]["version"] == MAX_HISTORICAL_VERSIONS + 40
    assert c.to_dict()["historical_versions_count"] == MAX_HISTORICAL_VERSIONS + 40


def test_confidence_and_stability_dynamics_are_unchanged():
    now = time.time()
    stale = _concept("stale", 0.5, last_updated=now - 2 * 86400)
    stable = _concept("stable", 0.5, last_updated=now - 7200, experience_count=5)
    stable.stability = 0.9
    eng = _engine(stale, stable)
    eng.evolve_concepts(now)
    assert stale.confidence == 0.5 - stale.decay_rate
    assert stale.stability == 0.5 - stale.decay_rate * 0.5
    assert stable.confidence == 0.51
