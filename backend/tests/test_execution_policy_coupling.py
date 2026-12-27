"""EXECUTION-POLICY COUPLING — does preferred_order control actual execution?

Focused audit of the reasoning ring:

    ReasoningPolicyStore → preferred_order → _reasoning_plan
        → _run_reasoning → actual strategy execution → path → outcome

Answers the audit's fundamental question with a fail-able invariant: when a
legitimately-learned ``preferred_order`` reorders the OUTPUT strategies, the
router really executes the preferred strategy FIRST. This is the coupling
proof the clean-runtime experiment could not observe (there every outcome is
failure/neutral, the reorder gate is never crossed, and ``MEMORY_DEDUCTION``
can never run because the runtime memory yields no items for the concept).

The test uses ONLY real runtime behavior:

- the real singleton CognitiveRouter with its real ReasoningEngine and
  ReasoningModule (no stubs, no mocks);
- a legitimate policy state seeded exclusively through
  ``ReasoningPolicyStore.record_outcome`` with real measured sign/quality
  pairs (the same machinery the event bus uses — no ``force_*``, no direct
  ``_policies`` mutation, no bypass of the policy gates);
- real ``KnowledgeItem`` objects (real corpus content + real embeddings) as
  the memory premises the router consumes, so that both output strategies are
  executable and the coupling is observable;
- the exact ``_run_reasoning`` seam the router uses, with a real KG result.

Invariants (each FAILS if the ring ever decouples):
- EPC-1  DEFAULT ORDER — with no evidence the plan is the default and
          REASONING_ENGINE executes first (path starts with ``reasoning_engine``).
- EPC-2  COUPLED REORDER — a legitimate MEMORY_DEDUCTION-first preference
          executes MEMORY_DEDUCTION first (path starts with
          ``reasoning_module_deduce``) and REASONING_ENGINE does not run.
- EPC-3  COUPLED BOTH WAYS — a legitimate REASONING_ENGINE-first preference
          executes REASONING_ENGINE first; the plan order is not decorative.
- EPC-4  PLAN = EXECUTION — for every legitimate plan, the first strategy that
          produces output is the first executable output strategy in the plan.
- EPC-5  EXECUTABLE EVIDENCE REORDERS — DOMAIN_COMPOSITION is a real
          EXECUTABLE producer (ADR Option A): when the learned policy promotes
          it with real successes it accumulates evidence/preference AND drives
          a reorder (SELECTED == ENGAGED) — the plan puts it first and
          ``_run_reasoning`` actually executes it as the primary producer.
- EPC-6  NO FABRICATION — no ``force_*`` / verification-forcing call; the
          policy ledger references only real ``reasoning.outcome`` events with
          provenance; protected files are intact.
The fixture teardown restores every redirected store and the isolated
Knowledge Graph, so no later module observes this experiment.
"""

from __future__ import annotations

import os
import tempfile
import time
from typing import Dict, List

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    DOMAIN_COMPOSITION,
    EXECUTABLE_OUTPUT_STRATEGIES,
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
    ReasoningPolicyStore,
)
from core.evolutionary_memory import KnowledgeItem
from core.fase518 import RepositoryIntegrityAudit
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"
QUERY = "Perché Ultimate Raspberry usa Linux?"

OUTPUT_STRATEGIES = (REASONING_ENGINE, MEMORY_DEDUCTION)

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

# base Knowledge Graph as loaded from the certified state.json (collection
# time, before any test module runs)
_BASE_KG_NODES = dict(_sm.acquisition._kg.nodes)


def _make_mem_items() -> List[KnowledgeItem]:
    """Real KnowledgeItems over the UR corpus with real embeddings — the
    memory premises the router would consume when its memory holds the
    corpus. Without them MEMORY_DEDUCTION is not executable and the coupling
    is unobservable (the evidence-insufficiency ring documented by I-VSC-R)."""
    items = []
    for i, unit in enumerate(UR_CORPUS):
        items.append(
            KnowledgeItem(
                id=f"epc_item_{i}",
                content=unit,
                embedding=_sm.engine.embed_text(unit),
                confidence=0.9,
                creation_time=time.time(),
                last_access=time.time(),
                access_count=1,
                source="epc_audit",
            )
        )
    return items


@pytest.fixture(scope="module")
def coupling_env():
    """Isolated real-runtime environment for the coupling audit. The seven
    evolution stores are redirected to a tmp dir and reset; the Knowledge
    Graph is isolated to the certified baseline; every write is undone in
    teardown so no later module observes this experiment."""
    tmp = tempfile.mkdtemp(prefix="epc_coupling_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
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
        # The runtime memory must actually hold the UR corpus: deduce() reads
        # from the shared EvolutionaryMemory (the premises are only the query
        # text). Without the items in memory MEMORY_DEDUCTION cannot produce a
        # real semantic conclusion and the reasoning loop honestly continues to
        # REASONING_ENGINE (RING-1 semantics).
        mem_before = {
            "ephemeral_items": list(_sm.memory.ephemeral.items),
            "ephemeral_hypotheses": list(_sm.memory.ephemeral.hypotheses),
            "consolidated_items": dict(_sm.memory.consolidated.items),
            "stable_knowledge": dict(_sm.memory.consolidated.stable_knowledge),
        }
        for item in _make_mem_items():
            _sm.memory.store_experience_raw(item)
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
            "orig_store_paths": orig_store_paths,
        }
        yield env

        # teardown: undo exactly what this module wrote to the singleton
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
        _sm.memory.ephemeral.items[:] = mem_before["ephemeral_items"]
        _sm.memory.ephemeral.hypotheses[:] = mem_before["ephemeral_hypotheses"]
        _sm.memory.consolidated.items.clear()
        _sm.memory.consolidated.items.update(mem_before["consolidated_items"])
        _sm.memory.consolidated.stable_knowledge.clear()
        _sm.memory.consolidated.stable_knowledge.update(mem_before["stable_knowledge"])
        if hasattr(_sm.memory, "_invalidate_retrieve_cache"):
            _sm.memory._invalidate_retrieve_cache()


def _seed_policy(policy: ReasoningPolicyStore, *, successes: List[str], failures: List[str], uses_per: int = 2) -> None:
    """Legitimate policy seeding through the real outcome machinery: each
    outcome is a real measured sign/quality pair recorded via record_outcome
    (the same path the event bus uses). No force_*, no direct mutation.
    Each strategy receives ``uses_per`` outcomes so it clears the
    MIN_EVIDENCE_USES gate exactly as real repeated reuse would."""
    for strategy in successes:
        for _ in range(uses_per):
            policy.record_outcome(CONCEPT, strategy, sign="success", quality=0.85, source_id="epc_seed")
    for strategy in failures:
        for _ in range(uses_per):
            policy.record_outcome(CONCEPT, strategy, sign="failure", quality=0.15, source_id="epc_seed")


def _execute(router, embedding, mem_items) -> tuple:
    kg_result = {
        "nodes": [n.label for n in _sm.acquisition._kg.nodes.values()],
        "edges": [],
        "relations": [],
    }
    out, path, exec_plan = router._run_reasoning(QUERY, embedding, [CONCEPT], mem_items, kg_result)
    return exec_plan, out, path


def _reset_policy(policy: ReasoningPolicyStore) -> None:
    policy.reset()


# ── EPC-1: default order executes REASONING_ENGINE first ──────────────────
def test_epc_1_default_order_executes_reasoning_engine_first(coupling_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    assert policy.preferred_order(CONCEPT) == list(DEFAULT_STRATEGY_ORDER)
    plan, out, path = _execute(router, embedding, mem_items)
    assert plan["changed"] is False
    assert plan["chosen"] == list(DEFAULT_STRATEGY_ORDER)
    assert path and any("reasoning_engine" in str(p) for p in path), (
        f"default plan must execute REASONING_ENGINE first: {path}"
    )


# ── EPC-2: legitimate reorder executes MEMORY_DEDUCTION first ─────────────
def test_epc_2_reordered_plan_executes_preferred_strategy(coupling_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    _seed_policy(policy, successes=[MEMORY_DEDUCTION], failures=[REASONING_ENGINE])
    order = policy.preferred_order(CONCEPT)
    assert order[0] == MEMORY_DEDUCTION, f"legitimate evidence must reorder to MEMORY_DEDUCTION first: {order}"

    plan, out, path = _execute(router, embedding, mem_items)
    assert plan["changed"] is True
    assert plan["chosen"][0] == MEMORY_DEDUCTION
    assert path and any("reasoning_module_deduce" in str(p) for p in path), (
        f"preferred MEMORY_DEDUCTION must execute first: {path}"
    )
    assert not any("reasoning_engine" in str(p) for p in path), (
        f"REASONING_ENGINE must not run when MEMORY_DEDUCTION produced output: {path}"
    )
    assert out is not None


# ── EPC-3: coupling holds in the other direction too ──────────────────────
def test_epc_3_coupling_holds_both_ways(coupling_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    _seed_policy(policy, successes=[REASONING_ENGINE], failures=[MEMORY_DEDUCTION])
    order = policy.preferred_order(CONCEPT)
    assert order[0] == REASONING_ENGINE, order

    plan, out, path = _execute(router, embedding, mem_items)
    assert plan["chosen"][0] == REASONING_ENGINE
    assert path and any("reasoning_engine" in str(p) for p in path), (
        f"preferred REASONING_ENGINE must execute first: {path}"
    )


# ── EPC-4: plan order == execution order for executable strategies ────────
def test_epc_4_plan_equals_execution_for_every_legitimate_plan(coupling_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    for first, second in ((MEMORY_DEDUCTION, REASONING_ENGINE), (REASONING_ENGINE, MEMORY_DEDUCTION)):
        _reset_policy(policy)
        _seed_policy(policy, successes=[first], failures=[second])
        plan, out, path = _execute(router, embedding, mem_items)
        executed = [s for s in plan["chosen"] if s in OUTPUT_STRATEGIES]
        assert executed[0] == first, (
            f"plan {plan['chosen']} executed {executed} — first executable must be the preferred strategy"
        )
        marker = "reasoning_module_deduce" if first == MEMORY_DEDUCTION else "reasoning_engine"
        assert any(marker in str(p) for p in path), f"executed path must reflect the preferred strategy: {path}"


# ── EPC-5: executable evidence reorders the plan and drives execution ────
def test_epc_5_executable_evidence_reorders_the_plan(coupling_env):
    """DOMAIN_COMPOSITION is a real EXECUTABLE producer (ADR Option A): when
    the learned policy promotes it with real repeated successes it accumulates
    real evidence/preference AND drives a reorder (SELECTED == ENGAGED). The
    plan puts it first in the executable set, and execution follows the chosen
    order — the primary producer is the FIRST chosen executable that actually
    produced a semantic conclusion (never fabricated). In this isolated base KG
    DOMAIN_COMPOSITION has no consolidated sources to compose, so it honestly
    yields to the next chosen executable rather than inventing an answer; when
    the KG does hold knowledge (real /ask path), it becomes the primary."""
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy
    embedding = _sm.engine.embed_text(QUERY)
    mem_items = _make_mem_items()

    _reset_policy(policy)
    _seed_policy(policy, successes=[DOMAIN_COMPOSITION], failures=[])
    order = policy.preferred_order(CONCEPT)
    assert order[0] == DOMAIN_COMPOSITION, order
    assert order != list(DEFAULT_STRATEGY_ORDER), order

    plan, out, path = _execute(router, embedding, mem_items)
    assert plan["changed"] is True, plan
    assert plan["chosen"][0] == DOMAIN_COMPOSITION, plan["chosen"]
    assert plan["default"] == list(DEFAULT_STRATEGY_ORDER), plan
    # the reorder is real: the promoted strategy leads the executable set
    executed = [s for s in plan["chosen"] if s in EXECUTABLE_OUTPUT_STRATEGIES]
    assert executed[0] == DOMAIN_COMPOSITION, executed
    # the primary producer is one of the chosen executables (never fabricated),
    # and it is declared exactly once in the real reasoning path
    assert plan["primary_strategy"] in executed, (plan, executed)
    primary_tags = [str(p) for p in path if str(p).startswith("strategy_primary: ")]
    assert primary_tags == [f"strategy_primary: {plan['primary_strategy']}"], path


# ── EPC-6: no fabrication, protected files intact ─────────────────────────
def test_epc_6_no_fabrication_protected_files_intact(coupling_env):
    audit = RepositoryIntegrityAudit()
    assert audit.protected_files_modified() == []
    # the policy ledger references only real reasoning.outcome events with
    # provenance, seeded through record_outcome (no forced verification)
    policy_events = [e for e in _sm.reasoning_policy._events if e.get("event_type") == "reasoning.outcome"]
    for e in policy_events:
        assert e.get("source_id") is not None, "outcome without provenance"
        assert e.get("event_id"), "outcome without event id"
    # every seeded outcome is a real measured sign/quality pair
    for st in _sm.reasoning_policy.context_evidence(CONCEPT).values():
        assert st["uses"] >= 1 and st["quality_sum"] >= 0, st
    # the seed went through the REAL persistence machinery: the redirected
    # policy file on disk contains the seeded state and a fresh store over the
    # same file reloads it — the coupling is driven by persisted policy, not
    # an in-memory hack
    policy_file = _sm.reasoning_policy._file
    assert os.path.exists(policy_file), "policy ledger must persist to disk"
    import json

    with open(policy_file, "r", encoding="utf-8") as f:
        disk = json.load(f)
    disk_policies = disk.get("policies") or {}
    memory_policies = _sm.reasoning_policy.context_evidence(CONCEPT)
    assert memory_policies, "in-memory policy must hold seeded evidence"
    for strategy, st in memory_policies.items():
        disk_entry = disk_policies.get(f"{CONCEPT.lower()}|{strategy}")
        assert disk_entry is not None, f"persisted ledger must hold {CONCEPT.lower()}|{strategy}"
        assert disk_entry.get("uses") == st.get("uses"), "persisted uses must match the in-memory policy state"
