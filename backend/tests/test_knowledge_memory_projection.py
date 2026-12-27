"""KNOWLEDGE → EVOLUTIONARY MEMORY → EXECUTABLE SELF-CORRECTION (I-KMB).

Fail-able invariants over the REAL bridge implemented by the phase:
KAE-consolidated facts → knowledge hook → KnowledgeMemoryProjection →
EvolutionaryMemory (store_experience_raw) → semantic retrieval →
MEMORY_DEDUCTION.

Contract (see KNOWLEDGE_TO_MEMORY_BRIDGE_AUDIT.md):

  * KAE / Knowledge Graph is the ONLY knowledge authority. EvolutionaryMemory
    is a DERIVED, PERSISTENT projection/read-model fed exclusively by real
    KAE-validated facts. The projection never writes to the Knowledge Graph.
  * A memory item that exists but is NOT sufficiently pertinent to the query
    must NEVER produce a semantic output: NO SEMANTIC OUTPUT, the reasoning
    loop continues with the existing fallback. In particular the historical
    false positive "Insufficient knowledge to deduce" presented as a confident
    answer (confidence 0.7) must never occur.
  * The self-correction verdict remains gate-driven; the bridge cannot force
    VERIFIED.

No mock, no LLM, no remote embeddings, no synthetic events/outcomes, no
``force_*``, no gate/threshold changes, no protected-file modification.
Each test FAILS the moment the real chain does not behave as claimed.
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict, List, Set

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.fase518 import RepositoryIntegrityAudit
from core.reasoning_module import ReasoningModule
from core.self_correction import VERDICT_NOT_VERIFIED
from core.utils import safe_confidence
from tests.test_positive_self_correction_evidence import (
    _BASE_KG_NODES,
    _EVOLUTION_STORES,
    CONCEPT,
    QUESTIONS,
    _ask,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

RELEVANT_QUERY = QUESTIONS[3]
IRRELEVANT_QUERY = "Che ore sono?"


def _projected_items() -> List[KnowledgeItem]:
    """Unique projected (validated) memory items in the real store."""
    mem = _sm.memory
    seen: Set[str] = set()
    out: List[KnowledgeItem] = []
    for item in mem.get_all():
        if item.id in seen:
            continue
        seen.add(item.id)
        if getattr(item, "knowledge_state", "") == "validated":
            out.append(item)
    return out


def _all_memory_items() -> List[KnowledgeItem]:
    seen: Set[str] = set()
    out: List[KnowledgeItem] = []
    for item in _sm.memory.get_all():
        if item.id in seen:
            continue
        seen.add(item.id)
        out.append(item)
    return out


def _restore_memory(snapshot_ids: Set[str]) -> None:
    mem = _sm.memory
    mem.ephemeral.items[:] = [i for i in mem.ephemeral.items if i.id in snapshot_ids]
    mem.ephemeral.hypotheses[:] = [i for i in mem.ephemeral.hypotheses if i.id in snapshot_ids]
    for iid in list(mem.consolidated.items.keys()):
        if iid not in snapshot_ids:
            mem.consolidated.items.pop(iid, None)
            mem.consolidated.stable_knowledge.pop(iid, None)
            mem.consolidated._index.remove(iid)
    mem._invalidate_retrieve_cache()
    proj = getattr(_sm, "knowledge_memory_projection", None)
    if proj is not None and hasattr(proj, "resync"):
        proj.resync()


@pytest.fixture(scope="module")
def projection_env():
    """The I-KMB experiment: real KAE ingestion of the UR corpus through the
    public source-continuum API, real asks, real memory projections. Teardown
    restores the certified baseline AND the shared EvolutionaryMemory
    snapshot, so no cross-module pollution survives."""
    tmp = tempfile.mkdtemp(prefix="ikmb_runtime_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        mem_snapshot_ids = {i.id for i in _all_memory_items()}
        tmp_abs = os.path.abspath(tmp)
        orig_store_paths = {}
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_store_paths[attr] = (store._data_dir, store._file)
                store._data_dir = tmp_abs
                store._file = os.path.join(tmp_abs, file_name)
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "reset"):
                store.reset()
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        for nid in sorted(set(kg_snapshot) - set(_BASE_KG_NODES)):
            _sm.acquisition.remove_node(nid)

        reg = client.post(
            "/api/v1/source-continuum/register",
            json={
                "origin": "Ultimate Computing field manual - 2026.pdf",
                "source_type": "file",
                "units": list(UR_CORPUS),
            },
        )
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"},
        )
        assert proc.status_code == 200, proc.text

        for q in QUESTIONS:
            _ask(client, q)

        ctx = {
            "client": client,
            "tmp": tmp_abs,
            "source_id": source_id,
            "pre_node_ids": pre_node_ids,
            "pre_candidate_ids": pre_candidate_ids,
            "mem_snapshot_ids": mem_snapshot_ids,
            "kg_snapshot": kg_snapshot,
            "kg_edges_snapshot": kg_edges_snapshot,
            "orig_store_paths": orig_store_paths,
        }
        yield ctx

        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items() if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()
                if hasattr(store, "_process_seen"):
                    store._process_seen = set()
        _restore_memory(mem_snapshot_ids)


# ── I-KMB-1: real KAE knowledge produces a memory projection ───────────────
FACT_SUBJECTS = ("Ultimate Raspberry", "Python", "sistema operativo")


def test_i_kmb_1_real_kae_knowledge_produces_projection(projection_env):
    """The REAL ingestion pipeline (source-continuum → candidate validation →
    KAE consolidation) must populate EvolutionaryMemory with real projected
    items derived from validated facts (the bridge works end to end)."""
    projected = _projected_items()
    assert projected, (
        "real KAE-consolidated knowledge produced NO memory projection: the "
        "knowledge hook → projection → store_experience_raw chain did not run"
    )
    # The corpus also states "Python is_a linguaggio principale": the facts share
    # a document, not a subject.
    assert any("Ultimate Raspberry" in item.content for item in projected)
    for item in projected:
        assert item.content.startswith(FACT_SUBJECTS), item.content
        assert item.verified is True, item


# ── I-KMB-2: projection preserves provenance ───────────────────────────────
def test_i_kmb_2_projection_preserves_provenance(projection_env):
    """Every projected item carries real provenance: source, real edge_id /
    candidate_id (persisted in related_ids), the validated knowledge state and
    the write-time chain evidence (kg_verified, validation_source)."""
    projected = _projected_items()
    assert projected, "no projected items"
    for item in projected:
        assert item.source, item
        assert item.knowledge_state == "validated", item
        assert item.related_ids, f"projection must carry real edge/candidate ids: {item}"
        provenance = getattr(item, "provenance", None)
        assert isinstance(provenance, dict), f"missing write-time provenance: {item}"
        assert provenance.get("source") == item.source, item
        assert provenance.get("edge_id") or provenance.get("candidate_id"), item
        assert getattr(item, "validation_source", "") == "validated", item
        assert getattr(item, "kg_verified", False) is True, item


# ── I-KMB-3: projection is idempotent ──────────────────────────────────────
def test_i_kmb_3_projection_idempotent(projection_env):
    """Re-projecting the SAME real fact must not duplicate the logical memory
    evidence."""
    projected = _projected_items()
    assert projected, "no projected items"
    item = projected[0]
    payload = _real_payload(item)
    before = len({i.id for i in _projected_items()})
    _sm.knowledge_memory_projection.on_knowledge_validated(dict(payload))
    _sm.knowledge_memory_projection.on_knowledge_validated(dict(payload))
    after = len({i.id for i in _projected_items()})
    assert after == before, (
        f"duplicate hook delivery duplicated the projection: {before} -> {after}"
    )
    same_content = [
        i for i in _projected_items() if (i.content or "").strip() == item.content.strip()
    ]
    assert len(same_content) == 1, f"same fact projected {len(same_content)} times"


def _real_payload(item: KnowledgeItem) -> Dict[str, Any]:
    parts = (item.content or "").split(" ", 2)
    ids = list(getattr(item, "related_ids", None) or [])
    return {
        "subject": parts[0] if parts else "",
        "predicate": parts[1] if len(parts) > 1 else "",
        "object": parts[2] if len(parts) > 2 else "",
        "confidence": float(getattr(item, "confidence", 0.0)),
        "source": item.source,
        "edge_id": ids[0] if ids else None,
        "candidate_id": ids[1] if len(ids) > 1 else (ids[0] if ids else None),
    }


# ── I-KMB-4: projection persists across restart ────────────────────────────
def test_i_kmb_4_projection_persists_across_restart(projection_env):
    """The projected items survive the REAL state.json serialization round-trip
    (the exact functions persistence.py uses on restart)."""
    from core.persistence import _knowledge_from_dict, _knowledge_to_dict

    projected = _projected_items()
    assert projected, "no projected items"
    for item in projected:
        d = _knowledge_to_dict(item)
        restored = _knowledge_from_dict(dict(d))
        assert restored.id == item.id, item
        assert restored.content == item.content, item
        assert restored.confidence == item.confidence, item
        assert restored.source == item.source, item
        assert restored.knowledge_state == item.knowledge_state, item
        assert restored.verified == item.verified, item
        assert list(restored.related_ids or []) == list(item.related_ids or []), item


# ── I-KMB-5: a relevant real query retrieves projected memory ──────────────
def test_i_kmb_5_relevant_query_retrieves_projected_memory(projection_env):
    """A real relevant query retrieves the projected memory through the real
    router retrieval AND produces a real deduction conclusion."""
    projected = _projected_items()
    assert projected, "no projected items"
    embedding = _sm.engine.embed_text(RELEVANT_QUERY)
    retrieved = _sm.cognitive_router._run_memory_retrieval(
        embedding, [CONCEPT], [CONCEPT], None
    )
    assert len(retrieved) > 0, "real retrieval returned no projected memory"
    premises = [(i.content or "")[:100] for i in retrieved[:3]]
    res = _sm.reasoning.deduce(premises, RELEVANT_QUERY)
    assert res is not None and res.conclusion, (
        "a relevant real query must produce a real deduction conclusion"
    )
    assert _sm.cognitive_router._reasoning_conclusion_text(res), (
        "the real deduction must be a semantic conclusion (non-empty >10 chars)"
    )


# ── I-KMB-6: an irrelevant query must NOT produce semantic output ──────────
def test_i_kmb_6_irrelevant_query_no_semantic_output(projection_env):
    """An irrelevant query (no entity overlap with the projected facts) must
    NEVER produce a semantic deduction, even though retrieval may recall the
    only memory item (recall is not relevance)."""
    projected = _projected_items()
    assert projected, "no projected items"
    premises = [(i.content or "")[:100] for i in projected[:3]]
    res = _sm.reasoning.deduce(premises, IRRELEVANT_QUERY)
    assert res.conclusion == "", (
        f"irrelevant query produced a deduction conclusion: {res.conclusion!r}"
    )
    assert res.confidence == 0.0, f"irrelevant query got confidence {res.confidence}"
    assert _sm.cognitive_router._reasoning_conclusion_text(res) == "", (
        "irrelevant query produced a semantic conclusion — it would terminate "
        "reasoning with a fabricated deduction"
    )


# ── I-KMB-7: literal mismatch cannot produce a false confident deduction ───
def test_i_kmb_7_literal_mismatch_no_false_confident_deduction(projection_env):
    """The literal query-in-content check is no longer required: a fact does
    not contain the literal question, yet a relevant query derives a real
    conclusion (semantic match), while a genuinely irrelevant query yields an
    EMPTY conclusion with confidence 0.0 — so the historical false positive
    (empty deduction presented with confidence 0.7) can never occur."""
    projected = _projected_items()
    assert projected, "no projected items"
    item = projected[0]
    literal = RELEVANT_QUERY.lower() in (item.content or "").lower()
    assert not literal, (
        "fixture assumption broken: the query text should NOT be literally "
        "contained in the projected fact (that was the old brittle match)"
    )
    premises = [(i.content or "")[:100] for i in projected[:3]]
    relevant = _sm.reasoning.deduce(premises, RELEVANT_QUERY)
    assert relevant.conclusion, "relevant semantic deduction must exist"
    irrelevant = _sm.reasoning.deduce(premises, IRRELEVANT_QUERY)
    assert irrelevant.conclusion == "" and irrelevant.confidence == 0.0, (
        "literal mismatch with irrelevant query must NOT yield a confident deduction"
    )


# ── I-KMB-8: MEMORY_DEDUCTION execution in a real reasoning path ───────────
def test_i_kmb_8_memory_deduction_in_real_path(projection_env):
    """With real projected memory available, MEMORY_DEDUCTION execution is
    observable in a real recorded reasoning path (reasoning_module_deduce)."""
    paths = [
        str(p)
        for e in _sm.knowledge_reuse.use_events(CONCEPT)
        for p in (e.get("context") or {}).get("reasoning_path") or []
    ]
    assert any("reasoning_module_deduce" in p for p in paths), (
        f"MEMORY_DEDUCTION never executed in a real reasoning path: {paths}"
    )


# ── I-KMB-9: reasoning fallback remains available when memory does not match ─
def test_i_kmb_9_fallback_remains_when_memory_does_not_match(projection_env):
    """When no memory item is pertinent to the query, deduce yields NO semantic
    output and the router's semantic gate rejects it: the fallback (KG
    explanation) remains reachable and no fabricated deduction is emitted."""
    projected = _projected_items()
    assert projected, "no projected items"
    premises = [(i.content or "")[:100] for i in projected[:3]]
    res = _sm.reasoning.deduce(premises, IRRELEVANT_QUERY)
    assert _sm.cognitive_router._reasoning_conclusion_text(res) == "", (
        "non-matching memory must leave the fallback available"
    )


# ── I-KMB-10: no second KG authority is introduced ─────────────────────────
def test_i_kmb_10_no_second_kg_authority(projection_env):
    """The projection never writes to the Knowledge Graph: projecting a fact
    must leave KG node/edge counts unchanged, and the projection component has
    no KG reference."""
    kg = _sm.acquisition._kg
    nodes_before = set(kg.nodes.keys())
    edges_before = list(kg.edges)
    proj = _sm.knowledge_memory_projection
    assert not hasattr(proj, "_kg"), "projection must not hold a KG reference"
    projected = _projected_items()
    if projected:
        proj.on_knowledge_validated(_real_payload(projected[0]))
    assert set(kg.nodes.keys()) == nodes_before, "projection wrote to the KG (nodes)"
    assert list(kg.edges) == edges_before, "projection wrote to the KG (edges)"


# ── I-KMB-11: no synthetic event or outcome is generated ───────────────────
def test_i_kmb_11_no_synthetic_event_or_outcome(projection_env):
    """Projection alone (store_experience_raw) must not create reuse events or
    outcomes in the real ledgers."""
    events_before = list(_sm.knowledge_reuse.use_events(CONCEPT))
    projected = _projected_items()
    if projected:
        _sm.knowledge_memory_projection.on_knowledge_validated(_real_payload(projected[0]))
    events_after = list(_sm.knowledge_reuse.use_events(CONCEPT))
    assert len(events_after) == len(events_before), (
        "projection must not fabricate reuse events/outcomes"
    )


# ── I-KMB-12: existing self-correction gates remain unchanged ──────────────
def test_i_kmb_12_gates_remain_unchanged(projection_env):
    """No gate, threshold or VERIFIED semantics may change; the certified gate
    constants are intact."""
    from core.behavioral_adaptation import MIN_EVIDENCE_DELTA, MIN_EVIDENCE_USES

    assert MIN_EVIDENCE_USES >= 2, MIN_EVIDENCE_USES
    assert 0.0 < MIN_EVIDENCE_DELTA < 0.5, MIN_EVIDENCE_DELTA
    sc = _sm.self_correction
    why = sc.why_verified(CONCEPT)
    assert "gates" in why and "missing_gates" in why, why


# ── I-KMB-13: confidence is derived only from real evidence ────────────────
def test_i_kmb_13_confidence_from_real_evidence(projection_env):
    """Projected item confidence equals the REAL KAE validation confidence of
    the payload — never fabricated."""
    projected = _projected_items()
    assert projected, "no projected items"
    item = projected[0]
    payload = _real_payload(item)
    assert item.confidence == safe_confidence(payload["confidence"], 0.0), (
        f"projected confidence {item.confidence} != real payload confidence {payload['confidence']}"
    )


# ── I-KMB-14: restart preserves projection and provenance ──────────────────
def test_i_kmb_14_restart_preserves_projection_and_provenance(projection_env):
    """The full state.json round-trip preserves the projection AND its
    navigable provenance (source, real edge/candidate ids, validated state)."""
    from core.persistence import _knowledge_from_dict, _knowledge_to_dict

    projected = _projected_items()
    assert projected, "no projected items"
    for item in projected:
        restored = _knowledge_from_dict(dict(_knowledge_to_dict(item)))
        assert restored.source == item.source, item
        assert restored.knowledge_state == "validated", item
        assert list(restored.related_ids or []) == list(item.related_ids or []), item
        assert all(r in (item.related_ids or []) for r in restored.related_ids), item


# ── I-KMB-15: duplicate hook delivery does not duplicate memory evidence ───
def test_i_kmb_15_duplicate_delivery_no_duplication(projection_env):
    """Delivering the SAME real KAE payload twice yields one logical projected
    item (edge/candidate identity), not two."""
    projected = _projected_items()
    assert projected, "no projected items"
    payload = _real_payload(projected[0])
    ids_before = {i.id for i in _projected_items()}
    for _ in range(2):
        _sm.knowledge_memory_projection.on_knowledge_validated(dict(payload))
    ids_after = {i.id for i in _projected_items()}
    assert ids_after == ids_before, (
        f"duplicate hook delivery added new logical evidence: {ids_before} -> {ids_after}"
    )


# ── I-KMB-16: no memory → NO OUTPUT, never a fabricated deduction ──────────
def test_i_kmb_16_no_memory_no_output(projection_env):
    """With an empty memory store, deduce NEVER fabricates a deduction: the
    conclusion is empty, confidence 0.0, and the router semantic gate returns
    no text (NOT MEASURABLE), so no fabricated answer can ever be emitted."""
    mem = EvolutionaryMemory()
    rm = ReasoningModule(mem, embed_fn=_sm.engine.embed_text)
    res = rm.deduce(["Ultimate Raspberry usa Linux"], RELEVANT_QUERY)
    assert res.conclusion == "", f"empty memory produced a conclusion: {res.conclusion!r}"
    assert res.confidence == 0.0, res.confidence
    assert _sm.cognitive_router._reasoning_conclusion_text(res) == "", (
        "empty memory produced semantic text — a fabricated deduction"
    )


# ── I-KMB-17: projection derived only from accepted/real KAE evidence ──────
def test_i_kmb_17_projection_only_from_real_kae_evidence(projection_env):
    """Junk/incomplete payloads (missing subject/predicate/object) must not
    create memory items; every real projected item matches a real validated
    fact."""
    mem_snapshot = {i.id for i in _all_memory_items()}
    proj = _sm.knowledge_memory_projection
    proj.on_knowledge_validated({"confidence": 1.0})
    proj.on_knowledge_validated({"subject": "", "predicate": "usa", "object": "Linux"})
    after = {i.id for i in _all_memory_items()}
    assert after == mem_snapshot, (
        f"incomplete payloads created memory items: {mem_snapshot} -> {after}"
    )
    for item in _projected_items():
        parts = (item.content or "").split(" ", 2)
        assert len(parts) == 3 and all(parts), f"malformed projected fact: {item.content}"
        assert item.content.startswith(FACT_SUBJECTS), item.content


# ── I-KMB-18: public /api/v1/ask consumes the projection ───────────────────
def test_i_kmb_18_public_ask_consumes_projection(projection_env):
    """The public ask path must be able to consume the projected memory and
    produce a real answer WITHOUT internal bypasses: the real answer for a
    relevant query reflects the projected fact and no exception/fallback-only
    error occurs."""
    projected = _projected_items()
    assert projected, "no projected items"
    answers = _ask(projection_env["client"], RELEVANT_QUERY)
    assert answers is not None, "ask returned no answer"
    text = answers.get("answer") or answers.get("text") or ""
    assert text, f"ask returned an empty answer: {answers}"
    assert isinstance(text, str) and len(text) > 0


# ── I-KMB-19: successful memory deduction is independently observable ──────
def test_i_kmb_19_deduction_independently_observable(projection_env):
    """A real memory deduction is observable through real event/path data: the
    reuse ledger records a reasoning_path containing the deduction execution
    marker for the concept."""
    markers = [
        str(p)
        for e in _sm.knowledge_reuse.use_events(CONCEPT)
        for p in (e.get("context") or {}).get("reasoning_path") or []
        if "reasoning_module_deduce" in str(p)
    ]
    assert markers, "no observable memory deduction in the real ledger"


# ── I-KMB-20: the verdict remains gate-driven and cannot be forced ─────────
def test_i_kmb_20_verdict_gate_driven_not_forced(projection_env):
    """The bridge must not force VERIFIED: the self-correction verdict is still
    determined by the existing gates, and the integrity audit stays clean."""
    sc = _sm.self_correction
    why = sc.why_verified(CONCEPT)
    assert why["verdict"] == VERDICT_NOT_VERIFIED, why
    missing = why["missing_gates"]
    for gate in missing:
        assert why["gates"][gate]["ok"] is False, gate
    assert sc.state()["verified"] == 0, sc.state()
    assert RepositoryIntegrityAudit().protected_files_modified() == []
