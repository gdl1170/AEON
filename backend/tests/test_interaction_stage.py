"""InteractionStage: experience, transparency and curiosity, fail-open.

Extracted from _ask_sync (blocks 4, 11, 13). These tests pin that the stage
returns explicit values, delegates process dependency-by-name, collects
curiosity with the documented fallback order, and never raises on failure.
"""

from core.application.interaction_stage import InteractionStage


class _Exp:
    def __init__(self, gaps=None):
        self.knowledge_gaps = gaps or []


class _Orchestrator:
    def __init__(self, result):
        self._result = result
        self.created = None
        self.processed = None

    def create_experience(self, raw_input, source_type, context):
        self.created = {"raw_input": raw_input, "context": context}
        return _Exp()

    def process(self, exp, **kwargs):
        self.processed = kwargs
        return self._result, "transparency"


class _Curiosity:
    def __init__(self):
        self.identified = False

    def identify_knowledge_gaps(self, embedding, q):
        self.identified = True

    def generate_internal_questions(self, embedding, q, max_questions=2):
        return ["perché?"]


def test_create_and_process_returns_explicit_values():
    orch = _Orchestrator({"curiosity_questions": ["x"]})
    stage = InteractionStage(lambda *a, **k: None)
    exp, result, transparency = stage.create_and_process(
        orch, q="ciao", ctx_raw=None, source_type="user",
        process_deps={"engine": object()},
    )
    assert exp is not None
    assert result == {"curiosity_questions": ["x"]}
    assert transparency == "transparency"
    assert orch.created["raw_input"] == "ciao"


def test_no_orchestrator_returns_nones():
    stage = InteractionStage(lambda *a, **k: None)
    exp, result, transparency = stage.create_and_process(
        None, q="x", ctx_raw=None, source_type="u", process_deps={}
    )
    assert (exp, result, transparency) == (None, None, None)


def test_curiosity_from_orchestrator_result():
    stage = InteractionStage(lambda *a, **k: None)
    out = stage.collect_curiosity(
        orchestrator_result={"curiosity_questions": ["a", "b"]},
        exp=None, curiosity_engine=None, embedding=None, q="x",
    )
    assert out == ["a", "b"]


def test_curiosity_falls_back_to_knowledge_gaps():
    stage = InteractionStage(lambda *a, **k: None)
    out = stage.collect_curiosity(
        orchestrator_result=None, exp=_Exp(["gap1"]),
        curiosity_engine=None, embedding=None, q="x",
    )
    assert out == ["gap1"]


def test_curiosity_falls_back_to_engine():
    eng = _Curiosity()
    stage = InteractionStage(lambda *a, **k: None)
    out = stage.collect_curiosity(
        orchestrator_result=None, exp=None, curiosity_engine=eng,
        embedding=object(), q="x",
    )
    assert out == ["perché?"]
    assert eng.identified is True


def test_self_referential_overrides_with_router_curiosity():
    stage = InteractionStage(lambda *a, **k: None)
    out = stage.apply_self_referential_curiosity(
        {"response_mode": "self_reflection", "curiosity_questions": ["r"]},
        ["old"],
    )
    assert out == ["r"]


def test_non_self_referential_keeps_current():
    stage = InteractionStage(lambda *a, **k: None)
    out = stage.apply_self_referential_curiosity(
        {"response_mode": "known", "curiosity_questions": ["r"]}, ["old"]
    )
    assert out == ["old"]


def test_failing_orchestrator_is_reported_not_raised():
    class _Boom:
        def create_experience(self, **kwargs):
            raise RuntimeError("boom")

    reported = []
    stage = InteractionStage(lambda comp, exc, **kw: reported.append(comp))
    exp, result, transparency = stage.create_and_process(
        _Boom(), q="x", ctx_raw=None, source_type="u", process_deps={}
    )
    assert (exp, result, transparency) == (None, None, None)
    assert "interaction_orchestrator" in reported
