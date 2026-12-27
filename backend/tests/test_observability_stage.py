"""ObservabilityStage: fail-open hooks extracted from _ask_sync.

These tests pin that observability never breaks the request and never mutates
the answer: a failing hook is reported through the injected callback and the
stage returns normally.
"""

from core.application.observability_stage import ObservabilityStage


class _Observatory:
    def __init__(self):
        self.events = []
        self.trajectories = []

    def record_event(self, **kwargs):
        self.events.append(kwargs)

    def update_trajectory(self, name, value):
        self.trajectories.append((name, value))


class _Cycle:
    def __init__(self):
        self.steps = []

    def step(self, **kwargs):
        self.steps.append(kwargs)


class _Mcrl:
    def __init__(self):
        self.observed = []

    def observe(self, **kwargs):
        self.observed.append(kwargs)

    def policy_summary(self):
        return {"ok": True}


def _stage(reported=None):
    reported = reported if reported is not None else []
    return ObservabilityStage(lambda comp, exc, **kw: reported.append(comp)), reported


def test_srv_metrics_recorded():
    obs = _Observatory()
    stage, _ = _stage()
    stage.record_srv_metrics(
        obs,
        {"accepted_count": 2, "rejected_count": 0, "average_score": 0.8},
        {"retrieved_domains": ["geo"], "expected_domain": "geo"},
    )
    assert obs.events and obs.events[0]["event_type"] == "validated"
    assert obs.events[0]["metadata"]["domain_matched"] is True


def test_srv_metrics_noop_without_report():
    obs = _Observatory()
    stage, _ = _stage()
    stage.record_srv_metrics(obs, None, None)
    assert obs.events == []


def test_cognitive_cycle_step():
    cycle = _Cycle()
    stage, _ = _stage()
    stage.step_cognitive_cycle(cycle, "ciao", 0.5, None)
    assert cycle.steps and cycle.steps[0]["text"] == "ciao"


def test_mcrl_observation_and_trajectory():
    obs = _Observatory()
    mcrl = _Mcrl()
    sm = type("SM", (), {"mcrl": mcrl, "observatory": obs})()
    stage, _ = _stage()
    stage.observe_mcrl(
        sm,
        {"confidence": 0.4, "response_mode": "low_confidence",
         "knowledge_status_info": {"state": "absent", "sources": 0}},
        {"composition": {"validation": {"valid": False}}},
        None,
    )
    assert mcrl.observed and mcrl.observed[0]["blocked"] is True
    assert obs.trajectories and obs.trajectories[0][0] == "mcrl"


def test_a_failing_hook_is_reported_not_raised():
    class _Boom:
        def record_event(self, **kwargs):
            raise RuntimeError("boom")

    reported = []
    stage, _ = _stage(reported)
    stage.record_srv_metrics(
        _Boom(),
        {"accepted_count": 1, "rejected_count": 0, "average_score": 0.5},
        None,
    )
    assert "observatory_metrics" in reported
