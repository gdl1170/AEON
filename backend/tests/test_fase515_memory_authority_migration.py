"""FASE 5.15 — Memory Promotion Authority Migration tests.

Migrazione delle promozioni di memoria fuori dalla catena verificata operate
da ``CognitiveMemoryController`` (promozione di stato in ``consolidate`` e
promozione di confidence in ``store``) e da ``EvolutionaryMemory``
(``store_experience_raw``, ``store_experience``, ``promote_to_consolidated`` e
``ConsolidatedMemory.consolidate`` / ``advanced_consolidation``).

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = OFF (default)
        → comportamento legacy byte-identico (soglie, verified-flag e
          consolidazioni automatiche invariate).

    KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED = ON
        → una promozione verso memoria consolidata / verificata è eseguita
          SOLO con la catena verificata completa: candidate id →
          ValidationPipeline VALIDATED → consolidazione KAE → KG verified →
          KnowledgeState updated. Senza catena la promozione è bloccata
          (allowed=False + block_reason): mai promossa, mai persa, mai
          cancellata.

Garanzie sotto test: rollback immediato, gate completo, catena reale, adapter
per componente, integrazione sui due componenti, safety gate, metriche, audit
log append-only (mai contenuti documento / memoria) e report read-only.
"""
from __future__ import annotations

import os
import time
import uuid

import numpy as np
import pytest

from core import fase515 as f
from core.cognitive_memory_controller import CognitiveMemoryController
from core.evolutionary_memory import (
    ConsolidatedMemory,
    EvolutionaryMemory,
    KnowledgeItem,
    KnowledgeStatus,
)
from core.evolutionary_memory_router import EvolutionaryMemoryRouter
from core.memory_consolidation_router import MemoryConsolidationRouter
from core.memory_promotion_router import (
    ENV_PROMOTION,
    MODE_KNOWLEDGE,
    MODE_LEGACY,
    VALIDATED_STATUS,
    MemoryPromotionDecision,
    MemoryPromotionRouter,
    is_memory_authority_enabled,
)
from models.cmc_models import MemoryType


@pytest.fixture(autouse=True)
def _clean_flag_env():
    os.environ.pop(ENV_PROMOTION, None)
    yield
    os.environ.pop(ENV_PROMOTION, None)


def _router(on: bool) -> MemoryPromotionRouter:
    return MemoryPromotionRouter(enabled=on)


def _embed(_text: str) -> np.ndarray:
    return np.zeros(8)


def _gate_evidence(**overrides) -> dict:
    base = {
        "candidate_id": "cand_mem_1",
        "validation_status": VALIDATED_STATUS,
        "kae_consolidation": True,
        "provenance": {"source_id": "src_mem_1"},
        "kg_verified": True,
        "knowledge_state_updated": True,
    }
    base.update(overrides)
    return base


def _validated_result():
    from models.cmc_models import KnowledgeOperation, ValidationResult

    return ValidationResult(operation=KnowledgeOperation.CONFIRM, status=VALIDATED_STATUS)


def _item(content: str = "python is a language", confidence: float = 0.9) -> KnowledgeItem:
    return KnowledgeItem(
        id=f"item_{uuid.uuid4().hex[:10]}",
        content=content,
        embedding=np.zeros(8),
        confidence=confidence,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source="test",
        verified=False,
        status=KnowledgeStatus.UNCERTAIN,
    )


def _chain_item(candidate: str = "cand_chain_1", **overrides) -> KnowledgeItem:
    it = _item()
    it.candidate_id = candidate
    it.validation_source = VALIDATED_STATUS
    it.provenance = {"source_id": "src_chain"}
    it.kg_verified = True
    it.knowledge_state_updated = True
    it.kae_consolidation = True
    for k, v in overrides.items():
        setattr(it, k, v)
    return it


def _cmc(router=None, evidence=None) -> CognitiveMemoryController:
    ctrl = CognitiveMemoryController(
        memory=EvolutionaryMemory(),
        ontology=None,
        procedural_memory=None,
        experience_engine=None,
        knowledge_validation=None,
        embed_fn=lambda x: np.zeros(64),
        memory_promotion_router=router,
    )
    if evidence:
        ctrl.set_promotion_evidence(**evidence)
    return ctrl


# ═════════════════════════════════════════════════════════════════════════════
# A — Feature flag
# ═════════════════════════════════════════════════════════════════════════════
def test_flag_default_off():
    assert is_memory_authority_enabled() is False


def test_flag_off_env_unknown_values():
    for raw in ("", "0", "false", "no", "off", "random"):
        os.environ[ENV_PROMOTION] = raw
        assert is_memory_authority_enabled() is False, raw


def test_flag_on_env_true_values():
    for raw in ("1", "true", "yes", "on", "TRUE"):
        os.environ[ENV_PROMOTION] = raw
        assert is_memory_authority_enabled() is True, raw


def test_router_mode_mapping():
    assert _router(False).mode() == MODE_LEGACY
    assert _router(True).mode() == MODE_KNOWLEDGE
    assert _router(False).is_enabled() is False
    assert _router(True).is_enabled() is True


def test_flag_off_gate_skipped_returns_legacy_decision():
    r = _router(False)
    d = r.promotion_allowed()
    assert d.allowed is True
    assert d.mode == MODE_LEGACY
    assert d.block_reason == ""
    assert d.classification == f.CLASS_LEGACY_ALLOWED


# ═════════════════════════════════════════════════════════════════════════════
# B — Memory promotion gate (catena completa)
# ═════════════════════════════════════════════════════════════════════════════
def test_no_promotion_without_candidate():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(candidate_id=None))
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_no_promotion_without_validation():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(validation_status=None, validation_result=None))
    assert d.allowed is False
    assert "missing_validation" in d.block_reason


def test_no_promotion_without_kae_consolidation():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(kae_consolidation=False))
    assert d.allowed is False
    assert "missing_kae_consolidation" in d.block_reason


def test_no_promotion_without_provenance():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(provenance=None))
    assert d.allowed is False
    assert "missing_provenance" in d.block_reason


def test_no_promotion_without_kg_verification():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(kg_verified=False))
    assert d.allowed is False
    assert "missing_KG_verification" in d.block_reason


def test_no_promotion_without_knowledge_state_update():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(knowledge_state_updated=False))
    assert d.allowed is False
    assert "missing_KnowledgeState_update" in d.block_reason


def test_no_promotion_with_validation_not_validated():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(validation_status="pending"))
    assert d.allowed is False
    assert "validation_status_not_validated" in d.block_reason


def test_no_promotion_with_confidence_only():
    r = _router(on=True)
    d = r.promotion_allowed(confidence=0.99)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_no_promotion_with_verified_only():
    r = _router(on=True)
    d = r.promotion_allowed(verified=True)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_gate_requires_all_evidence_legacy_skips_gate():
    r = _router(on=True)
    assert r.promotion_allowed(**_gate_evidence()).allowed is True
    legacy = _router(on=False)
    assert legacy.promotion_allowed().allowed is True


def test_block_reason_is_explicit():
    r = _router(on=True)
    d = r.promotion_allowed()
    assert isinstance(d, MemoryPromotionDecision)
    assert d.allowed is False
    for part in ("missing_candidate", "missing_validation",
                 "validation_status_not_validated", "missing_kae_consolidation",
                 "missing_provenance", "missing_KG_verification",
                 "missing_KnowledgeState_update"):
        assert part in d.block_reason
    assert d.classification == f.CLASS_UNSAFE_PROMOTION


def test_gate_accepts_real_validation_result_object():
    r = _router(on=True)
    d = r.promotion_allowed(**_gate_evidence(validation_result=_validated_result(),
                                             validation_status=None))
    assert d.allowed is True


def test_gate_off_does_not_require_chain():
    r = _router(on=False)
    assert r.promotion_allowed(confidence=0.99).allowed is True


# ═════════════════════════════════════════════════════════════════════════════
# C — Router promote() guarded promotion
# ═════════════════════════════════════════════════════════════════════════════
def test_promote_off_adds_to_consolidated():
    mem = EvolutionaryMemory()
    r = _router(False)
    out = r.promote(memory=mem, item=_item(confidence=0.9), confidence=0.9)
    assert out["stored"] is True
    assert out["mode"] == MODE_LEGACY
    assert len(mem.consolidated.items) == 1


def test_promote_on_blocks_without_chain():
    mem = EvolutionaryMemory()
    r = _router(True)
    out = r.promote(memory=mem, item=_item(confidence=0.9), confidence=0.9)
    assert out["allowed"] is False
    assert out["stored"] is False
    assert "missing_candidate" in out["block_reason"]
    assert len(mem.consolidated.items) == 0


def test_promote_on_writes_with_chain():
    mem = EvolutionaryMemory()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    out = r.promote(memory=mem, item=_item(confidence=0.9), confidence=0.9)
    assert out["allowed"] is True
    assert out["mode"] == MODE_KNOWLEDGE
    assert len(mem.consolidated.items) == 1


def test_promote_stable_target():
    mem = EvolutionaryMemory()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    item = _item()
    out = r.promote(memory=mem, item=item, target="stable", confidence=0.9)
    assert out["stored"] is True
    assert item.id in mem.consolidated.stable_knowledge


def test_promote_clear_evidence_blocks():
    mem = EvolutionaryMemory()
    r = _router(True)
    r.set_evidence(**_gate_evidence())
    r.clear_evidence()
    out = r.promote(memory=mem, item=_item(), confidence=0.9)
    assert out["allowed"] is False
    assert out["stored"] is False


def test_promote_never_loses_item():
    mem = EvolutionaryMemory()
    r = _router(True)
    item = _item()
    out = r.promote(memory=mem, item=item, confidence=0.9)
    assert out["stored"] is False
    assert item.id not in mem.consolidated.items


# ═════════════════════════════════════════════════════════════════════════════
# D — Catena completa reale
# ═════════════════════════════════════════════════════════════════════════════
def _real_chain():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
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
        "kae_consolidation": True,
        "provenance": chain["provenance"],
        "kg_verified": chain["kg_verified"],
        "knowledge_state_updated": chain["knowledge_state_updated"],
    }
    base.update(overrides)
    return base


def test_chain_evidence_allows_promotion():
    chain = _real_chain()
    assert chain["validated_count"] >= 1
    assert chain["kg_verified"] is True
    assert chain["knowledge_state_updated"] is True
    r = _router(True)
    d = r.promotion_allowed(**_chain_evidence(chain))
    assert d.allowed is True
    assert d.classification == f.CLASS_AUTHENTICATED


def test_chain_missing_validation_blocks():
    chain = _real_chain()
    r = _router(True)
    d = r.promotion_allowed(**_chain_evidence(chain, validation_status="pending"))
    assert d.allowed is False
    assert "validation_status_not_validated" in d.block_reason


def test_chain_missing_kg_verification_blocks():
    chain = _real_chain()
    r = _router(True)
    d = r.promotion_allowed(**_chain_evidence(chain, kg_verified=False))
    assert d.allowed is False
    assert "missing_KG_verification" in d.block_reason


def test_chain_missing_knowledge_state_blocks():
    chain = _real_chain()
    r = _router(True)
    d = r.promotion_allowed(**_chain_evidence(chain, knowledge_state_updated=False))
    assert d.allowed is False
    assert "missing_KnowledgeState_update" in d.block_reason


# ═════════════════════════════════════════════════════════════════════════════
# E — Adapter per componente
# ═════════════════════════════════════════════════════════════════════════════
def test_cmc_adapter_component_and_modes():
    a = MemoryConsolidationRouter(enabled=True)
    assert a.COMPONENT == "cognitive_memory_controller"
    assert a.mode() == MODE_KNOWLEDGE
    assert MemoryConsolidationRouter(enabled=False).mode() == MODE_LEGACY
    assert MemoryConsolidationRouter(enabled=False).is_enabled() is False
    assert MemoryConsolidationRouter(enabled=True).is_enabled() is True


def test_evolutionary_adapter_component_and_modes():
    a = EvolutionaryMemoryRouter(enabled=True)
    assert a.COMPONENT == "evolutionary_memory"
    assert a.mode() == MODE_KNOWLEDGE
    assert EvolutionaryMemoryRouter(enabled=False).mode() == MODE_LEGACY


def test_cmc_store_promotion_validated_allowed():
    a = MemoryConsolidationRouter(enabled=True)
    d = a.store_promotion_allowed(**_gate_evidence())
    assert d.allowed is True
    assert d.classification == f.CLASS_AUTHENTICATED


def test_cmc_store_promotion_confidence_only_blocked():
    a = MemoryConsolidationRouter(enabled=True)
    d = a.store_promotion_allowed(confidence=0.99)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_cmc_store_promotion_verified_only_blocked():
    a = MemoryConsolidationRouter(enabled=True)
    d = a.store_promotion_allowed(verified=True)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_cmc_consolidate_promotion_gate():
    a = MemoryConsolidationRouter(enabled=True)
    assert a.consolidate_promotion_allowed(**_gate_evidence()).allowed is True
    blocked = a.consolidate_promotion_allowed(confidence=0.9)
    assert blocked.allowed is False
    legacy = MemoryConsolidationRouter(enabled=False)
    assert legacy.consolidate_promotion_allowed().allowed is True
    assert legacy.consolidate_promotion_allowed().mode == MODE_LEGACY


def test_evolutionary_confidence_not_enough():
    a = EvolutionaryMemoryRouter(enabled=True)
    d = a.confidence_promotion_allowed(confidence=0.95)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_evolutionary_verified_flag_not_enough():
    a = EvolutionaryMemoryRouter(enabled=True)
    item = _item(confidence=0.9)
    item.verified = True
    d = a.verified_promotion_allowed(item=item)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_evolutionary_provenance_required():
    a = EvolutionaryMemoryRouter(enabled=True)
    d = a.promotion_allowed(provenance={"source_id": "src"})
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason
    assert "missing_provenance" not in d.block_reason


def test_evolutionary_item_evidence_derivation():
    a = EvolutionaryMemoryRouter(enabled=True)
    item = _chain_item()
    d = a.promotion_allowed(item=item)
    assert d.allowed is True
    assert d.classification == f.CLASS_AUTHENTICATED


def test_evolutionary_item_evidence_without_chain_blocks():
    a = EvolutionaryMemoryRouter(enabled=True)
    item = _chain_item(candidate=None, validation_source="", provenance=None)
    d = a.promotion_allowed(item=item)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason
    assert "missing_validation" in d.block_reason
    assert "missing_provenance" in d.block_reason


def test_evolutionary_automatic_consolidation_allowed_with_chain():
    a = EvolutionaryMemoryRouter(enabled=True)
    d = a.automatic_consolidation_allowed(item=_chain_item())
    assert d.allowed is True


def test_adapter_evidence_injection():
    a = EvolutionaryMemoryRouter(enabled=True)
    a.set_evidence(**_gate_evidence())
    d = a.promotion_allowed(item=_item())
    assert d.allowed is True
    a.clear_evidence()
    assert a.gate_evidence() == {}
    assert a.promotion_allowed(item=_item()).allowed is False


# ═════════════════════════════════════════════════════════════════════════════
# F — Integrazione CognitiveMemoryController
# ═════════════════════════════════════════════════════════════════════════════
def test_cmc_off_consolidate_legacy_identical():
    ctrl = _cmc()
    ctrl.store("python is a language", MemoryType.SEMANTIC, confidence=0.9)
    res = ctrl.consolidate()
    assert res["promoted"] == 1
    assert res["blocked_promotions"] == 0
    entries = ctrl._semantic_store
    assert all(e.status.value == "validated" for e in entries.values())


def test_cmc_on_consolidate_blocks_without_chain():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True))
    ctrl.store("django is a framework", MemoryType.SEMANTIC, confidence=0.9)
    res = ctrl.consolidate()
    assert res["promoted"] == 0
    assert res["blocked_promotions"] == 1
    assert all(e.status.value == "uncertain" for e in ctrl._semantic_store.values())


def test_cmc_on_consolidate_allows_with_full_evidence():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True), evidence=_gate_evidence())
    ctrl.store("python is a language", MemoryType.SEMANTIC, confidence=0.9)
    res = ctrl.consolidate()
    assert res["promoted"] == 1
    assert res["blocked_promotions"] == 0


def test_cmc_off_store_no_metadata():
    ctrl = _cmc()
    entry = ctrl.store("django is a framework", MemoryType.WORKING, confidence=0.8)
    assert "promotion_blocked" not in entry.metadata


def test_cmc_on_store_records_blocked_metadata():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True))
    entry = ctrl.store("django is a framework", MemoryType.WORKING, confidence=0.8)
    assert "promotion_blocked" in entry.metadata
    assert "missing_candidate" in entry.metadata["promotion_blocked"]


def test_cmc_on_store_records_allowed_with_evidence():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True), evidence=_gate_evidence())
    entry = ctrl.store("django is a framework", MemoryType.WORKING, confidence=0.8)
    assert "promotion_blocked" not in entry.metadata


def test_cmc_promotion_evidence_clear_blocks_consolidate():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True), evidence=_gate_evidence())
    ctrl.store("python is a language", MemoryType.SEMANTIC, confidence=0.9)
    ctrl.clear_promotion_evidence()
    res = ctrl.consolidate()
    assert res["promoted"] == 0
    assert res["blocked_promotions"] == 1


def test_cmc_set_promotion_evidence_roundtrip():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True), evidence=_gate_evidence())
    assert ctrl._promotion_evidence["candidate_id"] == "cand_mem_1"
    ctrl.clear_promotion_evidence()
    assert ctrl._promotion_evidence == {}


# ═════════════════════════════════════════════════════════════════════════════
# G — Integrazione EvolutionaryMemory
# ═════════════════════════════════════════════════════════════════════════════
def test_evol_off_store_experience_raw_legacy_identical():
    mem = EvolutionaryMemory()
    mem.store_experience_raw(_item(confidence=0.9))
    assert len(mem.consolidated.items) == 1
    mem2 = EvolutionaryMemory()
    mem2.store_experience_raw(_item(confidence=0.5))
    assert len(mem2.consolidated.items) == 0
    assert len(mem2.ephemeral.items) == 1


def test_evol_on_store_experience_raw_blocks_without_chain():
    mem = EvolutionaryMemory(promotion_router=EvolutionaryMemoryRouter(enabled=True))
    mem.store_experience_raw(_item(confidence=0.9))
    assert len(mem.consolidated.items) == 0
    assert len(mem.ephemeral.items) == 1


def test_evol_on_store_experience_raw_allows_with_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    router.set_evidence(**_gate_evidence())
    mem = EvolutionaryMemory(promotion_router=router)
    mem.store_experience_raw(_item(confidence=0.9))
    assert len(mem.consolidated.items) == 1


def _question(text: str = "what is python"):
    from models.state import QuestionAnalysis

    return QuestionAnalysis.from_text(text, np.zeros(8))


def test_evol_on_store_experience_blocks_without_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    mem = EvolutionaryMemory(promotion_router=router)
    q = _question()
    mem.store_experience(q, "python is a language", 0.9, error=0.1)
    assert len(mem.consolidated.items) == 0
    assert len(mem.ephemeral.items) == 1


def test_evol_on_store_experience_allows_with_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    router.set_evidence(**_gate_evidence())
    mem = EvolutionaryMemory(promotion_router=router)
    q = _question()
    mem.store_experience(q, "python is a language", 0.9, error=0.1)
    assert len(mem.consolidated.items) == 1


def test_evol_off_store_experience_legacy_identical():
    mem = EvolutionaryMemory()
    q = _question()
    mem.store_experience(q, "python is a language", 0.9, error=0.1)
    assert len(mem.consolidated.items) == 1
    mem2 = EvolutionaryMemory()
    mem2.store_experience(q, "python is a language", 0.5, error=0.8)
    assert len(mem2.consolidated.items) == 0
    assert len(mem2.ephemeral.items) == 1


def test_evol_on_promote_to_consolidated_blocks_without_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    mem = EvolutionaryMemory(promotion_router=router)
    item = _item(confidence=0.9)
    mem.ephemeral.items.append(item)
    mem.promote_to_consolidated(item.id)
    assert item.id not in mem.consolidated.items
    assert item.id in [i.id for i in mem.ephemeral.items]


def test_evol_on_promote_to_consolidated_allows_with_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    router.set_evidence(**_gate_evidence())
    mem = EvolutionaryMemory(promotion_router=router)
    item = _chain_item()
    mem.ephemeral.items.append(item)
    mem.promote_to_consolidated(item.id)
    assert item.id in mem.consolidated.items
    assert item.id not in [i.id for i in mem.ephemeral.items]


def test_evol_off_promote_to_consolidated_legacy_identical():
    mem = EvolutionaryMemory()
    item = _item()
    mem.ephemeral.items.append(item)
    mem.promote_to_consolidated(item.id)
    assert item.id in mem.consolidated.items


def test_consolidated_off_verified_flag_legacy_identical():
    cm = ConsolidatedMemory()
    cm.consolidate(_item(confidence=0.9), importance=1.0, frequency_bonus=0.5)
    assert any(i.verified for i in cm.items.values())


def test_consolidated_on_verified_flag_blocks_without_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    cm = ConsolidatedMemory(promotion_router=router)
    cm.consolidate(_item(confidence=0.9), importance=1.0, frequency_bonus=0.5)
    assert len(cm.items) == 0


def test_consolidated_on_verified_flag_allows_with_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    router.set_evidence(**_gate_evidence())
    cm = ConsolidatedMemory(promotion_router=router)
    item = _chain_item(confidence=0.9)
    cm.consolidate(item, importance=1.0, frequency_bonus=0.5)
    assert item.id in cm.items
    assert cm.items[item.id].verified is True


def test_consolidated_advanced_off_legacy_identical():
    cm = ConsolidatedMemory()
    item = _item(confidence=0.9)
    stage = cm.advanced_consolidation(item, 1.0, 1.0, 1.0)
    assert stage == "stable_knowledge"
    assert item.id in cm.items
    assert item.id in cm.stable_knowledge


def test_consolidated_advanced_on_blocks_without_chain():
    router = EvolutionaryMemoryRouter(enabled=True)
    cm = ConsolidatedMemory(promotion_router=router)
    stage = cm.advanced_consolidation(_item(confidence=0.9), 1.0, 1.0, 1.0)
    assert stage == "ephemeral"
    assert len(cm.items) == 0


def test_evol_default_router_wired_off():
    mem = EvolutionaryMemory()
    assert mem._promotion_router is not None
    assert mem._promotion_router.is_enabled() is False


# ═════════════════════════════════════════════════════════════════════════════
# H — Safety gate
# ═════════════════════════════════════════════════════════════════════════════
def test_safety_gate_default_legacy():
    gate = f.MemoryAuthoritySafetyGate()
    assert gate.mode == f.MODE_LEGACY
    assert gate.readiness()["mode"] == f.MODE_LEGACY
    assert gate.readiness()["activation_ready"] is False


def test_safety_gate_flag_off_stays_legacy():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(rollback_test_passed=True, flag_enabled=False)
    assert mode == f.MODE_LEGACY
    assert gate.readiness()["mode"] == f.MODE_LEGACY


def test_safety_gate_pilot_when_safe_and_flag_on():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_PILOT
    assert gate.blocking_reasons == []


def test_safety_gate_block_on_unsafe_promotions():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        unsafe_promotion_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "unsafe_promotions_present" in gate.blocking_reasons


def test_safety_gate_block_on_missing_candidate():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_candidate_count=2, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_candidate" in gate.blocking_reasons


def test_safety_gate_block_on_missing_validation():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_validation_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_validation" in gate.blocking_reasons


def test_safety_gate_block_on_missing_provenance():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_provenance_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_provenance" in gate.blocking_reasons


def test_safety_gate_block_on_missing_kg_verification():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_KG_verification_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_KG_verification" in gate.blocking_reasons


def test_safety_gate_block_on_missing_knowledge_state_update():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        missing_KnowledgeState_update_count=1, rollback_test_passed=True, flag_enabled=True)
    assert mode == f.MODE_BLOCK
    assert "missing_KnowledgeState_update" in gate.blocking_reasons


def test_safety_gate_rollback_required():
    gate = f.MemoryAuthoritySafetyGate()
    mode = gate.evaluate(
        flag_enabled=True, rollback_test_passed=False)
    assert mode == f.MODE_BLOCK
    assert "rollback_test_not_passed" in gate.blocking_reasons


def test_safety_gate_request_shadow_and_pilot_only():
    gate = f.MemoryAuthoritySafetyGate()
    assert gate.request(f.MODE_SHADOW) == f.MODE_SHADOW
    fresh = f.MemoryAuthoritySafetyGate()
    assert fresh.request(f.MODE_PILOT) == f.MODE_PILOT
    fresh2 = f.MemoryAuthoritySafetyGate()
    assert fresh2.request(f.MODE_BLOCK) == f.MODE_LEGACY


def test_safety_gate_derived_from_report_flag_off_legacy():
    mode, reasons = f.evaluate_memory_authority_gate_from_report(
        flag_enabled=False, rollback_test_passed=True)
    assert mode == f.MODE_LEGACY
    assert reasons == []


def test_safety_gate_derived_from_report_flag_on_pilot():
    mode, reasons = f.evaluate_memory_authority_gate_from_report(
        flag_enabled=True, rollback_test_passed=True)
    assert mode == f.MODE_PILOT
    assert reasons == []


# ═════════════════════════════════════════════════════════════════════════════
# I — Metriche
# ═════════════════════════════════════════════════════════════════════════════
def test_metrics_initial():
    m = f.MemoryAuthorityMetrics()
    assert m.promotion_attempts == 0
    assert m.to_dict()["allowed_promotions"] == 0


def test_metrics_legacy_records_attempt():
    m = f.MemoryAuthorityMetrics()
    m.record_attempt(allowed=True, legacy=True)
    assert m.promotion_attempts == 1
    assert m.legacy_promotions_detected == 1
    assert m.allowed_promotions == 0


def test_metrics_allowed_counts():
    m = f.MemoryAuthorityMetrics()
    m.record_attempt(allowed=True, legacy=False)
    assert m.allowed_promotions == 1
    assert m.blocked_promotions == 0


def test_metrics_blocked_counts_missing_elements():
    m = f.MemoryAuthorityMetrics()
    m.record_attempt(
        allowed=False, legacy=False,
        block_reason="missing_candidate; missing_validation; missing_kae_consolidation; "
                     "missing_provenance; missing_KG_verification; missing_KnowledgeState_update",
    )
    assert m.promotion_attempts == 1
    assert m.blocked_promotions == 1
    assert m.unsafe_promotion_count == 1
    assert m.missing_candidate == 1
    assert m.missing_validation == 1
    assert m.missing_provenance == 1
    assert m.missing_KG_verification == 1
    assert m.missing_KnowledgeState_update == 1


def test_metrics_to_dict_shape():
    m = f.MemoryAuthorityMetrics()
    d = m.to_dict()
    for key in ("promotion_attempts", "allowed_promotions", "blocked_promotions",
                "legacy_promotions_detected", "missing_candidate", "missing_validation",
                "missing_provenance", "missing_KG_verification",
                "missing_KnowledgeState_update", "unsafe_promotion_count"):
        assert key in d


def test_router_records_metrics():
    m = f.MemoryAuthorityMetrics()
    r = MemoryPromotionRouter(enabled=True, metrics=m)
    r.promotion_allowed()
    r.promotion_allowed(**_gate_evidence())
    assert m.promotion_attempts == 2
    assert m.blocked_promotions == 1
    assert m.allowed_promotions == 1


def test_router_legacy_records_metrics():
    m = f.MemoryAuthorityMetrics()
    r = MemoryPromotionRouter(enabled=False, metrics=m)
    r.promotion_allowed()
    assert m.promotion_attempts == 1
    assert m.legacy_promotions_detected == 1


# ═════════════════════════════════════════════════════════════════════════════
# J — Audit log append-only
# ═════════════════════════════════════════════════════════════════════════════
def test_audit_log_append_only():
    log = f.MemoryAuthorityAuditLog()
    log.record(component="cognitive_memory_controller", operation="consolidate",
               decision="blocked", reason="missing_candidate")
    log.record(component="evolutionary_memory", operation="store_experience_raw",
               decision="allowed")
    assert log.count() == 2
    before = [e.to_dict() for e in log.events()]
    log.record(component="x", operation="y", decision="blocked")
    after = [e.to_dict() for e in log.events()]
    assert after[:2] == before
    assert after[2]["decision"] == "blocked"


def test_audit_log_never_stores_document_content():
    log = f.MemoryAuthorityAuditLog()
    log.record(component="cognitive_memory_controller", operation="store",
               decision="blocked", document="python is a high-level language")
    serialized = str(log.as_dicts())
    assert "high-level" not in serialized
    event = log.events()[0]
    assert event.hash == f._content_hash("python is a high-level language")


def test_audit_log_never_stores_memory_content():
    log = f.MemoryAuthorityAuditLog()
    log.record(component="evolutionary_memory", operation="store_experience",
               decision="blocked", document="Q: what is python A: python is a language")
    serialized = str(log.as_dicts())
    assert "python is a language" not in serialized
    assert log.events()[0].hash


def test_audit_event_fields_present():
    log = f.MemoryAuthorityAuditLog()
    ev = log.record(component="c", operation="consolidate", decision="blocked",
                    reason="missing_provenance", mode=MODE_KNOWLEDGE,
                    classification=f.CLASS_UNSAFE_PROMOTION)
    d = ev.to_dict()
    for key in ("timestamp", "component", "operation", "decision",
                "reason", "hash", "mode", "classification"):
        assert key in d
    assert d["reason"] == "missing_provenance"


def test_router_records_audit_events():
    audit = f.MemoryAuthorityAuditLog()
    r = MemoryPromotionRouter(enabled=True, audit=audit)
    r.promotion_allowed(component="cognitive_memory_controller", operation="consolidate")
    assert audit.count() == 1
    assert audit.events()[0].component == "cognitive_memory_controller"
    assert audit.events()[0].operation == "consolidate"
    assert audit.events()[0].decision == "blocked"
    assert audit.events()[0].classification == f.CLASS_UNSAFE_PROMOTION


def test_audit_log_never_reorders():
    log = f.MemoryAuthorityAuditLog()
    for i in range(10):
        log.record(component="c", operation=f"op{i}", decision="blocked")
    events = log.events()
    assert [e.operation for e in events] == [f"op{i}" for i in range(10)]


# ═════════════════════════════════════════════════════════════════════════════
# K — Report read-only
# ═════════════════════════════════════════════════════════════════════════════
def _snapshot_targets() -> dict:
    return {
        "cmc": (f._repo_root() / "backend/core/cognitive_memory_controller.py").read_text(),
        "evol": (f._repo_root() / "backend/core/evolutionary_memory.py").read_text(),
    }


def test_report_audits_both_promotion_paths():
    report = f.build_memory_promotion_authority_report()
    assert len(report) == 6
    components = {r.component for r in report}
    assert components == {"cognitive_memory_controller", "evolutionary_memory"}
    methods = {(r.component, r.method) for r in report}
    assert methods == {
        ("cognitive_memory_controller", "consolidate"),
        ("cognitive_memory_controller", "store"),
        ("evolutionary_memory", "store_experience_raw"),
        ("evolutionary_memory", "store_experience"),
        ("evolutionary_memory", "promote_to_consolidated"),
        ("evolutionary_memory", "consolidate"),
    }


def test_report_classifications_authenticated_after_migration():
    report = f.build_memory_promotion_authority_report()
    assert all(r.classification == f.CLASS_AUTHENTICATED for r in report)


def test_report_fields_shape():
    report = f.build_memory_promotion_authority_report()
    for r in report:
        d = r.to_dict()
        for key in ("component", "method", "promotion_type", "source_level",
                    "target_level", "has_candidate_id", "has_validation",
                    "has_KAE_context", "has_KG_verified",
                    "has_KnowledgeState_confirmation", "classification"):
            assert key in d
        assert d["classification"] in f.ALL_CLASSIFICATIONS
        assert d["promotion_type"] in f.ALL_PROMOTION_TYPES


def test_report_no_document_content():
    report = f.build_memory_promotion_authority_report()
    serialized = str([r.to_dict() for r in report])
    assert "python is a language" not in serialized
    assert "django is a framework" not in serialized


def test_report_read_only_never_modifies_source_files():
    before = _snapshot_targets()
    f.build_memory_promotion_authority_report()
    f.unsafe_promotion_open()
    after = _snapshot_targets()
    assert before == after
    assert "_memory_promotion_router" in before["cmc"]
    assert "_promotion_router" in before["evol"]


def test_unsafe_promotion_open_false_after_migration():
    assert f.unsafe_promotion_open() is False


def test_classify_promotion_attempt_mapping():
    assert f.classify_promotion_attempt(enabled=False, allowed=True) == f.CLASS_LEGACY_ALLOWED
    assert f.classify_promotion_attempt(enabled=True, allowed=False,
                                        block_reason="missing_candidate") == f.CLASS_UNSAFE_PROMOTION
    assert f.classify_promotion_attempt(enabled=True, allowed=True) == f.CLASS_AUTHENTICATED
    assert f.classify_promotion_attempt(enabled=True, allowed=False) == f.CLASS_UNSAFE_PROMOTION


def test_router_classify_attempt_wrapper():
    from core.memory_promotion_router import classify_attempt
    assert classify_attempt(enabled=True, allowed=False, block_reason="x") == f.CLASS_UNSAFE_PROMOTION
    assert classify_attempt(enabled=False, allowed=True) == f.CLASS_LEGACY_ALLOWED


def test_missing_router_marker_is_not_reported_as_unsafe_promotion(monkeypatch):
    """A configured marker absent from runtime source is unknown, not unsafe."""
    monkeypatch.setattr(f, "_PROMOTION_PATHS", [{
        "source_component": "evolutionary_memory",
        "method": "store_experience_raw",
        "file": "backend/core/evolutionary_memory.py",
        "promotion_type": f.PT_CONFIDENCE_THRESHOLD,
        "source_level": "ephemeral",
        "target_level": "consolidated",
        "direct_markers": ["if item.verified or item.confidence >= 0.7:"],
        "router_markers": ["__never_present__"],
        "has_candidate_id": True,
        "has_validation": True,
        "has_KAE_context": True,
        "has_KG_verified": True,
        "has_KnowledgeState_confirmation": True,
    }])
    report = f.build_memory_promotion_authority_report()
    assert report[0].classification == f.CLASS_UNKNOWN
    assert f.unsafe_promotion_open(report) is False


# ═════════════════════════════════════════════════════════════════════════════
# L — Garanzie di sicurezza (mai raise, rollback immediato, zero side effects)
# ═════════════════════════════════════════════════════════════════════════════
def test_gate_never_raises_on_incomplete_evidence():
    r = _router(on=True)
    d = r.promotion_allowed()  # no evidence at all
    assert d.allowed is False
    assert isinstance(d, MemoryPromotionDecision)


def test_gate_never_raises_on_none_validation():
    r = _router(on=True)
    d = r.promotion_allowed(candidate_id="c", validation_result=None, validation_status=None)
    assert d.allowed is False


def test_router_default_is_legacy_off():
    r = MemoryPromotionRouter()
    assert r.is_enabled() is False
    assert r.mode() == MODE_LEGACY


def test_promote_never_raises_with_bad_memory():
    r = _router(on=True)
    out = r.promote(memory=None, item=_item(), confidence=0.9)
    assert out["stored"] is False
    assert out["allowed"] is False


def test_promote_off_never_raises_with_bad_memory():
    r = _router(on=False)
    out = r.promote(memory=None, item=_item(), confidence=0.9)
    assert out["stored"] is False


def test_rollback_immediate_fresh_router_is_legacy():
    r = _router(on=True)
    r.set_evidence(**_gate_evidence())
    assert r.is_enabled() is True
    fresh = MemoryPromotionRouter()
    assert fresh.is_enabled() is False
    assert fresh.promotion_allowed().allowed is True


def test_zero_side_effects_on_blocked_store_raw():
    router = EvolutionaryMemoryRouter(enabled=True)
    mem = EvolutionaryMemory(promotion_router=router)
    item = _item(confidence=0.9)
    before_ephemeral = list(mem.ephemeral.items)
    mem.store_experience_raw(item)
    assert len(mem.consolidated.items) == 0
    assert len(mem.ephemeral.items) == len(before_ephemeral) + 1
    assert item.content not in [i.content for i in mem.consolidated.items.values()]


def test_zero_side_effects_on_blocked_consolidate_cmc():
    ctrl = _cmc(router=MemoryConsolidationRouter(enabled=True))
    ctrl.store("django is a framework", MemoryType.SEMANTIC, confidence=0.9)
    ctrl.consolidate()
    entries = list(ctrl._semantic_store.values())
    assert len(entries) == 1
    assert entries[0].status.value == "uncertain"
    assert entries[0].content == "django is a framework"


def test_full_flag_lifecycle_roundtrip():
    os.environ[ENV_PROMOTION] = "1"
    assert is_memory_authority_enabled() is True
    os.environ[ENV_PROMOTION] = "0"
    assert is_memory_authority_enabled() is False
