"""FASE 5.13 — Conversation Learning Migration tests.

Migrazione dell'ultimo bypass critico di consolidamento: il percorso diretto
``conversation → KnowledgeItem → memory.consolidated`` nel
``ConversationLearningEngine.consolidate_knowledge`` avviene ora tramite un
router flag-protected.

    KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED = OFF (default)
        → comportamento legacy byte-identico (ogni knowledge item estratto con
          embedding va su consolidated)

    KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED = ON
        → consolidazione SOLO con catena validata completa:
            conversation input → knowledge candidate → CandidateStore →
            ValidationPipeline → VALIDATED → KAE → KG verified →
            KnowledgeState → memory.consolidated
        → senza catena: consolidation_allowed=False + block_reason, elemento
          non consolidato (mai promosso, mai scartato).

Garanzie sotto test: rollback immediato, gate a 6 requisiti, catena reale,
error handling degradation-safe, compatibilità (conversazione vuota/lunga,
input duplicato, memoria popolata, apprendimento concorrente).
"""
from __future__ import annotations

import os
import threading

import numpy as np
import pytest

from core.conversation_knowledge_router import (
    ENV_CONVERSATION,
    MODE_KNOWLEDGE,
    MODE_LEGACY,
    VALIDATED_STATUS,
    ConversationConsolidationDecision,
    ConversationKnowledgeRouter,
    is_conversation_pipeline_enabled,
)
from core.conversation_learning import ConversationLearningEngine
from core.evolutionary_memory import EvolutionaryMemory


@pytest.fixture(autouse=True)
def _clean_flag_env():
    os.environ.pop(ENV_CONVERSATION, None)
    yield
    os.environ.pop(ENV_CONVERSATION, None)


def _router(on: bool) -> ConversationKnowledgeRouter:
    return ConversationKnowledgeRouter(enabled=on)


def _memory() -> EvolutionaryMemory:
    return EvolutionaryMemory()


def _evidence(**overrides) -> dict:
    base = {
        "candidate_id": "cand_conv_1",
        "validation_status": VALIDATED_STATUS,
        "provenance": {"source_id": "src_conv_1"},
        "kg_verified": True,
        "knowledge_state_updated": True,
    }
    base.update(overrides)
    return base


def _validated_result():
    from models.cmc_models import KnowledgeOperation, ValidationResult

    return ValidationResult(operation=KnowledgeOperation.CONFIRM, status=VALIDATED_STATUS)


def _embed(_text: str) -> np.ndarray:
    return np.zeros(64)


def _engine(mem: EvolutionaryMemory, router=None) -> ConversationLearningEngine:
    return ConversationLearningEngine(
        embed_fn=_embed,
        memory=mem,
        conversation_router=router,
    )


def _feed_factual(eng: ConversationLearningEngine, session_id: str) -> None:
    """Adds assistant turns that reliably produce extracted knowledge items."""
    eng.add_turn(
        "assistant",
        "Research shows Python is a high-level programming language, widely used, and very popular.",
        session_id=session_id,
    )
    eng.add_turn(
        "assistant",
        "Research shows Django is a popular web framework, written in Python, and widely adopted.",
        session_id=session_id,
    )
    eng.add_turn(
        "assistant",
        "Research shows Pandas is a data analysis library, built on NumPy, and used for tables.",
        session_id=session_id,
    )


# ═════════════════════════════════════════════════════════════════════════════
# A — Feature flag
# ═════════════════════════════════════════════════════════════════════════════
def test_flag_default_off():
    assert is_conversation_pipeline_enabled() is False


def test_flag_off_env_unknown_values():
    for raw in ("", "0", "false", "no", "off", "random"):
        os.environ[ENV_CONVERSATION] = raw
        assert is_conversation_pipeline_enabled() is False, raw


def test_flag_on_env_true_values():
    for raw in ("1", "true", "yes", "on", "TRUE"):
        os.environ[ENV_CONVERSATION] = raw
        assert is_conversation_pipeline_enabled() is True, raw


def test_flag_off_keeps_legacy_behavior():
    mem = _memory()
    r = _router(on=False)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    assert len(eng.knowledge_items) >= 2
    count = eng.consolidate_knowledge()
    assert count == len(eng.knowledge_items)
    assert len(mem.consolidated.items.values()) == len(eng.knowledge_items)
    assert all(k.consolidated for k in eng.knowledge_items)
    assert len(mem.ephemeral.items) == 0


def test_flag_on_routes_to_knowledge_pipeline():
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    count = eng.consolidate_knowledge()
    assert count == 0
    assert len(mem.consolidated.items.values()) == 0
    assert all(not k.consolidated for k in eng.knowledge_items)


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


def test_gate_requires_all_evidence_legacy_skips_gate():
    r = _router(on=True)
    assert r.consolidation_allowed(**_evidence()).allowed is True
    legacy = _router(on=False)
    d = legacy.consolidation_allowed()
    assert d.allowed is True
    assert d.mode == MODE_LEGACY


def test_block_reason_is_explicit():
    r = _router(on=True)
    d = r.consolidation_allowed()
    assert isinstance(d, ConversationConsolidationDecision)
    assert d.allowed is False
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


def test_conversation_consolidation_reaches_memory_with_chain():
    chain = _real_chain()
    assert chain["validated_count"] >= 1
    assert chain["kg_verified"] is True
    assert chain["knowledge_state_updated"] is True
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    count = eng.consolidate_knowledge()
    assert count == len(eng.knowledge_items)
    assert len(mem.consolidated.items.values()) == len(eng.knowledge_items)
    assert all(k.consolidated for k in eng.knowledge_items)


def test_conversation_chain_required_when_flag_on():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    # Senza lo step VALIDATED → KG non verified → KnowledgeState non aggiornata.
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status="pending",
        provenance=chain["provenance"],
        kg_verified=False,
        knowledge_state_updated=False,
    )
    count = eng.consolidate_knowledge()
    assert count == 0
    assert len(mem.consolidated.items.values()) == 0
    assert all(not k.consolidated for k in eng.knowledge_items)


def test_conversation_kg_verification_required():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=False,
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    count = eng.consolidate_knowledge()
    assert count == 0
    assert len(mem.consolidated.items.values()) == 0


def test_conversation_knowledge_state_authority():
    chain = _real_chain()
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"],
        validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"],
        kg_verified=True,
        knowledge_state_updated=False,
    )
    count = eng.consolidate_knowledge()
    assert count == 0
    assert len(mem.consolidated.items.values()) == 0


# ═════════════════════════════════════════════════════════════════════════════
# D — Rollback
# ═════════════════════════════════════════════════════════════════════════════
def test_flag_on_error_then_off_restores_legacy():
    chain = _real_chain()
    mem = _memory()
    r_on = _router(on=True)
    eng = _engine(mem, r_on)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"], validation_status="pending",
        provenance=chain["provenance"], kg_verified=False,
        knowledge_state_updated=False,
    )
    assert eng.consolidate_knowledge() == 0
    assert len(mem.consolidated.items.values()) == 0

    r_off = _router(on=False)
    eng2 = _engine(mem, r_off)
    sid2 = eng2.start_session()
    _feed_factual(eng2, sid2)
    count = eng2.consolidate_knowledge()
    assert count == len(eng2.knowledge_items)
    assert len(mem.consolidated.items.values()) == len(eng2.knowledge_items)


def test_new_engine_defaults_to_legacy_after_flag_off():
    mem = _memory()
    r_on = _router(on=True)
    eng = _engine(mem, r_on)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    assert eng.consolidate_knowledge() == 0
    assert len(mem.consolidated.items.values()) == 0
    eng_off = _engine(_memory(), _router(on=False))
    sid2 = eng_off.start_session()
    _feed_factual(eng_off, sid2)
    assert eng_off.consolidate_knowledge() > 0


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
        d = r.store_item(memory=mem, item=_dummy_item())
    assert d["allowed"] is False
    assert "missing_validation_result" in d["block_reason"]
    assert len(mem.consolidated.items.values()) == 0


def test_candidate_store_failure_safe():
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(
        memory=mem, item=_dummy_item(),
        candidate_id=None, validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=True,
        knowledge_state_updated=True,
    )
    assert d["allowed"] is False
    assert "missing_candidate" in d["block_reason"]
    assert len(mem.consolidated.items.values()) == 0


def test_kae_failure_safe():
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(
        memory=mem, item=_dummy_item(),
        candidate_id="c1", validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=False,
        knowledge_state_updated=False,
    )
    assert d["allowed"] is False
    assert "missing_kg_verification" in d["block_reason"]
    assert len(mem.consolidated.items.values()) == 0


def test_timeout_degradation_safe():
    mem = _memory()
    r = _router(on=True)

    def kg_verification_timeout():
        raise TimeoutError("kg verification timeout")

    try:
        kg_verified = kg_verification_timeout()
    except TimeoutError:
        kg_verified = False
    d = r.store_item(
        memory=mem, item=_dummy_item(),
        candidate_id="c1", validation_status=VALIDATED_STATUS,
        provenance={"source_id": "s"}, kg_verified=kg_verified,
        knowledge_state_updated=True,
    )
    assert d["allowed"] is False
    assert len(mem.consolidated.items.values()) == 0


def test_incomplete_input_safe():
    mem = _memory()
    r = _router(on=True)
    d = r.store_item(memory=mem, item=_dummy_item())
    assert d["stored"] is True
    assert d["allowed"] is False
    assert len(mem.consolidated.items.values()) == 0


def test_storage_error_never_raises():
    class BrokenMemory:
        consolidated = None

    r = _router(on=False)
    d = r.store_item(memory=BrokenMemory(), item=_dummy_item())
    assert d["stored"] is False
    assert d["allowed"] is False
    assert "storage_error" in d["block_reason"]


def _dummy_item():
    from core.evolutionary_memory import KnowledgeItem

    return KnowledgeItem(
        id="conv_dummy", content="a factual statement about python is true",
        embedding=np.zeros(64), confidence=0.8, creation_time=0.0,
        last_access=0.0, access_count=1, source="conversation:test",
        verified=True,
    )


# ═════════════════════════════════════════════════════════════════════════════
# F — Compatibilità
# ═════════════════════════════════════════════════════════════════════════════
def test_empty_conversation():
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    eng.start_session()
    assert eng.consolidate_knowledge() == 0
    assert len(mem.consolidated.items.values()) == 0


def test_long_conversation():
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    for i in range(20):
        eng.add_turn("assistant",
                     f"Statement {i}: a useful fact, about python tools, is fully described.",
                     session_id=sid)
    items = len(eng.knowledge_items)
    assert items >= 10
    eng.set_consolidation_evidence(**_evidence(candidate_id="c_long"))
    count = eng.consolidate_knowledge()
    assert count == items
    assert len(mem.consolidated.items.values()) == items


def test_duplicate_input():
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    text = "Python is a high-level programming language, widely used, and very popular today."
    eng.add_turn("assistant", text, session_id=sid)
    eng.add_turn("assistant", text, session_id=sid)
    eng.set_consolidation_evidence(**_evidence(candidate_id="c_dup"))
    count = eng.consolidate_knowledge()
    assert count > 0
    assert len(mem.consolidated.items.values()) == count


def test_populated_memory():
    mem = _memory()
    for i in range(3):
        from core.evolutionary_memory import KnowledgeItem
        mem.consolidated.add(KnowledgeItem(
            id=f"pre_{i}", content=f"pre{i}", embedding=np.zeros(64),
            confidence=0.9, creation_time=0.0, last_access=0.0,
            access_count=1, source="pre", verified=True,
        ))
    before = len(mem.consolidated.items.values())
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(**_evidence(candidate_id="c_pop"))
    count = eng.consolidate_knowledge()
    assert count == len(eng.knowledge_items)
    assert len(mem.consolidated.items.values()) == before + count


def test_concurrent_learning():
    mem = _memory()
    r = _router(on=True)
    errors = []

    def worker(i: int):
        try:
            eng = _engine(mem, r)
            sid = eng.start_session()
            _feed_factual(eng, sid)
            eng.set_consolidation_evidence(**_evidence(candidate_id=f"c_{i}"))
            eng.consolidate_knowledge()
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(mem.consolidated.items.values()) >= 8


def test_concurrent_learning_blocked_without_chain():
    mem = _memory()
    r = _router(on=True)
    errors = []

    def worker(_i: int):
        try:
            eng = _engine(mem, r)
            sid = eng.start_session()
            _feed_factual(eng, sid)
            eng.consolidate_knowledge()
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(mem.consolidated.items.values()) == 0


def test_repeated_consolidation_idempotent():
    mem = _memory()
    r = _router(on=True)
    eng = _engine(mem, r)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(**_evidence(candidate_id="c_rep"))
    first = eng.consolidate_knowledge()
    second = eng.consolidate_knowledge()
    assert first == len(eng.knowledge_items)
    assert second == 0
    assert len(mem.consolidated.items.values()) == first


# ═════════════════════════════════════════════════════════════════════════════
# G — Integrazione con ConversationLearningEngine
# ═════════════════════════════════════════════════════════════════════════════
def test_engine_off_byte_identical_to_legacy():
    mem = _memory()
    eng = _engine(mem, _router(on=False))
    sid = eng.start_session()
    _feed_factual(eng, sid)
    count = eng.consolidate_knowledge()
    assert count == len(eng.knowledge_items)
    consolidated = list(mem.consolidated.items.values())
    assert len(consolidated) == count
    assert all(item.verified for item in consolidated)


def test_engine_on_no_evidence_blocks_all():
    mem = _memory()
    eng = _engine(mem, _router(on=True))
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.clear_consolidation_evidence()
    assert eng.consolidate_knowledge() == 0
    assert len(mem.consolidated.items.values()) == 0
    assert all(not k.consolidated for k in eng.knowledge_items)


def test_engine_on_clear_evidence_blocks_again():
    chain = _real_chain()
    mem = _memory()
    eng = _engine(mem, _router(on=True))
    sid = eng.start_session()
    _feed_factual(eng, sid)
    eng.set_consolidation_evidence(
        candidate_id=chain["candidate_id"], validation_status=VALIDATED_STATUS,
        provenance=chain["provenance"], kg_verified=chain["kg_verified"],
        knowledge_state_updated=chain["knowledge_state_updated"],
    )
    first = eng.consolidate_knowledge()
    assert first == len(eng.knowledge_items)
    eng.clear_consolidation_evidence()
    sid2 = eng.start_session()
    _feed_factual(eng, sid2)
    new_items = [k for k in eng.knowledge_items if not k.consolidated]
    assert eng.consolidate_knowledge() == 0
    assert len(mem.consolidated.items.values()) == first
    assert all(not k.consolidated for k in new_items)


def test_engine_default_router_created_when_none():
    mem = _memory()
    eng = _engine(mem)  # router=None → default (legacy)
    assert eng._conversation_router.is_enabled() is False


def test_engine_api_unchanged_legacy_callers():
    # The engine can still be constructed exactly as before 5.13 and
    # consolidate_knowledge still returns the consolidated count.
    mem = _memory()
    eng = ConversationLearningEngine(embed_fn=_embed, memory=mem)
    sid = eng.start_session()
    _feed_factual(eng, sid)
    count = eng.consolidate_knowledge()
    assert isinstance(count, int)
    assert count >= 1
    assert eng.get_stats()["total_knowledge_extracted"] == len(eng.knowledge_items)
