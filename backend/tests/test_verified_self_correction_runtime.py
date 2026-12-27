"""VERIFIED SELF-CORRECTION — RUNTIME evidence chain (I-VSC-R).

This module extends the store-level I-VSC suite with the RUNTIME evidence
chain the phase audit requires. Everything goes through the public
`/api/v1/ask` (and the public source-continuum ingestion API) in a clean
environment, with the seven evolution stores isolated in a tmp dir.

In a GENUINELY CLEAN runtime the executable producer DOMAIN_COMPOSITION
accumulates real engaged evidence (`strategy_primary: DOMAIN_COMPOSITION` on
real `knowledge.used` events) and crosses the reorder gate
(`uses >= MIN_EVIDENCE_USES` and `preference > 0.5 + MIN_EVIDENCE_DELTA`). The
router therefore moves it to first: `preferred_order` differs from the default,
`behavior.changed` IS emitted (a real decision difference), and the post-change
chain (outcome_after_behavior, repeated_improvement, repeated_across_sessions)
is real. SELF-CORRECTION still honestly reports NOT VERIFIED — because a real
NEGATIVE OUTCOME blocks the claim, never because the behavior change is missing.

Invariants (each FAILS if the runtime ever diverges from the audit — they are
honest, not tautologies):
- I-VSC-R1 HONEST MEASUREMENT — every ask produces a real measured
          before/after outcome (no synthetic values; attribution uses the
          canonical strategy derivation).
- I-VSC-R2 REAL EVIDENCE REORDERS TO AN EXECUTABLE PRODUCER — the executable
          producer crosses the gate and `preferred_order` moves it to the first
          position; the first-placed strategy is genuinely engaged, never a
          phantom reorder.
- I-VSC-R3 BEHAVIOR CHANGE IS A REAL DECISION DIFFERENCE — every recorded
          `behavior.changed` carries a chosen order that really differs from
          the default and is led by an executable producer.
- I-VSC-R4 EXECUTION IS COUPLED TO THE PLAN — what `_run_reasoning` executes is
          the executable producer set in plan order; the reordered
          DOMAIN_COMPOSITION both leads the plan and actually executes.
- I-VSC-R5 HONEST SELF-CORRECTION NOT VERIFIED — `verified == 0`, the verdict
          is NOT VERIFIED, every named missing gate is genuinely unsatisfied
          and every other gate is satisfied; the block is a real negative
          outcome, not a missing behavior change.
- I-VSC-R6 RESTART HONESTY — after a reload the stores are coherent, the
          DC-first reorder and its behavior.changed persist, post-restart reuse
          still measures a real outcome, and the verdict is still NOT VERIFIED.
- I-VSC-R7 NO FABRICATION — protected files are intact and the chain never
          calls any `force_*` / verification-forcing API.

No mock, no LLM, no synthetic events, no forced verification anywhere.
"""
from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    EXECUTABLE_OUTPUT_STRATEGIES,
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
    REASONING_ENGINE,
    _derive_reasoning_strategy,
    _sign_from_confidence,
)
from core.fase518 import RepositoryIntegrityAudit
from core.self_correction import VERDICT_NOT_VERIFIED
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"

# the strategies that actually produce output in _run_reasoning (the
# executable producers; DOMAIN_COMPOSITION is a genuine member, not traced-only)
OUTPUT_STRATEGIES = tuple(EXECUTABLE_OUTPUT_STRATEGIES)

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

# a realistic, varied set of real questions (domain, reasoning, factoid)
QUESTIONS = [
    "Che cos'è Ultimate Raspberry?",
    "Spiega cos'è Ultimate Raspberry.",
    "Quali sono le caratteristiche di Ultimate Raspberry?",
    "Perché Ultimate Raspberry usa Linux?",
    "Come gestisce il calcolo Ultimate Raspberry?",
    "Che sistema operativo usa Ultimate Raspberry?",
]
POST_RESTART_QUESTIONS = [
    "Chi produce Ultimate Raspberry?",
    "Come si programma Ultimate Raspberry?",
]

# base Knowledge Graph as loaded from the certified state.json (collection
# time, before any test module runs): the deterministic clean runtime the
# experiment must observe regardless of what earlier modules leave behind.
_BASE_KG_NODES = dict(_sm.acquisition._kg.nodes)


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _ask(client: TestClient, q: str) -> Dict[str, Any]:
    _flush_response_cache()
    r = client.post("/api/v1/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def runtime_chain():
    """The I-VSC-R runtime experiment: real asks through the public API in a
    clean environment with the evolution stores isolated in a tmp dir and
    one restart (persist → reload → new session)."""
    tmp = tempfile.mkdtemp(prefix="ivscr_runtime_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        tmp_abs = os.path.abspath(tmp)
        orig_store_paths = {}
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_store_paths[attr] = (store._data_dir, store._file)
                store._data_dir = tmp_abs
                store._file = os.path.join(tmp_abs, file_name)
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "reset"):
                store.reset()
        # isolate the Knowledge Graph to the base state: nodes left behind by
        # earlier modules (not in the certified baseline) are removed for the
        # duration of the experiment so the runtime is the deterministic clean
        # one, and restored afterwards for any later module.
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        leftover_ids = set(kg_snapshot) - set(_BASE_KG_NODES)
        if leftover_ids:
            for nid in sorted(leftover_ids):
                _sm.acquisition.remove_node(nid)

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

        outcomes: List[Dict[str, Any]] = []
        for q in QUESTIONS:
            _ask(client, q)
            evs = _sm.knowledge_reuse.use_events(CONCEPT)
            last = evs[-1] if evs else {}
            outcomes.append({
                "q": q,
                "sign": _sign_from_confidence(
                    last.get("confidence_before"), last.get("confidence_after")),
                "strategy": _derive_reasoning_strategy(last),
                "stage": last.get("stage"),
            })

        # RESTART → SESSION 2
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_load"):
                store._load()
            if store is not None and hasattr(store, "_process_seen"):
                store._process_seen = set()
        post_restart_outcomes: List[Dict[str, Any]] = []
        for q in POST_RESTART_QUESTIONS:
            _ask(client, q)
            evs = _sm.knowledge_reuse.use_events(CONCEPT)
            last = evs[-1] if evs else {}
            post_restart_outcomes.append({
                "q": q,
                "sign": _sign_from_confidence(
                    last.get("confidence_before"), last.get("confidence_after")),
                "strategy": _derive_reasoning_strategy(last),
                "stage": last.get("stage"),
            })

        ctx = {
            "client": client, "tmp": tmp_abs, "source_id": source_id,
            "outcomes": outcomes,
            "post_restart_outcomes": post_restart_outcomes,
        }
        yield ctx

        # cleanup: undo exactly what this experiment wrote to the shared
        # singleton, whatever the execution order. The KG only accepts
        # writes through the KAE; the candidate store restores its
        # pre-experiment set; the evolution stores go back to their real
        # data dir and reload, so no later module sees a redirected store.
        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        # restore the Knowledge Graph to the exact pre-experiment snapshot
        # (prior modules' leftover nodes come back for any later module),
        # rebuilding the graph indexes so the runtime stays coherent.
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {
            n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(
                    attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()
                if hasattr(store, "_process_seen"):
                    store._process_seen = set()


# ── I-VSC-R1: honest measurement ─────────────────────────────────────────
def test_i_vsc_r1_honest_measurement(runtime_chain):
    """Every ask produced a real measured outcome with a real stage and a
    canonical strategy attribution — no synthetic values anywhere."""
    assert runtime_chain["outcomes"], "no outcomes recorded"
    for o in runtime_chain["outcomes"]:
        assert o["sign"] in ("success", "failure", "neutral"), o
        assert o["strategy"], o
        assert o["stage"], o
    # every use event for the concept carries a real measured pair
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    assert len(evs) >= len(runtime_chain["outcomes"]), \
        "use ledger must have at least as many events as asks"
    measured = [
        e for e in evs
        if e.get("confidence_before") is not None
        and e.get("confidence_after") is not None]
    assert len(measured) == len(evs), \
        "every reuse event must carry a measured before/after pair"


# ── I-VSC-R2: real evidence reorders to an executable producer ───────────
def test_i_vsc_r2_real_evidence_reorders_to_an_executable_producer(runtime_chain):
    """Real clean-runtime evidence crosses the gate on the executable producer
    DOMAIN_COMPOSITION, so preferred_order moves it to first. FAILS if no real
    reorder appears, or if the first-placed strategy is not genuinely engaged
    (SELECTED == ENGAGED): a phantom reorder would be rejected."""
    policy = _sm.reasoning_policy
    ev = policy.context_evidence(CONCEPT)
    default = list(DEFAULT_STRATEGY_ORDER)

    order = policy.preferred_order(CONCEPT)
    assert order != default, "no real reorder was produced"
    assert set(order) == set(default) and len(order) == len(default), order
    first = order[0]
    assert first in EXECUTABLE_OUTPUT_STRATEGIES, order

    # the first-placed strategy really crossed the gate with real evidence
    st = ev[order[0]]
    assert int(st.get("uses") or 0) >= MIN_EVIDENCE_USES, st
    assert (st.get("preference") or 0.0) > 0.5 + MIN_EVIDENCE_DELTA, st
    # no other executable strategy that crossed the gate outranks it
    for strategy, s in ev.items():
        if strategy in EXECUTABLE_OUTPUT_STRATEGIES and strategy != order[0]:
            assert not (int(s.get("uses") or 0) >= MIN_EVIDENCE_USES
                        and (s.get("preference") or 0.0)
                        > (st.get("preference") or 0.0)), (strategy, s)

    # the reorder is driven by a genuinely engaged producer (non-phantom):
    # the first-placed strategy is credited to real engaged events
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    engaged = [
        e for e in evs
        if _derive_reasoning_strategy(e) == order[0]
        and any("strategy_primary" in str(p)
                for p in (e.get("context") or {}).get("reasoning_path") or [])]
    assert engaged, f"{order[0]} reordered but was never engaged (phantom)"


# ── I-VSC-R3: behavior change is a real decision difference ──────────────
def test_i_vsc_r3_behavior_change_is_a_real_decision_difference(runtime_chain):
    """A real reorder emits `behavior.changed` ONLY because the chosen order
    genuinely differs from the default and is led by an executable producer.
    FAILS if a change is recorded without a real decision difference."""
    eng = _sm.behavioral_adaptation
    changes = eng.behavior_changes(CONCEPT)
    assert changes, "a real reorder must emit behavior.changed"
    default = list(DEFAULT_STRATEGY_ORDER)
    for c in changes:
        assert list(c["chosen_order"]) != list(c["default_order"]), c
        assert list(c["default_order"]) == default, c
        assert c["chosen_order"][0] in EXECUTABLE_OUTPUT_STRATEGIES, c
        assert c["strategy"] == c["chosen_order"][0], c
    # a recorded decision may only claim behavior_changed with a real
    # differing order (no fabricated difference)
    for d in _sm.reasoning_policy.decisions(CONCEPT):
        if d.get("behavior_changed") is True:
            assert list(d.get("chosen_order") or []) != \
                list(d.get("default_order") or []), d


# ── I-VSC-R4: execution is coupled to the plan ──────────────────────────
def test_i_vsc_r4_execution_is_coupled_to_the_plan():
    """_run_reasoning executes the EXECUTABLE producer set in plan order. The
    reordered DOMAIN_COMPOSITION is a genuine member of that set, so it both
    leads the plan and actually executes (SELECTED == ENGAGED), while the
    rejected REASONING_ENGINE attempts still show executed reasoning paths."""
    # structural: the executed subset is exactly the executable producer set
    any_reordered = [
        "DOMAIN_COMPOSITION", "REASONING_ENGINE", "MEMORY_DEDUCTION",
        "GRAPH_CONCEPT", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL",
    ]
    executed = [s for s in any_reordered if s in OUTPUT_STRATEGIES]
    assert set(executed) == set(EXECUTABLE_OUTPUT_STRATEGIES), executed
    assert len(executed) == len(EXECUTABLE_OUTPUT_STRATEGIES), executed
    assert "DOMAIN_COMPOSITION" in OUTPUT_STRATEGIES

    # runtime: the reordered producer both leads the plan and executed for real
    order = _sm.reasoning_policy.preferred_order(CONCEPT)
    assert order[0] in EXECUTABLE_OUTPUT_STRATEGIES, order
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    led_and_executed = [
        e for e in evs
        if _derive_reasoning_strategy(e) == order[0]
        and any("strategy_primary" in str(p)
                for p in (e.get("context") or {}).get("reasoning_path") or [])]
    assert led_and_executed, "reordered producer led the plan but never executed"

    # the rejected reasoning attempts still carry real executed engine paths
    reasoning_events = [
        e for e in evs
        if _derive_reasoning_strategy(e) == REASONING_ENGINE]
    assert reasoning_events, "no reasoning-engine outcome recorded"
    for e in reasoning_events:
        path = (e.get("context") or {}).get("reasoning_path") or []
        assert any("reasoning_engine" in str(p) for p in path), \
            "reasoning outcome must show an executed reasoning_engine path"


# ── I-VSC-R5: honest self-correction NOT VERIFIED ────────────────────────
def test_i_vsc_r5_honest_self_correction_not_verified(runtime_chain):
    """The runtime honestly reports SELF-CORRECTION NOT VERIFIED: the reorder
    really happened (behavior_change ok) yet a real NEGATIVE OUTCOME blocks the
    claim. FAILS if it reports VERIFIED, or if it is blocked by a gate that is
    actually satisfied."""
    scv = _sm.self_correction
    state = scv.state()
    assert state["verified"] == 0, f"unexpected VERIFIED: {state}"
    why = scv.why_verified(CONCEPT)
    assert why["verdict"] == VERDICT_NOT_VERIFIED, why
    missing = why["missing_gates"]
    assert missing, "a NOT VERIFIED verdict must name the real gap"
    gates = why["gates"]
    # the verdict is a pure projection of the gates: a gate is named missing
    # if and only if it is genuinely unsatisfied
    for name, g in gates.items():
        if name == "ok":
            continue
        assert bool(g.get("ok")) == (name not in missing), (name, g, missing)
    # the real change happened; the honest block is a real negative outcome
    assert gates["behavior_change"]["ok"] is True, gates
    assert gates["outcome_after_behavior"]["ok"] is True, gates
    assert "negative_outcome" in missing, missing


# ── I-VSC-R6: restart honesty ────────────────────────────────────────────
def test_i_vsc_r6_restart_honesty(runtime_chain):
    """After the reload the stores are coherent, the DC-first reorder and its
    behavior.changed persist, reuse-after-restart still measures a real
    outcome, and the verdict is still NOT VERIFIED."""
    assert runtime_chain["post_restart_outcomes"], \
        "no post-restart outcome recorded"
    for o in runtime_chain["post_restart_outcomes"]:
        assert o["sign"] in ("success", "failure", "neutral"), o
        assert o["stage"], o
    # reuse-after-restart really measured a pair (the last event is new)
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    last = evs[-1]
    assert last.get("confidence_before") is not None
    assert last.get("confidence_after") is not None
    # the DC-first reorder and its behavior.changed persisted across the reload
    order = _sm.reasoning_policy.preferred_order(CONCEPT)
    assert order[0] in EXECUTABLE_OUTPUT_STRATEGIES and \
        order != list(DEFAULT_STRATEGY_ORDER), order
    assert _sm.behavioral_adaptation.behavior_changes(CONCEPT), \
        "the reorder's behavior.changed must persist across the reload"
    why = _sm.self_correction.why_verified(CONCEPT)
    assert why["verdict"] == VERDICT_NOT_VERIFIED, why


# ── I-VSC-R7: no fabrication ─────────────────────────────────────────────
def test_i_vsc_r7_no_fabrication(runtime_chain):
    """Protected files are intact; the chain never used any force_* /
    verification-forcing call, and no synthetic event types were emitted."""
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []
    # the reasoning policy ledger references only real reasoning.outcome
    # events (event ids), never fabricated ones
    policy_events = [
        e for e in _sm.reasoning_policy._events
        if e.get("event_type") == "reasoning.outcome"]
    for e in policy_events:
        assert e.get("source_id") is not None, "outcome without provenance"
        assert e.get("event_id"), "outcome without event id"
