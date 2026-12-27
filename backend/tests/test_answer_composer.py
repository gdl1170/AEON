"""AnswerComposer: the /ask last mile, pinned by contract.

Extracted from _ask_sync (blocks 31, 32). These tests pin the payload key set
(the API contract), the confidence sanitization, and the finalize side effects
(cache flags, metrics, optional R12 that must never fail the request).
"""

import math

from core.application.answer_composer import AnswerComposer

PAYLOAD_KEYS = {
    "answer",
    "confidence",
    "doubt",
    # P1-7: machine-usable abstention taxonomy (additive, string list is
    # still ``structured.doubt_reasons``). Pinned here because it is part of
    # the /ask payload contract.
    "doubt_reasons_detailed",
    "degraded",
    "degraded_phases",
    "degradation_cap",
    "degradation_reason",
    "learning_event",
    "verdict",
    "num_activated",
    "structured",
    "evaluator",
    "autonomy",
    "progression",
    "exploration_level",
    "question_type",
    "reasoning_conclusion",
    "argumentation",
    "argumentation_validation",
    "simulation_outcome",
    "curiosity_questions",
    "interaction_controller",
    "language_analysis",
    "cre_response_id",
    "intent",
    "knowledge_status",
    "question_driven_reprocessing",
    "entities",
    "related_concepts",
    "reasoning_status",
    "value_evaluation",
    "philosophical_analysis",
    "argumentative_text",
    "response_mode",
    "response_mode_explanation",
    "self_model_confidence",
    "knowledge_confidence",
    "external_sources",
    "reasoning_required",
    "self_reflection",
    "consensus",
    "fused_knowledge",
    "explanation",
    "confidence_breakdown",
    "cognitive_synthesis",
    "transparency",
    "world_model_feedback",
    "domain_knowledge",
    "knowledge_artifact",
    "domain_validation",
    "domain_evolution",
    "knowledge_level",
    "resolved_concepts",
    "unresolved_terms",
    "registered_knowledge_gaps",
    "cognitive_reasoning",
    "provenance",
    "query_router",
    "query_router_diagnostic",
}


class _Change(dict):
    def __init__(self):
        super().__init__(should_change=True)


class _ToDict:
    def to_dict(self):
        return {"ok": True}


class _Reasoning:
    conclusion = "conclusione" * 100


class _Simulation:
    predicted_outcome = "esito" * 100


def _extras(**overrides):
    extras = {
        "change_decision": _Change(),
        "verdict": "uncertain",
        "num_activated": 3,
        "structured": "structured",
        "evaluator_output": "evaluator",
        "autonomy": "autonomy",
        "prog_vector": "prog",
        "exploration_level": 0.2,
        "question_type": "knowledge",
        "reasoning_output": _Reasoning(),
        "argumentation_plan": _ToDict(),
        "argumentation_validation": None,
        "simulation_result": _Simulation(),
        "curiosity_questions": ["x" * 200],
        "interaction_decision": _ToDict(),
        "language_analysis": {"lang": True},
        "response_id": "r-1",
        "intent": "informational",
        "knowledge_status": "known",
        "question_driven": None,
        "entities": ["Terra"],
        "related_concepts": [],
        "reasoning_status": "ok",
        "value_evaluation": None,
        "philosophical_analysis": None,
        "argumentative_text": None,
        "transparency_report": _ToDict(),
        "wm_feedback": {"f": 1},
        "query_router": {"route": "knowledge"},
        "query_router_diagnostic": {"why": "x"},
    }
    extras.update(overrides)
    return extras


def _composer(reported=None):
    reported = reported if reported is not None else []
    return AnswerComposer(lambda comp, exc, **kw: reported.append(comp)), reported


def test_sanitize_replaces_nan_inf_and_none():
    composer, _ = _composer()
    assert composer.sanitize_confidence(float("nan"), float("inf")) == (0.05, 0.95)
    assert composer.sanitize_confidence(None, None) == (0.05, 0.95)
    assert composer.sanitize_confidence(0.7, 0.2) == (0.7, 0.2)
    assert not math.isnan(composer.sanitize_confidence(float("nan"), 0.1)[0])


def test_payload_key_set_is_the_contract():
    composer, _ = _composer()
    result = composer.assemble(
        answer="a", confidence=0.5, doubt=0.5, router_result={}, extras=_extras()
    )
    assert set(result) == PAYLOAD_KEYS


def test_payload_carries_the_degradation_contract():
    composer, _ = _composer()
    result = composer.assemble(
        answer="a",
        confidence=0.5,
        doubt=0.5,
        router_result={"degraded": True, "degraded_phases": ["ethics"], "degradation_cap": 0.6},
        extras=_extras(),
    )
    assert result["degraded"] is True
    assert result["degraded_phases"] == ["ethics"]
    assert result["degradation_cap"] == 0.6


def test_payload_truncates_free_text_fields():
    composer, _ = _composer()
    result = composer.assemble(
        answer="a", confidence=0.5, doubt=0.5, router_result={}, extras=_extras()
    )
    assert len(result["curiosity_questions"][0]) == 120
    assert len(result["reasoning_conclusion"]) == 300
    assert len(result["simulation_outcome"]) == 300


def test_payload_learning_event_follows_change_decision():
    composer, _ = _composer()
    result = composer.assemble(
        answer="a", confidence=0.5, doubt=0.5, router_result={}, extras=_extras()
    )
    assert result["learning_event"] is True


class _Cache:
    def __init__(self):
        self.puts = []

    def put(self, embedding, result, fingerprint):
        self.puts.append((embedding, result, fingerprint))


def test_finalize_sets_cache_flags_metrics_and_puts():
    composer, _ = _composer()
    cache = _Cache()
    published = []
    result = composer.finalize(
        {"answer": "a"},
        q="ciao",
        embedding=[0.1],
        fingerprint="fp",
        response_cache=cache,
        publish_metrics=published.append,
        sm=object(),
        r12_enabled=False,
    )
    assert result["cache_hit"] is False
    assert "_cache_created_at" in result
    assert published == [result]
    assert cache.puts == [([0.1], result, "fp")]
    assert "answer_intelligence" not in result


def test_finalize_r12_failure_never_raises(monkeypatch):
    composer, reported = _composer()

    def _boom(q, kg=None):
        raise RuntimeError("boom")

    import core.answer.orchestrator as orchestrator

    monkeypatch.setattr(orchestrator, "answer_sync", _boom)
    sm = type("SM", (), {"knowledge_graph": object()})()
    result = composer.finalize(
        {"answer": "a"},
        q="ciao",
        embedding=None,
        fingerprint="fp",
        response_cache=_Cache(),
        publish_metrics=lambda r: None,
        sm=sm,
        r12_enabled=True,
    )
    assert "answer_intelligence" not in result
    assert "r12_answer_intelligence" in reported
