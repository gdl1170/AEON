"""CognitiveCoreStage: one router call, one normalised contract.

Extracted from _ask_sync (blocks 20, 22). These tests pin that the stage maps
the router's published fields explicitly and that a router failure degrades
loudly into the documented pipeline_error shape instead of propagating.
"""

from core.application.cognitive_core_stage import CognitiveCoreStage, CoreOutputs


class _Router:
    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc
        self.calls = []

    def process(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return self.result


def _result(**overrides):
    result = {
        "answer": "la Terra è un pianeta",
        "confidence": 0.7,
        "doubt": 0.3,
        "knowledge_status": "known",
        "source_trace": ["kg"],
        "reasoning_path": [],
        "related_concepts": ["Terra"],
        "uncertainties": [],
        "pipeline_trace": {"phases": 21},
        "response_id": "r-1",
        "intent": "GENERAL",
        "entities": ["Terra"],
        "reasoning_status": "NOT_REQUIRED",
        "semantic_relevance_validation": {"accepted_count": 1, "rejected_count": 0},
    }
    result.update(overrides)
    return result


def _run(router, reported=None):
    reported = reported if reported is not None else []
    stage = CognitiveCoreStage(lambda comp, exc, **kw: reported.append((comp, kw)))
    out = stage.run(
        cognitive_router=router,
        q="Parlami della Terra",
        embedding=[0.1],
        question_type="knowledge",
        memory_items=[],
        ctx=None,
        engine=type("E", (), {"_last_activated_ids": ["a", "b"]})(),
    )
    return out, reported


def test_contract_fields_are_mapped():
    out, _ = _run(_Router(_result()))
    assert isinstance(out, CoreOutputs)
    assert out.answer == "la Terra è un pianeta"
    assert out.confidence == 0.7
    assert out.knowledge_status == "known"
    assert out.response_id == "r-1"
    assert out.num_activated == 2
    assert out.srv_rejected_all is False


def test_confidence_falls_back_to_breakdown_only_when_missing():
    out, _ = _run(_Router(_result(confidence=None, confidence_breakdown={"overall": 0.12})))
    assert out.confidence == 0.12


def test_all_documents_rejected_sets_the_gap_flag():
    out, _ = _run(
        _Router(
            _result(
                semantic_relevance_validation={"accepted_count": 0, "rejected_count": 3},
                knowledge_gap={"expected_domain": "geo"},
            )
        )
    )
    assert out.srv_rejected_all is True
    assert out.srv_gap_info == {"expected_domain": "geo"}


def test_router_failure_degrades_loudly_without_raising():
    out, reported = _run(_Router(exc=RuntimeError("boom")))
    assert out.answer == "I'm unable to process this question at the moment."
    assert out.confidence == 0.1
    assert out.doubt == 0.9
    assert out.knowledge_status == "unknown"
    assert out.reasoning_status == "PIPELINE_FAILURE"
    assert out.router_result["response_mode"] == "pipeline_error"
    assert out.router_result["pipeline_error"] is True
    assert out.router_result["confidence_breakdown"]["overall"] == 0.0
    # The failure is reported as a degraded phase, so the cap applies.
    assert reported and reported[0][0] == "cognitive_router"
    assert reported[0][1]["degraded"] is True
