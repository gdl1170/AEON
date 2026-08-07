"""FASE 5.12 — Cognitive Memory Controller Migration tests.

Migrazione del secondo bypass critico: la promozione automatica a
``memory.consolidated`` nel ``CognitiveMemoryController.store`` avviene
ora tramite un router flag-protected.

    KNOWLEDGE_PIPELINE_MEMORY_ENABLED = OFF (default)
        → comportamento legacy byte-identico (confidence > 0.6 → consolidated)

    KNOWLEDGE_PIPELINE_MEMORY_ENABLED = ON
        → consolidazione SOLO con catena validata completa:
            KnowledgeItem → Candidate → CandidateStore → ValidationPipeline
            → VALIDATED → KAE → KnowledgeState → memory.consolidated
        → senza catena: consolidation_allowed=False + block_reason, elemento
          degradato su ephemeral (mai consolidato, mai scartato).

Garanzie sotto test: rollback immediato, gate a 6 requisiti, catena reale
(estrazione → candidate → validazione → KG verified → KnowledgeState),
error handling degradation-safe, compatibilità (memoria vuota/popolata,
input grande, scritture concorrenti, esecuzioni ripetute).
"""
from __future__ import annotations

import os
import threading

import numpy as np
import pytest

from core.cognitive_memory_router import (
    ENV_MEMORY,
    MODE_KNOWLEDGE,
    MODE_LEGACY,
    VALIDATED_STATUS,
    CognitiveMemoryRouter,
    ConsolidationDecision,
    is_memory_pipeline_enabled,
)
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem


@pytest.fixture(autouse=True)
def _clean_flag_env():
    os.environ.pop(ENV_MEMORY, None)
    yield
    os.environ.pop(ENV_MEMORY, None)


def _router(on: bool) -> CognitiveMemoryRouter:
    return CognitiveMemoryRouter(enabled=on)


def _memory() -> EvolutionaryMemory:
    return EvolutionaryMemory()


def _item(content: str = "python is a language", confidence: float = 0.8) -> KnowledgeItem:
    import uuid

    return KnowledgeItem(
        id=f"item_{uuid.uuid4().hex[:12]}",
        content=content,
        embedding=np.zeros(64),
        confidence=confidence,
        creation_time=0.0,
        last_access=0.0,
        access_count=1,
        source="test:doc",
        verified=confidence > 0.7,
    )


def _evidence(**overrides) -> dict:
    base = {
        "candidate_id": "cand_1",
        "validation_status": VALIDATED_STATUS,
        "provenance": {"source_id": "src_1"},
        "kg_verified": True,
        "knowledge_state_updated": True,
    }
    base.update(overrides)
    return base


def _validated_result():
    from models.cmc_models import KnowledgeOperation, ValidationResult

    return ValidationResult(operation=KnowledgeOperation.CONFIRM, status=VALIDATED_STATUS)


# ═════════════════════════════════════════════════════════════════════════════
# A — Feature flag
# ═════════════════════════════════════════════════════════════════════════════
def test_default_flag_is_off():
    assert is_memory_pipeline_enabled() is False


def test_flag_off_env_unknown_values():
    for raw in ("", "0", "false", "no", "off", "random"):
        os.environ[ENV_MEMORY] = raw
        assert is_memory_pipeline_enabled() is False, raw


def test_flag_on_env_true_values():
    for raw in ("1", "true", "yes", "on", "TRUE"):
        os.environ[ENV_MEMORY] = raw
        assert is_memory_pipeline_enabled() is True, raw


def test_flag_off_keeps_legacy_behavior():
    mem = _memory()
    r = _router(on=False)
    r.store_item(memory=mem, item=_item(confidence=0.8), confidence=0.8)
    r.store_item(memory=mem, item=_item(confidence=0.5), confidence=0.5)
    assert len(mem.consolidated.items.values()) == 1
    assert len(mem.ephemeral.items) == 1


def test_flag_on_uses_knowledge_router():
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(memory=mem, item=_item(confidence=0.99), confidence=0.99)
    assert d["mode"] == MODE_KNOWLEDGE
    assert d["allowed"] is False
    assert len(mem.consolidated.items.values()) == 0
    assert len(mem.ephemeral.items) == 1


def test_router_mode_mapping():
    assert _router(False).mode() == MODE_LEGACY
    assert _router(True).mode() == MODE_KNOWLEDGE
    assert _router(False).is_enabled() is False
    assert _router(True).is_enabled() is True


# ═════════════════════════════════════════════════════════════════════════════
# B — Consolidation gate (6 requisiti)
# ═════════════════════════════════════════════════════════════════════════════
def test_no_consolidation_without_candidate():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(candidate_id=None))
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_no_consolidation_without_validation():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(validation_status=None, validation_result=None))
    assert d.allowed is False
    assert "missing_validation_result" in d.block_reason


def test_no_consolidation_without_provenance():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(provenance=None))
    assert d.allowed is False
    assert "missing_provenance" in d.block_reason


def test_no_consolidation_without_kg_verification():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(kg_verified=False))
    assert d.allowed is False
    assert "missing_kg_verification" in d.block_reason


def test_no_consolidation_without_knowledge_state_update():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(knowledge_state_updated=False))
    assert d.allowed is False
    assert "missing_knowledge_state_update" in d.block_reason


def test_no_consolidation_with_validation_not_validated():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(validation_status="pending"))
    assert d.allowed is False
    assert "validation_status_not_validated" in d.block_reason


def test_no_consolidation_with_confidence_only():
    r = _router(on=True)
    d = r.consolidation_allowed(confidence=0.99)
    assert d.allowed is False
    assert "missing_candidate" in d.block_reason


def test_gate_requires_all_evidence_legacy_mode_skips_gate():
    r = _router(on=True)
    assert r.consolidation_allowed(**_evidence()).allowed is True
    legacy = _router(on=False)
    d = legacy.consolidation_allowed()
    assert d.allowed is True
    assert d.mode == MODE_LEGACY


def test_block_reason_is_explicit():
    r = _router(on=True)
    d = r.consolidation_allowed()
    assert isinstance(d, ConsolidationDecision)
    assert d.allowed is False
    assert d.block_reason
    for part in ("missing_candidate", "missing_validation_result",
                 "validation_status_not_validated", "missing_provenance",
                 "missing_kg_verification", "missing_knowledge_state_update"):
        assert part in d.block_reason


def test_gate_accepts_real_validation_result_object():
    r = _router(on=True)
    d = r.consolidation_allowed(**_evidence(validation_result=_validated_result(),
                                            validation_status=None))
    assert d.allowed is True


# ═════════════════════════════════════════════════════════════════════════════
# C — Catena completa reale
# ═════════════════════════════════════════════════════════════════════════════
def _real_chain():
    """Estrazione → CandidateStore → ValidationPipeline → KAE → KG verified
    → KnowledgeState. Restituisce l'evidenza per il router."""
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
    validated = []
    for cid in sub["candidate_ids"]:
        if kae.validate_candidate(cid) == VALIDATED_STATUS:
            validated.append(cid)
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


def test_validated_candidate_reaches_memory():
    chain = _real_chain()
    assert chain["validated_count"] >= 1
    assert chain["kg_verified"] is True
    assert chain["knowledge_state_updated"] is True
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    assert d["allowed"] is True
    assert d["target"] == "consolidated"
    assert len(mem.consolidated.items.values()) == 1
    assert len(mem.ephemeral.items) == 0


def test_validation_chain_required():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    # Senza lo step VALIDATED → la KnowledgeState non è aggiornata e il KG
    # non è verified: il gate blocca.
    blocked = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id=chain["candidate_id"],
        validation_status="pending",
        provenance=chain["provenance"],
        kg_verified=False,
        knowledge_state_updated=False,
    )
    assert blocked["allowed"] is False
    assert blocked["target"] == "ephemeral"
    assert len(mem.consolidated.items.values()) == 0
    # Con la catena intera → consolidato.
    allowed = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    assert allowed["allowed"] is True
    assert len(mem.consolidated.items.values()) == 1


def test_kg_verified_required():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=False,
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    assert d["allowed"] is False
    assert "missing_kg_verification" in d["block_reason"]
    assert len(mem.consolidated.items.values()) == 0


def test_knowledge_state_authority():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(
        memory=mem, item=_item(confidence=0.99), confidence=0.99,
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=True,
        knowledge_state_updated=False,
    )
    assert d["allowed"] is False
    assert "missing_knowledge_state_update" in d["block_reason"]
    assert len(mem.consolidated.items.values()) == 0


# ═════════════════════════════════════════════════════════════════════════════
# D — Rollback
# ═════════════════════════════════════════════════════════════════════════════
def test_disable_flag_restores_legacy():
    chain = _real_chain()
    mem = _memory()
    r_on = _router(on=True)
    d = r_on.store_item(
        memory=mem, item=_item(confidence=0.99), confidence=0.99,
        candidate_id=chain["candidate_id"], validation_status="pending",
        provenance=chain["provenance"], kg_verified=False,
        knowledge_state_updated=False,
    )
    assert d["allowed"] is False
    assert len(mem.consolidated.items.values()) == 0

    r_off = _router(on=False)
    d2 = r_off.store_item(memory=mem, item=_item(confidence=0.99), confidence=0.99)
    assert d2["allowed"] is True
    assert d2["target"] == "consolidated"
    assert len(mem.consolidated.items.values()) == 1


# ═════════════════════════════════════════════════════════════════════════════
# E — Error handling (degradation-safe)
# ═════════════════════════════════════════════════════════════════════════════
def test_validation_failure_safe():
    mem = _memory()
    r = _router(on=True)
    # La ValidationPipeline è fallita → nessun ValidationResult → gate bloccato.
    try:
        raise RuntimeError("validation pipeline down")
    except RuntimeError:
        d = r.store_item(memory=mem, item=_item(confidence=0.9), confidence=0.9)
    assert d["allowed"] is False
    assert "missing_validation_result" in d["block_reason"]
    assert len(mem.ephemeral.items) == 1
    assert len(mem.consolidated.items.values()) == 0


def test_candidate_store_failure_safe():
    mem = _memory()
    r = _router(on=True)
    # CandidateStore non disponibile → candidate_id None → bloccato.
    d = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id=None, validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=True,
        knowledge_state_updated=True,
    )
    assert d["allowed"] is False
    assert "missing_candidate" in d["block_reason"]
    assert len(mem.ephemeral.items) == 1
    assert len(mem.consolidated.items.values()) == 0


def test_kae_failure_safe():
    mem = _memory()
    r = _router(on=True)
    # KAE non disponibile → nessuna verifica KG → bloccato.
    d = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id="c1", validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=False,
        knowledge_state_updated=False,
    )
    assert d["allowed"] is False
    assert "missing_kg_verification" in d["block_reason"]
    assert len(mem.ephemeral.items) == 1
    assert len(mem.consolidated.items.values()) == 0


def test_timeout_degradation_safe():
    mem = _memory()
    r = _router(on=True)
    # Timeout nel calcolo della verifica KG → kg_verified False → bloccato.
    def kg_verification_timeout():
        raise TimeoutError("kg verification timeout")

    try:
        kg_verified = kg_verification_timeout()
    except TimeoutError:
        kg_verified = False
    d = r.store_item(
        memory=mem, item=_item(confidence=0.9), confidence=0.9,
        candidate_id="c1", validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=kg_verified,
        knowledge_state_updated=True,
    )
    assert d["allowed"] is False
    assert len(mem.ephemeral.items) == 1
    assert len(mem.consolidated.items.values()) == 0


def test_incomplete_input_safe():
    mem = _memory()
    r = _router(on=True)
    # Input incompleto (nessuna evidenza) non solleva mai.
    d = r.store_item(memory=mem, item=_item(), confidence=0.8)
    assert d["stored"] is True
    assert d["allowed"] is False
    assert len(mem.ephemeral.items) == 1


# ═════════════════════════════════════════════════════════════════════════════
# F — Compatibilità
# ═════════════════════════════════════════════════════════════════════════════
def test_empty_memory():
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(memory=mem, item=_item(confidence=0.9), confidence=0.9,
                     **_evidence())
    assert d["allowed"] is True
    assert len(mem.consolidated.items.values()) == 1


def test_populated_memory():
    mem = _memory()
    for i in range(3):
        mem.consolidated.add(KnowledgeItem(
            id=f"pre_{i}", content=f"pre{i}", embedding=np.zeros(64),
            confidence=0.9, creation_time=0.0, last_access=0.0,
            access_count=1, source="pre", verified=True,
        ))
    before = len(mem.consolidated.items.values())
    r = _router(on=True)
    r.store_item(memory=mem, item=_item(confidence=0.9), confidence=0.9,
                 **_evidence())
    assert len(mem.consolidated.items.values()) == before + 1


def test_large_input():
    mem = _memory()
    r = _router(on=True)
    for i in range(50):
        item = KnowledgeItem(
            id=f"big_{i}", content=f"item {i}", embedding=np.zeros(64),
            confidence=0.9, creation_time=0.0, last_access=0.0,
            access_count=1, source="test", verified=True,
        )
        d = r.store_item(memory=mem, item=item, confidence=0.9, **_evidence(
            candidate_id=f"c_{i}",
        ))
        assert d["allowed"] is True
    assert len(mem.consolidated.items.values()) == 50
    assert len(mem.ephemeral.items) == 0


def test_concurrent_writes():
    mem = _memory()
    r = _router(on=True)
    errors = []

    def worker(i: int):
        try:
            r.store_item(memory=mem, item=_item(confidence=0.9), confidence=0.9,
                         **_evidence(candidate_id=f"c_{i}"))
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(mem.consolidated.items.values()) == 8


def test_repeated_execution():
    mem = _memory()
    r = _router(on=True)
    for _ in range(5):
        d = r.store_item(memory=mem, item=_item(confidence=0.9), confidence=0.9,
                         **_evidence())
        assert d["allowed"] is True
    assert len(mem.consolidated.items.values()) == 5


def test_concurrent_writes_blocked_without_chain():
    mem = _memory()
    r = _router(on=True)
    errors = []

    def worker(_i: int):
        try:
            r.store_item(memory=mem, item=_item(confidence=0.99), confidence=0.99)
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(mem.ephemeral.items) == 6
    assert len(mem.consolidated.items.values()) == 0


# ═════════════════════════════════════════════════════════════════════════════
# G — Integrazione con il CognitiveMemoryController
# ═════════════════════════════════════════════════════════════════════════════
def _controller(mem: EvolutionaryMemory, router=None):
    from core.cognitive_memory_controller import CognitiveMemoryController

    return CognitiveMemoryController(
        memory=mem,
        ontology=None,
        procedural_memory=None,
        experience_engine=None,
        knowledge_validation=None,
        embed_fn=lambda x: np.zeros(64),
        memory_router=router,
    )


def test_controller_off_byte_identical():
    from models.cmc_models import MemoryType

    mem = _memory()
    ctrl = _controller(mem, _router(on=False))
    ctrl.store("high confidence", memory_type=MemoryType.WORKING, confidence=0.8)
    ctrl.store("low confidence", memory_type=MemoryType.WORKING, confidence=0.5)
    assert len(mem.consolidated.items.values()) == 1
    assert len(mem.ephemeral.items) == 1
    item = next(iter(mem.consolidated.items.values()))
    assert item.verified is True


def test_controller_on_no_chain_goes_to_ephemeral():
    from models.cmc_models import MemoryType

    mem = _memory()
    ctrl = _controller(mem, _router(on=True))
    entry = ctrl.store("alpha", memory_type=MemoryType.WORKING, confidence=0.99)
    assert len(mem.consolidated.items.values()) == 0
    assert len(mem.ephemeral.items) == 1
    assert "consolidation_blocked" in entry.metadata


def test_controller_on_full_evidence_reaches_consolidated():
    from models.cmc_models import MemoryType

    chain = _real_chain()
    mem = _memory()
    ctrl = _controller(mem, _router(on=True))
    ctrl.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    ctrl.store("delta", memory_type=MemoryType.WORKING, confidence=0.99)
    assert len(mem.consolidated.items.values()) == 1
    assert len(mem.ephemeral.items) == 0


def test_controller_clear_evidence_blocks_again():
    from models.cmc_models import MemoryType

    chain = _real_chain()
    mem = _memory()
    ctrl = _controller(mem, _router(on=True))
    ctrl.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    ctrl.store("first", memory_type=MemoryType.WORKING, confidence=0.99)
    ctrl.clear_consolidation_evidence()
    entry = ctrl.store("second", memory_type=MemoryType.WORKING, confidence=0.99)
    assert len(mem.consolidated.items.values()) == 1
    assert len(mem.ephemeral.items) == 1
    assert "consolidation_blocked" in entry.metadata


def test_store_epistemic_does_not_bypass_gate():
    from models.cmc_models import EpistemicStatus, MemoryType

    mem = _memory()
    ctrl = _controller(mem, _router(on=True))
    result = ctrl.store_epistemic(
        "verified claim", memory_type=MemoryType.WORKING,
        confidence=0.95, epistemic_status=EpistemicStatus.VERIFIED,
    )
    assert result["stored"] is True
    assert len(mem.consolidated.items.values()) == 0
    assert len(mem.ephemeral.items) == 1
