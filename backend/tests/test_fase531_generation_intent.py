"""GENERATION is an act, not a topic (F-03).

"Scrivi un prototipo Python…" is a request to produce an artefact, not a
question about Python. The router must say so, so the rest of the pipeline can
answer "this capability does not exist" instead of "Conoscenza su Python".
"""
from __future__ import annotations

import pytest

from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory


@pytest.fixture()
def router() -> CognitiveQueryRouter:
    return CognitiveQueryRouter()


def test_write_prototype_is_generation_not_knowledge(router):
    route = router.route(
        "Scrivi un prototipo Python con test automatici per un sistema che "
        "riceve dati da più fonti, individua anomalie e duplicati."
    )
    assert route.category == QueryCategory.GENERATION
    assert route.knowledge_required is False
    assert route.handler == "GenerationLayer"
    assert route.matched_pattern.startswith("generation:")
    assert route.answer.strip()
    assert "non" in route.answer.lower()


def test_generation_route_does_not_claim_the_work_was_done(router):
    answer = router.route("Genera un programma che ordina una lista").answer.lower()
    assert "conoscenza su" not in answer
    assert "non dispone" in answer or "non è disponibile" in answer


def test_rewrite_request_stays_transformation(router):
    route = router.route("Riscrivi questo testo in modo professionale")
    assert route.category == QueryCategory.TRANSFORMATION


def test_create_file_stays_action(router):
    route = router.route("Crea un file con i risultati")
    assert route.category == QueryCategory.ACTION


def test_plain_concept_question_stays_knowledge(router):
    route = router.route("Che cos'è Python?")
    assert route.category == QueryCategory.KNOWLEDGE
    assert route.knowledge_required is True


def test_generation_is_reported_in_the_diagnostic_payload(router):
    payload = router.route("Scrivi una funzione Python che legge un CSV").to_dict()
    assert payload["classification"] == "Generation Query"
    assert payload["knowledge_required"] is False
