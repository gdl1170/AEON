"""FASE 5.14 — KG Authority Migration tests.

Migrazione dell'ultima classe di bypass aperta: le scritture dirette sul
Knowledge Graph fuori dalla Knowledge Acquisition Engine operate da
``semantic_learning_layer`` (``_w_node`` / ``_w_edge``) e da
``cognitive_learning_controller`` (``_update_ontology`` /
``_handle_contradiction``).

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = OFF (default)
        → comportamento legacy byte-identico: il router inoltra alle
          low-level ingestion esattamente come a HEAD (il write guard del KG
          si applica in modo invariato).

    KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED = ON
        → la scrittura è eseguita SOLO dentro ``authorized_write("knowledge_acquisition_engine")`` E con la
          catena verificata completa: candidate id → ValidationPipeline
          VALIDATED → contesto KAE → provenance → verified rule. Senza catena
          la scrittura è bloccata (allowed=False + block_reason): mai scritta,
          mai persa, mai promossa.

Garanzie sotto test: rollback immediato, gate a 5 requisiti, catena reale,
adapter per componente, integrazione sui due componenti, safety gate, metriche,
audit log append-only (mai contenuti documento) e report read-only.
"""
from __future__ import annotations

import os
import time
import uuid

import numpy as np
import pytest

from core import fase514 as f
from core.cognitive_knowledge_router import CognitiveKnowledgeRouter
from core.cognitive_learning_controller import CognitiveLearningController
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem, KnowledgeStatus
from core.kg_authority_router import (
    ENV_KG_AUTHORITY,
    MODE_KNOWLEDGE,
    MODE_LEGACY,
    VALIDATED_STATUS,
    KGWriteDecision,
    KGWriteRouter,
    is_kg_authority_enabled,
)
from core.semantic_knowledge_router import SemanticKnowledgeRouter
from core.semantic_learning_layer import SemanticLearningLayer
from models.state import CognitiveKnowledgeState


@pytest.fixture(autouse=True)
def _clean_flag_env():
    os.environ.pop(ENV_KG_AUTHORITY, None)
    yield
    os.environ.pop(ENV_KG_AUTHORITY, None)


def _router(on: bool) -> KGWriteRouter:
    return KGWriteRouter(enabled=on)


def _embed(_text: str) -> np.ndarray:
    return np.zeros(8)


def _gate_evidence(**overrides) -> dict:
    base = {
        "candidate_id": "cand_kg_1",
        "validation_status": VALIDATED_STATUS,
        "kae_context": True,
        "provenance": {"source_id": "src_kg_1"},
        "verified_rule": True,
    }
    base.update(overrides)
    return base


def _validated_result():
    from models.cmc_models import KnowledgeOperation, ValidationResult

    return ValidationResult(operation=KnowledgeOperation.CONFIRM, status=VALIDATED_STATUS)


def _kg() -> EnhancedKnowledgeGraph:
    return EnhancedKnowledgeGraph()


def _item(content: str = "Python programming language", confidence: float = 0.9) -> KnowledgeItem:
    return KnowledgeItem(
        id=str(uuid.uuid4())[:8],
        content=content,
        embedding=np.zeros(8),
        confidence=confidence,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=0,
        source="test",
        verified=False,
        status=KnowledgeStatus.UNCERTAIN,
        knowledge_state="hypothesis",
    )


class _FakeOntology:
    def __init__(self):
        self.added = []

    def add_concept(self, name, concept_type, embedding, confidence):
        self.added.append({"name": name, "type": concept_type, "confidence": confidence})
        return {"name": name}


def _cognitive(
    on: bool,
    evidence: bool = True,
    kg=None,
    mem=None,
    ont=None,
) -> CognitiveLearningController:
    kg = kg if kg is not None else _kg()
    mem = mem if mem is not None else EvolutionaryMemory()
    ctrl = CognitiveLearningController(
        knowledge_graph=kg,
        memory=mem,
        ontology_engine=ont if ont is not None else _FakeOntology(),
        kg_router=_router(on),
    )
    if evidence:
        ctrl.set_kg_authority_evidence(**_gate_evidence())
    return ctrl


# ═════════════════════════════════════════════════════════════════════════════
# A — Feature flag
# ═════════════════════════════════════════════════════════════════════════════
def test_flag_default_off():
    assert is_kg_authority_enabled() is False


def test_flag_off_env_unknown_values():
    for raw in ("", "0", "false", "no", "off", "random"):
        os.environ[ENV_KG_AUTHORITY] = raw
        assert is_kg_authority_enabled() is False, raw


def test_flag_on_env_true_values():
    for raw in ("1", "true", "yes", "on", "TRUE"):
        os.environ[ENV_KG_AUTHORITY] = raw
        assert is_kg_authority_enabled() is True, raw


def test_router_mode_mapping():
    assert _router(False).mode() == MODE_LEGACY
    assert _router(True).mode() == MODE_KNOWLEDGE
    assert _router(False).is_enabled() is False
    assert _router(True).is_enabled() is True


def test_flag_off_gate_skipped_returns_legacy_decision():
    r = _router(False)
    d = r.write_allowed()
    assert d.allowed is True
    assert d.mode == MODE_LEGACY
    assert d.block_reason == ""
    assert d.classification == f.CLASS_LEGACY_BYPASS


# ═════════════════════════════════════════════════════════════════════════════
# B — KG write gate (5 requisiti)
# ═════════════════════════════════════════════════════════════════════════════
def test_no_write_without_candidate():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(candidate_id=None))
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_no_write_without_validation():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(validation_status=None, validation_result=None))
    assert d.allowed is False
    assert "missing_validation_result" in d.block_reason


def test_no_write_without_kae_context():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(kae_context=False))
    assert d.allowed is False
    assert "missing_kae_context" in d.block_reason


def test_no_write_without_provenance():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(provenance=None))
    assert d.allowed is False
    assert "missing_provenance" in d.block_reason


def test_no_write_without_verified_rule():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(verified_rule=False))
    assert d.allowed is False
    assert "missing_verified_rule" in d.block_reason


def test_no_write_with_validation_not_validated():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(validation_status="pending"))
    assert d.allowed is False
    assert "validation_status_not_validated" in d.block_reason


def test_no_write_with_confidence_only():
    r = _router(on=True)
    d = r.write_allowed(confidence=0.99)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_gate_requires_all_evidence_legacy_skips_gate():
    r = _router(on=True)
    assert r.write_allowed(**_gate_evidence()).allowed is True
    legacy = _router(on=False)
    assert legacy.write_allowed().allowed is True


def test_block_reason_is_explicit():
    r = _router(on=True)
    d = r.write_allowed()
    assert isinstance(d, KGWriteDecision)
    assert d.allowed is False
    for part in ("missing_candidate", "missing_validation_result",
                 "validation_status_not_validated", "missing_kae_context",
                 "missing_provenance", "missing_verified_rule"):
        assert part in d.block_reason
    assert d.classification == f.CLASS_BLOCKED


def test_gate_accepts_real_validation_result_object():
    r = _router(on=True)
    d = r.write_allowed(**_gate_evidence(validation_result=_validated_result(),
                                         validation_status=None))
    assert d.allowed is True


# ═════════════════════════════════════════════════════════════════════════════
# C — Router write_node / write_edge
# ═════════════════════════════════════════════════════════════════════════════
def test_write_node_legacy_raises_guard_violation():
    # OFF = legacy byte-identico: la scrittura fuori da authorized_write("knowledge_acquisition_engine")
    # solleva esattamente come a HEAD (write guard del KG invariato).
    kg = _kg()
    r = _router(False)
    with pytest.raises(PermissionError):
        r.write_node(kg=kg, label="Python", embed_fn=_embed, source="test")
    assert "Python" not in [n.label for n in kg.nodes.values()]


def test_write_node_on_blocks_without_chain():
    kg = _kg()
    r = _router(True)
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="test")
    assert out["allowed"] is False
    assert out["node_id"] is None
    assert "missing_candidate" in out["block_reason"]
    assert len(kg.nodes) == 0


def test_write_node_on_writes_with_chain():
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="test")
    assert out["allowed"] is True
    assert out["mode"] == MODE_KNOWLEDGE
    node = kg.find_node("Python")
    assert node is not None
    assert node.id == out["node_id"]


def test_write_edge_legacy_raises_guard_violation():
    kg = _kg()
    r = _router(False)
    with pytest.raises(PermissionError):
        r.write_edge(kg=kg, source_label="Python", target_label="Django",
                     predicate="supports", source="test")
    assert len(kg.edges) == 0


def test_write_edge_on_blocks_without_chain():
    kg = _kg()
    r = _router(True)
    out = r.write_edge(kg=kg, source_label="Python", target_label="Django",
                       predicate="supports", source="test")
    assert out["allowed"] is False
    assert out["edge_id"] is None
    assert len(kg.edges) == 0


def test_write_edge_on_writes_with_chain():
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    out = r.write_edge(kg=kg, source_label="Python", target_label="Django",
                       predicate="supports", embed_fn=_embed, source="test")
    assert out["allowed"] is True
    edge = next((e for e in kg.edges if e.id == out["edge_id"]), None)
    assert edge is not None
    assert edge.relation_type == "supports"


def test_write_node_gate_evidence_prefers_per_call():
    kg = _kg()
    r = _router(True)
    r.set_evidence(candidate_id="stale", validation_status="pending",
                   kae_context=True, provenance={}, verified_rule=False)
    out = r.write_node(
        kg=kg, label="Python", embed_fn=_embed, source="test",
        gate_evidence=_gate_evidence(),
    )
    assert out["allowed"] is True
    assert kg.find_node("Python") is not None


def test_write_node_clear_evidence_blocks():
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    r.clear_evidence()
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="test")
    assert out["allowed"] is False
    assert out["node_id"] is None


# ═════════════════════════════════════════════════════════════════════════════
# D — Catena completa reale
# ═════════════════════════════════════════════════════════════════════════════
def _real_chain():
    """Estrazione → CandidateStore → ValidationPipeline → KAE → KG verified
    → KnowledgeState. Restituisce l'evidenza per il router."""
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
    from core.knowledge_extraction import extract_knowledge, submit_extracted_knowledge
    from core.knowledge_state import KnowledgeStateBuilder

    doc = (
        "Python is a high-level programming language. "
        "Python supports object-oriented programming. "
        "Django is a web framework. "
        "Pandas is a data analysis library for Python."
    )
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    res = extract_knowledge(doc, source="file:chain.txt")
    sub = submit_extracted_knowledge(
        acquisition=kae, result=res, source="file:chain.txt",
        context="chain", confidence_bonus=0.2,
    )
    validated = [cid for cid in sub["candidate_ids"]
                 if kae.validate_candidate(cid) == VALIDATED_STATUS]
    ks = KnowledgeStateBuilder.build(
        domain="python", candidate_store=kae.candidates, knowledge_graph=kg,
    )
    return {
        "kg": kg,
        "kae": kae,
        "candidate_id": validated[0] if validated else None,
        "validated_count": len(validated),
        "kg_verified": KnowledgeStateBuilder._n_validated_relations(kg) > 0,
        "knowledge_state_updated": ks.consolidation > 0.0,
        "provenance": {"source_id": "chain"},
    }


def _chain_evidence(chain: dict, **overrides) -> dict:
    base = {
        "candidate_id": chain["candidate_id"],
        "validation_status": VALIDATED_STATUS,
        "kae_context": True,
        "provenance": chain["provenance"],
        "verified_rule": chain["kg_verified"],
    }
    base.update(overrides)
    return base


def test_chain_evidence_allows_write():
    chain = _real_chain()
    assert chain["validated_count"] >= 1
    assert chain["kg_verified"] is True
    assert chain["knowledge_state_updated"] is True
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_chain_evidence(chain))
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="chain")
    assert out["allowed"] is True
    assert kg.find_node("Python") is not None


def test_chain_missing_validation_blocks():
    chain = _real_chain()
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_chain_evidence(chain, validation_status="pending"))
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="chain")
    assert out["allowed"] is False
    assert "validation_status_not_validated" in out["block_reason"]
    assert len(kg.nodes) == 0


def test_chain_missing_kg_verification_blocks():
    chain = _real_chain()
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_chain_evidence(chain, verified_rule=False))
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="chain")
    assert out["allowed"] is False
    assert "missing_verified_rule" in out["block_reason"]
    assert len(kg.nodes) == 0


def test_chain_missing_kae_context_blocks():
    chain = _real_chain()
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_chain_evidence(chain, kae_context=False))
    out = r.write_node(kg=kg, label="Python", embed_fn=_embed, source="chain")
    assert out["allowed"] is False
    assert "missing_kae_context" in out["block_reason"]


def test_chain_missing_provenance_blocks():
    chain = _real_chain()
    kg = _kg()
    r = _router(True)
    r.set_evidence(**_chain_evidence(chain, provenance=None))
    out = r.write_edge(kg=kg, source_label="Python", target_label="Django",
                       predicate="supports", embed_fn=_embed, source="chain")
    assert out["allowed"] is False
    assert "missing_provenance" in out["block_reason"]


# ═════════════════════════════════════════════════════════════════════════════
# E — Adapter per componente
# ═════════════════════════════════════════════════════════════════════════════
def test_semantic_adapter_component_and_writes():
    adapter = SemanticKnowledgeRouter(enabled=True)
    assert adapter.COMPONENT == "semantic_learning_layer"
    kg = _kg()
    adapter.set_evidence(**_gate_evidence())
    out = adapter.write_node(kg=kg, label="Python", embed_fn=_embed, source="t")
    assert out["allowed"] is True
    assert out["mode"] == MODE_KNOWLEDGE
    assert kg.find_node("Python") is not None
    out2 = adapter.write_edge(
        kg=kg, source_label="Python", target_label="Django",
        predicate="supports", embed_fn=_embed, source="t",
    )
    assert out2["allowed"] is True


def test_cognitive_adapter_component_and_writes():
    adapter = CognitiveKnowledgeRouter(enabled=True)
    assert adapter.COMPONENT == "cognitive_learning_controller"
    kg = _kg()
    adapter.set_evidence(**_gate_evidence())
    out = adapter.write_node(kg=kg, label="Python", embed_fn=_embed, source="t")
    assert out["allowed"] is True
    assert kg.find_node("Python") is not None


def test_adapter_modes():
    assert SemanticKnowledgeRouter(enabled=False).mode() == MODE_LEGACY
    assert SemanticKnowledgeRouter(enabled=True).mode() == MODE_KNOWLEDGE
    assert CognitiveKnowledgeRouter(enabled=False).is_enabled() is False
    assert CognitiveKnowledgeRouter(enabled=True).is_enabled() is True


def test_adapter_write_allowed_off():
    a = SemanticKnowledgeRouter(enabled=False)
    d = a.write_allowed()
    assert d.allowed is True
    assert d.mode == MODE_LEGACY


def test_adapter_write_allowed_on_blocked():
    a = SemanticKnowledgeRouter(enabled=True)
    d = a.write_allowed()
    assert d.allowed is False
    assert d.classification == f.CLASS_BLOCKED


def test_adapter_write_allowed_on_authorized():
    a = SemanticKnowledgeRouter(enabled=True)
    d = a.write_allowed(**_gate_evidence())
    assert d.allowed is True
    assert d.classification == f.CLASS_AUTHORIZED


# ═════════════════════════════════════════════════════════════════════════════
# F — Integrazione SemanticLearningLayer
# ═════════════════════════════════════════════════════════════════════════════
def _semantic(on: bool, evidence: bool = True) -> SemanticLearningLayer:
    kg = _kg()
    layer = SemanticLearningLayer(
        knowledge_graph=kg,
        embed_fn=_embed,
        kg_router=_router(on),
    )
    if evidence:
        layer.set_kg_authority_evidence(**_gate_evidence())
    return layer


def test_semantic_legacy_write_guard_preserved():
    # FASE 5.14: il layer semantico è un percorso di acquisizione legittimo —
    # il suo helper interno _w_node entra in authorized_write("knowledge_acquisition_engine"), quindi la
    # scrittura riesce. La guardia resta invece attiva sul KG standalone:
    # una mutazione diretta fuori dal contesto KAE solleva ancora.
    kg = _kg()
    layer = SemanticLearningLayer(knowledge_graph=kg, embed_fn=_embed)
    nid = layer._w_node("Python", source="test")
    assert nid is not None
    assert kg.find_node("Python") is not None
    with pytest.raises(PermissionError):
        kg.add_node("Go", node_type="concept", source="test")
    assert kg.find_node("Go") is None


def test_semantic_on_blocks_without_chain():
    layer = _semantic(on=True, evidence=False)
    nid = layer._w_node("Python", source="test")
    assert nid is None
    assert layer._kg.find_node("Python") is None


def test_semantic_on_writes_with_chain():
    layer = _semantic(on=True, evidence=True)
    nid = layer._w_node("Python", node_type="language", confidence=0.8,
                        source="test", description="Linguaggio")
    assert nid is not None
    node = layer._kg.find_node("Python")
    assert node is not None
    assert node.node_type == "language"


def test_semantic_edge_blocks_without_chain():
    kg = _kg()
    layer = SemanticLearningLayer(
        knowledge_graph=kg, embed_fn=_embed, kg_router=_router(True))
    nid = layer._w_node("Python", source="test")  # no evidence → blocked
    assert nid is None
    eid = layer._w_edge("Python", "Django", "supports", source="test")
    assert eid is None
    assert len(kg.edges) == 0


def test_semantic_edge_writes_with_chain():
    layer = _semantic(on=True, evidence=True)
    nid = layer._w_node("Python", source="test")
    assert nid is not None
    eid = layer._w_edge("Python", "Django", "supports", source="test")
    assert eid is not None
    edge = next((e for e in layer._kg.edges if e.id == eid), None)
    assert edge is not None
    assert edge.relation_type == "supports"


def test_semantic_evidence_clear_blocks_writes():
    layer = _semantic(on=True, evidence=True)
    assert layer._w_node("Python", source="test") is not None
    layer.clear_kg_authority_evidence()
    nid = layer._w_node("Django", source="test")
    assert nid is None
    assert layer._kg.find_node("Django") is None


# ═════════════════════════════════════════════════════════════════════════════
# G — Integrazione CognitiveLearningController
# ═════════════════════════════════════════════════════════════════════════════
_HYP = CognitiveKnowledgeState.HYPOTHESIS


def test_cognitive_legacy_kg_write_blocked_by_guard():
    # OFF = legacy byte-identico: la scrittura è rifiutata dal write guard e
    # inghiottita dal try/except (nessun nodo entra nel KG).
    kg = _kg()
    ctrl = _cognitive(on=False)
    ctrl._update_ontology(_item(), _HYP)
    assert kg.find_node("Python programming language") is None


def test_cognitive_on_blocks_without_chain():
    kg = _kg()
    ctrl = _cognitive(on=True, evidence=False, kg=kg)
    ctrl._update_ontology(_item(), _HYP)
    assert kg.find_node("Python programming language") is None


def test_cognitive_on_writes_with_chain():
    kg = _kg()
    ctrl = _cognitive(on=True, evidence=True, kg=kg)
    ctrl._update_ontology(_item(), _HYP)
    node = kg.find_node("Python programming language")
    assert node is not None


def test_cognitive_contradiction_blocks_without_chain():
    kg = _kg()
    # Inserisci i nodi esistenti via KAE per la risoluzione dei label.
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    assert kae.ingest_node("Python", node_type="language", source="seed") is not None
    assert kae.ingest_node("Django", node_type="library", source="seed") is not None
    ctrl = _cognitive(on=True, evidence=False, kg=kg)
    existing = _item(content="Django is a full framework", confidence=0.95)
    incoming = _item(content="Python is a simple language", confidence=0.9)
    conflict = {"type": "high_confidence_overlap", "existing": existing,
                "similarity": 0.9}
    ctrl._handle_conflict(incoming, conflict)
    contradicts = [e for e in kg.edges if e.relation_type == "contradicts"]
    assert contradicts == []


def test_cognitive_contradiction_writes_with_chain():
    kg = _kg()
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    assert kae.ingest_node("Python", node_type="language", source="seed") is not None
    assert kae.ingest_node("Django", node_type="library", source="seed") is not None
    ctrl = _cognitive(on=True, evidence=True, kg=kg)
    existing = _item(content="Django is a full framework", confidence=0.95)
    incoming = _item(content="Python is a simple language", confidence=0.9)
    conflict = {"type": "high_confidence_overlap", "existing": existing,
                "similarity": 0.9}
    ctrl._handle_conflict(incoming, conflict)
    contradicts = [e for e in kg.edges if e.relation_type == "contradicts"]
    assert len(contradicts) == 1


def test_cognitive_evidence_injection_and_clear():
    kg = _kg()
    ctrl = _cognitive(on=True, evidence=True, kg=kg)
    assert ctrl._kg_router.gate_evidence()["candidate_id"] == "cand_kg_1"
    ctrl.clear_kg_authority_evidence()
    assert ctrl._kg_router.gate_evidence() == {}
    ctrl._update_ontology(_item(), _HYP)
    assert kg.find_node("Python programming language") is None


# ═════════════════════════════════════════════════════════════════════════════
# H — Safety gate
# ═════════════════════════════════════════════════════════════════════════════
def test_safety_gate_default_legacy():
    gate = f.KGAuthoritySafetyGate()
    assert gate.mode == f.MODE_LEGACY
    assert gate.readiness()["mode"] == f.MODE_LEGACY
    assert gate.readiness()["activation_ready"] is False


def test_safety_gate_flag_off_stays_legacy():
    gate = f.KGAuthoritySafetyGate()
    mode = gate.evaluate(rollback_test_passed=True, flag_enabled=False)
    assert mode == f.MODE_LEGACY
    assert gate.readiness()["mode"] == f.MODE_LEGACY


def test_safety_gate_pilot_when_safe_and_flag_on():
    gate = f.KGAuthoritySafetyGate()
    mode = gate.evaluate(rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_PILOT
    assert gate.blocking_reasons == []


def test_safety_gate_block_on_unsafe_writes():
    gate = f.KGAuthoritySafetyGate()
    mode = gate.evaluate(
        unsafe_write_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "unsafe_writes_present" in gate.blocking_reasons


def test_safety_gate_block_on_missing_validation():
    gate = f.KGAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_validation_count=2, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_validation" in gate.blocking_reasons


def test_safety_gate_rollback_required():
    gate = f.KGAuthoritySafetyGate()
    mode = gate.evaluate(
        flag_enabled=True, rollback_test_passed=False)
    assert mode == f.MODE_BLOCK
    assert "rollback_test_not_passed" in gate.blocking_reasons


def test_safety_gate_request_shadow_and_pilot_only():
    gate = f.KGAuthoritySafetyGate()
    assert gate.request(f.MODE_SHADOW) == f.MODE_SHADOW
    fresh = f.KGAuthoritySafetyGate()
    assert fresh.request(f.MODE_PILOT) == f.MODE_PILOT
    fresh2 = f.KGAuthoritySafetyGate()
    assert fresh2.request(f.MODE_BLOCK) == f.MODE_LEGACY


def test_safety_gate_derived_from_report_flag_off_legacy():
    mode, reasons = f.evaluate_kg_authority_gate_from_report(
        flag_enabled=False, rollback_test_passed=True)
    assert mode == f.MODE_LEGACY


# ═════════════════════════════════════════════════════════════════════════════
# I — Metriche
# ═════════════════════════════════════════════════════════════════════════════
def test_metrics_initial():
    m = f.KGAuthorityMetrics()
    assert m.total_attempts == 0
    assert m.to_dict()["allowed_writes"] == 0


def test_metrics_legacy_records_attempt():
    m = f.KGAuthorityMetrics()
    m.record_attempt(allowed=True, legacy=True)
    assert m.total_attempts == 1
    assert m.legacy_writes_detected == 1
    assert m.allowed_writes == 0


def test_metrics_blocked_counts_missing_elements():
    m = f.KGAuthorityMetrics()
    m.record_attempt(allowed=False, legacy=False,
                     block_reason="missing_candidate; missing_validation_result; "
                                  "missing_provenance; missing_kae_context")
    assert m.total_attempts == 1
    assert m.blocked_writes == 1
    assert m.missing_validation == 1
    assert m.missing_provenance == 1
    assert m.missing_KAE_context == 1


def test_metrics_allowed_counts():
    m = f.KGAuthorityMetrics()
    m.record_attempt(allowed=True, legacy=False)
    assert m.allowed_writes == 1
    assert m.blocked_writes == 0


def test_router_records_metrics():
    m = f.KGAuthorityMetrics()
    r = KGWriteRouter(enabled=True, metrics=m)
    r.write_allowed()
    r.write_allowed(**_gate_evidence())
    assert m.total_attempts == 2
    assert m.blocked_writes == 1
    assert m.allowed_writes == 1


# ═════════════════════════════════════════════════════════════════════════════
# J — Audit log append-only
# ═════════════════════════════════════════════════════════════════════════════
def test_audit_log_append_only():
    log = f.KGAuthorityAuditLog()
    log.record(component="semantic_learning_layer", operation="_w_node",
               decision="blocked", reason="missing_candidate")
    log.record(component="cognitive_learning_controller", operation="_update_ontology",
               decision="allowed")
    assert log.count() == 2
    before = [e.to_dict() for e in log.events()]
    log.record(component="x", operation="y", decision="blocked")
    after = [e.to_dict() for e in log.events()]
    assert after[:2] == before
    assert after[2]["decision"] == "blocked"


def test_audit_log_never_stores_document_content():
    log = f.KGAuthorityAuditLog()
    log.record(component="semantic_learning_layer", operation="_w_node",
               decision="blocked", document="Python is a high-level language")
    serialized = str(log.as_dicts())
    assert "high-level" not in serialized
    event = log.events()[0]
    assert event.hash == f._content_hash("Python is a high-level language")


def test_audit_event_fields_present():
    log = f.KGAuthorityAuditLog()
    ev = log.record(component="c", operation="write_node", decision="blocked",
                    reason="missing_provenance", mode=MODE_KNOWLEDGE,
                    classification=f.CLASS_BLOCKED)
    d = ev.to_dict()
    for key in ("timestamp", "component", "operation", "decision",
                "reason", "hash", "mode", "classification"):
        assert key in d
    assert d["reason"] == "missing_provenance"


def test_router_records_audit_events():
    audit = f.KGAuthorityAuditLog()
    r = KGWriteRouter(enabled=True, audit=audit)
    r.write_allowed(component="semantic_learning_layer", operation="_w_node")
    assert audit.count() == 1
    assert audit.events()[0].component == "semantic_learning_layer"
    assert audit.events()[0].decision == "blocked"
    assert audit.events()[0].classification == f.CLASS_BLOCKED


def test_audit_log_never_reorders():
    log = f.KGAuthorityAuditLog()
    for i in range(10):
        log.record(component="c", operation=f"op{i}", decision="blocked")
    events = log.events()
    assert [e.operation for e in events] == [f"op{i}" for i in range(10)]


# ═════════════════════════════════════════════════════════════════════════════
# K — Report read-only
# ═════════════════════════════════════════════════════════════════════════════
def _snapshot_targets() -> dict:
    return {
        "semantic": (f._repo_root() / "backend/core/semantic_learning_layer.py").read_text(),
        "cognitive": (f._repo_root() / "backend/core/cognitive_learning_controller.py").read_text(),
    }


def test_report_audits_all_known_sites():
    report = f.build_kg_write_authority_report()
    assert len(report) == 4
    sources = {(r.source_component, r.write_method) for r in report}
    assert sources == {
        ("semantic_learning_layer", "_w_node"),
        ("semantic_learning_layer", "_w_edge"),
        ("cognitive_learning_controller", "_update_ontology"),
        ("cognitive_learning_controller", "_handle_contradiction"),
    }
    assert all(r.write_type == f.WT_KG_OUTSIDE_KAE for r in report)


def test_report_classifications_authorized_after_migration():
    report = f.build_kg_write_authority_report()
    assert all(r.classification == f.CLASS_AUTHORIZED for r in report)


def test_report_fields_shape():
    report = f.build_kg_write_authority_report()
    for r in report:
        d = r.to_dict()
        for key in ("source_component", "write_method", "write_type",
                    "has_candidate", "has_validation", "has_KAE_context",
                    "has_provenance", "has_verified_rule", "classification"):
            assert key in d
        assert d["classification"] in f.ALL_CLASSIFICATIONS


def test_report_no_document_content():
    report = f.build_kg_write_authority_report()
    serialized = str([r.to_dict() for r in report])
    assert "high-level" not in serialized
    assert "Django framework" not in serialized


def test_report_read_only_never_modifies_source_files():
    before = _snapshot_targets()
    f.build_kg_write_authority_report()
    f.kg_write_bypass_open()
    after = _snapshot_targets()
    assert before == after
    assert "_kg_router" in before["semantic"]
    assert "return safe_add_node(" not in before["semantic"]
    assert "_kg_router" in before["cognitive"]


def test_kg_write_bypass_open_false_after_migration():
    assert f.kg_write_bypass_open() is False


def test_classify_write_attempt_mapping():
    assert f.classify_write_attempt(enabled=False, allowed=True) == f.CLASS_LEGACY_BYPASS
    assert f.classify_write_attempt(enabled=True, allowed=False,
                                    block_reason="missing_candidate") == f.CLASS_BLOCKED
    assert f.classify_write_attempt(enabled=True, allowed=True) == f.CLASS_AUTHORIZED
    assert f.classify_write_attempt(enabled=True, allowed=True,
                                    direct_write=True) == f.CLASS_LEGACY_BYPASS


def test_router_classify_attempt_wrapper():
    from core.kg_authority_router import classify_attempt
    assert classify_attempt(enabled=True, allowed=False, block_reason="x") == f.CLASS_BLOCKED
    assert classify_attempt(enabled=False, allowed=True) == f.CLASS_LEGACY_BYPASS
