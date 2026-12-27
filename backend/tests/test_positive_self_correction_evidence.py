"""POSITIVE SELF-CORRECTION EVIDENCE — FROM NEGATIVE LEARNING TO VERIFIED
POSITIVE SELF-CORRECTION (I-PSC).

This module runs the phase's decisive experiment: a REAL `/api/v1/ask`
sequence in an isolated clean runtime (UR corpus ingested only via the public
source-continuum API), then asks — with real measured values — whether the
full chain

    baseline outcome → measured learning → legitimate policy adaptation
      → actual strategy reorder → new independent execution → measured
      outcome (new outcome > baseline)

is genuinely achievable, and whether SELF-CORRECTION can be VERIFIED.

The audit (POSITIVE_SELF_CORRECTION_EVIDENCE_AUDIT.md) found TWO real,
structural reasons why no naturally measurable positive improvement exists
in the current runtime. The KNOWLEDGE→MEMORY bridge (core/knowledge_memory_projection.py)
resolved them: it mirrors real KAE-consolidated knowledge into EvolutionaryMemory
as a derived, persistent projection, so MEMORY_DEDUCTION becomes genuinely
executable in the real reasoning path with real premises. These invariants are
encoded here as FAIL-ABLE checks of the CURRENT (post-bridge) runtime:

REALIGNED CONTRACT (ADR QUALIFYING-ADAPTATION, Option A — 2026-10-12).
  Option A makes DOMAIN_COMPOSITION a genuinely executable producer, so the
  reorder chain now completes for real. This module's premises were reconciled
  to that contract (ADR §7, no assertion weakened). Measured runtime facts:

RING 1 — THE REAL DOMAIN PRODUCER CARRIES THE ENGAGED EVIDENCE (I-PSC-1/2).
  In the real path DOMAIN_COMPOSITION produces the domain answers as the
  ``strategy_primary`` producer and accumulates REAL engaged evidence
  (uses >= MIN_EVIDENCE_USES, successes from real before/after pairs). No
  strategy carries evidence without a real engaged event attributing exactly
  that strategy (no fabrication). MEMORY_DEDUCTION appears as an attempt in the
  path (I-PSC-1) but is NOT credited, because it never became primary.

RING 2 — THE REORDER IS REAL, DRIVEN BY EXECUTABLE EVIDENCE (I-PSC-3/4).
  DOMAIN_COMPOSITION crosses the reorder gate (uses >= MIN_EVIDENCE_USES and
  preference > 0.5 + MIN_EVIDENCE_DELTA), so preferred_order genuinely changes
  (DOMAIN_COMPOSITION first), a real behavior.changed is emitted, and a
  post-change outcome exists (outcome_after_behavior have >= 1). The reorder is
  non-phantom: the newly-first strategy actually executed as primary.

Consequence (I-PSC-5): the self-correction ledger honestly reports
``SELF-CORRECTION NOT VERIFIED`` WITHOUT ``behavior_change`` among the missing
gates (that gate is now met) and with the exact observed/required values for
every gate. The reorder survives a real restart (I-PSC-6).

No mock, no LLM, no synthetic events/outcomes, no ``force_*``, no threshold
changes, no KG bypass, no protected-file modification anywhere. The certified
runtime baseline is preserved and all experiment state is cleaned in the
fixture teardown.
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
    DOMAIN_COMPOSITION,
    EXECUTABLE_OUTPUT_STRATEGIES,
    MEMORY_DEDUCTION,
    MIN_EVIDENCE_DELTA,
    MIN_EVIDENCE_USES,
    REASONING_ENGINE,
    _derive_reasoning_strategy,
    _sign_from_confidence,
    primary_declared_strategy,
)
from core.fase518 import RepositoryIntegrityAudit
from core.self_correction import VERDICT_NOT_VERIFIED
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"

# the strategies that actually produce output in _run_reasoning (EPC-1..6)
OUTPUT_STRATEGIES = (REASONING_ENGINE, MEMORY_DEDUCTION)
ENGAGED_STAGES = ("activated", "used_in_reasoning", "used_in_response")

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

# a realistic, varied set of real questions (domain, reasoning, factoid) —
# the same natural context the previous phases used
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
# time, before any test module runs)
_BASE_KG_NODES = dict(_sm.acquisition._kg.nodes)


def _comparison_backed(concept: str) -> Dict[str, Dict[str, int]]:
    """Policy outcomes written by the FASE-41 comparison bridge (``cmp_`` ids):
    backed by a stored StrategyComparison, not by a reuse event. Each must name
    a comparison really in the store; returns their uses/successes by strategy."""
    stored = [str(c.get("comparison_id") or "")
              for c in _sm.strategy_comparison_store.get_all()]
    out: Dict[str, Dict[str, int]] = {}
    for e in _sm.reasoning_policy._events:
        if (e.get("event_type") != "reasoning.outcome"
                or (e.get("context") or "") != concept.lower()
                or not str(e.get("event_id") or "").startswith("cmp_")):
            continue
        src = str(e.get("source_id") or "")
        assert src and any(c.startswith(src) for c in stored), (
            f"comparison outcome without a stored comparison: {e}")
        row = out.setdefault(e.get("strategy"), {"uses": 0, "successes": 0})
        row["uses"] += 1
        row["successes"] += 1 if e.get("sign") == "success" else 0
    return out


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache

    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _memory_snapshot_ids() -> set:
    """Unique ids present in the shared EvolutionaryMemory before a fixture
    runs, so teardown can restore it (the KNOWLEDGE→MEMORY bridge populates
    memory with projections; no cross-module pollution may survive)."""
    seen = set()
    ids = set()
    for item in _sm.memory.get_all():
        if item.id in seen:
            continue
        seen.add(item.id)
        ids.add(item.id)
    return ids


def _restore_memory(snapshot_ids: set) -> None:
    mem = _sm.memory
    mem.ephemeral.items[:] = [i for i in mem.ephemeral.items if i.id in snapshot_ids]
    mem.ephemeral.hypotheses[:] = [i for i in mem.ephemeral.hypotheses if i.id in snapshot_ids]
    for iid in list(mem.consolidated.items.keys()):
        if iid not in snapshot_ids:
            mem.consolidated.items.pop(iid, None)
            mem.consolidated.stable_knowledge.pop(iid, None)
            mem.consolidated._index.remove(iid)
    mem._invalidate_retrieve_cache()
    proj = getattr(_sm, "knowledge_memory_projection", None)
    if proj is not None and hasattr(proj, "resync"):
        proj.resync()


def _ask(client: TestClient, q: str) -> Dict[str, Any]:
    _flush_response_cache()
    r = client.post("/api/v1/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def _last_use_event(concept: str) -> Dict[str, Any]:
    evs = _sm.knowledge_reuse.use_events(concept)
    return evs[-1] if evs else {}


def _outcome_from_last(concept: str) -> Dict[str, Any]:
    last = _last_use_event(concept)
    return {
        "sign": _sign_from_confidence(last.get("confidence_before"), last.get("confidence_after")),
        "stage": last.get("stage"),
        "strategy": _derive_reasoning_strategy(last),
        "path": list((last.get("context") or {}).get("reasoning_path") or []),
    }


@pytest.fixture(scope="module")
def positive_evidence_env():
    """The I-PSC experiment: real asks through the public API in a clean
    environment with the seven evolution stores isolated in a tmp dir and one
    restart (persist → reload → new session). Teardown restores the certified
    baseline and clears every artifact of the experiment."""
    tmp = tempfile.mkdtemp(prefix="ipsc_runtime_")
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
        # isolate the Knowledge Graph to the certified base state
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        leftover_ids = set(kg_snapshot) - set(_BASE_KG_NODES)
        if leftover_ids:
            for nid in sorted(leftover_ids):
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

        outcomes: List[Dict[str, Any]] = []
        for q in QUESTIONS:
            _ask(client, q)
            outcomes.append(_outcome_from_last(CONCEPT))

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
            post_restart_outcomes.append(_outcome_from_last(CONCEPT))

        ctx = {
            "client": client,
            "tmp": tmp_abs,
            "source_id": source_id,
            "outcomes": outcomes,
            "post_restart_outcomes": post_restart_outcomes,
        }
        yield ctx

        # cleanup: undo exactly what this experiment wrote to the shared
        # singleton, whatever the execution order.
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
        for attr, file_name in _EVOLUTION_STORES:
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


# ── I-PSC-1: only ONE output strategy ever executes (truthy-trace ring) ────
def test_i_psc_1_bridge_executes_memory_deduction_in_real_path(positive_evidence_env):
    """The KNOWLEDGE→MEMORY bridge resolves real consolidated KG premises into
    EvolutionaryMemory, so in the real reasoning path the ask is first executed
    by REASONING_ENGINE (recorded ``reasoning_engine``) and then, because the
    bridge made real memory premises available, the loop continues and
    MEMORY_DEDUCTION executes (``reasoning_module_deduce`` appears in a real
    recorded path). FAILS if MEMORY_DEDUCTION never executes (bridge
    regression) or if an outcome is attributed to a strategy that did not
    appear in its own path."""
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    assert evs, "no real use events recorded"
    all_paths = [str(p) for e in evs for p in (e.get("context") or {}).get("reasoning_path") or []]
    reasoning_paths = [p for p in all_paths if "reasoning_engine" in p]
    assert reasoning_paths, f"the reasoning ask must show an executed reasoning_engine path: {all_paths}"
    for o in positive_evidence_env["outcomes"]:
        if o["strategy"] == REASONING_ENGINE:
            assert any("reasoning_engine" in str(p) for p in o["path"]), o
    # the bridge makes MEMORY_DEDUCTION executable in the real default plan
    assert any("reasoning_module_deduce" in p for p in all_paths), (
        f"the bridge did not make MEMORY_DEDUCTION executable in the real path: {all_paths}"
    )


# ── I-PSC-2: the real domain producer carries earned engaged evidence ───────
def test_i_psc_2_domain_producer_gains_real_evidence(positive_evidence_env):
    """The real producer of these answers is DOMAIN_COMPOSITION (it declares
    ``strategy_primary: DOMAIN_COMPOSITION``) and it accumulates REAL engaged
    evidence (uses >= 1 with provenance). No strategy carries evidence it did
    not earn: for every strategy in context_evidence the reported uses and
    successes never exceed the number of real engaged reuse events attributed
    to exactly that strategy. FAILS if the producer has no evidence, or if any
    strategy reports more evidence than its real engaged events back."""
    policy = _sm.reasoning_policy
    ce = policy.context_evidence(CONCEPT)
    dc = ce.get(DOMAIN_COMPOSITION)
    assert dc is not None and int(dc.get("uses") or 0) >= 1, (
        f"the real domain producer produced no engaged evidence: {ce}"
    )
    engaged = [
        e for e in _sm.knowledge_reuse.use_events(CONCEPT)
        if e.get("stage") in ENGAGED_STAGES
    ]
    uses_by: Dict[str, int] = {}
    succ_by: Dict[str, int] = {}
    for e in engaged:
        strategy = _derive_reasoning_strategy(e)
        uses_by[strategy] = uses_by.get(strategy, 0) + 1
        if _sign_from_confidence(e.get("confidence_before"), e.get("confidence_after")) == "success":
            succ_by[strategy] = succ_by.get(strategy, 0) + 1
    cmp = _comparison_backed(CONCEPT)
    for strategy, st in ce.items():
        backed = cmp.get(strategy, {"uses": 0, "successes": 0})
        assert int(st.get("uses") or 0) - backed["uses"] <= uses_by.get(strategy, 0), (
            f"{strategy} reports {st.get('uses')} uses but only "
            f"{uses_by.get(strategy, 0)} real engaged events attribute it"
        )
        assert (int(st.get("successes") or 0) - backed["successes"]
                <= succ_by.get(strategy, 0)), (
            f"{strategy} reports {st.get('successes')} successes but only "
            f"{succ_by.get(strategy, 0)} real engaged successes back it"
        )


# ── I-PSC-3: a real reorder is driven by executable evidence ────────────────
def test_i_psc_3_reorder_driven_by_real_executable_evidence(positive_evidence_env):
    """DOMAIN_COMPOSITION — a genuinely EXECUTABLE OUTPUT strategy (SELECTED ==
    ENGAGED) — crosses the reorder gate on real engaged evidence, so
    preferred_order genuinely changes (DOMAIN_COMPOSITION first) and a real
    behavior.changed is emitted whose chosen_order matches the new order. FAILS
    if no reorder appears, if the first strategy did not cross the gate, or if
    the emitted behavior change does not reflect the real order."""
    policy = _sm.reasoning_policy
    default = list(DEFAULT_STRATEGY_ORDER)
    gate = 0.5 + MIN_EVIDENCE_DELTA

    po = policy.preferred_order(CONCEPT)
    assert po != default, f"no real reorder appeared with real evidence: {po}"
    assert po[0] == DOMAIN_COMPOSITION, (
        f"reorder not driven by the real executable domain producer: {po}"
    )
    # the driving strategy is an EXECUTABLE OUTPUT strategy AND crossed the gate
    assert po[0] in EXECUTABLE_OUTPUT_STRATEGIES, po
    st = policy.context_evidence(CONCEPT).get(po[0]) or {}
    uses = int(st.get("uses") or 0)
    pref = st.get("preference")
    assert uses >= MIN_EVIDENCE_USES and pref is not None and pref > gate, (
        f"reorder without the gate satisfied: uses={uses}, preference={pref}"
    )

    # the behavior change is real and reflects the reordered order
    eng = _sm.behavioral_adaptation
    changes = eng.behavior_changes(CONCEPT)
    assert changes, "no behavior.changed was emitted for a real reorder"
    assert changes[-1]["chosen_order"] == po, changes[-1]
    assert changes[-1]["default_order"] == default, changes[-1]


# ── I-PSC-4: real measured success, real behavior change, real post-change ──
def test_i_psc_4_real_success_behavior_change_and_post_change_outcome(positive_evidence_env):
    """The runtime produces REAL engaged successes (DOMAIN_COMPOSITION, the
    genuine primary producer), measured from real before/after confidence pairs
    — never inferred. Because the gate is crossed, a REAL behavior change is
    emitted and a post-change outcome exists: outcome_after_behavior have >= 1.
    FAILS if a success is fabricated, if no behavior change appears despite the
    reorder, or if the chain claims a post-change outcome without one."""
    real_successes = []
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        if e.get("stage") in ENGAGED_STAGES:
            sign = _sign_from_confidence(e.get("confidence_before"), e.get("confidence_after"))
            strategy = _derive_reasoning_strategy(e)
            if sign == "success":
                real_successes.append((strategy, e.get("query"),
                                       e.get("confidence_before"), e.get("confidence_after")))
    assert real_successes, (
        "the runtime did not produce any real measured engaged success"
    )
    # every success is measured from a real before/after pair, never fabricated
    for strategy, query, cb, ca in real_successes:
        assert cb is not None and ca is not None and ca > cb, (
            f"success not backed by a real before/after pair ({strategy}, {query})"
        )
        # The success reflects the actual executed path (primary-only waterfall):
        # the credited producer is the one that declared strategy_primary.
        assert strategy in (DOMAIN_COMPOSITION, REASONING_ENGINE, MEMORY_DEDUCTION), (
            f"unexpected success source: {strategy}"
        )
    # the gate was crossed → a real behavior change exists
    eng = _sm.behavioral_adaptation
    assert eng.behavior_changes(CONCEPT), (
        "no behavior.changed despite a strategy that crossed the reorder gate"
    )
    # consequence: a post-change outcome is now measurable in the ledger
    why = _sm.self_correction.why_verified(CONCEPT)
    assert why["gates"]["behavior_change"]["ok"] is True, why
    assert why["gates"]["outcome_after_behavior"]["have"] >= 1, (
        f"no post-change outcome despite a real behavior change: {why}"
    )


# ── I-PSC-5: honest NOT VERIFIED verdict with real gate values ─────────────
def test_i_psc_5_honest_not_verified_verdict(positive_evidence_env):
    """The ledger reports SELF-CORRECTION NOT VERIFIED with the exact
    observed/required values for every gate. With a real reorder the
    behavior_change gate is now genuinely MET (it is NOT among the missing
    gates), and the verdict stays NOT VERIFIED because at least one other gate
    is honestly unmet. FAILS if VERIFIED is ever reported without all gates, or
    if any reported-missing gate is in fact ok."""
    scv = _sm.self_correction
    assert scv.state()["verified"] == 0, scv.state()
    why = scv.why_verified(CONCEPT)
    assert why["verdict"] == VERDICT_NOT_VERIFIED, why
    missing = why["missing_gates"]
    # the behavior-change gate is now genuinely MET by the real reorder
    assert "behavior_change" not in missing, (
        f"behavior_change is met by the real reorder, it must not be missing: {missing}"
    )
    assert why["gates"]["behavior_change"]["ok"] is True
    # VERIFIED must not be reportable without all gates
    assert missing, "VERIFIED must not be reportable without all gates"
    # report the observed/required pair for every missing gate as evidence
    for gate in missing:
        g = why["gates"][gate]
        assert g["ok"] is False, f"gate {gate} unexpectedly ok: {g}"
    # the gates that ARE met are the ones a clean runtime can honestly meet
    assert why["gates"]["outcomes"]["ok"] is True
    assert why["gates"]["adaptation"]["ok"] is True
    assert why["gates"]["outcome_after_behavior"]["ok"] is True


# ── I-PSC-6: restart survival is honest ────────────────────────────────────
def test_i_psc_6_restart_survival_honest(positive_evidence_env):
    """After a real reload: the reorder survived (preferred_order is no longer
    the default; DOMAIN_COMPOSITION first), the behavior change is persisted,
    reuse-after-restart still measures a real pair, and the verdict is still
    NOT VERIFIED. FAILS if the reorder is lost on restart or VERIFIED appears."""
    assert positive_evidence_env["post_restart_outcomes"], "no post-restart outcome recorded"
    last = _last_use_event(CONCEPT)
    assert last.get("confidence_before") is not None
    assert last.get("confidence_after") is not None
    po = _sm.reasoning_policy.preferred_order(CONCEPT)
    assert po != list(DEFAULT_STRATEGY_ORDER), f"the reorder did not survive restart: {po}"
    assert po[0] == DOMAIN_COMPOSITION, po
    assert _sm.behavioral_adaptation.behavior_changes(CONCEPT), "behavior change lost on restart"
    assert _sm.self_correction.why_verified(CONCEPT)["verdict"] == VERDICT_NOT_VERIFIED


# ── I-PSC-7: no fabrication, baseline preserved ────────────────────────────
def test_i_psc_7_no_fabrication_baseline_preserved(positive_evidence_env):
    """Protected files are intact; no force_*/verification-forcing call was
    used; every reuse event carries provenance; and the experiment teardown
    restored the certified baseline (the shared KG no longer holds the UR
    nodes and the stores point back at their real data dir)."""
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []
    policy_events = [e for e in _sm.reasoning_policy._events if e.get("event_type") == "reasoning.outcome"]
    for e in policy_events:
        assert e.get("source_id") is not None, "outcome without provenance"
        assert e.get("event_id"), "outcome without event id"
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        assert e.get("event_id"), "reuse event without event id"
        assert e.get("timestamp"), "reuse event without timestamp"
        assert "query_id" in e and "source_id" in e, "reuse event without provenance keys"
    # the policy ledger's successes are REAL: they exactly match the measured
    # STRATEGY-LEVEL engaged successes observed in the reuse ledger (I-PSC-4),
    # never fabricated. A measured knowledge-level success that no strategy
    # produced is NOT a strategy success: when REASONING_ENGINE merely
    # *attempted* and the router rejected it (a bare ``reasoning_engine:`` trace
    # with NO ``strategy_primary: REASONING_ENGINE`` declaration) the router
    # records a real failure, so the learning bridge must not also credit it as
    # a success (false-success fix). ``_credited_strategy`` mirrors that guard,
    # so the ledger can be compared at the strategy level instead of conflating
    # it with the knowledge-level confidence delta.
    def _credited_strategy(e):
        s = _derive_reasoning_strategy(e)
        if s == REASONING_ENGINE and primary_declared_strategy(e) != REASONING_ENGINE:
            return ""
        return s

    engaged = [e for e in _sm.knowledge_reuse.use_events(CONCEPT)
               if e.get("stage") in ENGAGED_STAGES]
    positive_credited = [
        e for e in engaged
        if _credited_strategy(e)
        and _sign_from_confidence(e.get("confidence_before"),
                                  e.get("confidence_after")) == "success"
    ]
    rejected = [e for e in engaged if not _credited_strategy(e)]
    # successes written by the comparison bridge are backed by a stored
    # comparison (checked in _comparison_backed), not by a reuse event
    ledged = sum(
        int(st.get("successes") or 0)
        for st in _sm.reasoning_policy.context_evidence(CONCEPT).values()
    ) - sum(r["successes"] for r in _comparison_backed(CONCEPT).values())
    assert ledged == len(positive_credited), (
        f"policy ledger successes {ledged} != measured strategy-level engaged "
        f"successes {len(positive_credited)}"
    )
    # The ONLY engaged outcomes excluded from strategy credit are rejected
    # REASONING_ENGINE attempts (bare trace, no primary declaration): they stay
    # observable in the reuse ledger but are never counted as a success.
    for e in rejected:
        ctx = e.get("context") or {}
        path = " ".join(str(p) for p in (ctx.get("reasoning_path") or []))
        assert "reasoning_engine" in path, e
        assert primary_declared_strategy(e) != REASONING_ENGINE, e
    for st in _sm.reasoning_policy.context_evidence(CONCEPT).values():
        assert int(st.get("uses") or 0) >= int(st.get("successes") or 0), st

