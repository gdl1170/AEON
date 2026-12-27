"""P1.5 — Knowledge routing: relational/domain questions must reach the KG.

Regression: "che relazione ha python con l'intelligenza artificiale?" was
captured by the self-knowledge layer (SELF_KNOWLEDGE_RANKING matched on the
word "relazione") and answered as a knowledge-ranking report instead of the
domain path. The domain check (PHASE 1b) runs BEFORE self-knowledge (PHASE 1c)
in cognitive_router.process, so the fix lives in the intent classifier: it must
recognise relational ("che relazione ha X con Y"), "si sa" and "conosci per"
interrogatives as EXPLANATION/DOMAIN queries with a real domain, so they route
to knowledge_graph provenance instead of self_reflection.

Exit target: >= 4/5 of the P1.5 audit questions are KG-traceable
(processing_path == "knowledge_graph" OR external_sources >= 1); "come stai?"
stays self_reflection.
"""

from __future__ import annotations

import pytest

from core.knowledge_intent_classifier import KnowledgeIntentClassifier
from core.state_manager import get_state

AUDIT_QUESTIONS = [
    "cos'è il python?",
    "che relazione ha python con l'intelligenza artificiale?",
    "quali framework web conosci per python?",
    "che cos'è fastapi?",
    "cosa si sa di Ultimate Raspberry?",
]

_UR_CORPUS = [
    "Ultimate Raspberry è un piccolo computer a scheda singola.",
    "Python è il linguaggio principale per programmare Ultimate Raspberry.",
    "FastAPI è un framework web per Python.",
    "Il sistema operativo di Ultimate Raspberry è basato su Linux.",
]


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture(scope="module")
def seeded(sm):
    """Register a real (probe) corpus so python/UR are in the KG, then yield."""
    sc = sm.source_continuum
    rec = sc.register_source(
        "", origin="probe_p1_5_knowledge_routing.md",
        source_type="file", units=list(_UR_CORPUS))
    out = sc.process_source(rec.source_id, max_units=len(_UR_CORPUS))
    assert out["knowledge_delta"] >= 0
    return out


def _kg_traceable(r):
    tr = r.get("transparency") or {}
    path = tr.get("processing_path")
    src = tr.get("external_sources", r.get("external_sources") or 0) or 0
    return (path == "knowledge_graph") or (src >= 1)


def _from_the_graph(r):
    """Answered from the graph, or an honest abstention of the graph (2026-12-23):
    what the seeded text does not say is "Non lo so", never other facts."""
    return r.get("response_mode") == "domain_knowledge" or (
        r.get("response_mode") == "low_confidence" and r["answer"].startswith("Non lo so")
        and r["source_trace"][0]["source"] == "knowledge_graph")


def test_relational_domain_questions_route_to_knowledge_graph(sm, seeded):
    router = sm.cognitive_router
    q = "che relazione ha python con l'intelligenza artificiale?"
    emb = sm.engine.embed_text(q)
    r = router.process(query=q, embedding=emb)
    assert _from_the_graph(r), (
        f"relational question must NOT route to self_reflection; got "
        f"{r.get('response_mode')} / {str(r.get('source_trace'))}"
    )
    assert _kg_traceable(r), (
        f"relational question must be KG-traceable; source_trace="
        f"{r.get('source_trace')}"
    )


def test_partial_signals_never_leak_into_self_knowledge_ranking(sm, seeded):
    router = sm.cognitive_router
    q = "quale relazione c'è tra python e intelligenza artificiale?"
    emb = sm.engine.embed_text(q)
    r = router.process(query=q, embedding=emb)
    assert _from_the_graph(r), (
        f"expected domain_knowledge, got {r.get('response_mode')}"
    )


def test_self_status_query_unchanged(sm, seeded):
    """The fix must not hijack genuine self queries."""
    router = sm.cognitive_router
    q = "come stai?"
    emb = sm.engine.embed_text(q)
    r = router.process(query=q, embedding=emb)
    assert r.get("response_mode") == "self_reflection", (
        f"'come stai?' must stay self_reflection, got {r.get('response_mode')}"
    )


def test_audit_questions_kg_traceable_4_of_5(sm, seeded):
    router = sm.cognitive_router
    traceable = 0
    for q in AUDIT_QUESTIONS:
        emb = sm.engine.embed_text(q)
        r = router.process(query=q, embedding=emb)
        if _kg_traceable(r):
            traceable += 1
    assert traceable >= 4, (
        f"only {traceable}/{len(AUDIT_QUESTIONS)} audit questions are "
        f"KG-traceable"
    )


@pytest.mark.parametrize("query,expected_domain", [
    ("che relazione ha python con l'intelligenza artificiale?", "python"),
    ("quale relazione c'è tra python e intelligenza artificiale?", "python"),
    ("quali framework web conosci per python?", "python"),
    ("cosa si sa di Ultimate Raspberry?", "ultimate raspberry"),
])
def test_intent_classifier_extracts_relational_domains(query, expected_domain):
    r = KnowledgeIntentClassifier().classify(query)
    assert r.domain == expected_domain, (
        f"expected domain {expected_domain!r}, got {r.domain!r} "
        f"(category={r.category.value})"
    )
    assert r.confidence >= 0.3


def test_intent_classifier_keeps_self_query_out_of_domain():
    r = KnowledgeIntentClassifier().classify("come stai?")
    assert r.confidence < 0.3
    assert r.domain is None
