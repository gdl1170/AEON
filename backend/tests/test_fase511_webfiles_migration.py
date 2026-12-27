"""FASE 5.11 — Controlled Legacy Migration: web_files upload path.

First REAL migration: the primary legacy bypass in ``web_files.py``
(``_feed_file_to_memory`` writing chunks directly to ``memory.consolidated``
with ``verified=True``) is routed through a flag-protected
``FileKnowledgeRouter``.

    KNOWLEDGE_PIPELINE_UPLOAD_ENABLED = OFF (default)
        → IDENTICAL legacy behaviour (chunks → consolidated, verified=True)

    KNOWLEDGE_PIPELINE_UPLOAD_ENABLED = ON
        → document → FileKnowledgeRouter → process_file_into_knowledge()
          → CandidateStore → ValidationPipeline → VALIDATED → KAE
          → KG verified → KnowledgeState
        → chunks go ONLY to memory.ephemeral / Candidate, NEVER directly to
          memory.consolidated before validation.

Guarantees under test: rollback (flag OFF == legacy), no direct consolidated
write on the new path, candidates/validation/KnowledgeState chaining, no
regression of the public API, and graceful degradation on CandidateStore /
ValidationPipeline failures.
"""
from __future__ import annotations

import os
import threading

import numpy as np
import pytest

from core.file_knowledge_router import (
    ENV_UPLOAD,
    MODE_KNOWLEDGE,
    MODE_LEGACY,
    STORAGE_CONSOLIDATED,
    STORAGE_EPHEMERAL,
    FileKnowledgeRouter,
    is_upload_pipeline_enabled,
)
from core.state_manager import get_state

# Names `_feed_file_to_memory` reads from module globals — rebound to the
# freshly reset state so assertions inspect the SAME objects the code writes.
_REBIND = (
    "memory", "engine", "ontology", "knowledge_graph", "concept_formation",
    "language_acquisition", "grammar_engine", "concept_emergence",
    "document_provenance", "acquisition",
)

_BASE = (
    "Python is a high-level programming language. "
    "Python supports object-oriented programming. "
    "Django is a web framework. "
    "Pandas is a data analysis library for Python. "
    "Machine learning is a field of artificial intelligence. "
)

# ~3000 chars → 2 chunks of 2000.
DOC = _BASE * 12

PY_DOC = "def add(a, b):\n    return a + b\n\nclass Vector:\n    pass\n" * 40

BINARY_DOC = "".join(chr(c) for c in range(0, 4)) + "text"  # control-char heavy


@pytest.fixture(autouse=True)
def _fresh_route_bindings():
    """Reset state and re-seat shared/route globals onto the fresh state.

    ``get_state().reset()`` rebinds attributes on the singleton, leaving
    references captured at import time (``api.routes._shared`` and
    ``api.routes.web_files``) stale. Re-seat the names the upload path uses so
    every test observes the objects actually written to.
    """
    import api.routes._shared as sh
    import api.routes.web_files as wf
    from core.candidate_knowledge import CandidateKnowledgeStore

    sm = get_state()
    sm.reset()
    # reset() intentionally KEEPS the persistent candidate store and the
    # Knowledge Graph across tests; give each test a fresh store and an empty
    # KG so candidate / KnowledgeState assertions are deterministic.
    fresh_candidates = CandidateKnowledgeStore()
    sm.candidate_store = fresh_candidates
    sm.acquisition.candidates = fresh_candidates
    kg = sm.knowledge_graph
    kg.nodes.clear()
    kg.edges.clear()
    kg._node_index.clear()
    kg._type_index.clear()
    kg._edge_index.clear()
    sh._sm = sm
    wf._sm = sm
    for name in _REBIND:
        value = getattr(sm, name, None)
        setattr(sh, name, value)
        setattr(wf, name, value)
    yield
    os.environ.pop(ENV_UPLOAD, None)


def _feed(doc: str, filename: str = "doc.txt", mode: str = "off") -> dict:
    import api.routes.web_files as wf

    if mode == "on":
        os.environ[ENV_UPLOAD] = "true"
    else:
        os.environ.pop(ENV_UPLOAD, None)
    sm = get_state()
    return wf._feed_file_to_memory(doc, filename, sm.engine.embed_text)


def _kp(r: dict) -> dict:
    return r.get("knowledge_pipeline", {})


def _file_items(items) -> list:
    # FASE 5.11 governs the CHUNK channel only: direct writes performed by the
    # FileKnowledgeRouter. Projected read-model items mirrored by the KAE
    # knowledge hook (KnowledgeMemoryProjection) are a separate, validated
    # memory channel (source "file:", knowledge_state="validated") and must
    # NOT be counted as chunk-channel file items.
    return [
        i for i in items
        if getattr(i, "source", "").startswith("file:")
        and getattr(i, "knowledge_state", "") != "validated"
    ]


def _kg():
    return get_state().knowledge_graph


def _ks():
    from core.knowledge_state import KnowledgeStateBuilder

    return KnowledgeStateBuilder.build(
        domain="python",
        candidate_store=get_state().candidate_store,
        knowledge_graph=get_state().knowledge_graph,
    )


# ═════════════════════════════════════════════════════════════════════════════
# A — Flag semantics
# ═════════════════════════════════════════════════════════════════════════════
def test_flag_defaults_to_off():
    os.environ.pop(ENV_UPLOAD, None)
    assert is_upload_pipeline_enabled() is False


def test_flag_off_on_empty_and_unknown_values():
    for raw in ("", "0", "false", "no", "off", "random"):
        os.environ[ENV_UPLOAD] = raw
        assert is_upload_pipeline_enabled() is False, raw


def test_flag_on_env_true_values():
    for raw in ("1", "true", "yes", "on", "TRUE"):
        os.environ[ENV_UPLOAD] = raw
        assert is_upload_pipeline_enabled() is True, raw


def test_router_mode_and_storage_mapping():
    legacy = FileKnowledgeRouter(enabled=False)
    knowledge = FileKnowledgeRouter(enabled=True)
    assert legacy.mode() == MODE_LEGACY
    assert knowledge.mode() == MODE_KNOWLEDGE
    assert legacy.chunk_storage() == STORAGE_CONSOLIDATED
    assert knowledge.chunk_storage() == STORAGE_EPHEMERAL


def test_router_consolidation_allowed_only_in_legacy():
    assert FileKnowledgeRouter(enabled=False).consolidation_allowed() is True
    assert FileKnowledgeRouter(enabled=True).consolidation_allowed() is False


def test_router_constructor_overrides_env():
    os.environ[ENV_UPLOAD] = "true"
    try:
        assert FileKnowledgeRouter(enabled=False).mode() == MODE_LEGACY
    finally:
        os.environ.pop(ENV_UPLOAD, None)


def test_router_reevaluates_flag_per_instance():
    os.environ.pop(ENV_UPLOAD, None)
    assert FileKnowledgeRouter().mode() == MODE_LEGACY
    os.environ[ENV_UPLOAD] = "true"
    try:
        assert FileKnowledgeRouter().mode() == MODE_KNOWLEDGE
    finally:
        os.environ.pop(ENV_UPLOAD, None)


# ═════════════════════════════════════════════════════════════════════════════
# B — Legacy (OFF) must stay identical
# ═════════════════════════════════════════════════════════════════════════════
def test_legacy_chunks_go_to_consolidated_verified_true():
    r = _feed(DOC, "legacy.txt", mode="off")
    sm = get_state()
    file_items = _file_items(sm.memory.consolidated.items.values())
    assert r["memory_items_count"] == 2
    assert len(file_items) == 2
    assert all(i.verified is True for i in file_items)


def test_legacy_items_keep_legacy_confidence_0_8():
    _feed(DOC, "legacy.txt", mode="off")
    sm = get_state()
    file_items = _file_items(sm.memory.consolidated.items.values())
    assert file_items
    assert all(round(float(i.confidence), 4) == 0.8 for i in file_items)


def test_legacy_chunks_not_routed_to_ephemeral():
    _feed(DOC, "legacy.txt", mode="off")
    sm = get_state()
    assert _file_items(sm.memory.ephemeral.items) == []


def test_legacy_knowledge_pipeline_still_submits_candidates():
    r = _feed(DOC, "legacy.txt", mode="off")
    assert _kp(r)["success"] is True
    assert _kp(r)["candidates_submitted"] >= 1


def test_legacy_api_response_shape():
    r = _feed(DOC, "legacy.txt", mode="off")
    assert "memory_items_count" in r
    assert "knowledge_pipeline" in r
    assert "success" in r
    assert "concepts_extracted" in _kp(r)


# ═════════════════════════════════════════════════════════════════════════════
# C — Knowledge (ON): no direct consolidated write
# ═════════════════════════════════════════════════════════════════════════════
def test_knowledge_chunks_go_to_ephemeral_not_consolidated():
    r = _feed(DOC, "k.txt", mode="on")
    sm = get_state()
    assert r["memory_items_count"] == 2
    assert len(_file_items(sm.memory.ephemeral.items)) == 2
    assert _file_items(sm.memory.consolidated.items.values()) == []


def test_knowledge_items_are_unverified():
    _feed(DOC, "k.txt", mode="on")
    sm = get_state()
    file_items = _file_items(sm.memory.ephemeral.items)
    assert file_items
    assert all(i.verified is False for i in file_items)


def test_knowledge_never_creates_file_item_in_consolidated():
    _feed(DOC, "k.txt", mode="on")
    sm = get_state()
    # No CHUNK-channel file item may reach consolidated in knowledge mode.
    # Validated projection read-model items (knowledge_state="validated") are
    # a separate memory channel and are legitimately present.
    assert _file_items(sm.memory.consolidated.items.values()) == []


def test_knowledge_memory_items_count_equal_to_legacy():
    r_off = _feed(DOC, "same.txt", mode="off")
    r_on = _feed(DOC, "same.txt", mode="on")
    assert r_on["memory_items_count"] == r_off["memory_items_count"]


def test_knowledge_candidates_submitted_to_candidate_store():
    r = _feed(DOC, "k.txt", mode="on")
    assert _kp(r)["candidates_submitted"] >= 1
    assert _kp(r)["success"] is True
    assert get_state().candidate_store.total() >= 1


# ═════════════════════════════════════════════════════════════════════════════
# D — Knowledge chain: CandidateStore → Validation → KAE → KG → KnowledgeState
# ═════════════════════════════════════════════════════════════════════════════
def test_validated_candidates_reach_kg_and_knowledge_state():
    from core.knowledge_state import KnowledgeStateBuilder

    assert KnowledgeStateBuilder._n_validated_relations(_kg()) == 0
    assert _ks().consolidation == 0.0

    r = _feed(DOC, "k.txt", mode="on")

    assert _kp(r)["candidates_validated"] >= 1
    assert get_state().candidate_store.count("validated") >= 1
    assert KnowledgeStateBuilder._n_validated_relations(_kg()) > 0
    assert _ks().consolidation > 0.0


def test_no_kg_or_knowledge_state_change_when_validation_rejects():
    from core.knowledge_state import KnowledgeStateBuilder

    sm = get_state()
    original = sm.acquisition.validate_candidate

    def reject(_candidate_id: str) -> str:
        return "rejected"

    sm.acquisition.validate_candidate = reject
    try:
        r = _feed(DOC, "k.txt", mode="on")
    finally:
        sm.acquisition.validate_candidate = original

    assert _kp(r)["candidates_submitted"] >= 1
    assert _kp(r)["candidates_validated"] == 0
    assert KnowledgeStateBuilder._n_validated_relations(_kg()) == 0
    assert _ks().consolidation == 0.0


def test_no_kg_or_knowledge_state_change_with_zero_candidates():
    import core.knowledge_extraction as ke
    from core.knowledge_state import KnowledgeStateBuilder

    def no_candidates(*args, **kwargs):
        return {"candidates_submitted": 0, "candidates_duplicated": 0, "nodes_ingested": 0}

    original = ke.submit_extracted_knowledge
    ke.submit_extracted_knowledge = no_candidates
    try:
        r = _feed(DOC, "k.txt", mode="on")
    finally:
        ke.submit_extracted_knowledge = original

    assert _kp(r)["candidates_submitted"] == 0
    assert KnowledgeStateBuilder._n_validated_relations(_kg()) == 0
    assert _ks().consolidation == 0.0


def test_candidate_store_error_degrades_gracefully():
    import core.knowledge_extraction as ke

    def boom(*args, **kwargs):
        raise RuntimeError("candidate store down")

    original = ke.submit_extracted_knowledge
    ke.submit_extracted_knowledge = boom
    try:
        r = _feed(DOC, "legacy.txt", mode="off")
    finally:
        ke.submit_extracted_knowledge = original

    assert _kp(r)["success"] is False
    assert "candidate store down" in _kp(r)["error"]
    sm = get_state()
    assert len(_file_items(sm.memory.consolidated.items.values())) == 2


def test_validation_pipeline_error_degrades_gracefully():
    from core.knowledge_state import KnowledgeStateBuilder

    sm = get_state()

    def boom(*args, **kwargs):
        raise RuntimeError("validation pipeline down")

    original = sm.acquisition.validation_pipeline.run
    sm.acquisition.validation_pipeline.run = boom
    try:
        r = _feed(DOC, "k.txt", mode="on")
    finally:
        sm.acquisition.validation_pipeline.run = original

    assert _kp(r)["candidates_submitted"] >= 1
    assert _kp(r)["candidates_validated"] == 0
    assert KnowledgeStateBuilder._n_validated_relations(_kg()) == 0


def test_knowledge_state_ignores_memory_confidence_without_kg():
    """KnowledgeState reads ONLY KG verified content, never memory."""
    from core.evolutionary_memory import EvolutionaryMemory
    from core.knowledge_state import KnowledgeStateBuilder

    mem = EvolutionaryMemory()
    from core.evolutionary_memory import KnowledgeItem

    mem.consolidated.add(KnowledgeItem(
        id="x", content="Python is a language", embedding=np.zeros(64),
        confidence=0.99, verified=True,
        creation_time=0.0, last_access=0.0, access_count=1, source="legacy",
    ))
    ks = KnowledgeStateBuilder.build(
        domain="python",
        candidate_store=get_state().candidate_store,
        knowledge_graph=get_state().knowledge_graph,
    )
    assert ks.consolidation == 0.0


# ═════════════════════════════════════════════════════════════════════════════
# E — Robustness of the upload path
# ═════════════════════════════════════════════════════════════════════════════
def test_empty_document_handled_in_both_modes():
    for mode in ("off", "on"):
        r = _feed("", f"empty_{mode}.txt", mode=mode)
        assert r["memory_items_count"] == 0
        assert _kp(r)["success"] is False
        assert "empty_content" in _kp(r)["error"]


def test_python_source_document_handled_in_both_modes():
    for mode in ("off", "on"):
        r = _feed(PY_DOC, f"code_{mode}.py", mode=mode)
        assert r["memory_items_count"] >= 1
        assert _kp(r)["success"] is True


def test_binary_chunk_is_skipped():
    r = _feed(BINARY_DOC, "bin.txt", mode="off")
    assert r["memory_items_count"] == 0


def test_very_large_document_handled_on():
    large = DOC * 40  # ~120 KB → many chunks
    r = _feed(large, "large.txt", mode="on")
    assert r["memory_items_count"] >= 2
    sm = get_state()
    file_items = _file_items(sm.memory.ephemeral.items)
    assert len(file_items) == r["memory_items_count"]
    assert _file_items(sm.memory.consolidated.items.values()) == []


def test_concurrent_uploads_no_crash():
    r_results = []
    errors = []

    def worker(i: int):
        try:
            r_results.append(_feed(DOC, f"conc_{i}.txt", mode="off"))
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(r_results) == 4
    assert sum(r["memory_items_count"] for r in r_results) == 8
    sm = get_state()
    assert len(_file_items(sm.memory.consolidated.items.values())) == 8


# ═════════════════════════════════════════════════════════════════════════════
# F — API surface & rollback
# ═════════════════════════════════════════════════════════════════════════════
def test_api_response_shape_identical_in_both_modes():
    r_off = _feed(DOC, "shape.txt", mode="off")
    r_on = _feed(DOC, "shape.txt", mode="on")
    assert set(r_off.keys()) == set(r_on.keys())
    assert set(_kp(r_off).keys()) == set(_kp(r_on).keys())


def test_rollback_flag_off_restores_legacy_behavior():
    sm = get_state()
    r_on = _feed(DOC, "rollback.txt", mode="on")
    assert _file_items(sm.memory.consolidated.items.values()) == []

    r_off = _feed(DOC, "rollback.txt", mode="off")
    assert r_off["memory_items_count"] == r_on["memory_items_count"]
    file_items = _file_items(sm.memory.consolidated.items.values())
    assert len(file_items) == r_on["memory_items_count"]
    assert all(i.verified is True for i in file_items)
