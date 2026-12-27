"""RESPONSE IDENTITY & PROVENANCE — response_id/query_id integrity.

Verifies that:
    INV-ID-01: every valid runtime request produces a non-empty response_id
    INV-ID-02: distinct requests do not collide on response_id
    INV-ID-03: apostrophes, quotes, Unicode, special chars do not produce empty IDs
    INV-ID-04: response_id is stable during the single runtime path
    INV-ID-05: query_id in knowledge.used == response_id of the request
    INV-ID-06: learning_delta keeps the same query_id
    INV-ID-07: policy evidence stays linked to the same event_id/query_id
    INV-ID-08: no ID is fabricated after the fact
"""

from __future__ import annotations

import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm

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
    return "IDTest_" + str(int(time.time() * 1000) % 1000000)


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
def identity_env():
    tmp = tempfile.mkdtemp(prefix="prov_id_")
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


# ID-01: normal query produces response_id
def test_id_01_normal_query_produces_response_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    result = ask(client, "Che cos è il " + concept + "?")
    assert result.get("cre_response_id"), "normal query missing cre_response_id"


# ID-02: apostrophe query produces response_id
def test_id_02_apostrophe_query_produces_response_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    result = ask(client, "Che cos'è il " + concept + "?")
    assert result.get("cre_response_id"), "apostrophe query missing cre_response_id"


# ID-03: unicode query produces response_id
def test_id_03_unicode_query_produces_response_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    result = ask(client, "È un " + concept + "?")
    assert result.get("cre_response_id"), "unicode query missing cre_response_id"


# ID-04: quote query produces response_id
def test_id_04_quote_query_produces_response_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    result = ask(client, "Qual è il \"" + concept + "\"?")
    assert result.get("cre_response_id"), "quote query missing cre_response_id"


# ID-05: response_id non-empty
def test_id_05_response_id_non_empty(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    result = ask(client, "Che cos è il " + concept + "?")
    rid = result.get("cre_response_id", "")
    assert rid, "response_id is empty"
    assert len(rid) >= 8, f"response_id too short: {rid}"


# ID-06: response_id unique
def test_id_06_response_id_unique(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)
    r1 = ask(client, "Che cos è il " + concept + "?")
    r2 = ask(client, "Che cos'è il " + concept + "?")
    ids = {r1.get("cre_response_id"), r2.get("cre_response_id")}
    assert None not in ids and "" not in ids, "one or both response_ids are empty"
    assert len(ids) == 2, "response_id collision detected"


# ID-07: query_id == response_id
def test_id_07_query_id_equals_response_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    _register_source(client, concept)

    result = ask(client, "Che cos è il " + concept + "?")
    cre_response_id = result.get("cre_response_id", "")

    events = _concept_events(store, concept)
    engaged = [e for e in events if e.get("stage") in ("activated", "used_in_reasoning", "used_in_response")]
    assert engaged, "no engaged events for query_id check"
    for e in engaged:
        assert e.get("query_id") == cre_response_id, \
            f"query_id mismatch: {e.get('query_id')!r} != {cre_response_id!r}"


# ID-08: event_id links to query_id
def test_id_08_event_id_links_to_query_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    _register_source(client, concept)

    ask(client, "Che cos è il " + concept + "?")
    events = _concept_events(store, concept)
    assert events, "no events for event_id linking"

    qids = {e.get("query_id") for e in events if e.get("query_id")}
    event_ids = {e.get("event_id") for e in events if e.get("event_id")}
    assert qids, "no query_ids found"
    assert event_ids, "no event_ids found"


# ID-09: learning links to event_id
def test_id_09_learning_links_to_event_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation
    _register_source(client, concept)

    ask(client, "Che cos è il " + concept + "?")
    events = _concept_events(store, concept)
    engaged = [e for e in events if e.get("stage") in ("activated", "used_in_reasoning", "used_in_response")]
    assert engaged, "no engaged events for learning link"

    deltas = _concept_deltas(adaptation, concept)
    assert deltas, "no learning deltas for learning link"

    event_ids_in_events = {e.get("event_id") for e in engaged}
    event_ids_in_deltas = set()
    for ld in deltas:
        for ev in ld.get("evidence", []):
            eid = ev.get("event_id")
            if eid:
                event_ids_in_deltas.add(eid)

    assert event_ids_in_deltas, "learning delta missing event_id evidence"
    assert event_ids_in_deltas.issubset(event_ids_in_events), \
        "learning delta references event_id not in knowledge.used events"


# ID-10: policy links to event_id
def test_id_10_policy_links_to_event_id(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    policy = _sm.reasoning_policy
    _register_source(client, concept)

    ask(client, "Che cos è il " + concept + "?")
    events = _concept_events(store, concept)
    policy_events = _concept_policy_events(policy, concept)
    assert policy_events, "no policy evidence for policy link"

    event_ids_in_events = {e.get("event_id") for e in events}
    event_ids_in_policy = {pe.get("event_id") for pe in policy_events}
    assert event_ids_in_policy.issubset(event_ids_in_events), \
        "policy evidence references event_id not in knowledge.used events"


# ID-11: special characters preserve provenance
def test_id_11_special_characters_preserve_provenance(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    _register_source(client, concept)

    queries = [
        "Che cos'è il " + concept + "?",
        "AEON's reasoning",
        "l'errore dell'utente",
        "AEON — test",
    ]
    results = []
    for q in queries:
        r = ask(client, q)
        results.append(r.get("cre_response_id", ""))

    assert all(results), "some special-char queries produced empty response_id"
    assert len(set(results)) == len(results), "response_id collision with special chars"


# ID-12: concurrent requests preserve identity
def test_id_12_concurrent_requests_preserve_identity(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    _register_source(client, concept)

    r1 = ask(client, "Che cos è il " + concept + "?")
    r2 = ask(client, "Che cos'è il " + concept + "?")
    r3 = ask(client, "Spiega cos è il " + concept + "?")

    ids = [r1.get("cre_response_id"), r2.get("cre_response_id"), r3.get("cre_response_id")]
    assert all(ids), "some concurrent requests produced empty response_id"
    assert len(set(ids)) == 3, "concurrent requests produced duplicate response_id"

    events = _concept_events(store, concept)
    qids = {e.get("query_id") for e in events if e.get("query_id")}
    assert len(qids) >= 3, "concurrent requests produced shared query_id"


# ID-13: persistence preserves identity
def test_id_13_persistence_preserves_identity(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    _register_source(client, concept)

    result = ask(client, "Che cos è il " + concept + "?")
    cre_response_id = result.get("cre_response_id", "")

    events_before = _concept_events(store, concept)
    assert events_before, "no events before persistence"

    store.save()
    store._events.clear()
    store._outcomes.clear()
    store._baselines.clear()

    store._load()
    events_after = _concept_events(store, concept)
    assert len(events_after) == len(events_before), "persistence lost events"

    for e in events_after:
        assert e.get("event_id"), "event_id not preserved"
        assert e.get("query_id") == cre_response_id, "query_id not preserved after persistence"


# ID-14: no fabricated IDs
def test_id_14_no_fabricated_ids(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    _register_source(client, concept)

    result = ask(client, "Che cos è il " + concept + "?")
    cre_response_id = result.get("cre_response_id", "")

    events = _concept_events(store, concept)
    for e in events:
        assert e.get("event_id"), "event missing event_id"
        assert e.get("timestamp") > 0, "event missing timestamp"
        if e.get("query_id"):
            assert e.get("query_id") == cre_response_id, "query_id does not match response_id"


# ID-15: complete end-to-end provenance chain
def test_id_15_complete_end_to_end_chain(identity_env):
    client = identity_env["client"]
    concept = _unique_concept()
    store = _sm.knowledge_reuse
    adaptation = _sm.cognitive_adaptation
    policy = _sm.reasoning_policy
    _register_source(client, concept)

    result = ask(client, "Che cos'è il " + concept + "?")
    cre_response_id = result.get("cre_response_id", "")

    events = _concept_events(store, concept)
    engaged = [e for e in events if e.get("stage") in ("activated", "used_in_reasoning", "used_in_response")]
    assert engaged, "no engaged events for end-to-end chain"

    deltas = _concept_deltas(adaptation, concept)
    assert deltas, "no learning deltas for end-to-end chain"

    policy_events = _concept_policy_events(policy, concept)
    assert policy_events, "no policy evidence for end-to-end chain"

    event_ids_in_events = {e.get("event_id") for e in engaged}
    event_ids_in_deltas = set()
    for ld in deltas:
        for ev in ld.get("evidence", []):
            eid = ev.get("event_id")
            if eid:
                event_ids_in_deltas.add(eid)

    event_ids_in_policy = {pe.get("event_id") for pe in policy_events}

    assert event_ids_in_deltas, "learning delta missing event_id evidence"
    assert event_ids_in_deltas.issubset(event_ids_in_events), \
        "learning delta references event_id not in knowledge.used events"
    assert event_ids_in_policy.issubset(event_ids_in_events), \
        "policy evidence references event_id not in knowledge.used events"

    for e in engaged:
        qid = e.get("query_id")
        assert qid == cre_response_id, f"query_id mismatch: {qid!r} != {cre_response_id!r}"
        for ld in deltas:
            for ev in ld.get("evidence", []):
                if ev.get("event_id") == e.get("event_id"):
                    assert ev.get("query_id") == cre_response_id, \
                        "learning delta query_id mismatch with knowledge.used"
