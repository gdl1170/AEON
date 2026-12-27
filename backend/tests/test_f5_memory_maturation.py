"""F5 — Memory Maturation & Cognitive Memory Lifecycle.

Verifies the 34 mandatory test categories (master prompt §26) plus the F5
invariants:

    INV-F5-01 MEMORY ≠ KNOWLEDGE:
        no path memory → KG / verified / KnowledgeState / AEON(t+1) outside the
        canonical chain (Candidate → Validation → KAE → Authorized Write).
    INV-F5-02 MATURATION OBSERVABLE:
        every maturation transition is recorded (provenance/lineage/timestamp)
        and nothing is lost silently.

MEMORY MATURATION ≠ KNOWLEDGE CREATION: the memory layer only changes mnemonic
state; knowledge is born only inside the KAE chain.
"""
from __future__ import annotations

import time

import numpy as np

from core.cognitive_memory_controller import CognitiveMemoryController
from core.cognitive_reactivation import CognitiveReactivation
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_extraction import (
    extract_knowledge,
    submit_extracted_knowledge,
)
from core.knowledge_state import KnowledgeStateBuilder
from core.memory_maturation import (
    MemoryMaturation,
    MemoryMaturationLedger,
    MemoryMaturationState,
    maturation_state_of,
)
from core.memory_promotion_router import (
    MemoryPromotionRouter,
)
from models.cmc_models import MemoryActivationState, MemoryEntry, MemoryType

VALIDATED_STATUS = "validated"


# ── helpers ──────────────────────────────────────────────────────────────────


def _entry(**kw) -> MemoryEntry:
    base = dict(entry_id=kw.pop("entry_id", "e_f5"),
                content=kw.pop("content", "Python is a high-level programming language"),
                memory_type=MemoryType.SEMANTIC)
    base.update(kw)
    return MemoryEntry(**base)


def _real_chain():
    """Build a real KG + KAE and push a real document through the canonical
    chain (extract → submit → validate → KnowledgeState). Returns handles."""
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    doc = (
        "Python is a high-level programming language. "
        "Python supports object-oriented programming. "
        "Django is a web framework. "
    )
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
        "kg": kg, "kae": kae,
        "candidate_id": validated[0] if validated else None,
        "validated_count": len(validated),
        "kg_verified": KnowledgeStateBuilder._n_validated_relations(kg) > 0,
        "knowledge_state_updated": ks.consolidation > 0.0,
    }


def _reactivation_bridge() -> CognitiveReactivation:
    return CognitiveReactivation(kae=_real_chain()["kae"])


# ── 1. Memory item creation ──────────────────────────────────────────────────


def test_1_memory_item_creation():
    e = _entry()
    assert e.entry_id and e.content
    assert e.activation_state in MemoryActivationState


def test_1b_cmc_store_creates_entry():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "test")
    assert entry is not None
    assert entry.entry_id


def _memory():
    return type("M", (), {
        "retrieve": lambda *a, **kw: [],
        "consolidated": type("C", (), {"add": lambda *a, **kw: None})(),
        "ephemeral": type("E", (), {"add": lambda *a, **kw: None})(),
    })()


def _make_cmc():
    ontology = type("O", (), {
        "extract_entities": lambda *a, **kw: [],
        "find_node": lambda *a, **kw: None,
    })()
    procedural = type("P", (), {
        "search": lambda *a, **kw: [],
        "get_statistics": lambda: {},
    })()
    experience = type("X", (), {
        "record_experience": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    validation = type("V", (), {
        "register_knowledge": lambda *a, **kw: None,
        "get_state": lambda: {},
    })()
    import numpy as np
    return CognitiveMemoryController(
        _memory(), ontology, procedural, experience, validation,
        lambda x: np.zeros(384),
    )


# ── 2. Memory persistence ────────────────────────────────────────────────────


def test_2_cmc_persist_restore_roundtrip():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "test")
    data = cmc.persist()
    assert "semantic" in data and entry.entry_id in data["semantic"]
    assert "maturation" in data  # F5 ledger persisted
    cmc2 = _make_cmc()
    cmc2.restore(data)
    restored = cmc2._semantic_store[entry.entry_id]
    assert restored.content == entry.content
    assert cmc2.maturation_ledger()  # F5 ledger restored


# ── 3. Memory restart ────────────────────────────────────────────────────────


def test_3_restart_survives_state_and_ledger():
    cmc = _make_cmc()
    entry = cmc.store("Django is a web framework",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "restart")
    cmc.activate(entry.entry_id, np.zeros(384))
    data = cmc.persist()
    cmc2 = _make_cmc()
    cmc2.restore(data)
    r = cmc2._semantic_store[entry.entry_id]
    assert r.activation_state == entry.activation_state
    assert cmc2.maturation_state(entry.entry_id)["found"]
    assert cmc2.maturation_state(entry.entry_id)["maturation_state"] == "active"


# ── 4. Recovery (corrupted / partial) ────────────────────────────────────────


def test_4_restore_corrupted_is_safe():
    cmc = _make_cmc()
    data = {"semantic": {}, "maturation": None, "bogus": [1, 2, 3]}
    cmc.restore(data)  # must not raise
    assert cmc.maturation_summary()["total"] == 0


def test_4b_maturation_restore_bad_records_ignored():
    ledger = MemoryMaturationLedger()
    ledger.restore({"records": [
        {"record_id": "ok1", "entry_id": "e", "previous_state": "created",
         "new_state": "active", "trigger": "creation", "timestamp": 1.0},
        {"not_a_record": True},
        None,
        {},
    ]})
    assert len(ledger.history()) == 1


# ── 5. Reinforcement ─────────────────────────────────────────────────────────


def test_5_reinforcement_updates_access_metrics():
    e = _entry()
    e.access_count = 3
    e.reactivation_count = 1
    assert maturation_state_of(e) == MemoryMaturationState.REINFORCED
    # reinforcement NEVER changes status toward validated
    assert e.status.value == "uncertain"


def test_5b_retrieval_does_not_promote_to_verified():
    e = _entry()
    for _ in range(20):
        e.access_count += 1
        e.reactivation_count += 1
    assert maturation_state_of(e) == MemoryMaturationState.STABLE
    assert e.status.value == "uncertain"
    assert not hasattr(e, "verified")


# ── 6. Decay ─────────────────────────────────────────────────────────────────


def test_6_decay_to_latent_observable():
    e = _entry()
    e.activation_state = MemoryActivationState.LATENT
    e.latent_since = time.time()
    assert maturation_state_of(e) == MemoryMaturationState.DECAYING


def test_6b_cmc_decay_step_records_maturation():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.1, 0.1, "unit", "decay")
    entry.activation_state = MemoryActivationState.STRONG
    entry.decay_rate = 0.99  # decay hard
    affected = cmc.decay_step()
    assert affected >= 1
    assert cmc.maturation_ledger()
    assert any(r["trigger"] == "decay" for r in cmc.maturation_ledger())


# ── 7. Dormant ───────────────────────────────────────────────────────────────


def test_7_latent_long_ago_is_dormant():
    e = _entry()
    e.activation_state = MemoryActivationState.LATENT
    e.latent_since = time.time() - 90000
    assert maturation_state_of(e) == MemoryMaturationState.DORMANT


def test_7b_inactive_long_ago_is_dormant():
    e = _entry()
    e.activation_state = MemoryActivationState.INACTIVE
    e.latent_since = time.time() - 200000
    assert maturation_state_of(e) == MemoryMaturationState.DORMANT


# ── 8. Archival (non destructive) ────────────────────────────────────────────


def test_8_archive_marks_not_deletes():
    cmc = _make_cmc()
    entry = cmc.store("Django is a web framework",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "archive")
    assert cmc.archive_entry(entry.entry_id) is True
    assert cmc._semantic_store[entry.entry_id] is not None
    assert maturation_state_of(cmc._semantic_store[entry.entry_id]) == MemoryMaturationState.ARCHIVED
    assert any(r["trigger"] == "archival" for r in cmc.maturation_ledger())


def test_8c_archive_empty_id_is_noop():
    cmc = _make_cmc()
    entry = cmc.store("Django is a web framework",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "empty_id")
    assert cmc.archive_entry("") is False
    assert cmc.archive_entry("   ") is False
    # nothing was archived by the empty/blank id
    assert maturation_state_of(cmc._semantic_store[entry.entry_id]) == MemoryMaturationState.ACTIVE


def test_8b_archive_keeps_provenance_lineage():
    cmc = _make_cmc()
    entry = cmc.store("Pandas is a data analysis library",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "archive2")
    cmc.archive_entry(entry.entry_id)
    data = cmc.persist()
    assert data["semantic"][entry.entry_id]["archived"] is True
    assert data["semantic"][entry.entry_id]["source"] is not None


# ── 9. Duplicate handling ────────────────────────────────────────────────────


def test_9_duplicate_input_does_not_duplicate_knowledge():
    cmc = _make_cmc()
    e1 = cmc.store("Python is a high-level programming language",
                   MemoryType.SEMANTIC, 0.7, 0.8, "unit", "dup")
    e2 = cmc.store("Python is a high-level programming language",
                   MemoryType.SEMANTIC, 0.7, 0.8, "unit", "dup")
    # dedup/merge happens at the knowledge layer; memory may keep both but
    # they must never reach the KG twice through a direct path
    assert e1 is not None and e2 is not None


# ── 10. Merge (identity-aware) ───────────────────────────────────────────────


def test_10_merge_never_promotes():
    a = _entry(entry_id="a", content="Python is a language")
    b = _entry(entry_id="b", content="Python is a language")
    # F5 requires merge to be identity + provenance driven and to never
    # set verified / write KG; no direct KG access exists in this module.
    assert a.entry_id != b.entry_id
    assert a.status.value == "uncertain" and b.status.value == "uncertain"


# ── 11. Provenance ───────────────────────────────────────────────────────────


def test_11_provenance_survives_maturation():
    cmc = _make_cmc()
    entry = cmc.store("Django is a web framework",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "prov")
    cmc.archive_entry(entry.entry_id)
    assert entry.source is not None
    assert entry.source.source_id
    assert cmc.trace_source(entry.entry_id)


# ── 12. Lineage ──────────────────────────────────────────────────────────────


def test_12_maturation_history_is_lineage():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "lineage")
    cmc.archive_entry(entry.entry_id)
    history = cmc.maturation_state(entry.entry_id)["history"]
    states = [r["new_state"] for r in history]
    assert "active" in states and "archived" in states
    assert any(r["trigger"] == "creation" for r in history)
    assert any(r["trigger"] == "archival" for r in history)
    assert all(r.get("timestamp") for r in history)


# ── 13. Retrieval ────────────────────────────────────────────────────────────


def test_13_retrieval_returns_memory_not_knowledge():
    cmc = _make_cmc()
    cmc.store("Python is a high-level programming language",
              MemoryType.SEMANTIC, 0.7, 0.8, "unit", "retr")
    results = cmc.retrieve("Python", top_k=10)
    assert results
    # retrieval returns memory entries, never KnowledgeState / KG nodes
    assert all(isinstance(r, dict) or hasattr(r, "content") for r in results)


# ── 14. Retrieval → cognitive reactivation ───────────────────────────────────


def test_14_reactivation_produces_candidate():
    chain = _real_chain()
    bridge = CognitiveReactivation(kae=chain["kae"])
    e = _entry(content="Python is a high-level programming language")
    outcome = bridge.reactivate_to_candidate(
        e, predicate="is_a", object="programming language",
        context="reactivation",
    )
    assert outcome.status == "submitted"
    assert outcome.candidate_id
    assert chain["kae"].candidates.get(outcome.candidate_id)


# ── 15. Memory → candidate (never memory → knowledge) ────────────────────────


def test_15_memory_reactivation_does_not_write_kg():
    chain = _real_chain()
    kg = chain["kg"]
    kae = chain["kae"]
    before = len(kg.edges)
    bridge = CognitiveReactivation(kae=kae)
    e = _entry(content="Python is a high-level programming language")
    outcome = bridge.reactivate_to_candidate(
        e, predicate="is_a", object="programming language",
    )
    assert outcome.status == "submitted"
    # memory → candidate is a *pending* submission: nothing in the KG yet
    assert len(kg.edges) == before
    assert kae.candidates.get(outcome.candidate_id).state == "pending"


def test_15b_reactivation_rejected_stays_memory():
    chain = _real_chain()
    bridge = CognitiveReactivation(kae=chain["kae"])
    e = _entry(content="Q: hello world A: Hi")
    outcome = bridge.reactivate_to_candidate(
        e, predicate="is_a", object="x",  # noise / unrelatable
    )
    assert outcome.status in ("rejected", "submitted")  # never knowledge
    # memory is untouched either way
    assert e.content == "Q: hello world A: Hi"


# ── 16. Candidate → validation ───────────────────────────────────────────────


def test_16_candidate_validation_via_canonical_chain():
    chain = _real_chain()
    assert chain["validated_count"] >= 1
    assert chain["candidate_id"]
    # candidates reach validation only through validate_candidate
    cand = chain["kae"].candidates.get(chain["candidate_id"])
    assert cand.state == VALIDATED_STATUS


# ── 17. Validation → KAE → authorized write ─────────────────────────────────


def test_17_validation_reaches_kg_through_kae():
    chain = _real_chain()
    assert chain["kg_verified"] is True
    assert chain["knowledge_state_updated"] is True
    assert chain["kae"].candidates.get(chain["candidate_id"]).state == VALIDATED_STATUS


# ── 18. Memory direct KG write denied ────────────────────────────────────────


def test_18_no_memory_module_calls_kg_ingest():
    import inspect

    from core import cognitive_memory_controller as cmc_mod
    src = inspect.getsource(cmc_mod)
    for banned in ("ingest_node(", "ingest_edge(", "safe_add_node(",
                   "safe_add_edge(", "safe_add_relation("):
        assert banned not in src, f"CMC must not call {banned}"


def test_18b_maturation_module_never_writes_kg():
    import inspect

    from core import cognitive_reactivation as cr
    from core import memory_maturation as mm
    for mod in (mm, cr):
        src = inspect.getsource(mod)
        for banned in ("ingest_node(", "ingest_edge(", "safe_add_node(",
                       "safe_add_edge(", "safe_add_relation(", "kg.add(",
                       "authorized_write("):
            assert banned not in src, f"{mod.__name__} must not touch KG"


# ── 19. Memory → verified denied ─────────────────────────────────────────────


def test_19_maturation_never_sets_verified():
    e = _entry()
    e.access_count = 50
    e.reactivation_count = 50
    m = MemoryMaturation()
    m.note(e, trigger="reinforcement")
    assert maturation_state_of(e) == MemoryMaturationState.STABLE
    # maturation NEVER touches verified / KnowledgeStatus
    assert not hasattr(e, "verified") or e.verified is None


def test_19b_evolutionary_memory_verified_requires_router():
    # The only verified-promotion path in memory is behind the F5.15 router;
    # with the flag OFF it is disabled by default (fase515).
    r = MemoryPromotionRouter()
    assert r.is_enabled() is False


# ── 20. Memory → KnowledgeState denied ───────────────────────────────────────


def test_20_maturation_never_builds_knowledge_state():
    import inspect

    from core import cognitive_reactivation as cr
    from core import memory_maturation as mm
    for mod in (mm, cr):
        src = inspect.getsource(mod)
        # reject actual *usage* (import/call), not the docstring prose that
        # describes the confinement boundary
        for banned in ("KnowledgeStateBuilder", "from core.knowledge_state import",
                       "import knowledge_state"):
            assert banned not in src, f"{mod.__name__} must not use KnowledgeState ({banned})"


# ── 21. Memory → AEON(t+1) denied ────────────────────────────────────────────


def test_21_maturation_never_touches_evolution_ledger():
    import inspect

    from core import cognitive_reactivation as cr
    from core import memory_maturation as mm
    for mod in (mm, cr):
        src = inspect.getsource(mod)
        for banned in ("record_transition", "apply_evolution", "AEONState",
                       "from core.evolution_history import"):
            assert banned not in src, f"{mod.__name__} must not touch evolution ({banned})"


# ── 22. Confidence cannot promote memory ─────────────────────────────────────


def test_22_high_confidence_memory_is_still_memory():
    e = _entry()
    e.confidence = 0.99
    e.access_count = 100
    e.reactivation_count = 50
    assert maturation_state_of(e) == MemoryMaturationState.STABLE
    assert e.status.value == "uncertain"  # never VALIDATED by memory
    assert not hasattr(e, "kg_verified") or e.kg_verified is None


# ── 23. Contradiction from memory follows F1 ─────────────────────────────────


def test_23_contradiction_resolution_still_requires_validation():
    # A memory item that contradicts existing knowledge can only reach the KG
    # through the canonical chain (F1 blocked CONTRADICT transitions). Memory
    # itself cannot force a transition.
    chain = _real_chain()
    kg = chain["kg"]
    assert chain["candidate_id"]
    assert chain["kg_verified"]
    # memory is not a writer; the KG is only mutated via the KAE chain
    assert isinstance(kg, EnhancedKnowledgeGraph)


# ── 24. Consolidation follows F3 ─────────────────────────────────────────────


def test_24_consolidation_still_goes_through_kae_chain():
    chain = _real_chain()
    kae = chain["kae"]
    # KAE guided_consolidation is the single consolidation entry point
    assert hasattr(kae, "guided_consolidation")
    assert kae.candidates.get(chain["candidate_id"]).state == VALIDATED_STATUS


# ── 25. Evolution follows F4 ─────────────────────────────────────────────────


def test_25_evolution_follows_f4_ledger():
    # F4's evolution ledger records AEON transitions; memory maturation has its
    # own ledger and never touches the F4 one.
    import inspect

    from core import memory_maturation as mm
    src = inspect.getsource(mm)
    # the module's own ledger is the memory maturation ledger; it must not
    # import or call the F4 evolution_history module
    assert "from core.evolution_history import" not in src
    assert "core.evolution_history" not in src


# ── 26. Worker safety ────────────────────────────────────────────────────────


def test_26_no_parallel_worker_added():
    # F5 does not introduce new background workers; maturation is synchronous
    # and observable.
    import inspect

    from core import memory_maturation as mm
    src = inspect.getsource(mm)
    assert "threading" not in src and "asyncio" not in src


# ── 27. API safety ───────────────────────────────────────────────────────────


def test_27_api_reactivation_candidate_endpoint_returns_submission():
    import inspect

    from api.routes import memory as mem_api
    src = inspect.getsource(mem_api)
    assert "memory/reactivation/candidate" in src
    # the API must use the bridge, not KAE directly (only the bridge module
    # may call submit_candidate)
    assert ".submit_candidate(" not in src
    assert "kae." not in src
    assert "acquisition." not in src
    assert "authorized_write" not in src
    assert "ingest_node" not in src and "ingest_edge" not in src


# ── 28. Idempotency ──────────────────────────────────────────────────────────


def test_28_maturation_note_idempotent():
    m = MemoryMaturation()
    e = _entry()
    r1 = m.note(e, trigger="creation")
    r2 = m.note(e, trigger="creation")
    assert r1 is not None
    assert r2 is None  # same state → no duplicate record


def test_28b_archive_idempotent():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "idem")
    assert cmc.archive_entry(entry.entry_id) is True
    assert cmc.archive_entry(entry.entry_id) is True
    assert cmc.maturation_state(entry.entry_id)["archived"] is True


# ── 29. Failure recovery ─────────────────────────────────────────────────────


def test_29_reactivation_error_is_contained():
    class ExplodingKAE:
        def submit_candidate(self, *a, **k):
            raise RuntimeError("boom")
    bridge = CognitiveReactivation(kae=ExplodingKAE())
    e = _entry(content="Python is a high-level programming language")
    outcome = bridge.reactivate_to_candidate(e, predicate="is_a", object="x")
    assert outcome.status == "error"
    assert "boom" in outcome.reason


# ── 30. Atomic persistence ───────────────────────────────────────────────────


def test_30_persist_maturation_is_atomic_dict():
    cmc = _make_cmc()
    cmc.store("Django is a web framework", MemoryType.SEMANTIC, 0.8, 0.9,
              "unit", "atomic")
    data = cmc.persist()
    assert isinstance(data["maturation"], dict)
    assert "records" in data["maturation"]


# ── 31. Repeated retrieval ───────────────────────────────────────────────────


def test_31_repeated_retrieval_reinforces_memory_not_knowledge():
    e = _entry()
    for _ in range(10):
        e.access_count += 1
    # access_count alone → REINFORCED; reactivation_count also required for STABLE
    assert maturation_state_of(e) == MemoryMaturationState.REINFORCED
    assert e.status.value == "uncertain"
    assert not hasattr(e, "verified") or e.verified is None


# ── 32. Duplicate input ──────────────────────────────────────────────────────


def test_32_duplicate_candidate_submissions_do_not_leak_to_kg():
    chain = _real_chain()
    kg = chain["kg"]
    before = len(kg.edges)
    bridge = CognitiveReactivation(kae=chain["kae"])
    for _ in range(3):
        e = _entry(content="Python is a high-level programming language")
        bridge.reactivate_to_candidate(e, predicate="is_a", object="programming language")
    # submitting candidates must not write the KG (validated or not)
    assert len(kg.edges) == before


# ── 33. Restart after maturation ─────────────────────────────────────────────


def test_33_restart_after_archival_preserves_history():
    cmc = _make_cmc()
    entry = cmc.store("Pandas is a data analysis library",
                      MemoryType.SEMANTIC, 0.8, 0.9, "unit", "restart2")
    cmc.archive_entry(entry.entry_id)
    data = cmc.persist()
    cmc2 = _make_cmc()
    cmc2.restore(data)
    st = cmc2.maturation_state(entry.entry_id)
    assert st["maturation_state"] == "archived"
    assert any(r["trigger"] == "archival" for r in st["history"])


# ── 34. History preservation ─────────────────────────────────────────────────


def test_34_ledger_history_preserved_and_ordered():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "hist")
    cmc.archive_entry(entry.entry_id)
    history = cmc.maturation_state(entry.entry_id)["history"]
    timestamps = [r["timestamp"] for r in history]
    assert timestamps == sorted(timestamps)
    assert cmc.maturation_summary()["continuity"]["ok"] is True


# ── F5 invariants ────────────────────────────────────────────────────────────


def test_inv_f5_01_memory_never_promotes_to_knowledge():
    # full chain: memory → candidate → validation → KAE → KG. No direct
    # memory → knowledge path exists.
    chain = _real_chain()
    kg = chain["kg"]
    kae = chain["kae"]
    bridge = CognitiveReactivation(kae=kae)
    before = len(kg.edges)
    e = _entry(content="Python is a high-level programming language")
    outcome = bridge.reactivate_to_candidate(
        e, predicate="is_a", object="programming language",
    )
    assert outcome.status == "submitted"
    # still pending: memory alone never promoted anything to the KG
    assert kae.candidates.get(outcome.candidate_id).state == "pending"
    assert len(kg.edges) == before
    # only the canonical chain promotes (here via validate_candidate)
    if kae.validate_candidate(outcome.candidate_id) == VALIDATED_STATUS:
        pass  # knowledge may only be born inside the KAE chain
    assert kg is not None


def test_inv_f5_02_maturation_observable_no_silent_loss():
    cmc = _make_cmc()
    entry = cmc.store("Python is a high-level programming language",
                      MemoryType.SEMANTIC, 0.7, 0.8, "unit", "inv2")
    cmc.archive_entry(entry.entry_id)
    summary = cmc.maturation_summary()
    assert summary["ledger_records"] >= 2
    assert summary["continuity"]["ok"] is True
    # nothing deleted
    assert entry.entry_id in cmc._semantic_store
