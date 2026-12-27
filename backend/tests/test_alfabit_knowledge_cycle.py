"""Alfabit full knowledge-cycle regression test.

Task-driven (2026-09-09): verify the complete cognitive knowledge cycle for a
previously-unknown concept:

    unknown concept ("alfabit")
      -> no_knowledge answer (semantic signal, NO fabrication, real counters)
      -> content acquisition via the sanctioned /source-continuum (KAE, INV-11)
      -> extraction + candidate + validation + consolidation -> KG nodes/edges
      -> /ask answers the domain from the rescued knowledge

Regression it locks:

1. Case A — an unknown concept must produce a truthful "Segnale semantico"
   diagnostic (zero nodes/candidates), never invented facts; the knowledge-gap
   it creates is recorded as waiting_for_evidence.
2. Case B — after real content is ingested through the KAE, the same domain is
   answerable from the KG (response_mode domain_knowledge), counters > 0.
3. Stale-response-cache guard — the pre-acquisition "Segnale semantico" answer
   was served again for the SAME query embedding AFTER the KG had evolved,
   because ResponseCache (ask.py) only keyed on the question embedding and
   never invalidated on knowledge mutation. Now the knowledge fingerprint
   (KG nodes/edges + real candidates + gaps) becomes part of the cache key, so
   the identical repeated query is recomputed against the evolved state.

Runs only in a conftest module epoch: the sanctioned /source-continuum path
touches gap_store and self_correction (conflicting-candidate ledger) which
conftest redirects to the epoch dir, so backend/data and state.json stay
untouched (P1 guard).
"""

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm

ALFABIT_CORPUS = [
    "Alfabit è un modulo cognitivo di ricerca e classificazione.",
    "Alfabit organizza concetti in livelli gerarchici.",
    "Alfabit supporta la deduzione di relazioni tra entità.",
    "Alfabit integra una memoria associativa ad accesso rapido.",
    "Alfabit è implementato nel linguaggio di programmazione Python.",
]


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _ask(client, q):
    return client.post("/api/v1/ask", json={"question": q}).json()


def _register_and_process(client, corpus=ALFABIT_CORPUS):
    code = client.post(
        "/api/v1/source-continuum/register",
        json={
            "origin": "Alfabit technical manual - 2026.pdf",
            "source_type": "file",
            "units": corpus,
        },
    ).json()
    assert code.get("source_id"), f"register failed: {code}"
    res = client.post(
        f"/api/v1/source-continuum/sources/{code['source_id']}/process",
        json={"max_units": len(corpus), "reason": "alfabit_cycle_regression"},
    ).json()
    return code["source_id"], res


def _candidates_for_domain(domain: str):
    store = getattr(_sm, "candidate_store", None)
    if store is None:
        return []
    out = []
    for c in (getattr(store, "_candidates", {}) or {}).values():
        subject = (getattr(c, "subject", None) or "") + " " + (
            getattr(c, "object", None) or ""
        )
        if domain.lower() in subject.lower():
            out.append(c)
    return out


def test_case_a_unknown_concept_no_fabrication(client):
    assert len(_sm.knowledge_graph.nodes) == 0
    pre = _ask(client, "alfabit")
    assert "Segnale semantico" in pre["answer"]
    assert not _candidates_for_domain("alfabit")
    gaps = (getattr(_sm.gap_store, "_gaps", {}) or {}).values()
    assert any(
        getattr(g, "topic", None) == "alfabit"
        and getattr(g, "status", None) == "waiting_for_evidence"
        for g in gaps
    )


def test_case_b_content_to_knowledge_and_stale_cache_guard(client):
    source_id, res = _register_and_process(client)
    assert source_id
    assert res.get("validated", 0) >= 1, f"no validation: {res}"
    assert res.get("nodes_delta", 0) >= 1, f"no KG nodes: {res}"
    assert res.get("extracted", 0) >= 1, f"no extraction: {res}"

    assert len(_candidates_for_domain("alfabit")) >= 1
    alfabit_nodes = [
        n for n in _sm.knowledge_graph.nodes.values()
        if "alfabit" in (getattr(n, "label", "") or "").lower()
    ]
    assert alfabit_nodes, "KG node Alfabit missing after acquisition"
    gaps = (getattr(_sm.gap_store, "_gaps", {}) or {}).values()
    assert any(
        getattr(g, "topic", None) == "alfabit"
        and getattr(g, "status", None) == "addressed"
        for g in gaps
    )

    r1 = _ask(client, "cos'è alfabit?")
    assert r1.get("response_mode") == "domain_knowledge", (
        f"mode={r1.get('response_mode')} answer={r1.get('answer')!r:.120}"
    )
    assert "Alfabit" in (r1.get("answer") or "")

    r2 = _ask(client, "alfabit")
    assert "Segnale semantico" not in (r2.get("answer") or ""), (
        "stale pre-acquisition answer replayed for the same embedding after "
        "knowledge evolved"
    )
    assert (r2.get("knowledge_status") or r2.get("response_mode")) not in (
        "no_knowledge",
        "observation",
    ), f"bare alfabit still refused after acquisition: {r2.get('answer')!r:.120}"
