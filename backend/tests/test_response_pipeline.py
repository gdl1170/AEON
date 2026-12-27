"""ResponsePipeline: argumentation + composition, fail-open.

Extracted from _ask_sync. These tests pin that:
* a plan/validation pair is returned when the planner works;
* the verdict of the validator can adjust the argumentation level;
* a failing planner is reported and returns (None, None);
* composition returns a dict or None, never raises.
"""

from core.application.response_pipeline import ResponsePipeline


class _Plan:
    def __init__(self):
        self.argumentation_level = "medium"

    def to_dict(self):
        return {"level": self.argumentation_level}


class _Validation:
    def __init__(self, adjusted):
        self.adjusted_level = adjusted


class _Planner:
    def __init__(self, adjustable=None):
        self.adjustable = adjustable

    def plan(self, **kwargs):
        return _Plan()


class _Validator:
    def __init__(self, adjusted=None):
        self.adjusted = adjusted

    def validate(self, plan):
        return _Validation(self.adjusted)


class _Composed:
    def to_dict(self):
        return {"ok": True}


def _stage(reported=None):
    reported = reported if reported is not None else []
    return ResponsePipeline(lambda comp, exc, **kw: reported.append(comp)), reported


def test_argumentation_plan_and_validation_returned():
    stage, _ = _stage()
    plan, validation = stage.plan_argumentation(
        q="x", router_result={}, reasoning_output=None,
        lossless_blob_fn=lambda o: None,
        planner=_Planner(), validator=_Validator(None),
    )
    assert plan is not None and validation is not None


def test_validator_can_adjust_the_level():
    stage, _ = _stage()
    plan, _ = stage.plan_argumentation(
        q="x", router_result={}, reasoning_output=None,
        lossless_blob_fn=lambda o: None,
        planner=_Planner(), validator=_Validator("strong"),
    )
    assert plan.argumentation_level == "strong"


def test_failing_planner_is_reported_not_raised():
    class _Boom:
        def plan(self, **kwargs):
            raise RuntimeError("boom")

    reported = []
    stage, _ = _stage(reported)
    plan, validation = stage.plan_argumentation(
        q="x", router_result={}, reasoning_output=None,
        lossless_blob_fn=lambda o: None,
        planner=_Boom(), validator=_Validator(None),
    )
    assert plan is None and validation is None
    assert "argumentation_planning" in reported


def test_compose_returns_dict():
    stage, _ = _stage()
    out = stage.compose(
        compose_fn=lambda **kw: _Composed(),
        router_result={}, structured=None, q="x", question_type="knowledge",
        reasoning_output=None, best_deductive=None, curiosity_questions=[],
        embed_fn=lambda t: None, policy=None,
    )
    assert out == {"ok": True}


def test_failing_compose_returns_none():
    def _boom(**kwargs):
        raise RuntimeError("boom")

    reported = []
    stage, _ = _stage(reported)
    out = stage.compose(
        compose_fn=_boom,
        router_result={}, structured=None, q="x", question_type="knowledge",
        reasoning_output=None, best_deductive=None, curiosity_questions=[],
        embed_fn=lambda t: None, policy=None,
    )
    assert out is None
    assert "response_composer" in reported
