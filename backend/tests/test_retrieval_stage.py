"""RetrievalStage: request-scoped context construction, paid once.

Extracted from _ask_sync (blocks 5, 6). These tests pin that:

* base retrieval and augmented retrieval are deduplicated within one request
  scope (same arguments ⇒ one store call);
* an augmented-retrieval failure is recorded as an advisory degradation and the
  base items survive;
* the neural engine is activated once per request, not twice.
"""

import numpy as np

from core.application.retrieval_stage import RetrievalOutputs, RetrievalStage
from core.pipeline.request_context import current_request_context, request_scope
from models.state import QuestionAnalysis


class _Item:
    def __init__(self, content, embedding=None):
        self.content = content
        self.embedding = embedding if embedding is not None else np.ones(4)


class _Memory:
    def __init__(self):
        self.calls = 0

    def retrieve(self, embedding, top_k=5):
        self.calls += 1
        return [_Item("memoria uno", embedding)]


class _Augmented:
    def __init__(self, exc=None):
        self.calls = 0
        self.exc = exc

    def retrieve(self, q, embedding, top_k=3):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return [{"content": "extra", "source": "web", "score": 0.9}]


class _Engine:
    def __init__(self):
        self.neurons = {"n1": object()}
        self.activations = 0
        self.specializations = []

    def process_question(self, embedding):
        self.activations += 1
        return np.zeros(4)

    def update_neuron_specializations(self, question_type, embedding):
        self.specializations.append(question_type)


def _stage(reported=None):
    reported = reported if reported is not None else []
    return RetrievalStage(lambda comp, exc, **kw: reported.append(comp)), reported


def _run(stage, memory, augmented=None, request_ctx=None):
    return stage.run(
        q="Parlami della Terra",
        embedding=np.ones(4),
        ctx_raw=None,
        memory=memory,
        memory_retrieval=augmented,
        engine=_Engine(),
        request_ctx=request_ctx,
        publish_event=lambda *a, **k: None,
        detect_question_type=lambda q: "knowledge",
        question_analysis_cls=QuestionAnalysis,
    )


def test_outputs_are_built():
    stage, _ = _stage()
    out = _run(stage, _Memory(), _Augmented())
    assert isinstance(out, RetrievalOutputs)
    assert out.question_type == "knowledge"
    assert len(out.memory_items) == 1
    # base + one extra, deduplicated by content
    assert len(out.augmented_memory_items) == 2
    assert 0.1 <= out.novelty <= 0.95
    assert out.analysis is not None


def test_retrieval_is_paid_once_per_request():
    memory = _Memory()
    augmented = _Augmented()
    with request_scope():
        stage, _ = _stage()
        ctx = current_request_context()
        _run(stage, memory, augmented, request_ctx=ctx)
        _run(stage, memory, augmented, request_ctx=ctx)
    assert memory.calls == 1
    assert augmented.calls == 1


def test_augmented_failure_is_advisory_and_base_survives():
    memory = _Memory()
    stage, _ = _stage()
    with request_scope():
        ctx = current_request_context()
        out = _run(stage, memory, _Augmented(exc=RuntimeError("boom")), request_ctx=ctx)
        assert len(out.memory_items) == 1
        assert len(out.augmented_memory_items) == 1
        degradations = getattr(ctx, "degradations", None) or getattr(ctx, "degradation_events", None) or []
        assert any(
            (getattr(d, "component", None) or d.get("component")) == "augmented_memory_retrieval"
            for d in degradations
        )


def test_engine_is_activated_once(tmp_path):
    stage, _ = _stage()
    engine = _Engine()
    stage.run(
        q="x",
        embedding=np.ones(4),
        ctx_raw=None,
        memory=_Memory(),
        memory_retrieval=None,
        engine=engine,
        request_ctx=None,
        publish_event=lambda *a, **k: None,
        detect_question_type=lambda q: "knowledge",
        question_analysis_cls=QuestionAnalysis,
    )
    assert engine.activations == 1
