"""Learning-bridge rejected-attempt attribution contract.

``_run_reasoning`` records a rejected reasoning attempt as a REAL failure in the
reasoning-policy store (``_record_rejected_reasoning_attempts``). The learning
bridge (``state_manager._on_knowledge_reuse_event``) must not turn the SAME
reuse event into a ``REASONING_ENGINE`` success: a bare ``reasoning_engine:``
trace without the router's ``strategy_primary: REASONING_ENGINE`` declaration is
an attempted-but-rejected strategy, not a produced outcome.

These tests exercise the REAL bridge handler on the REAL event bus — no mock
sets the bridge result. They codify the honest runtime limit (Endpoint-B): the
natural runtime never declares REASONING_ENGINE as primary for the Ultimate
Raspberry corpus, so the rejected attempt is the observable case.
"""

import tempfile

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    _derive_reasoning_strategy,
    primary_declared_strategy,
)
from tests.test_autonomous_self_correction import (
    CONCEPT,
    DOMAIN_QUESTIONS,
    REASONING_QUESTIONS,
    _ask,
    _redirect_evolution_stores,
    _reset_evolution_stores,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

ENGAGED_STAGES = ("activated", "used_in_reasoning", "used_in_response")

# Questions whose REASONING_ENGINE attempt the router REJECTS on the real path
# (trace present, no ``strategy_primary: REASONING_ENGINE``).
#
# Measured 2026-11-14: the shared REASONING_QUESTIONS stopped producing one.
# "Perché Ultimate Raspberry usa Linux?" is now answered by the reasoning engine
# as the DECLARED primary producer ("Ultimate Raspberry based_on Linux"), and
# the other two are answered from the Knowledge Graph (DOMAIN_COMPOSITION), so
# the fixture held no rejected attempt and the premise of the first test was
# empty. A procedural question still runs the engine and is still rejected.
REJECTED_ATTEMPT_QUESTIONS = ["Come si programma Ultimate Raspberry?"]


@pytest.fixture()
def aeon():
    tmp = tempfile.mkdtemp(prefix="lbridge_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        _sm.reset()
        _sm.candidate_store._candidates.clear()
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()
        if hasattr(_sm, "_learning_bridge_seen"):
            _sm._learning_bridge_seen = set()
        yield client


@pytest.fixture()
def ur_aeon():
    """Real runtime + Ultimate Raspberry corpus through the sanctioned
    source-continuum path, then real questions. Evolution stores isolated."""
    tmp = tempfile.mkdtemp(prefix="lbridge_ur_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        _sm.reset()
        _sm.candidate_store._candidates.clear()
        _redirect_evolution_stores(tmp)
        _reset_evolution_stores()
        if hasattr(_sm, "_learning_bridge_seen"):
            _sm._learning_bridge_seen = set()

        reg = client.post(
            "/api/v1/source-continuum/register",
            json={"origin": "Ultimate Computing field manual - 2026.pdf",
                  "source_type": "file", "units": list(UR_CORPUS)})
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"})
        assert proc.status_code == 200, proc.text

        for q in DOMAIN_QUESTIONS + REASONING_QUESTIONS + REJECTED_ATTEMPT_QUESTIONS:
            _ask(client, q)
        yield client


def _path_text(event):
    return " ".join((event.get("context") or {}).get("reasoning_path") or [])


def test_rejected_reasoning_attempt_is_not_credited_as_success(ur_aeon):
    """Real /ask path: a rejected RE attempt stays observable and is NOT
    credited as a REASONING_ENGINE success."""
    rejected = [
        e for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES
        and _derive_reasoning_strategy(dict(e)) == "REASONING_ENGINE"
        and "strategy_primary: REASONING_ENGINE" not in _path_text(e)
    ]
    assert rejected, "rejected reasoning attempt must remain observable on the real path"

    # Every success credited to REASONING_ENGINE must come from an event where
    # the engine was the DECLARED primary producer and confidence really rose.
    # A rejected attempt contributes none, whatever its confidence pair.
    declared_successes = [
        e for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES
        and primary_declared_strategy(dict(e)) == "REASONING_ENGINE"
        and e.get("confidence_before") is not None
        and e.get("confidence_after") is not None
        and e["confidence_after"] > e["confidence_before"] + 1e-9
    ]
    re_ev = _sm.reasoning_policy.context_evidence(CONCEPT).get("REASONING_ENGINE", {})
    assert int(re_ev.get("successes") or 0) == len(declared_successes), (
        "a rejected reasoning attempt must NOT be credited as a success")
    # the router's own failure record for each rejected attempt is still there
    assert int(re_ev.get("failures") or 0) >= len(rejected)

    # The bridge records NO outcome for a rejected attempt, whatever its sign.
    # (Today the rejected attempt's confidence FALLS, so a missing guard would
    # show up as a second, bridge-written failure and not as a success: the
    # success count alone cannot see it.) The router's record is keyed
    # ``rej_<hash>``; a policy event keyed by the reuse event's own id can only
    # have been written by the bridge.
    rejected_ids = {e.get("event_id") for e in rejected if e.get("event_id")}
    assert rejected_ids
    bridged = [
        ev for ev in _sm.reasoning_policy._events
        if ev.get("event_id") in rejected_ids
    ]
    assert bridged == [], (
        "the learning bridge recorded an outcome for a rejected attempt")


def test_valid_domain_composition_outcome_is_still_credited(ur_aeon):
    """A real, declared primary outcome keeps being credited (no over-blocking)."""
    dc = _sm.reasoning_policy.context_evidence(CONCEPT).get("DOMAIN_COMPOSITION", {})
    assert int(dc.get("uses") or 0) >= 1
    assert int(dc.get("successes") or 0) >= 1


def test_declared_primary_reasoning_engine_outcome_is_credited(aeon):
    """When the runtime DECLARES REASONING_ENGINE as the primary producer, the
    bridge credits it: the guard blocks only undeclared (rejected) attempts."""
    label = "Bridge Positive RE"
    _sm.knowledge_reuse.record_usage(
        concept_label=label,
        stage="used_in_response",
        confidence_before=0.4,
        confidence_after=0.7,
        context={
            "reasoning_path": [
                f"reasoning_engine: {label} is_a oggetto",
                "strategy_primary: REASONING_ENGINE",
            ],
            "knowledge_status": "validated",
        },
    )
    re_ev = _sm.reasoning_policy.context_evidence(label).get("REASONING_ENGINE", {})
    assert int(re_ev.get("uses") or 0) >= 1
    assert int(re_ev.get("successes") or 0) >= 1


def test_duplicate_event_id_is_not_counted_twice(aeon):
    """The bridge dedups by event_id: the same reuse event cannot double-record."""
    label = "Bridge Dedup RE"
    data = {
        "event_id": "dedup-re-use-event-1",
        "concept_label": label,
        "stage": "used_in_response",
        "confidence_before": 0.4,
        "confidence_after": 0.7,
        "context": {
            "reasoning_path": [
                f"reasoning_engine: {label} is_a oggetto",
                "strategy_primary: REASONING_ENGINE",
            ],
            "knowledge_status": "validated",
        },
    }
    _sm.event_bus.publish("knowledge.used", dict(data), source="test")
    _sm.event_bus.publish("knowledge.used", dict(data), source="test")
    ev = _sm.reasoning_policy.context_evidence(label)
    assert int(ev.get("REASONING_ENGINE", {}).get("uses") or 0) == 1


def test_sc7_strategy_attribution_contract_is_preserved():
    """SC-7: the legacy ``_derive_reasoning_strategy`` fallbacks are untouched."""
    assert _derive_reasoning_strategy(
        {"reasoning_path": ["reasoning_module_deduce"]}) == "MEMORY_DEDUCTION"
    assert _derive_reasoning_strategy(
        {"reasoning_path": ["reasoning_engine"]}) == "REASONING_ENGINE"
    assert primary_declared_strategy({"reasoning_path": ["reasoning_engine"]}) == ""
    assert primary_declared_strategy(
        {"reasoning_path": ["reasoning_engine", "strategy_primary: REASONING_ENGINE"]}
    ) == "REASONING_ENGINE"
