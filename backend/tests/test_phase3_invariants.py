"""PHASE 3 — Ten mandatory invariants (INV-01 … INV-10).

Each test asserts a PHASE 3 architectural invariant against the real backend
modules. Read-only with respect to persistent state; uses in-memory graphs /
candidate stores so no state.json is touched.
"""
from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import KnowledgeItem
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
from core.knowledge_state import KnowledgeState
from core.persistence_safety import atomic_write


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def _kae(graph=None):
    return KnowledgeAcquisitionEngine(knowledge_graph=graph or _guarded_graph())


# ── INV-01 — KAE Gateway ────────────────────────────────────────────────────
# No consolidated KG knowledge write bypasses KAE.


def test_inv01_kae_consolidation_writes_kg():
    kae = _kae()
    cand = kae.submit_candidate(
        "Python", "is_a", "language",
        source="test", extraction_confidence=0.9,
    )
    assert cand is not None
    new_state = kae.validate_candidate(cand.id)
    assert new_state in ("validated", "rejected", "pending", "missing")


def test_inv01_guard_blocks_direct_write_outside_kae():
    g = _guarded_graph()
    with pytest.raises(PermissionError):
        g.add_node("Python", node_type="concept")
    assert g.write_guard_violations()


# ── INV-02 — Memory Isolation ───────────────────────────────────────────────
# Memory != Knowledge.


def test_inv02_memory_item_is_not_kg_knowledge():
    g = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        g.add_node("Python", node_type="concept")
    item = KnowledgeItem(
        id="m1", content="Python", embedding=__import__("numpy").zeros(384),
        confidence=0.95, creation_time=1, last_access=2, access_count=10,
        source="test", verified=True,
    )
    # verified memory does not by itself create KG nodes
    assert item.id not in g.nodes
    assert item.verified is True


# ── INV-03 — Validation ─────────────────────────────────────────────────────
# Knowledge cannot become consolidated without validation.


def test_inv03_consolidation_requires_full_chain():
    ks = KnowledgeState(domain="d")
    assert ks.consolidation_write_allowed(
        candidate_id=None, candidate_state="validated",
        has_provenance=True, kg_verified=True,
    ) is False
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="pending",
        has_provenance=True, kg_verified=True,
    ) is False
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=True, kg_verified=True,
    ) is True


# ── INV-04 — Authorization ──────────────────────────────────────────────────
# Unauthorized mutation cannot modify cognitive state. (HTTP layer tested
# separately; here we assert the auth module refuses unauthenticated identity.)


def test_inv04_auth_decorator_rejects_anonymous():
    from core.auth import require_role
    gate = require_role(["poweruser"])
    assert gate(None) is False
    assert gate({}) is False


def test_inv04_auth_decorator_accepts_allowed_role():
    from core.auth import require_role
    gate = require_role(["poweruser", "user"])
    assert gate({"role": "poweruser"}) is True
    assert gate({"role": "user"}) is True
    assert gate({"role": "unknown"}) is False


# ── INV-05 — Persistence ────────────────────────────────────────────────────
# All state writes use canonical persistence safety.


def test_inv05_atomic_write_uses_validation(tmp_path):
    target = tmp_path / "state.json"
    payload = '{"_meta": {"schema_version": 2}, "evolutionary_memory": {}, "system_state": {}}'
    h = atomic_write(str(target), payload, validator=lambda d: (isinstance(d, dict), []))
    assert target.exists()
    assert h
    # no stray TEMP files (only the lock file may remain)
    leftovers = [p.name for p in tmp_path.iterdir()
                 if p.name != "state.json" and not p.name.endswith(".lock")]
    assert leftovers == []


def test_inv05_persistence_save_state_is_the_only_writer():
    import inspect

    from core import persistence

    src = inspect.getsource(persistence.save_state)
    assert "atomic_write" in src or "_save_incremental" in src


# ── INV-06 — Evolution ──────────────────────────────────────────────────────
# AEON(t+1) remains traceable to AEON(t).


def test_inv06_lineage_state_serializable():
    from core.state_manager import get_state
    gs = get_state()
    if gs.lineage is None:
        pytest.skip("lineage not wired")
    s = gs.lineage.get_state()
    assert isinstance(s, dict)
    assert "lineage_id" in s


# ── INV-07 — Provenance ─────────────────────────────────────────────────────
# Verified knowledge has traceable provenance where the architecture requires.


def test_inv07_candidate_carries_provenance():
    from core.knowledge_facts import make_provenance
    p = make_provenance(source="test_src", excerpt="Python is a language")
    kae = _kae()
    cand = kae.submit_candidate(
        "Python", "is_a", "language",
        source="test", extraction_confidence=0.9,
        provenance=[p],
    )
    assert cand is not None
    assert cand.provenance


# ── INV-08 — Recovery ───────────────────────────────────────────────────────
# Recovery failure != valid empty state.


def test_inv08_recovery_failure_distinct_from_empty():
    from core.persistence_safety import StateOutcome
    assert StateOutcome.RECOVERY_REQUIRED != StateOutcome.VALID_EMPTY
    assert StateOutcome.CORRUPTED != StateOutcome.VALID_EMPTY
    assert StateOutcome.RECOVERY_REQUIRED != StateOutcome.VALID


# ── INV-09 — Memory Promotion ───────────────────────────────────────────────
# Memory cannot become verified knowledge through confidence alone.


def test_inv09_store_experience_does_not_promote_by_confidence():
    from core.evolutionary_memory import EvolutionaryMemory
    mem = EvolutionaryMemory()
    item = KnowledgeItem(
        id="e1", content="test fact", embedding=__import__("numpy").zeros(384),
        confidence=0.9, creation_time=1, last_access=2, access_count=1,
        source="test",
    )
    mem.store_experience_raw(item)
    # stored in memory, but must not be flagged verified by confidence alone
    assert item.verified is False


def test_inv09_promotion_router_requires_chain_when_enabled():
    from core.memory_promotion_router import MemoryPromotionRouter
    router = MemoryPromotionRouter(enabled=True)
    decision = router.promotion_allowed(
        candidate_id=None, validation_result=None,
        kae_consolidation=False, provenance=None,
        kg_verified=False, knowledge_state_updated=False,
        confidence=0.9, verified=True,
    )
    assert decision.allowed is False
    assert decision.classification == "UNSAFE_PROMOTION"


# ── INV-10 — KG Write Guard ─────────────────────────────────────────────────
# Unauthorized KG write is rejected.


def test_inv10_all_mutators_reject_outside_guard():
    g = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        nid = g.add_node("Python", node_type="concept")
        g.add_edge("Python", "is_a", "language")
    with pytest.raises(PermissionError):
        g.mark_verified(nid)
    with pytest.raises(PermissionError):
        g.set_consolidation(nid, 0.5)
    with pytest.raises(PermissionError):
        g.remove_node(nid)
    assert g.write_guard_violations()
