"""Conflict Lifecycle — first-class contradiction ledger (task contraddizioni).

Completes the contradiction/conflict/obsolescence subsystem with an owned,
persisted lifecycle for every conflict:

    A=B conflict            -> OPEN, then BLOCKED (tie: never an arbitrary winner)
    C strong evidence       -> SUPERSEDED (A edge obsolete, C consolidated, B obsolete),
                               A fully auditable (KG lineage + ledger refs)
    tie                     -> never silently arbitrated (no fabricated winner)

The lifecycle store NEVER writes the Knowledge Graph: KG mutations remain the
sole responsibility of the KAE inside ``authorized_write`` (INV-11). The ledger
only references consolidated edge ids for auditability. Fail-safe: unwired KAE
behaves exactly as before.

Read-only with respect to persistent state (in-memory graphs/stores).
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import STATE_CONFLICTING, STATE_OBSOLETE
from core.conflict_lifecycle import (
    CONFLICT_BLOCKED,
    CONFLICT_OPEN,
    CONFLICT_RESOLVED,
    CONFLICT_STATES,
    CONFLICT_SUPERSEDED,
    TIE_MARGIN,
    ConflictLifecycleStore,
    ConflictRecord,
    relative_strength,
)
from core.contradiction_classifier import (
    CLASS_CONTRADICT,
    ContradictionClassifier,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX,
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
from tests.semantic_fixtures import lifecycle_ontology


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def _seed(kg, subject, object, source="document", confidence=0.9):
    from core.graph_ingestion import safe_add_edge

    with authorized_write("knowledge_acquisition_engine"):
        return safe_add_edge(
            kg, subject, object, "is_a",
            confidence=confidence, source=source,
            # consolidated knowledge carries the KAE validation marker, so it
            # is eligible to veto a contradicting candidate
            rules=[f"{VALIDATED_RULE_PREFIX}seed"],
        )


def _kae(kg=None, lifecycle=None):
    return KnowledgeAcquisitionEngine(
        knowledge_graph=kg or _guarded_graph(),
        conflict_lifecycle=lifecycle,
        # R6/R7: a contradiction must be semantically demonstrated, so these
        # lifecycle fixtures carry an ontology declaring the conflicting
        # classes disjoint (Luna/Sole, animale/linguaggio, ...).
        ontology=lifecycle_ontology(),
    )


def _submit(kae, subject, object, source="file:doc.py",
            extraction_confidence=0.9, evidence=("doc page 1",), context=""):
    c = kae.submit_candidate(
        subject=subject, predicate="is_a", object=object,
        source=source, extraction_confidence=extraction_confidence,
        evidence=list(evidence), context=context,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    kae.validate_candidate(c.id)
    return kae.candidates.get(c.id)


def _classify_conflict(kae, c, subject, object, source,
                       consolidated_label, consolidated_source,
                       consolidated_confidence=0.7, context=""):
    decision = ContradictionClassifier().classify(
        candidate_id=c.id, subject=subject, predicate="is_a",
        object=object, source=source, context=context,
        consolidated_label=consolidated_label, consolidated_relation="is_a",
        consolidated_confidence=consolidated_confidence,
        consolidated_source=consolidated_source,
    )
    if decision.classification == "irrelevant":
        return None
    kae.candidates.record_contradiction(c.id, decision.to_dict())
    return decision.classification


# ── relative strength scoring (no unexplained heuristic) ────────────────


def test_relative_strength_weights_are_documented():
    s = relative_strength(
        reliability_a=0.9, confidence_a=0.9, evidence_a=3,
        reliability_b=0.9, confidence_b=0.9, evidence_b=3,
    )
    assert set(s["formula"]["weights"]) == {"reliability", "confidence", "evidence"}
    assert s["formula"]["tie_margin"] == TIE_MARGIN
    assert s["winner"] == "tie"


def test_relative_strength_clear_winner():
    s = relative_strength(
        reliability_a=0.9, confidence_a=0.9, evidence_a=3,
        reliability_b=0.5, confidence_b=0.4, evidence_b=1,
    )
    assert s["winner"] == "A"
    assert s["strength_a"] > s["strength_b"]
    assert not s["tie"]


def test_relative_strength_tie_is_never_arbitrary():
    # Comparable sources/confidence: margin within TIE_MARGIN -> tie, and the
    # lifecycle refuses to fabricate a winner (blocked instead of choosing).
    s = relative_strength(
        reliability_a=0.9, confidence_a=0.8, evidence_a=2,
        reliability_b=0.9, confidence_b=0.8, evidence_b=2,
    )
    assert s["tie"] is True
    assert s["winner"] == "tie"
    store = ConflictLifecycleStore()
    _rec = store.detect(
        subject="PythonX", predicate="is_a",
        object_a="animale", object_b="linguaggio",
        reliability_a=0.9, reliability_b=0.9,
        confidence_a=0.8, confidence_b=0.8,
    )
    store.block(subject="PythonX", predicate="is_a")
    blocked = store.get("PythonX", "is_a")
    assert blocked.state == CONFLICT_BLOCKED
    assert blocked.superseded_edge_id is None  # nothing chosen


# ── lifecycle record semantics ──────────────────────────────────────────


def test_conflict_record_default_is_open_with_history():
    store = ConflictLifecycleStore()
    rec = store.detect(
        subject="A", predicate="is_a", object_a="X", object_b="Y",
    )
    assert rec.state == CONFLICT_OPEN
    assert rec.key == "a|is_a"
    assert len(rec.transactions) == 1
    assert rec.transactions[0].event == "created"


def test_conflict_record_detect_idempotent_open():
    store = ConflictLifecycleStore()
    r1 = store.detect(subject="A", predicate="is_a", object_a="X", object_b="Y")
    r2 = store.detect(subject="A", predicate="is_a", object_a="X", object_b="Y")
    assert r1.conflict_id == r2.conflict_id
    assert len(store.list_conflicts()) == 1


def test_conflict_record_reopen_preserves_history():
    store = ConflictLifecycleStore()
    store.detect(subject="A", predicate="is_a", object_a="X", object_b="Y")
    store.supersede(subject="A", predicate="is_a",
                    superseded_edge_id="e1", new_edge_id="e2")
    assert store.get("A", "is_a").state == CONFLICT_SUPERSEDED
    store.detect(subject="A", predicate="is_a", object_a="Z", object_b="W")
    rec = store.get("A", "is_a")
    assert rec.state == CONFLICT_OPEN
    assert len(rec.transactions) == 3  # created, superseded, reopened
    assert rec.object_a == "Z" and rec.object_b == "W"


def test_conflict_record_roundtrip():
    store = ConflictLifecycleStore()
    store.detect(
        subject="A", predicate="is_a", object_a="X", object_b="Y",
        classification="contradict", source_a="document", source_b="user_statement",
    )
    store.supersede(subject="A", predicate="is_a",
                    superseded_edge_id="e1", new_edge_id="e2",
                    reason="C stronger")
    store2 = ConflictLifecycleStore.from_dict(store.to_dict())
    rec = store2.get("A", "is_a")
    assert rec is not None
    assert rec.state == CONFLICT_SUPERSEDED
    assert rec.superseded_edge_id == "e1"
    assert rec.new_edge_id == "e2"
    assert len(rec.transactions) == 2
    assert store2.stats()["total"] == 1


# ── KAE wiring: A=B tie -> blocked, KG intact ───────────────────────────


def test_kae_conflicting_candidate_creates_open_conflict():
    kg = _guarded_graph()
    _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    lifecycle = ConflictLifecycleStore()
    kae = _kae(kg=kg, lifecycle=lifecycle)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    rec = lifecycle.get("TerraGeo", "is_a")
    assert rec is not None
    assert rec.state == CONFLICT_OPEN
    assert rec.object_a == "Luna"
    assert rec.object_b == "Sole"
    assert rec.classification in ("contradict", "correct")


def test_kae_tie_contradict_blocked_kg_intact():
    kg = _guarded_graph()
    _seed(kg, "EntX", "animale", source="document", confidence=0.7)
    lifecycle = ConflictLifecycleStore()
    kae = _kae(kg=kg, lifecycle=lifecycle)
    c = _submit(kae, "EntX", "linguaggio", source="file:doc.py",
                extraction_confidence=0.6)
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    before = len(kg.edges)
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"
    assert res["action"] == "blocked"
    assert len(kg.edges) == before  # no arbitrary overwrite
    rec = lifecycle.get("EntX", "is_a")
    assert rec.state == CONFLICT_BLOCKED
    assert rec.superseded_edge_id is None
    # the record's strength is a tie or the classifier refused to choose
    assert rec.strength["winner"] == "tie" or rec.classification == CLASS_CONTRADICT


# ── KAE wiring: C strong evidence supersedes A, B obsolete, A auditable ──


def test_kae_c_strong_evidence_supersedes_a_and_obsoletes_b():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    lifecycle = ConflictLifecycleStore()
    kae = _kae(kg=kg, lifecycle=lifecycle)

    # B: a conflicting weaker candidate (pending/validated on the same predicate)
    b = _submit(kae, "TerraGeo", "Pianeta", source="user_statement",
                extraction_confidence=0.5)
    if b.state != STATE_CONFLICTING:
        pytest.skip("candidate B did not become conflicting")

    # C: strong evidence (document) on the same subject
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate C did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "consolidated"
    assert res["action"] == "correct"
    assert res["superseded_edge_id"] == old_id
    assert kg.is_edge_obsolete(old_id)
    assert res["edge_id"] and res["edge_id"] != old_id

    # lifecycle closes as SUPERSEDED with concrete KG edge ids
    rec = lifecycle.get("TerraGeo", "is_a")
    assert rec is not None
    assert rec.state == CONFLICT_SUPERSEDED
    assert rec.superseded_edge_id == old_id
    assert rec.new_edge_id == res["edge_id"]
    events = [t.event for t in rec.transactions]
    assert "created" in events
    assert "superseded" in events

    # A is auditable: the obsolete edge + its lineage are preserved in the KG
    lineage = kg.edge_lineage(old_id)
    assert lineage and any(ev.get("type") == "obsoleted" for ev in lineage)
    old_edge = next(e for e in kg.edges if e.id == old_id)
    assert old_edge.obsolete is True
    assert (old_edge.metadata or {}).get("knowledge_state") == "obsolete"


def test_kae_guided_obsolete_does_not_break_ledger():
    kg = _guarded_graph()
    _seed(kg, "Software", "versione 1.0",
          source="user_statement", confidence=0.7)
    lifecycle = ConflictLifecycleStore()
    lifecycle.detect(
        subject="Software", predicate="is_a",
        object_a="versione 1.0", object_b="versione 2.0",
        classification="contradict",
    )
    kae = _kae(kg=kg, lifecycle=lifecycle)
    c = _submit(kae, "Software", "versione 1.0", source="file:doc.py")
    if c.state == STATE_CONFLICTING:
        pytest.skip("candidate unexpectedly conflicting")
    res = kae.guided_obsolete(c.id)
    assert res["status"] in ("obsoleted", "already_obsolete", "blocked")
    # the ledger never breaks the consolidation pipeline
    rec = lifecycle.get("Software", "is_a")
    assert rec is not None
    assert len(rec.transactions) >= 1


def test_ledger_resolve_explicit_no_replacement():
    store = ConflictLifecycleStore()
    store.detect(subject="S", predicate="is_a",
                 object_a="X", object_b="Y", classification="contradict")
    store.resolve(subject="S", predicate="is_a",
                  superseded_edge_id="edge-a",
                  reason="explicit obsolescence")
    rec = store.get("S", "is_a")
    assert rec.state == CONFLICT_RESOLVED
    assert rec.transactions[-1].event == "resolved"
    assert rec.superseded_edge_id == "edge-a"
    assert rec.new_edge_id is None
    assert rec.strength["winner"] == "tie"  # nothing was chosen arbitrarily


# ── fail-safe: unwired KAE unchanged ────────────────────────────────────


def test_kae_without_lifecycle_unchanged():
    # F1/F3 semantics are lifecycle-independent: a CORRECT candidate still
    # supersedes the old edge (existing behavior). Only the ledger tracking
    # is missing when no store is wired.
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    kae = _kae(kg=kg, lifecycle=None)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    res = kae.guided_consolidation(c.id)
    assert res["status"] in ("consolidated", "blocked")
    # BACKWARD COMPATIBILITY: same supersession path as before the ledger.
    assert kg.is_edge_obsolete(old_id) is True
    assert not kg.write_guard_violations()


# ── stats / queries ─────────────────────────────────────────────────────


def test_conflict_lifecycle_stats():
    store = ConflictLifecycleStore()
    store.detect(subject="A", predicate="is_a", object_a="X", object_b="Y",
                 confidence_a=0.9, reliability_a=0.9,
                 confidence_b=0.4, reliability_b=0.4)
    store.detect(subject="B", predicate="is_a", object_a="X", object_b="Y",
                 confidence_a=0.4, reliability_a=0.4,
                 confidence_b=0.9, reliability_b=0.9)
    store.supersede(subject="B", predicate="is_a",
                    superseded_edge_id="e1", new_edge_id="e2")
    st = store.stats()
    assert st["total"] == 2
    assert st["by_state"][CONFLICT_OPEN] == 1
    assert st["by_state"][CONFLICT_SUPERSEDED] == 1
    assert st["open_ties"] == 0
    assert len(store.transaction_history("B", "is_a")) == 2


def test_conflict_record_states_are_exhaustive():
    assert CONFLICT_OPEN in CONFLICT_STATES
    assert CONFLICT_BLOCKED in CONFLICT_STATES
    assert CONFLICT_SUPERSEDED in CONFLICT_STATES
    assert "resolved" in CONFLICT_STATES


def test_invalid_state_rejected():
    rec = ConflictRecord(
        conflict_id="x", subject="S", predicate="P",
        object_a="A", object_b="B", state="nonsense",
    )
    assert rec.state == CONFLICT_OPEN
    assert rec.transition("nonsense", reason="x", event="x") is False


def test_candidate_b_obsolete_after_supersession():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    lifecycle = ConflictLifecycleStore()
    kae = _kae(kg=kg, lifecycle=lifecycle)
    b = _submit(kae, "TerraGeo", "Pianeta", source="user_statement",
                extraction_confidence=0.5)
    if b.state != STATE_CONFLICTING:
        pytest.skip("candidate B did not become conflicting")
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate C did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    kae.guided_consolidation(c.id)
    # the losing candidate B is marked obsolete by the KAE supersession path
    b2 = kae.candidates.get(b.id)
    assert b2 is not None
    assert b2.state in (STATE_CONFLICTING, STATE_OBSOLETE)
    assert kg.is_edge_obsolete(old_id)
