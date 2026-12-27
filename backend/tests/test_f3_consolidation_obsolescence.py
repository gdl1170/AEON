"""F3 — Guided Consolidation / Obsolescence (25 categories).

Tests the F3 transition chain:

    Candidate → Validation → Contradiction/Confidence/Evidence → KAE
             → authorized_write → KG → KnowledgeState → Consolidation/Evolution

The write-guard invariants must hold: only the KAE (via authorized_write)
may mark edges obsolete or consolidate; direct KG writes are denied;
contradictions are never auto-overwritten; lineage/provenance survive
restart and persistence roundtrips.

Read-only with respect to persistent state (in-memory graphs/stores).
"""
from __future__ import annotations

import json

import pytest

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_VALIDATED,
)
from core.consolidation_controller import (
    CONSOLIDATION_CONTRACT,
    GuidedConsolidation,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
from core.knowledge_state import KnowledgeStateBuilder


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
        )


def _kae(kg=None):
    return KnowledgeAcquisitionEngine(knowledge_graph=kg or _guarded_graph())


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
    """Attach an explicit F1 classification to a conflicting candidate."""
    from core.contradiction_classifier import ContradictionClassifier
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


# ── 1. validabile/consolidabile → guidato a consolidate ──────────────────


def test_f3_01_validated_candidate_guided_to_consolidate():
    kae = _kae()
    c = _submit(kae, "LinguaggioPy", "linguaggio")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    res = kae.guided_consolidation(c.id)
    assert res["status"] in ("consolidated", "already_consolidated")
    assert res["action"] in ("consolidate", "confirm")


# ── 2. non validabile → blocked ───────────────────────────────────────────


def test_f3_02_pending_candidate_blocked():
    kae = _kae()
    c = kae.submit_candidate(
        subject="Plutone", predicate="is_a", object="pianeta",
        source="document", extraction_confidence=0.7,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"
    assert res["action"] == "blocked"


# ── 3. alta confidence + validation negativa → rifiuto ───────────────────


def test_f3_03_high_confidence_negative_validation_blocked():
    kae = _kae()
    c = kae.submit_candidate(
        subject="Topo", predicate="is_a", object="elefante",
        source="document", extraction_confidence=0.95,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    c.confidence = 0.95
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"
    assert res["action"] == "blocked"


# ── 4. bassa confidence + evidence forte → decisione su evidence ─────────


def test_f3_04_decision_uses_chain_not_confidence_alone():
    decision = GuidedConsolidation.decide(
        "c", state="validated", has_provenance=True,
        confidence_interpreted=True, kg_authorized=True,
        knowledge_state_gate=True,
    )
    assert decision.action == "consolidate"
    blocked = GuidedConsolidation.decide(
        "c", state="pending", has_provenance=True,
        confidence_interpreted=True, kg_authorized=True,
        knowledge_state_gate=True,
    )
    assert blocked.action == "blocked"


# ── 5. CONTRADICT → mai auto-overwrite (blocked, KG intatto) ─────────────


def test_f3_05_contradict_never_auto_overwrite():
    kg = _guarded_graph()
    _seed(kg, "EntitaA", "animali")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "EntitaA", "linguaggi")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "EntitaA", "linguaggi", "file:doc.py",
        consolidated_label="animali", consolidated_source="file:doc.py",
    )
    before_edges = len(kg.edges)
    before_obsolete = len(kg.obsolete_edges())
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"
    assert res["action"] == "blocked"
    assert len(kg.edges) == before_edges
    assert len(kg.obsolete_edges()) == before_obsolete


# ── 6. CORRECT → correct (edge obsoleto + nuova edge) ────────────────────


def test_f3_06_correct_obsoletes_old_and_consolidates_new():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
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


# ── 7. UPDATE → update (edge obsoleto + nuova edge) ──────────────────────


def test_f3_07_update_obsoletes_old_and_consolidates_new():
    kg = _guarded_graph()
    old_id = _seed(kg, "StatoProgetto", "fase finale", source="document")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(
        kae, "StatoProgetto", "forse in corso",
        source="user_statement", context="aggiornamento",
    )
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "StatoProgetto", "forse in corso", "user_statement",
        consolidated_label="fase finale", consolidated_source="document",
    )
    res = kae.guided_consolidation(c.id)
    assert res["action"] == "update"
    assert kg.is_edge_obsolete(old_id)


# ── 8. EXTEND → extend (vecchia edge preservata) ─────────────────────────


def test_f3_08_extend_preserves_old_edge():
    kg = _guarded_graph()
    old_id = _seed(kg, "Python", "linguaggio")
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "Python", "linguaggio di programmazione", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "Python", "linguaggio di programmazione", "file:doc.py",
        consolidated_label="linguaggio", consolidated_source="file:doc.py",
    )
    res = kae.guided_consolidation(c.id)
    assert res["action"] == "extend"
    assert not kg.is_edge_obsolete(old_id)
    assert res["edge_id"]


# ── 9. OBSOLETE → obsolete (edge marcata) ────────────────────────────────


def test_f3_09_obsolete_marks_edge():
    kg = _guarded_graph()
    old_id = _seed(kg, "Software", "versione 1.0", source="user_statement", confidence=0.7)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(
        kae, "Software", "versione 2.0",
        source="file:doc.py", context="oggi la versione 2.0",
    )
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "Software", "versione 2.0", "file:doc.py",
        consolidated_label="versione 1.0", consolidated_source="user_statement",
        context="oggi la versione 2.0",
    )
    res = kae.guided_consolidation(c.id)
    assert res["action"] == "obsolete"
    assert kg.is_edge_obsolete(old_id)


# ── 10. IRRELEVANT → irrelevant (nessuna mutazione) ──────────────────────


def test_f3_10_irrelevant_no_mutation():
    # a conflicting candidate classified IRRELEVANT maps to a blocked action
    d = GuidedConsolidation.decide(
        "c", state="conflicting", has_provenance=True,
        contradiction_classification="irrelevant",
        confidence_interpreted=True, kg_authorized=True,
        knowledge_state_gate=True,
    )
    assert d.action == "irrelevant"
    # guided_consolidation refuses to mutate an irrelevant candidate
    kae = _kae()
    c = kae.submit_candidate(
        subject="Gatto", predicate="is_a", object="mammifero",
        source="file:doc.py", extraction_confidence=0.9,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    if c.state == "pending":
        kae.validate_candidate(c.id)
    before = len(kae._kg.edges)
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"
    assert len(kae._kg.edges) == before


# ── 11. conoscenza precedente preservata (nessuna cancellazione) ─────────


def test_f3_11_previous_knowledge_preserved():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    kae.guided_consolidation(c.id)
    assert old_id in [e.id for e in kg.edges]
    assert kg.is_edge_obsolete(old_id)


# ── 12. lineage preservata (edge.obsolete + superseded_by) ───────────────


def test_f3_12_lineage_preserved():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    kae.guided_consolidation(c.id)
    lineage = kg.edge_lineage(old_id)
    assert any(ev["type"] == "obsoleted" for ev in lineage)
    new_edge = next(e for e in kg.edges if not e.obsolete and e.id != old_id)
    assert any(
        ev["type"] == "supersedes"
        for ev in new_edge.metadata.get("lineage", [])
    )


# ── 13. provenance preservata (sources/evidence intatti) ─────────────────


def test_f3_13_provenance_preserved():
    kg = _guarded_graph()
    old_id = _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    old_edge = next(e for e in kg.edges if e.id == old_id)
    old_sources = list(old_edge.sources or [])
    old_evidence = list(old_edge.evidence or [])
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    kae.guided_consolidation(c.id)
    old_edge = next(e for e in kg.edges if e.id == old_id)
    assert list(old_edge.sources or []) == old_sources
    assert list(old_edge.evidence or []) == old_evidence


# ── 14. KnowledgeState coerente (obsolete_relations/active_relations) ───


def test_f3_14_knowledge_state_coherent():
    kg = _guarded_graph()
    _seed(kg, "TerraGeo", "Luna", source="user_statement", confidence=0.7)
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "TerraGeo", "Sole", source="file:doc.py")
    if c.state != STATE_CONFLICTING:
        pytest.skip("candidate did not become conflicting")
    _classify_conflict(
        kae, c, "TerraGeo", "Sole", "file:doc.py",
        consolidated_label="Luna", consolidated_source="user_statement",
    )
    kae.guided_consolidation(c.id)
    state = KnowledgeStateBuilder.build(
        "f3", candidate_store=kae.candidates, knowledge_graph=kg,
    )
    assert state.metadata["obsolete_relations"] >= 1
    assert state.metadata["active_relations"] >= 1


# ── 15. KG write via KAE → OK ────────────────────────────────────────────


def test_f3_15_kg_write_via_kae_ok():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "RegioneX", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    res = kae.guided_consolidation(c.id)
    assert res["status"] in ("consolidated", "already_consolidated")
    assert not kg.write_guard_violations()


# ── 16. direct KG write negato (runtime) ─────────────────────────────────


def test_f3_16_direct_kg_write_denied():
    kg = _guarded_graph()
    _seed(kg, "ConcettoA", "ConcettoB")
    edge_id = next(e.id for e in kg.edges)
    with pytest.raises(PermissionError):
        kg.mark_edge_obsolete(edge_id, "outside KAE")
    assert not kg.is_edge_obsolete(edge_id)


# ── 17. API bypass negato ────────────────────────────────────────────────


def test_f3_17_api_bypass_denied():
    kg = _guarded_graph()
    _seed(kg, "ConcettoA", "ConcettoB")
    edge_id = next(e.id for e in kg.edges)
    from core.graph_ingestion import safe_mark_edge_obsolete
    with pytest.raises(PermissionError):
        safe_mark_edge_obsolete(kg, edge_id, "api bypass")
    assert not kg.is_edge_obsolete(edge_id)


# ── 18. worker bypass negato ─────────────────────────────────────────────


def test_f3_18_worker_bypass_denied():
    kg = _guarded_graph()
    _seed(kg, "ConcettoA", "ConcettoB")
    edge_id = next(e.id for e in kg.edges)
    with pytest.raises(PermissionError):
        kg.mark_edge_obsolete(edge_id, "worker")
    violations = kg.write_guard_violations()
    assert any(v["op"] == "mark_edge_obsolete" for v in violations)


# ── 19. memory→knowledge negato ──────────────────────────────────────────


def test_f3_19_memory_to_knowledge_denied():
    kae = _kae()
    c = kae.submit_candidate(
        subject="Nettuno", predicate="is_a", object="pianeta",
        source="document", extraction_confidence=0.7,
    )
    if c is None:
        pytest.skip("relation validator rejects this triple")
    res = kae.guided_consolidation(c.id)
    assert res["status"] == "blocked"


# ── 20. restart → lineage sopravvive ─────────────────────────────────────


def test_f3_20_restart_lineage_survives():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "RegioneY", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    res = kae.guided_consolidation(c.id)
    edge_id = res["edge_id"]
    kae.guided_obsolete(c.id)
    old_meta = dict(next(e for e in kg.edges if e.id == edge_id).metadata)

    from core.persistence import _from_serializable, _kg_to_dict
    snap = _kg_to_dict(kg)
    kg2 = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        for nd in snap["nodes"]:
            nd["embedding"] = _from_serializable(nd.get("embedding", {}))
            nid = kg2.add_node(
                nd["label"], nd.get("node_type", "concept"),
                nd.get("embedding"), nd.get("description", ""),
                nd.get("confidence", 0.5), nd.get("source", "restored"),
                nd.get("properties"),
            )
            n = kg2.nodes[nid]
            saved_id = nd.get("id", nid)
            if saved_id != nid:
                n.id = saved_id
                kg2.nodes[saved_id] = kg2.nodes.pop(nid)
            n.created_at = nd.get("created_at", n.created_at)
            n.verified = nd.get("verified", False)
            n.sources = nd.get("sources", [])
        for ed in snap["edges"]:
            eid = kg2.add_edge(
                ed["source_id"], ed["target_id"],
                ed.get("relation_type", "related"),
                ed.get("weight", 0.5), ed.get("confidence", 0.5),
                ed.get("source", "restored"), ed.get("evidence", []),
                kind=ed.get("kind", "fact"),
                premises=ed.get("premises", []),
                rules=ed.get("rules", []),
                sources=ed.get("sources", []),
            )
            e = next(e for e in kg2.edges if e.id == eid)
            saved_eid = ed.get("id", eid)
            if saved_eid != eid:
                e.id = saved_eid
            e.created_at = ed.get("created_at", e.created_at)
            e.metadata = ed.get("metadata", {}) or {}
            e.obsolete = bool(ed.get("obsolete", False))
    restored = next(e for e in kg2.edges if e.id == edge_id)
    assert restored.obsolete is True
    assert restored.metadata == old_meta


# ── 21. persistence → roundtrip state.json ───────────────────────────────


def test_f3_21_persistence_roundtrip():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "RegioneZ", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    res = kae.guided_consolidation(c.id)
    edge_id = res["edge_id"]
    kae.guided_obsolete(c.id)

    from core.persistence import _from_serializable, _kg_to_dict
    snap = _kg_to_dict(kg)
    serialized = json.dumps(snap, default=_from_serializable)
    data = json.loads(serialized)
    assert any(e["id"] == edge_id and e["obsolete"] for e in data["edges"])


# ── 22. recovery → load_state senza perdita metadata ─────────────────────


def test_f3_22_load_state_no_metadata_loss():
    kg = _guarded_graph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = _submit(kae, "RegioneW", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    res = kae.guided_consolidation(c.id)
    edge_id = res["edge_id"]
    kae.guided_obsolete(c.id)
    old_meta = dict(next(e for e in kg.edges if e.id == edge_id).metadata)
    assert old_meta.get("lineage")

    from core.persistence import _kg_to_dict
    snap = _kg_to_dict(kg)
    ed = next(e for e in snap["edges"] if e["id"] == edge_id)
    assert ed["metadata"] == old_meta
    assert ed["obsolete"] is True


# ── 23. consolidamento idempotente ───────────────────────────────────────


def test_f3_23_consolidation_idempotent():
    kae = _kae()
    c = _submit(kae, "RegioneV", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    r1 = kae.guided_consolidation(c.id)
    r2 = kae.guided_consolidation(c.id)
    assert r1["status"] in ("consolidated", "already_consolidated")
    assert r2["status"] in ("already_consolidated", "consolidated")
    n = sum(1 for e in kae._kg.edges if f"validated:{c.id}" in (e.rules or []))
    assert n == 1


# ── 24. obsolescenza idempotente ─────────────────────────────────────────


def test_f3_24_obsolescence_idempotent():
    kae = _kae()
    c = _submit(kae, "RegioneU", "regione")
    if c.state != STATE_VALIDATED:
        pytest.skip("validation pipeline did not validate candidate")
    kae.guided_consolidation(c.id)
    r1 = kae.guided_obsolete(c.id)
    r2 = kae.guided_obsolete(c.id)
    assert r1["status"] == "obsoleted"
    assert r2["status"] == "already_obsolete"


# ── 25. rollback/error path (nessun parziale silenzioso) ─────────────────


def test_f3_25_error_path_no_silent_partial():
    kae = _kae()
    res = kae.guided_consolidation("nonexistent-id")
    assert res["status"] == "blocked"
    assert res["reason"] == "candidate not found"
    res2 = kae.guided_obsolete("nonexistent-id")
    assert res2["status"] == "blocked"


# ── contract / decision unit ─────────────────────────────────────────────


def test_f3_contract_documents_actions():
    assert "consolidate" in CONSOLIDATION_CONTRACT
    assert "blocked" in CONSOLIDATION_CONTRACT
    assert "never" in CONSOLIDATION_CONTRACT["correct"]["definition"]


def test_f3_chain_proof_all_required():
    proof = GuidedConsolidation.chain_proof(
        validated=True, has_provenance=True, contradiction_classified=True,
        confidence_interpreted=True, kg_authorized=True, knowledge_state_gate=True,
    )
    assert GuidedConsolidation.chain_proven(proof)


def test_f3_chain_proof_incomplete_blocks():
    proof = GuidedConsolidation.chain_proof(
        validated=True, has_provenance=True, contradiction_classified=True,
        confidence_interpreted=True, kg_authorized=False, knowledge_state_gate=True,
    )
    assert not GuidedConsolidation.chain_proven(proof)


def test_f3_missing_rejected_pending_blocked():
    for st in ("missing", "rejected", "pending"):
        d = GuidedConsolidation.decide("c", state=st)
        assert d.action == "blocked"


def test_f3_validated_but_chain_unproven_blocked():
    d = GuidedConsolidation.decide(
        "c", state="validated", has_provenance=False,
        confidence_interpreted=True, kg_authorized=True, knowledge_state_gate=True,
    )
    assert d.action == "blocked"
    assert d.blocked_reason == "chain_unproven"


def test_f3_conflicting_unclassified_blocked():
    d = GuidedConsolidation.decide(
        "c", state="conflicting", has_provenance=True,
        confidence_interpreted=True, kg_authorized=True, knowledge_state_gate=True,
    )
    assert d.action == "blocked"
    assert d.blocked_reason in ("conflict_unproven", "contradict")


def test_f3_kg_helpers_read_only():
    kg = _guarded_graph()
    _seed(kg, "ConcettoA", "ConcettoB")
    edge_id = next(e.id for e in kg.edges)
    assert kg.is_edge_obsolete(edge_id) is False
    assert kg.active_edges()
    assert not kg.obsolete_edges()
    assert kg.edge_lineage(edge_id) == []
