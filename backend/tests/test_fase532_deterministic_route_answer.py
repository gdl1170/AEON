"""A route that carries an answer reaches the user (F-04).

ACTION and GENERATION answers existed in the router but were dead data: only
COMPUTATIONAL was short-circuited by the HTTP adapter, so an operational
request fell through to the knowledge pipeline. These tests pin the payload
that now leaves the service, without booting the app.
"""
from __future__ import annotations

from types import SimpleNamespace

from core.application.answer_composer import AnswerComposer
from core.application.deterministic_answer import (
    build_deterministic_result,
    route_carries_terminal_answer,
)
from core.cognitive_query_router import CognitiveQueryRouter


class _Cache:
    def __init__(self) -> None:
        self.puts = []

    def put(self, embedding, result, fingerprint):
        self.puts.append((fingerprint, result["response_mode"]))


class _Evaluator:
    def get_verdict(self, confidence, doubt):
        return "certain"


def _deps():
    return {
        "evaluator": _Evaluator(),
        "progression": SimpleNamespace(current=None),
        "state": SimpleNamespace(total_answers=0),
        "response_cache": _Cache(),
        "publish_request_metrics": lambda result: None,
        "query_router": CognitiveQueryRouter(),
        "autonomy": None,
    }


def _result_for(question: str):
    route = CognitiveQueryRouter().route(question)
    deps = _deps()
    result = build_deterministic_result(
        route,
        q=question,
        embedding=[0.0],
        fingerprint="fp",
        deps=deps,
        composer=AnswerComposer(lambda *a, **k: None),
    )
    return route, deps, result


def test_generation_route_is_answered_as_capability_unavailable():
    route, deps, result = _result_for(
        "Scrivi un prototipo Python con test automatici per un sistema che "
        "riceve dati da più fonti, individua anomalie e duplicati."
    )
    assert result["answer"] == route.answer
    assert result["response_mode"] == "capability_unavailable"
    assert result["knowledge_status"] == "capability_unavailable"
    assert result["intent"] == "GENERATION"
    assert result["learning_event"] is False
    assert result["external_sources"] == 0
    assert result["structured"].processing_path == "query_router.capability_unavailable"
    assert result["structured"].evidence[0].source_type == "capability"
    assert "non dispone" in result["answer"].lower()
    assert deps["state"].total_answers == 1


def test_action_route_is_answered_as_capability_unavailable():
    route, _deps_used, result = _result_for("Crea un file con i risultati")
    assert result["answer"] == route.answer
    assert result["response_mode"] == "capability_unavailable"
    assert result["intent"] == "ACTION"


def test_the_payload_is_cached_like_any_other_answer():
    _route, deps, _result = _result_for("Genera un programma che ordina una lista")
    assert len(deps["response_cache"].puts) == 1


def test_knowledge_route_never_short_circuits():
    route = CognitiveQueryRouter().route("Che cos'è Python?")
    assert route_carries_terminal_answer(route) is False


def test_empty_answer_does_not_short_circuit():
    route = SimpleNamespace(answer="   ", category=None)
    assert route_carries_terminal_answer(route) is False


def test_none_route_does_not_short_circuit():
    assert route_carries_terminal_answer(None) is False
