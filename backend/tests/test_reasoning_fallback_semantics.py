"""REASONING FALLBACK SEMANTICS — RING-1 regression invariants (R1..R5).

Audit conclusion (RING-1 genuine bug, contract-confirmed):

    ReasoningEngine.reason() ALWAYS returns a truthy ReasoningTrace, even
    when no inference was found (inference_available=False, conclusion=None,
    status="no_inference_found"). The rest of the codebase ALREADY treats
    such a trace as a NON-answer: _reasoning_conclusion_text() returns ""
    (cognitive_router.py) and process() classifies it as "no_output". But
    _run_reasoning()'s loop breaks on `if reasoning_output is not None` — a
    truthy empty trace stops the loop before MEMORY_DEDUCTION, the intended
    fallback, can ever run. In the real clean runtime that produced the
    observed "reasoning_engine: None" path with no fallback and no positive
    evidence.

The corrected semantics (this module's contract):

    A strategy's result is a SUCCESSFUL SEMANTIC OUTPUT only when it carries
    a real conclusion (_reasoning_conclusion_text() non-empty, i.e. a
    non-empty string longer than 10 chars — the exact gate process() and
    _build_*_answer already use). A trace-only / no-answer result must NOT
    terminate the reasoning loop; the next executable strategy
    (MEMORY_DEDUCTION) must run, and the trace-only result must NOT
    masquerade as reasoning_output downstream.

Invariants (each FAILS if the semantics regress):

    R1  TRACE-ONLY DOES NOT TERMINATE REASONING — with real memory premises
        available (MEMORY_DEDUCTION executable), a trace-only REASONING_ENGINE
        result is followed by the fallback: the path must record BOTH the
        reasoning_engine attempt AND the reasoning_module_deduce execution.
        [FAILS on the pre-fix behavior: the loop stops on the truthy trace.]

    R2  GENUINE SEMANTIC OUTPUT IS THE PRIMARY — a real inference (a causal
        edge seeded into the real Knowledge Graph) is the credited result:
        reasoning_output is the ReasoningTrace and it is declared as the
        primary strategy. Under primary-only attribution the fallback MAY run
        as an observable attempt (so its execution stays in the real path);
        what must hold is that it is NEVER credited over the genuine result.
        [Superseded the earlier "the fallback must NOT run" wording when
        primary-only attribution replaced the terminate-the-loop semantics.]

    R3  PREFERRED_ORDER STILL CONTROLS EXECUTABLE ORDER — a legitimate
        MEMORY_DEDUCTION-first preference still executes MEMORY_DEDUCTION
        first and REASONING_ENGINE does not run.

    R4  TRACE-ONLY IS NOT STRATEGY OUTPUT — with NO fallback executable (no
        memory premises), a trace-only result must NOT be returned as
        reasoning_output: `out is None`.
        [FAILS on the pre-fix behavior: the truthy trace is returned.]

    R5  EXISTING BEHAVIOR REMAINS COMPATIBLE — the default plan still
        executes REASONING_ENGINE first and records the attempt; the
        _reasoning_conclusion_text semantic gate is intact; protected files
        are untouched (no fabrication).
"""

from __future__ import annotations

import os
import tempfile
from typing import Dict

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
    ReasoningPolicyStore,
)
from core.fase518 import RepositoryIntegrityAudit
from tests.test_execution_policy_coupling import (
    _execute,
    _make_mem_items,
    _seed_policy,
)

CONCEPT = "Ultimate Raspberry"
QUERY = "Perché Ultimate Raspberry usa Linux?"

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

_BASE_KG_NODES = dict(_sm.acquisition._kg.nodes)
_BASE_ONTOLOGY_NODE_IDS = set(_sm.ontology.nodes.keys())


@pytest.fixture(scope="module")
def reasoning_env():
    """Isolated real-runtime environment mirroring the EPC coupling fixture:
    evolution stores redirected to tmp, Knowledge Graph isolated to the
    certified baseline, every write undone in teardown."""
    tmp = tempfile.mkdtemp(prefix="rfs_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())

        # Shared-memory isolation: earlier modules in the same process (e.g.
        # the longitudinal corpora clusters lsa/lsl) leave real KnowledgeItems
        # in the shared EvolutionaryMemory singleton. That residue makes
        # REASONING_ENGINE produce a genuine semantic output for QUERY, which
        # breaks the trace-only invariants (R1/R4) below. Snapshot and clear it
        # for this module, restore it exactly in teardown.
        mem = _sm.memory
        pre_mem_items = list(mem.ephemeral.items)
        pre_mem_hypotheses = list(mem.ephemeral.hypotheses)
        pre_mem_consolidated = dict(mem.consolidated.items)
        pre_mem_stable = dict(mem.consolidated.stable_knowledge)
        for item_id in list(mem.consolidated.items.keys()):
            mem.consolidated._index.remove(item_id)
        mem.ephemeral.items[:] = []
        mem.ephemeral.hypotheses[:] = []
        mem.consolidated.items.clear()
        mem.consolidated.stable_knowledge.clear()
        mem._invalidate_retrieve_cache()

        # Shared-ontology isolation: earlier modules in this process also add
        # entities to the state OntologyEngine (`sm.ontology`, bound as the
        # router's REASONING_ENGINE `ontology`). Leftover entity:custom nodes
        # make `_inductive_reasoning` emit a real "Pattern: entity:custom
        # includes ..." inference that breaks the trace-only invariants (R1/R4).
        # Snapshot for teardown, remove residue down to the module baseline.
        ont = _sm.ontology
        ont_snapshot = dict(ont.nodes)
        ont_relations_snapshot = dict(ont.relations)
        for nid in set(ont.nodes.keys()) - _BASE_ONTOLOGY_NODE_IDS:
            ont.remove_node(nid)

        tmp_abs = os.path.abspath(tmp)
        orig_store_paths: Dict[str, tuple] = {}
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
        leftover_ids = set(kg_snapshot) - set(_BASE_KG_NODES)
        if leftover_ids:
            for nid in sorted(leftover_ids):
                _sm.acquisition.remove_node(nid)

        env = {
            "client": client,
            "tmp": tmp_abs,
            "pre_node_ids": pre_node_ids,
            "pre_candidate_ids": pre_candidate_ids,
            "kg_snapshot": kg_snapshot,
            "kg_edges_snapshot": kg_edges_snapshot,
            "pre_mem_items": pre_mem_items,
            "pre_mem_hypotheses": pre_mem_hypotheses,
            "pre_mem_consolidated": pre_mem_consolidated,
            "pre_mem_stable": pre_mem_stable,
            "ont_snapshot": ont_snapshot,
            "ont_relations_snapshot": ont_relations_snapshot,
            "orig_store_paths": orig_store_paths,
        }
        yield env

        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items() if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        mem = _sm.memory
        for item_id in list(mem.consolidated.items.keys()):
            mem.consolidated._index.remove(item_id)
        mem.ephemeral.items[:] = pre_mem_items
        mem.ephemeral.hypotheses[:] = pre_mem_hypotheses
        mem.consolidated.items.clear()
        mem.consolidated.items.update(pre_mem_consolidated)
        mem.consolidated.stable_knowledge.clear()
        mem.consolidated.stable_knowledge.update(pre_mem_stable)
        for item_id, item in mem.consolidated.items.items():
            mem.consolidated._index.add(item_id, item.embedding)
        mem._invalidate_retrieve_cache()
        ont = _sm.ontology
        ont.nodes.clear()
        ont.nodes.update(ont_snapshot)
        ont.relations.clear()
        ont.relations.update(ont_relations_snapshot)
        ont._label_index = {}
        ont._type_index = {}
        for nid, n in ont.nodes.items():
            ont._label_index[n.name.lower()] = nid
            for alias in getattr(n, "aliases", []) or []:
                ont._label_index[alias.lower()] = nid
            ont._type_index.setdefault(f"{n.node_type}:{n.kind}", []).append(nid)
        ont._rebuild_relation_index()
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


def _seed_kg_causal_inference() -> str:
    """Seed a REAL causal inference through the REAL Knowledge Acquisition
    Engine (ingest_node/ingest_edge — the same authorized write path the
    pipeline uses; direct KG mutation is denied by design). The real
    ReasoningEngine._causal_reasoning() deterministically turns the 'causes'
    edge into a genuine semantic inference (conclusion = '<A> causes <B>').
    Returns the source node id; the fixture teardown removes seeded nodes."""
    acq = _sm.acquisition
    src = acq.ingest_node(
        label=CONCEPT,
        node_type="concept",
        description="Single-board computer (test seed)",
        confidence=0.9,
        source="rfs_seed",
    )
    assert src is not None, "ingest_node must succeed for the causal seed"
    acq.ingest_node(
        label="Linux",
        node_type="concept",
        description="Operating system (test seed)",
        confidence=0.9,
        source="rfs_seed",
    )
    edge_id = acq.ingest_edge(
        subject=CONCEPT,
        predicate="causes",
        object="Linux",
        confidence=0.9,
        source="rfs_seed",
        kind="fact",
    )
    assert edge_id is not None, "ingest_edge must succeed for the causal seed"
    return src


def _seed_memory(mem_items) -> None:
    """Store REAL KnowledgeItems (real corpus embeddings) into the REAL
    EvolutionaryMemory via the real public write API. This is the honest
    runtime precondition for "real memory premises available": MEMORY_DEDUCTION
    re-retrieves from the SAME memory the router reads, so the premises must
    actually live there."""
    for i in mem_items:
        _sm.memory.store_experience_raw(i)


def _clear_memory(item_ids) -> None:
    mem = _sm.memory
    for item_id in item_ids:
        mem.ephemeral.items[:] = [i for i in mem.ephemeral.items if i.id != item_id]
        mem.ephemeral.hypotheses[:] = [i for i in mem.ephemeral.hypotheses if i.id != item_id]
        mem.consolidated.items.pop(item_id, None)
        mem.consolidated.stable_knowledge.pop(item_id, None)
        mem.consolidated._index.remove(item_id)
    mem._invalidate_retrieve_cache()


# ── R1: trace-only result does NOT terminate reasoning ─────────────────────
def test_r1_trace_only_does_not_terminate_reasoning(reasoning_env):
    """A REASONING_ENGINE trace WITHOUT a semantic conclusion is not a
    successful strategy output: with MEMORY_DEDUCTION executable the loop must
    continue and the fallback must run (path records reasoning_module_deduce).
    FAILS on the pre-fix behavior (loop stops on the truthy empty trace)."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    assert policy.preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
    _seed_memory(mem_items)
    try:
        plan, out, path = _execute(router, embedding, mem_items)
    finally:
        _clear_memory([i.id for i in mem_items])

    assert any("reasoning_engine" in str(p) for p in path), (
        f"REASONING_ENGINE must run (and be recorded) in the default plan: {path}"
    )
    assert any("reasoning_module_deduce" in str(p) for p in path), (
        "RING-1 BUG: a trace-only REASONING_ENGINE result stopped the loop; "
        "the MEMORY_DEDUCTION fallback never executed. "
        f"path={path}"
    )
    assert out is not None, f"fallback must produce the strategy output: {path}"
    assert plan["changed"] is False, f"default order must not be reported as changed: {plan}"


# ── R2: genuine semantic output is the primary credited strategy ───────────
def test_r2_genuine_semantic_output_still_terminates(reasoning_env):
    """A REAL inference (causal edge in the real KG) is a successful semantic
    output: REASONING_ENGINE is the PRIMARY credited strategy and the fallback
    (even if it runs as an observable attempt) must NOT override it. Under
    primary-only attribution the fallback may execute; what must hold is that
    its result is never credited over genuine reasoning."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    kg = _sm.acquisition._kg
    kg_snapshot = dict(kg.nodes)
    kg_edges_snapshot = list(kg.edges)
    _seed_kg_causal_inference()

    try:
        _reset_policy(policy)
        assert policy.preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
        plan, out, path = _execute(router, embedding, mem_items)

        assert out is not None, f"genuine reasoning must produce output: {path}"
        assert hasattr(out, "inference_available") and out.inference_available, (
            f"output must be the real ReasoningTrace with an inference: {path}"
        )
        assert any("reasoning_engine" in str(p) for p in path), f"REASONING_ENGINE must run first: {path}"
        # primary-only attribution: the genuine reasoning result is the credited
        # strategy; a fallback attempt never overrides it.
        assert any(str(p) == "strategy_primary: REASONING_ENGINE" for p in path), (
            f"a genuine semantic output must be the primary credited strategy. path={path}"
        )
    finally:
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()


# ── R3: preferred_order still controls executable order ────────────────────
def test_r3_preferred_order_still_controls_executable_order(reasoning_env):
    """A legitimate MEMORY_DEDUCTION-first preference still executes
    MEMORY_DEDUCTION first; REASONING_ENGINE does not run. The fallback
    fix must not decouple the policy ring."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    _seed_policy(policy, successes=[MEMORY_DEDUCTION], failures=[REASONING_ENGINE])
    order = policy.preferred_order(CONCEPT)
    assert order[0] == MEMORY_DEDUCTION, f"legitimate evidence must reorder: {order}"

    _seed_memory(mem_items)
    try:
        plan, out, path = _execute(router, embedding, mem_items)
    finally:
        _clear_memory([i.id for i in mem_items])
    assert plan["changed"] is True
    assert plan["chosen"][0] == MEMORY_DEDUCTION
    assert path and any("reasoning_module_deduce" in str(p) for p in path), (
        f"preferred MEMORY_DEDUCTION must execute first: {path}"
    )
    assert not any("reasoning_engine" in str(p) for p in path), (
        f"REASONING_ENGINE must not run when MEMORY_DEDUCTION produced output: {path}"
    )
    assert out is not None


# ── R4: trace-only must not masquerade as strategy output ──────────────────
def test_r4_trace_only_is_not_strategy_output(reasoning_env):
    """With NO fallback executable (no memory premises), a trace-only
    REASONING_ENGINE result must NOT be returned as reasoning_output: `out`
    must be None. FAILS on the pre-fix behavior (the truthy empty trace is
    returned as if reasoning had produced an output)."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)

    _reset_policy(policy)
    plan, out, path = _execute(router, embedding, [])

    assert path and any("reasoning_engine" in str(p) for p in path), (
        f"REASONING_ENGINE must still run and be recorded: {path}"
    )
    assert out is None, (
        "RING-1 BUG: a trace-only ReasoningTrace was returned as strategy "
        f"output even though it carries no semantic answer. out={type(out)} path={path}"
    )
    assert not any("reasoning_module_deduce" in str(p) for p in path), (
        f"no memory premises -> fallback cannot run: {path}"
    )


# ── R5: existing behavior remains compatible ───────────────────────────────
def test_r5_existing_behavior_remains_compatible(reasoning_env):
    """Compatibility guard: the default plan still executes REASONING_ENGINE
    first and records the attempt; the _reasoning_conclusion_text semantic
    gate (the contract the fix relies on) is intact; protected files are
    untouched (no fabrication)."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    plan, _, path = _execute(router, embedding, mem_items)
    assert plan["chosen"] == list(DEFAULT_STRATEGY_ORDER), plan
    first_exec = next(
        (str(p) for p in path if "reasoning_engine" in str(p) or "reasoning_module_deduce" in str(p)), None
    )
    assert first_exec and "reasoning_engine" in first_exec, (
        f"default plan must still execute REASONING_ENGINE first: {path}"
    )

    engine = router._reasoning_engine
    trace = engine.reason(QUERY, [CONCEPT], ontology=router._ontology, knowledge_graph=router._kg)
    semantic = router._reasoning_conclusion_text(trace)
    assert isinstance(trace.conclusion, str) or trace.conclusion is None
    if trace.inference_available:
        assert semantic and len(semantic) > 10
    else:
        assert semantic == "", f"semantic gate must reject a trace-only result: {trace.conclusion!r}"

    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []


def _reset_policy(policy: ReasoningPolicyStore) -> None:
    policy.reset()
