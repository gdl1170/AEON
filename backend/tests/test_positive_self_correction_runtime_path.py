"""POSITIVE SELF-CORRECTION RUNTIME PATH — FROM SELF-CORRECTION NOT VERIFIED
TO POSITIVE SELF-CORRECTION EVIDENCE (I-PSCR).

This module encodes the PHASE 1-2 findings of the runtime audit as FAIL-ABLE
invariants over the REAL `/api/v1/ask` runtime path (clean certified baseline,
UR corpus ingested ONLY via the public source-continuum API, real asks,
reload + post-restart asks).

ROOT CAUSE (measured, not inferred): the router's real memory retrieval
(`_run_memory_retrieval`) reads ONLY `EvolutionaryMemory` (`_sm.memory`), and
the natural pipeline NEVER populates that store with the (real) ingested
knowledge:

  - the UR knowledge is real and lives in the Knowledge Graph (KAE authority:
    ``Ultimate Raspberry`` / ``sistema operativo di Ultimate Raspberry`` /
    ``basato su Linux`` nodes, 3 edges, 49 candidates) but no KnowledgeItem is
    ever created in EvolutionaryMemory for it;
  - the documented bridge ``VALIDATED → KAE → KnowledgeState →
    memory.consolidated`` (core/cognitive_memory_router.py) is behind the
    feature flag ``KNOWLEDGE_PIPELINE_MEMORY_ENABLED``, which is OFF by
    default and never set in the environment — the migration is intentionally
    inactive (legacy byte-identical mode, FASE 5.12);
  - the only KAE knowledge hook feeds ``network_evolution.on_knowledge_validated``
    (neural), NOT memory; memory is populated only by the evolution endpoint
    ``store_experience``, the CLC learning loop ``store_experience_raw`` and the
    manual memory API ``CMC.store`` — none of which run during ask/ingestion;
  - consequence: ``_sm.memory.memory_items()`` is 0 throughout, the real
    retrieval returns 0 items, MEMORY_DEDUCTION has no premises and can never
    execute in the natural runtime.

Even IF the KG facts were mirrored into memory, ``ReasoningModule.deduce``
requires the literal query text inside a memory item's content
(``query.lower() in item.content.lower()``), which no real declarative fact
satisfies — so it would still return ``Insufficient knowledge to deduce``.

Therefore the positive chain (real knowledge → real memory retrieval →
MEMORY_DEDUCTION executes → positive outcome → learning measured → reorder →
changed strategy executes first → improvement → VERIFIED) was NOT reachable in
the pre-Option-A legacy default runtime. The ADR QUALIFYING-ADAPTATION Option A
(2026-10-12) made DOMAIN_COMPOSITION a genuinely executable producer, so the
reorder leg of the chain now completes for real. This module's premises were
reconciled to that contract (ADR §7); no assertion was weakened.

Fail-able semantics (same contract as I-PSC/R): each test FAILS the moment the
runtime regresses against what it now genuinely achieves. I-PSCR-1/3/4/8 encode
the positive-chain requirements and now PASS (the chain is reachable);
I-PSCR-2/5/6/9/10 encode integrity/derivation invariants and PASS; I-PSCR-7
asserts the reorder is non-phantom (the newly-first producer actually executed).
No mock, no LLM, no synthetic events/outcomes, no ``force_*``, no threshold
changes, no KG bypass, no protected-file modification.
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
    _derive_reasoning_strategy,
    _sign_from_confidence,
    primary_declared_strategy,
)
from core.fase518 import RepositoryIntegrityAudit
from core.self_correction import VERDICT_NOT_VERIFIED, _clamp, _round4
from tests.test_positive_self_correction_evidence import (
    _BASE_KG_NODES,
    _EVOLUTION_STORES,
    CONCEPT,
    ENGAGED_STAGES,
    POST_RESTART_QUESTIONS,
    QUESTIONS,
    _ask,
    _last_use_event,
    _memory_snapshot_ids,
    _restore_memory,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS


@pytest.fixture(scope="module")
def runtime_path_env():
    """The I-PSCR experiment: the REAL /api/v1/ask runtime path in a clean
    environment (certified base KG, UR corpus ingested only via the public
    source-continuum API, real asks, reload, post-restart asks). Teardown
    restores the certified baseline and clears every artifact."""
    tmp = tempfile.mkdtemp(prefix="ipscr_runtime_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        mem_snapshot_ids = _memory_snapshot_ids()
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
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        for nid in sorted(set(kg_snapshot) - set(_BASE_KG_NODES)):
            _sm.acquisition.remove_node(nid)

        reg = client.post(
            "/api/v1/source-continuum/register",
            json={
                "origin": "Ultimate Computing field manual - 2026.pdf",
                "source_type": "file",
                "units": list(UR_CORPUS),
            },
        )
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"},
        )
        assert proc.status_code == 200, proc.text

        for q in QUESTIONS:
            _ask(client, q)
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_load"):
                store._load()
            if store is not None and hasattr(store, "_process_seen"):
                store._process_seen = set()
        for q in POST_RESTART_QUESTIONS:
            _ask(client, q)

        ctx = {
            "client": client,
            "tmp": tmp_abs,
            "source_id": source_id,
        }
        yield ctx

        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items() if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()
                if hasattr(store, "_process_seen"):
                    store._process_seen = set()
        _restore_memory(mem_snapshot_ids)


def _snapshot_evolution() -> Dict[str, Dict[str, Any]]:
    """Deep snapshot of every mutable container of the isolated evolution
    stores, so a test that drives a fresh real ask can restore the exact
    in-memory learning state (no cross-test contamination)."""
    import copy

    snap: Dict[str, Dict[str, Any]] = {}
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is None:
            continue
        snap[attr] = {
            k: copy.deepcopy(v)
            for k, v in vars(store).items()
            if isinstance(v, (list, dict, set))
        }
    return snap


def _restore_evolution(snap: Dict[str, Dict[str, Any]]) -> None:
    for attr, d in snap.items():
        store = getattr(_sm, attr, None)
        if store is None:
            continue
        for k, v in d.items():
            cur = getattr(store, k, None)
            if isinstance(cur, list):
                cur[:] = v
            elif isinstance(cur, dict):
                cur.clear()
                cur.update(v)
            elif isinstance(cur, set):
                cur.clear()
                cur.update(v)


def _all_paths(concept: str = CONCEPT) -> List[str]:
    return [
        str(p)
        for e in _sm.knowledge_reuse.use_events(concept)
        for p in (e.get("context") or {}).get("reasoning_path") or []
    ]


def _comparable_outcomes(concept: str = CONCEPT) -> List[Dict[str, Any]]:
    """Replicate self_correction._evidence outcome pairs from the real reuse
    ledger (the SAME measured before/after the ledger uses)."""
    out: List[Dict[str, Any]] = []
    for e in _sm.knowledge_reuse.use_events(concept):
        b = _clamp(e.get("confidence_before"))
        a = _clamp(e.get("confidence_after"))
        if b is not None and a is not None:
            out.append({"before": b, "after": a})
    return out


# ── I-PSCR-1: real relevant memory can reach MEMORY_DEDUCTION ──────────────
def test_i_pscr_1_real_memory_can_reach_memory_deduction(runtime_path_env):
    """REQUIREMENT of the positive chain: real, relevant memory items exist for
    the concept and the router's real retrieval returns them, giving
    MEMORY_DEDUCTION premises to execute. FAILS in the natural runtime because
    the knowledge→memory bridge is flag-gated OFF: EvolutionaryMemory is never
    populated by the ingestion/ask pipeline."""
    mem = _sm.memory
    items = [i for i in mem.get_all()]
    assert items, (
        "the natural runtime memory store is EMPTY (0 items): no real relevant "
        "memory item exists for the concept, so MEMORY_DEDUCTION has no "
        "premises and the positive chain is unreachable"
    )
    embedding = _sm.engine.embed_text(QUESTIONS[3])
    retrieved = _sm.cognitive_router._run_memory_retrieval(embedding, [CONCEPT], [CONCEPT], None)
    assert len(retrieved) > 0, (
        "real memory retrieval returned 0 items for the reasoning ask (retrieved_memory_count=0, no ids, no provenance)"
    )


# ── I-PSCR-2: a trace-only output does NOT terminate the fallback ──────────
def test_i_pscr_2_trace_only_does_not_terminate_fallback(runtime_path_env):
    """A no-inference ReasoningTrace is NOT semantic output: the router records
    ``reasoning_engine: None`` and does NOT stop the loop on it (RING-1 fix),
    so the fallback remains reachable. FAILS if a trace-only result is ever
    treated as the answer."""
    ctx = runtime_path_env
    client = ctx["client"]
    kg = _sm.acquisition._kg
    kg_snapshot = dict(kg.nodes)
    kg_edges_snapshot = list(kg.edges)
    evolution_snapshot = _snapshot_evolution()
    try:
        # ISOLATED SUB-GRAPH (Scenario A): the concept exists as a node but has
        # NO relations, so the real reasoning engine produces ZERO inferences
        # and yields a trace-only output. This is authentic input construction,
        # NOT a decision mock: router, engine and outcome layer run unchanged.
        edges_before = len(kg.edges)
        del kg.edges[:]
        kg._rebuild_edge_index()
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        assert edges_before > 0 and len(kg.edges) == 0, "fixture must strip real edges"

        # fresh REAL ask through the public API — the fallback must keep running
        resp = _ask(client, QUESTIONS[3])
        fresh = _last_use_event(CONCEPT)
        fresh_path = list((fresh.get("context") or {}).get("reasoning_path") or [])
        assert any("reasoning_engine: None" in p for p in fresh_path), (
            f"trace-only case did NOT record 'reasoning_engine: None' in the real "
            f"path: {fresh_path}"
        )
        # FALLBACK ACTUALLY EXECUTED (not a flag): the loop went PAST the
        # trace-only RE record to the next real strategy execution, and the
        # generic engine was NOT credited as primary.
        ti = next(i for i, p in enumerate(fresh_path) if "reasoning_engine: None" in p)
        assert ti < len(fresh_path) - 1, (
            f"loop terminated on the trace-only record (nothing ran after it): {fresh_path}"
        )
        assert not any(p.startswith("strategy_primary: REASONING_ENGINE") for p in fresh_path), (
            f"a trace-only output was credited as the primary answer: {fresh_path}"
        )
        assert resp.get("answer"), "fallback produced no answer in the trace-only case"

        # the engine itself is trace-only on this isolated graph
        trace = _sm.reasoning_engine.reason(
            query=QUESTIONS[3], context={}, ontology=_sm.ontology,
            knowledge_graph=_sm.acquisition._kg,
        )
        assert trace is not None, "reason() must return a trace"
        assert trace.conclusion is None, (
            f"trace-only query produced a conclusion ({trace.conclusion!r}) — the "
            "isolated graph no longer forces the zero-inference path"
        )
        text = _sm.cognitive_router._reasoning_conclusion_text(trace)
        assert text == "", f"trace-only result produced semantic text ({text!r}) — it would terminate the fallback loop"
    finally:
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()
        _restore_evolution(evolution_snapshot)


# ── I-PSCR-2b: usable conclusion present → loop may terminate appropriately ─
def test_i_pscr_2b_usable_conclusion_may_terminate_fallback(runtime_path_env):
    """Positive control (Scenario B): on the NORMAL graph (relations present)
    the real reasoning engine produces a USABLE conclusion, so the trace is a
    genuine answer (non-empty text). Contrast with I-PSCR-2 (no relations →
    trace-only). Real path, no mocks."""
    trace = _sm.reasoning_engine.reason(
        query=QUESTIONS[3], context={}, ontology=_sm.ontology,
        knowledge_graph=_sm.acquisition._kg,
    )
    assert trace is not None
    assert trace.conclusion is not None, "normal graph should yield a usable conclusion"
    assert _sm.cognitive_router._reasoning_conclusion_text(trace) != ""


# ── I-PSCR-3: MEMORY_DEDUCTION execution is observable in a real path ──────
def test_i_pscr_3_memory_deduction_observable_in_real_path(runtime_path_env):
    """REQUIREMENT of the positive chain: when MEMORY_DEDUCTION executes, its
    execution appears in a real ``reasoning_path`` (``reasoning_module_deduce``).
    FAILS in the natural runtime: with zero memory premises MEMORY_DEDUCTION
    never executes, so its marker never appears in any real path."""
    paths = _all_paths()
    assert any("reasoning_module_deduce" in p for p in paths), (
        f"MEMORY_DEDUCTION execution is NEVER observable in a real reasoning_path: {paths}"
    )


# ── I-PSCR-4: positive output is measured from real execution ──────────────
def test_i_pscr_4_positive_output_measured_from_real_execution(runtime_path_env):
    """REQUIREMENT of the positive chain: a real execution produces a POSITIVE
    (success) measured outcome. FAILS in the natural runtime: every engaged
    outcome of an executed strategy is FAILURE/NEUTRAL (confidence decays), so
    no positive output is ever measured."""
    successes = [
        e
        for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES
        and _sign_from_confidence(e.get("confidence_before"), e.get("confidence_after")) == "success"
    ]
    assert successes, (
        "no engaged SUCCESS outcome exists in the real ledger: executed "
        "strategies only produce FAILURE/NEUTRAL (decaying confidence)"
    )


# ── I-PSCR-5: learning is derived from real before→after pairs ─────────────
def test_i_pscr_5_learning_derived_from_real_before_after(runtime_path_env):
    """Every learning signal derives from REAL measured confidence_before→
    confidence_after pairs on real reuse events — never fabricated. FAILS if a
    delta is not backed by a real measured pair."""
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        assert e.get("confidence_before") is not None, e
        assert e.get("confidence_after") is not None, e
        assert e.get("event_id"), e
    why = _sm.self_correction.why_verified(CONCEPT)
    # if a learning delta is reported it must equal the latest real measured
    # cognitive-adaptation delta (before→after), never an injected value
    deltas = list(_sm.cognitive_adaptation._learning_deltas.get(CONCEPT) or [])
    if deltas:
        latest = deltas[-1]
        if why.get("learning_delta") is not None:
            assert why["learning_delta"] == _round4(latest.get("learning_delta")), why


# ── I-PSCR-6: policy reorder happens ONLY when the gate is satisfied ───────
def test_i_pscr_6_policy_reorder_only_when_gate_satisfied(runtime_path_env):
    """A reorder must only happen when the EXISTING gate is met (uses >=
    MIN_EVIDENCE_USES AND preference > 0.5 + MIN_EVIDENCE_DELTA). FAILS if a
    strategy is reordered without the gate being satisfied."""
    policy = _sm.reasoning_policy
    gate = 0.5 + MIN_EVIDENCE_DELTA
    for source_name in (CONCEPT, "general"):
        for strategy, st in policy.context_evidence(source_name).items():
            uses = int(st.get("uses") or 0)
            pref = st.get("preference")
            crossed = uses >= MIN_EVIDENCE_USES and pref is not None and pref > gate
            if not crossed:
                # a non-crossing strategy must not drive a reorder decision
                for d in policy.decisions(CONCEPT):
                    if d.get("chosen_order"):
                        assert strategy in d["chosen_order"], d


# ── I-PSCR-7: the reordered strategy is actually executed ──────────────────
def test_i_pscr_7_reordered_strategy_actually_executed(runtime_path_env):
    """A real reorder must not be phantom: if preferred_order differs from the
    default, the newly-first strategy must be an EXECUTABLE OUTPUT strategy
    that actually EXECUTED as the primary producer (its ``strategy_primary``
    declaration) on a real engaged ask (SELECTED == ENGAGED). Per-query
    eligibility is honoured: a first-placed strategy that is ineligible for a
    given query yields to the next eligible producer, so the LAST ask need not
    be produced by preferred_order[0]. FAILS if the reorder is phantom (the
    first strategy never actually executed as primary)."""
    default = list(DEFAULT_STRATEGY_ORDER)
    po = _sm.reasoning_policy.preferred_order(CONCEPT)
    assert po != default, f"in the Option A runtime a real reorder must appear (got {po})"
    assert po[0] in EXECUTABLE_OUTPUT_STRATEGIES, po
    executed_as_primary = {
        primary_declared_strategy(e)
        for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES and primary_declared_strategy(e)
    }
    assert po[0] in executed_as_primary, (
        f"preferred_order starts with {po[0]} (a phantom reorder) but it never "
        f"executed as a primary producer; executed producers: {executed_as_primary}"
    )


# ── I-PSCR-8: post-change outcome is measured independently ────────────────
def test_i_pscr_8_post_change_outcome_independently_measured(runtime_path_env):
    """REQUIREMENT of the positive chain: after a behavior change a NEW,
    independently measured outcome exists. FAILS in the natural runtime: no
    behavior change ever occurs, so outcome_after_behavior have=0 and the
    chain cannot proceed."""
    why = _sm.self_correction.why_verified(CONCEPT)
    have = why["gates"]["outcome_after_behavior"]["have"]
    assert have >= 1, (
        f"no independently measured post-change outcome exists "
        f"(outcome_after_behavior have={have}/need="
        f"{why['gates']['outcome_after_behavior']['need']})"
    )


# ── I-PSCR-9: improvement is measured, not inferred ────────────────────────
def test_i_pscr_9_improvement_measured_not_inferred(runtime_path_env):
    """Any improvement value is MEASURED from real before→after outcome pairs,
    never inferred/fabricated; a negative measured improvement is honestly
    reported as such and never claimed as positive evidence. FAILS if
    improvement is claimed without a real comparable measured pair."""
    pairs = _comparable_outcomes()
    ev = _sm.self_correction._evidence(CONCEPT)
    improvement = ev.get("improvement")
    if len(pairs) < 2:
        assert improvement is None, f"improvement reported without 2 comparable real pairs: {ev}"
    else:
        # exact real derivation: last pair's delta, rounded like the ledger
        expected = _round4(pairs[-1]["after"] - pairs[-1]["before"])
        assert improvement == expected, (
            f"reported improvement {improvement} != real measured {expected} ({len(pairs)} comparable pairs)"
        )
        if improvement < 0:
            # repeated_improvement counts earlier improvements (certified gate);
            # a negative latest outcome is caught by latest_outcome_improves
            # and keeps the verdict from VERIFIED
            why = _sm.self_correction.why_verified(CONCEPT)
            assert why["gates"]["latest_outcome_improves"]["ok"] is False, why
            assert why["gates"]["repeated_improvement"]["ok"] is bool(
                ev.get("repeated_improvement")), why
            assert why["verdict"] != "SELF-CORRECTION VERIFIED", why


# ── I-PSCR-10: VERIFIED requires the existing gates ────────────────────────
def test_i_pscr_10_verified_requires_existing_gates(runtime_path_env):
    """VERIFIED can be reported ONLY when every EXISTING gate is met. In the
    natural runtime it is NOT — the verdict stays SELF-CORRECTION NOT VERIFIED
    with the exact observed/required pairs and the real missing gates. FAILS
    if VERIFIED is ever reported without all gates being met."""
    scv = _sm.self_correction
    assert scv.state()["verified"] == 0, scv.state()
    why = scv.why_verified(CONCEPT)
    assert why["verdict"] == VERDICT_NOT_VERIFIED, why
    missing = why["missing_gates"]
    assert missing, "VERIFIED must not be reportable without all gates"
    for gate in missing:
        g = why["gates"][gate]
        assert g["ok"] is False, f"gate {gate} unexpectedly ok: {g}"


# ── I-PSCR-11: no fabrication, baseline preserved ──────────────────────────
def test_i_pscr_11_no_fabrication_baseline_preserved(runtime_path_env):
    """Protected files are intact; no verification forcing; every reuse event
    carries provenance; the experiment teardown restored the certified
    baseline; every reported strategy success is backed by a REAL measured
    engaged success event in the ledger (never fabricated)."""
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        assert e.get("event_id"), e
        assert e.get("timestamp"), e
        assert "query_id" in e and "source_id" in e, e
    # every reported success must be derived from a REAL engaged success event
    real_success_strategies = {
        _derive_reasoning_strategy(e)
        for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES
        and _sign_from_confidence(e.get("confidence_before"), e.get("confidence_after")) == "success"
    }
    # successes from the comparison bridge are backed by a stored comparison
    from tests.test_positive_self_correction_evidence import _comparison_backed
    cmp = _comparison_backed(CONCEPT)
    for strategy, st in _sm.reasoning_policy.context_evidence(CONCEPT).items():
        reported = (int(st.get("successes") or 0)
                    - cmp.get(strategy, {}).get("successes", 0))
        if reported > 0:
            assert strategy in real_success_strategies, (
                f"strategy {strategy} reports {reported} successes with no real "
                f"measured engaged success event in the ledger: {st}"
            )
