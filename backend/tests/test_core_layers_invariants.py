"""FASE — AEON Core Pipelines & Layer Architecture: cross-layer invariants.

Verifica la coerenza della catena autorizzata attraverso i layer del core:

    L1 Acquisition -> L2/3 Normalization/Extraction -> L4 Candidate ->
    L5 Validation -> L6 KAE -> L7 KG -> L8 KnowledgeState -> L9 Memory

Queste prove fissano (vedi sezione TEST OBBLIGATORI del piano):

  * information != knowledge; memory != knowledge; confidence != validation;
  * candidate senza validation non tocca il KG;
  * KG write fuori dal contesto KAE -> PermissionError;
  * KG senza KnowledgeState / validation senza provenance -> blocco;
  * memory promotion senza chain -> blocco (confidence/verified da soli mai);
  * flag OFF -> legacy preservato; flag ON -> catena obbligatoria;
  * duplicate web content deduplicato; contenuto modificato -> nuova evidenza;
  * audit append-only e SENZA contenuto (solo hash);
  * insufficient evidence -> mai inventare; state(t) -> state(t+1) tracciabile.

Tutti i test sono deterministici e in-memory: non toccano state.json ne' il KG
di produzione.
"""
from __future__ import annotations

import pytest

from core.candidate_knowledge import (
    STATE_PENDING,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.fase514 import KGAuthorityAuditLog
from core.fase515 import MemoryAuthorityAuditLog
from core.kg_authority_router import KGWriteRouter
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
)
from core.knowledge_state import KnowledgeState
from core.memory_promotion_router import MemoryPromotionRouter
from core.truth_engine import TruthEngine
from models.state import TruthValue

# ── L1/L4 — information != knowledge ─────────────────────────────────────────

def test_information_never_becomes_knowledge_until_validated():
    """Un candidato estratto (source web) resta pending e non scrive nel KG."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    c = kae.submit_candidate(
        "Python", "is_a", "linguaggio",
        source="web:https://ex.it/1", extraction_confidence=0.9,
    )
    assert c is not None
    assert c.state == STATE_PENDING
    assert c.state != STATE_VALIDATED
    assert len(kg.nodes) == 0 and len(kg.edges) == 0


def test_high_confidence_alone_is_not_validation():
    """Confidence alta non equivale a validation (INVARIANTE 3)."""
    ks = KnowledgeState(domain="tech")
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state=STATE_PENDING,
        has_provenance=True, kg_verified=True,
    ) is False
    # anche candidato validated + KG senza provenance -> blocco
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=False, kg_verified=True,
    ) is False
    # senza KG verificato -> blocco
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=True, kg_verified=False,
    ) is False


def test_memory_and_confidence_never_alone_consolidate():
    """Memoria e confidence da sole non producono consolidamento."""
    ks = KnowledgeState(domain="tech")
    assert ks.consolidation_write_allowed(
        candidate_id=None, has_provenance=True, kg_verified=True,
    ) is False


# ── L7 — KG write authority ──────────────────────────────────────────────────

def test_kg_write_outside_kae_context_raises():
    """Write diretto al KG fuori da authorized_write("knowledge_acquisition_engine") -> PermissionError."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    assert kae is not None
    with pytest.raises(PermissionError):
        kg.add_node(
            label="Python", node_type="concept",
            embedding=None, description="d", confidence=0.9, source="manual",
        )
    assert len(kg.nodes) == 0


def test_kg_write_allowed_only_inside_authorized_context():
    kg = EnhancedKnowledgeGraph()
    KnowledgeAcquisitionEngine(knowledge_graph=kg)
    with authorized_write("knowledge_acquisition_engine"):
        nid = kg.add_node(
            label="Python", node_type="concept",
            embedding=None, description="d", confidence=0.9, source="kae",
        )
    assert nid is not None
    assert len(kg.nodes) == 1


def test_knowledge_state_gate_all_or_nothing():
    """KnowledgeState e' l'autorita' del consolidamento: serve catena completa."""
    ks = KnowledgeState(domain="tech")
    full = dict(
        candidate_id="c1", candidate_state="validated",
        has_provenance=True, kg_verified=True,
    )
    assert ks.consolidation_write_allowed(**full) is True
    for key in ("candidate_id", "candidate_state", "has_provenance", "kg_verified"):
        broken = dict(full)
        broken[key] = None if key.endswith("id") or key.endswith("state") else False
        assert ks.consolidation_write_allowed(**broken) is False


# ── L6/L7 — KG authority router (FASE 5.14) ─────────────────────────────────

def test_kg_authority_router_flag_off_preserves_legacy():
    """FLAG OFF: il router lascia passare come il comportamento legacy."""
    audit = KGAuthorityAuditLog()
    router = KGWriteRouter(enabled=False, audit=audit)
    dec = router.write_allowed(candidate_id=None, kae_context=False)
    assert dec.allowed is True
    assert dec.mode == "legacy"
    assert len(audit.as_dicts()) == 1


def test_kg_authority_router_flag_on_requires_chain():
    """FLAG ON: senza catena completa la write e' bloccata, mai unknown->auto."""
    audit = KGAuthorityAuditLog()
    router = KGWriteRouter(enabled=True, audit=audit)
    dec = router.write_allowed(candidate_id="c1", kae_context=False)
    assert dec.allowed is False
    assert "missing" in dec.block_reason
    # confidence da sola non sblocca MAI
    dec = router.write_allowed(candidate_id="c1", confidence=0.99)
    assert dec.allowed is False
    # catena completa -> autorizzato
    dec = router.write_allowed(
        candidate_id="c1", validation_status="validated",
        kae_context=True, provenance=object(), verified_rule=object(),
    )
    assert dec.allowed is True
    assert dec.mode == "knowledge"


# ── L9 — Memory promotion authority (FASE 5.15) ──────────────────────────────

def test_memory_promotion_flag_off_preserves_legacy():
    audit = MemoryAuthorityAuditLog()
    router = MemoryPromotionRouter(enabled=False, audit=audit)
    dec = router.promotion_allowed(confidence=0.9, verified=True)
    assert dec.allowed is True
    assert dec.mode == "legacy"


def test_memory_promotion_flag_on_requires_full_chain():
    """Confidence/verified da soli non promuovono; serve la chain completa."""
    audit = MemoryAuthorityAuditLog()
    router = MemoryPromotionRouter(enabled=True, audit=audit)
    dec = router.promotion_allowed(confidence=0.9, verified=True)
    assert dec.allowed is False
    assert "missing" in dec.block_reason
    dec = router.promotion_allowed(
        candidate_id="c1", validation_status="validated",
        kae_consolidation=True, provenance=object(),
        kg_verified=True, knowledge_state_updated=True,
    )
    assert dec.allowed is True
    assert dec.mode == "knowledge"


# ── Pipeline WEB — dedup e contenuto modificato ──────────────────────────────

def test_web_duplicate_content_folded_not_duplicated():
    """Stesso URL + stesso contenuto -> duplicato (fold, non nuova evidenza)."""
    store = CandidateKnowledgeStore()
    c1 = store.add(CandidateKnowledge(
        subject="acqua", predicate="freezes", object="0 gradi",
        source="web:https://ex.it/1", evidence=["v1"],
    ))
    eq = store.find_equivalent("acqua", "freezes", "0 gradi", url="https://ex.it/1")
    assert eq is not None and eq.id == c1.id
    store.touch(c1.id)
    assert c1.access_count == 2
    assert store.total() == 1


def test_web_modified_content_is_new_evidence():
    """Stesso URL + contenuto modificato -> nuova evidenza, non duplicato."""
    store = CandidateKnowledgeStore()
    c1 = store.add(CandidateKnowledge(
        subject="acqua", predicate="freezes", object="0 gradi",
        source="web:https://ex.it/1",
    ))
    c2 = store.add(CandidateKnowledge(
        subject="acqua", predicate="freezes", object="-10 gradi",
        source="web:https://ex.it/1",
    ))
    assert c2.id != c1.id
    assert store.find_equivalent("acqua", "freezes", "-10 gradi",
                                 url="https://ex.it/1").id == c2.id
    assert store.total() == 2


# ── Audit — append-only e senza contenuto ────────────────────────────────────

def test_audit_append_only_and_stores_hash_not_content():
    audit = KGAuthorityAuditLog()
    audit.record(component="kg", operation="write", decision="blocked",
                 document="SEGRETO: documento privato del candidato")
    first = audit.as_dicts()
    audit.record(component="kg", operation="write", decision="allowed",
                 document="altro contenuto")
    after = audit.as_dicts()
    assert len(after) == 2
    assert after[0] == first[0], "l'audit deve essere append-only e immutabile"
    payload = " ".join(str(e) for e in after)
    assert "SEGRETO" not in payload
    assert "documento privato" not in payload
    assert all((e.get("hash") or "").isalnum() for e in after)


# ── Retrieval — insufficient evidence, mai inventare ─────────────────────────

def test_insufficient_evidence_is_not_invented():
    te = TruthEngine()
    te.statements["s_no_evidence"] = TruthValue()  # nessuna evidenza
    assert te.resolve_uncertainty("s_no_evidence") == "insufficient_evidence"
    # una dichiarazione mai registrata -> unknown, nessuna invenzione
    assert te.resolve_uncertainty("never_seen") == "unknown"
    assert te.get_truth("never_seen") is None


# ── Evoluzione — state(t) -> state(t+1) tracciabile e senza perdite ─────────

def test_state_t_to_state_t_plus_1_traceable_no_loss():
    store = CandidateKnowledgeStore()
    s0 = store.stats()
    c = store.add(CandidateKnowledge(
        subject="a", predicate="property_of", object="b", source="web:x",
    ))
    s1 = store.stats()
    assert s1["total"] == s0["total"] + 1
    assert store.get(c.id) is not None, "no data loss"
    store.update_state(c.id, STATE_VALIDATED, reason="catena verificata")
    after = store.get(c.id)
    assert after.state == STATE_VALIDATED
    assert after.validated_at is not None
    assert store.stats()["total"] == s1["total"]
