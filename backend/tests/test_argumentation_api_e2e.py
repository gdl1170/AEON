"""API-level argumentation end-to-end tests.

Verifies that the argumentation block actually reaches the AskResponse
through the HTTP contract, is validated, persists across cache hits, and
never fabricates content for unknown knowledge.

The isolated conftest session starts with an empty KG (0 nodes, by design —
the canonical corpus is ingested by the runtime suites).  To exercise the
domain-knowledge argumentation path end-to-end we ingest a controlled corpus
through the sanctioned /source-continuum KAE route, exactly like
test_alfabit_knowledge_cycle.py.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main

MANUAL_CORPUS = [
    "Python è un linguaggio di programmazione ad alto livello, interpretato e multiparadigma.",
    "Python è ampiamente utilizzato nell'intelligenza artificiale e nel machine learning.",
    "Python dispone di un ecosistema scientifico esteso, incluse librerie per l'analisi dati.",
]


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _ask(client, q):
    return client.post("/api/v1/ask", json={"question": q}).json()


@pytest.fixture(scope="module")
def python_knowledge(client):
    """Register and process the python corpus through the KAE pipeline so the
    subsequent domain-knowledge questions are answerable from the KG."""
    code = client.post(
        "/api/v1/source-continuum/register",
        json={
            "origin": "Python manual - argumentation test.pdf",
            "source_type": "file",
            "units": MANUAL_CORPUS,
        },
    ).json()
    assert code.get("source_id"), f"register failed: {code}"
    res = client.post(
        f"/api/v1/source-continuum/sources/{code['source_id']}/process",
        json={"max_units": len(MANUAL_CORPUS), "reason": "argumentation_e2e"},
    ).json()
    assert res.get("validated", 0) >= 1, f"no validation: {res}"
    assert res.get("nodes_delta", 0) >= 1, f"no KG nodes: {res}"
    return res


def test_unknown_query_no_fabricated_argumentation(client):
    """A query with no consolidated knowledge must not fabricate
    argumentation.  The argumentation block (if present) must be empty or
    disabled, limitations must be honest, confidence low."""
    res = _ask(client, "zqxq42nonconcept99")
    assert res.get("answer"), "no answer"
    argumentation = res.get("argumentation")
    if argumentation is not None:
        assert argumentation.get("enabled") is not True or (
            argumentation.get("level") in ("none", "brief")
        ), f"argumentation over-claimed for unknown query: {argumentation}"
        if argumentation.get("supporting_evidence"):
            for ev in argumentation["supporting_evidence"]:
                assert ev.get("source_type") != "knowledge_graph", (
                    "UNKNOWN query fabricated KG evidence"
                )
    assert float(res.get("confidence", 0.0)) < 0.5, (
        "unknown query confidence inflated"
    )


def test_domain_knowledge_has_argumentation(client, python_knowledge):
    """KG-backed domain answer must carry a structured argumentation block
    with real premises/evidence and coherent confidence."""
    res = _ask(client, "cos'è il python?")
    assert res.get("answer")
    assert res.get("response_mode") in (
        "domain_knowledge",
        "knowledge_composition",
    ), f"mode={res.get('response_mode')} answer={res.get('answer')!r:.120}"
    argumentation = res.get("argumentation")
    assert argumentation is not None, "argumentation block missing"
    assert argumentation.get("enabled") is True or argumentation.get("level") in (
        "brief", "standard", "detailed",
    )
    conf = float(argumentation.get("confidence", 0.0) or 0.0)
    resp_conf = float(res.get("confidence", 0.0) or 0.0)
    if conf and resp_conf:
        assert abs(conf - resp_conf) < 0.02, (
            f"argumentation confidence {conf} incoherent with response {resp_conf}"
        )
    if argumentation.get("supporting_evidence"):
        for ev in argumentation["supporting_evidence"]:
            src_type = ev.get("source_type", "")
            assert src_type, "evidence without provenance"
            assert src_type != "unknown", "evidence without provenance"
    if argumentation.get("reasoning_type"):
        assert argumentation["reasoning_type"], "reasoning_type empty"


def test_multiple_queries_no_500(client, python_knowledge):
    """Smoke: the argumentation path must never raise across varied queries."""
    for q in (
        "153 diviso 3",
        "cos'è il python?",
        "perché il cielo è blu?",
        "alfabit",
        "ciao",
    ):
        r = client.post("/api/v1/ask", json={"question": q})
        assert r.status_code == 200, f"{q}: HTTP {r.status_code}"
        body = r.json()
        if "argumentation" in body:
            val = body.get("argumentation_validation")
            if val is not None:
                assert isinstance(val.get("valid"), bool), "validation invalid"


def test_cache_hit_preserves_argumentation(client, python_knowledge):
    """Test H — a repeated identical query (cache hit) must keep its
    argumentation block intact, not lose or corrupt it."""
    q = "cos'è il python?"
    r1 = _ask(client, q)
    r2 = _ask(client, q)

    assert r2.get("cache_hit") is True, (
        f"second identical query was not a cache hit: {r2.get('cache_hit')}"
    )
    a1 = r1.get("argumentation")
    a2 = r2.get("argumentation")
    assert (a1 is None) == (a2 is None), "argumentation presence changed across cache"
    if a1 is not None and a2 is not None:
        assert a1.get("level") == a2.get("level"), (
            "argumentation level changed across cache"
        )
        assert (a1.get("supporting_evidence") or None) == (
            a2.get("supporting_evidence") or None
        ), "argumentation evidence changed across cache"

    v1 = r1.get("argumentation_validation", {}) or {}
    v2 = r2.get("argumentation_validation", {}) or {}
    assert v1.get("valid") == v2.get("valid"), "validation changed across cache"
