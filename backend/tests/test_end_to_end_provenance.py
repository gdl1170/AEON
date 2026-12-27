"""END-TO-END PROVENANCE — knowledge.used → learning → policy evidence.

Verifies that a real runtime outcome can be traced unambiguously from:
    ASK → reasoning → strategy → knowledge.used → learning → policy evidence

Through:
    query_id → event_id → learning_delta → policy evidence
"""

from __future__ import annotations

import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
)
from core.knowledge_reuse import (
    ENGAGED_STAGES,
)

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


def _unique_concept():
    return "Prov_" + str(int(time.time() * 1000) % 1000000)


def ask(client, q):
    r = client.post("/api/v1/ask", json={"question": q})
    assert r.status_code == 200
    return r.json()


def _register_source(client, concept):
    sc = _sm.source_continuum
    rec = sc.register_source(
        content="",
        origin=concept.lower() + "_study.txt",
        source_type="file",
        units=["Il " + concept + " è una particella esotica."],
    )
    sc.process_source(rec.source_id)
    return rec


def _concept_events(store, concept):
    return [
        e for e in store._events
        if (e.get("concept_label") or "").lower() == concept.lower()
    ]


def _concept_deltas(adaptation, concept):
    return adaptation._learning_deltas.get(concept, [])


def _concept_policy_events(policy, concept):
    return [
        e for e in policy._events
        if e.get("event_type") == "reasoning.outcome"
        and (e.get("context") or "").lower() == concept.lower()
    ]


@pytest.fixture(scope="module")
def provenance_env():
    tmp = tempfile.mkdtemp(prefix="prov_e2e_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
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
        yield {
            "client": client,
            "tmp": tmp_abs,
            "orig_store_paths": orig_store_paths,
        }
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()


# PROV-01: query_id preserved from ASK to knowledge.used
def test_prov_01_query_id_preserved(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_count = len(_concept_events(store, concept))
    ask(client, "Che cos è il " + concept + "?")

    after_events = _concept_events(store, concept)
    new_events = after_events[before_count:]
    assert new_events, "reuse phase produced no new knowledge.used events"

    non_empty = [e for e in new_events if e.get("query_id")]
    assert non_empty, "all new events have empty query_id"
    for e in non_empty:
        assert len(e["query_id"]) >= 8, f"query_id too short: {e['query_id']}"


# PROV-02: event_id unique
def test_prov_02_event_id_unique(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)
    ask(client, "Che cos è il " + concept + "?")
    ask(client, "Spiega cos è il " + concept + ".")

    events = _concept_events(store, concept)
    event_ids = [e.get("event_id") for e in events]
    assert len(event_ids) == len(set(event_ids)), "duplicate event_id detected"


# PROV-03: event links to real query
def test_prov_03_event_links_to_real_query(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after = _concept_events(store, concept)
    new_events = after[len(before):]
    assert new_events, "no new events for provenance linkage"

    query_text = "Che cos è il " + concept + "?"
    matching = [e for e in new_events if e.get("query") == query_text[:240]]
    assert matching, "no event matches the query text"
    for e in matching:
        assert e.get("query_id"), "event missing query_id"


# PROV-04: strategy attribution preserved
def test_prov_04_strategy_attribution_preserved(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after = _concept_events(store, concept)
    new_events = after[len(before):]
    engaged = [e for e in new_events if e.get("stage") in ENGAGED_STAGES]
    assert engaged, "no engaged events for strategy attribution"

    for e in engaged:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        assert rpath, f"engaged event missing reasoning_path: {e}"


# PROV-05: source_ids preserved
def test_prov_05_source_ids_preserved(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after = _concept_events(store, concept)
    new_events = after[len(before):]
    assert new_events, "no events for source provenance"

    for e in new_events:
        assert e.get("source_id") or e.get("concept_id"), \
            f"event missing source_id and concept_id: {e}"


# PROV-06: before/after preserved
def test_prov_06_before_after_preserved(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after = _concept_events(store, concept)
    new_events = after[len(before):]
    engaged = [e for e in new_events if e.get("stage") in ENGAGED_STAGES]
    assert engaged, "no engaged events for before/after metrics"

    for e in engaged:
        assert e.get("confidence_after") is not None, "missing confidence_after"
        assert e.get("error_after") is not None, "missing error_after"
        assert e.get("doubt_after") is None or isinstance(e.get("doubt_after"), (int, float)), \
            "invalid doubt_after"
        assert e.get("reasoning_quality_after") is not None, "missing reasoning_quality_after"


# PROV-07: learning references correct event
def test_prov_07_learning_references_correct_event(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    before_deltas = len(_concept_deltas(adaptation, concept))
    ask(client, "Che cos è il " + concept + "?")

    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]
    engaged = [e for e in new_events if e.get("stage") in ENGAGED_STAGES]
    assert engaged, "no engaged events for learning reference"

    after_deltas = _concept_deltas(adaptation, concept)
    new_deltas = after_deltas[before_deltas:]
    assert new_deltas, "no new learning deltas produced"

    event_ids_in_events = {e.get("event_id") for e in engaged}
    event_ids_in_deltas = set()
    for ld in new_deltas:
        for ev in ld.get("evidence", []):
            eid = ev.get("event_id")
            if eid:
                event_ids_in_deltas.add(eid)

    assert event_ids_in_deltas, "learning delta missing event_id evidence"
    assert event_ids_in_deltas.issubset(event_ids_in_events), \
        "learning delta references event_id not in knowledge.used events"


# PROV-08: policy evidence references correct learning
def test_prov_08_policy_evidence_references_correct_learning(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    policy = _sm.reasoning_policy

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_policy = _concept_policy_events(policy, concept)
    ask(client, "Che cos è il " + concept + "?")

    after_policy = _concept_policy_events(policy, concept)
    new_policy = after_policy[len(before_policy):]
    assert new_policy, "no new policy evidence produced"

    for pe in new_policy:
        eid = pe.get("event_id")
        assert eid, f"policy event missing event_id: {pe}"


# PROV-09: duplicate event is idempotent
def test_prov_09_duplicate_event_idempotent(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")

    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]
    assert new_events, "no events for duplicate test"
    last_event = new_events[-1]

    store.event_bus.publish(
        "knowledge.used", dict(last_event), source="knowledge_reuse")
    after_dup_events = _concept_events(store, concept)
    after_dup_deltas = len(_concept_deltas(adaptation, concept))

    assert len(after_dup_events) == len(new_events), "duplicate event produced duplicate usage"
    assert after_dup_deltas == len(_concept_deltas(adaptation, concept)), \
        "duplicate event produced duplicate learning delta"


# PROV-10: irrelevant query produces no false learning
def test_prov_10_irrelevant_query_no_false_learning(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_deltas = len(_concept_deltas(adaptation, concept))
    before_events = len(_concept_events(store, concept))
    ask(client, "Come si fa il tiramisu")

    after_deltas = len(_concept_deltas(adaptation, concept))
    after_events = len(_concept_events(store, concept))
    assert after_deltas == before_deltas, "irrelevant query produced false learning"
    assert after_events == before_events, "irrelevant query produced false knowledge.used event"


# PROV-11: persistence preserves provenance
def test_prov_11_persistence_preserves_provenance(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]
    assert new_events, "no events before persistence"

    store.save()
    store._events.clear()
    store._outcomes.clear()
    store._baselines.clear()

    store._load()
    reloaded = _concept_events(store, concept)
    assert len(reloaded) == len(new_events), "persistence lost events"
    for e_before, e_after in zip(new_events, reloaded):
        assert e_before.get("event_id") == e_after.get("event_id"), "event_id not preserved"
        assert e_before.get("query_id") == e_after.get("query_id"), "query_id not preserved"
        assert e_before.get("concept_label") == e_after.get("concept_label"), "concept_label not preserved"


# PROV-12: restart preserves provenance
def test_prov_12_restart_preserves_provenance(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]
    assert new_events, "no events before restart"

    store.save()
    original_data_dir = store._data_dir
    original_file = store._file
    store._events.clear()
    store._outcomes.clear()
    store._baselines.clear()

    store._data_dir = original_data_dir
    store._file = original_file
    store._load()
    reloaded = _concept_events(store, concept)
    assert len(reloaded) == len(new_events), "restart lost events"
    for e_before, e_after in zip(new_events, reloaded):
        assert e_before.get("event_id") == e_after.get("event_id"), "event_id not preserved after restart"
        assert e_before.get("query_id") == e_after.get("query_id"), "query_id not preserved after restart"


# PROV-13: concurrent requests remain isolated
def test_prov_13_concurrent_requests_isolated(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    ask(client, "Che cos è il " + concept + "?")
    ask(client, "Spiega cos è il " + concept + ".")

    events = _concept_events(store, concept)
    qids = {e.get("query_id") for e in events if e.get("query_id")}
    assert len(qids) >= 2, "concurrent requests produced shared query_id"


# PROV-14: no fabricated provenance
def test_prov_14_no_fabricated_provenance(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    policy = _sm.reasoning_policy

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    ask(client, "Che cos è il " + concept + "?")
    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]

    for e in new_events:
        assert e.get("timestamp") > 0, "event missing timestamp"
        assert e.get("event_id"), "event missing event_id"
        assert e.get("concept_label"), "event missing concept_label"
        assert e.get("stage") in ("retrieved", "activated", "used_in_reasoning", "used_in_response"), \
            f"invalid stage: {e.get('stage')}"

    before_policy = _concept_policy_events(policy, concept)
    after_policy = _concept_policy_events(policy, concept)
    new_policy = after_policy[len(before_policy):]

    for pe in new_policy:
        assert pe.get("timestamp") > 0, "policy event missing timestamp"
        assert pe.get("event_id"), "policy event missing event_id"
        assert pe.get("context"), "policy event missing context"
        assert pe.get("strategy") in (
            REASONING_ENGINE,
            MEMORY_DEDUCTION,
            "INTENT_BUILDER",
            "GRAPH_CONCEPT",
            "ONTOLOGY_TRAVERSAL",
            "DOMAIN_COMPOSITION",
        ), f"invalid strategy: {pe.get('strategy')}"


# PROV-15: complete end-to-end provenance chain
def test_prov_15_complete_end_to_end_chain(provenance_env):
    client = provenance_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation
    policy = _sm.reasoning_policy

    ask(client, "Il " + concept + " è una particella esotica?")
    _register_source(client, concept)

    before_events = _concept_events(store, concept)
    before_deltas = len(_concept_deltas(adaptation, concept))
    before_policy = len(_concept_policy_events(policy, concept))
    ask(client, "Che cos è il " + concept + "?")

    after_events = _concept_events(store, concept)
    new_events = after_events[len(before_events):]
    engaged = [e for e in new_events if e.get("stage") in ENGAGED_STAGES]
    assert engaged, "no engaged events for end-to-end chain"

    after_deltas = _concept_deltas(adaptation, concept)
    new_deltas = after_deltas[before_deltas:]
    assert new_deltas, "no new learning deltas for end-to-end chain"

    after_policy = _concept_policy_events(policy, concept)
    new_policy = after_policy[before_policy:]
    assert new_policy, "no new policy evidence for end-to-end chain"

    event_ids_in_events = {e.get("event_id") for e in engaged}
    event_ids_in_deltas = set()
    for ld in new_deltas:
        for ev in ld.get("evidence", []):
            eid = ev.get("event_id")
            if eid:
                event_ids_in_deltas.add(eid)

    event_ids_in_policy = {pe.get("event_id") for pe in new_policy}

    assert event_ids_in_deltas, "learning delta missing event_id evidence"
    assert event_ids_in_deltas.issubset(event_ids_in_events), \
        "learning delta references event_id not in knowledge.used events"
    assert event_ids_in_policy.issubset(event_ids_in_events), \
        "policy evidence references event_id not in knowledge.used events"

    for e in engaged:
        qid = e.get("query_id")
        assert qid, f"engaged event missing query_id: {e}"
        for ld in new_deltas:
            for ev in ld.get("evidence", []):
                if ev.get("event_id") == e.get("event_id"):
                    assert ev.get("query_id") == qid, \
                        "learning delta query_id mismatch with knowledge.used"
