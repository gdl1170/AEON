"""FASE 2 — Knowledge routing: forme relazionali/possessive/comparative al KG.

Estende P1.5. Regression: forme non definizionali ("con chi è in relazione X?",
"chi ha creato X?", "qual è l'opera di X?", "di cosa fa parte X?",
"cosa contiene X?", "differenza tra X e Y") non venivano riconosciute come
knowledge intent → `KnowledgeIntentClassifier` restituiva domain=None/conf 0.15
→ `_check_domain_knowledge` False → nessun path KG (e, per le forme con
"relazione"/"creato", falso positivo del self-detector → self_reflection).

Il fix (stesso pattern localizzato di P1.5) aggiunge pattern+estrattori per
queste forme. La domain check (PHASE 1b) gira PRIMA di self-knowledge (PHASE 1c),
quindi per un concetto presente nel KG vince il path dominio.
"""

from __future__ import annotations

import pytest

from core.knowledge_intent_classifier import KnowledgeIntentClassifier
from core.state_manager import get_state

_CORPUS = [
    "Alan Turing è il padre dell'informatica teorica.",
    "La macchina di Turing è un modello di calcolo ideato da Alan Turing.",
    "Alan Turing ha sviluppato la macchina di Turing.",
    "Il sistema di Turing è stato pubblicato nel 1936.",
]


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture(scope="module")
def seeded(sm):
    sc = sm.source_continuum
    rec = sc.register_source(
        "", origin="probe_fase2_routing_extended.md",
        source_type="file", units=list(_CORPUS))
    out = sc.process_source(rec.source_id, max_units=len(_CORPUS))
    assert out["knowledge_delta"] >= 0
    assert sm.knowledge_graph.find_node("Alan Turing") is not None
    return out


def _kg_traceable(r):
    tr = r.get("transparency") or {}
    path = tr.get("processing_path")
    src = tr.get("external_sources", r.get("external_sources") or 0) or 0
    return (path == "knowledge_graph") or (src >= 1)


@pytest.mark.parametrize("query,expected_domain", [
    ("con chi è in relazione Alan Turing?", "alan turing"),
    ("a cosa è collegato Alan Turing?", "alan turing"),
    ("chi ha creato la macchina di Turing?", "macchina di turing"),
    ("chi è lo sviluppatore di Alan Turing?", "alan turing"),
    ("qual è l'opera di Alan Turing?", "alan turing"),
    ("di cosa fa parte Alan Turing?", "alan turing"),
    ("cosa contiene Alan Turing?", "alan turing"),
    ("qual è la differenza tra Alan Turing e la macchina di Turing?", "alan turing"),
    ("confronta Alan Turing e la macchina di Turing", "alan turing"),
])
def test_extended_forms_extract_domain(query, expected_domain):
    r = KnowledgeIntentClassifier().classify(query)
    assert r.domain == expected_domain, (
        f"expected domain {expected_domain!r}, got {r.domain!r} "
        f"(category={r.category.value}, confidence={r.confidence})"
    )
    assert r.confidence >= 0.3


@pytest.mark.parametrize("query", [
    "come stai?",
    "quanti neuroni hai?",
    "cosa hai imparato ultimamente?",
    "qual è il tuo nome?",
    "cosa ricordi?",
])
def test_self_queries_never_become_domains(query):
    r = KnowledgeIntentClassifier().classify(query)
    assert r.domain is None
    assert r.confidence < 0.3


def _from_the_graph(r):
    """Answered from the graph, or an honest abstention of the graph (2026-12-23):
    what the seeded text does not say is "Non lo so", never other facts."""
    return r.get("response_mode") == "domain_knowledge" or (
        r.get("response_mode") == "low_confidence" and r["answer"].startswith("Non lo so")
        and r["source_trace"][0]["source"] == "knowledge_graph")


@pytest.mark.parametrize("query", [
    "con chi è in relazione Alan Turing?",
    "chi è lo sviluppatore di Alan Turing?",
    "di cosa fa parte Alan Turing?",
    "qual è la differenza tra Alan Turing e la macchina di Turing?",
])
def test_extended_forms_route_to_knowledge_graph(sm, seeded, query):
    router = sm.cognitive_router
    emb = sm.engine.embed_text(query)
    r = router.process(query=query, embedding=emb)
    assert _from_the_graph(r), (
        f"{query!r} must route to domain_knowledge, got "
        f"{r.get('response_mode')} / {str(r.get('source_trace'))}"
    )
    assert _kg_traceable(r), (
        f"{query!r} must be KG-traceable; source_trace={r.get('source_trace')}"
    )


def test_genuine_self_query_still_self_reflection(sm, seeded):
    router = sm.cognitive_router
    emb = sm.engine.embed_text("come stai?")
    r = router.process(query="come stai?", embedding=emb)
    assert r.get("response_mode") == "self_reflection"
