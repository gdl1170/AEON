"""ModuleOrchestrator: the parallel support modules, isolated and testable.

Extracted from ``_ask_sync`` (migration table block 19). These tests pin the
contract the handler relied on implicitly:

* the four modules run and their outputs are returned;
* simulation goes through the request-scoped cache, so an identical scenario
  is paid once;
* a *decorative* module failure (simulation, language) is reported through the
  injected callback and does not propagate. The evaluator is intentionally not
  fail-open here (the original handler let its exception escape), so it is not
  asserted as such.
"""

import numpy as np

from core.application.module_orchestrator import ModuleOrchestrator, ModuleOutputs
from core.pipeline.request_context import current_request_context, request_scope


class _Sim:
    def __init__(self):
        self.calls = 0

    def simulate(self, q):
        self.calls += 1
        return type("Out", (), {"predicted_outcome": "x"})()


class _BrokenSim:
    def simulate(self, q):
        raise RuntimeError("boom")


class _Eval:
    def evaluate_full(self, embedding, answer, confidence):
        return type("E", (), {"confidence": confidence, "doubt": 0.1, "consistency": 0.9})()


class _Lang:
    def understand(self, q, embedding):
        return {"ok": True}


def _run(orchestrator, **overrides):
    kwargs = dict(
        q="what if piove",
        embedding=np.zeros(384),
        answer="a",
        confidence=0.5,
        question_type="reasoning",
        router_result={},
        augmented_memory_items=[],
        reasoning=None,
        simulation=_Sim(),
        evaluator=_Eval(),
        language_cognition=_Lang(),
        request_ctx=current_request_context(),
        sm=type("SM", (), {"reasoning_engine": None})(),
    )
    kwargs.update(overrides)
    return orchestrator.run(**kwargs)


def test_outputs_are_returned():
    out = _run(ModuleOrchestrator(lambda *a: None))
    assert isinstance(out, ModuleOutputs)
    assert out.simulation_result is not None
    assert out.evaluator_output.consistency == 0.9
    assert out.lang_result == {"ok": True}


def test_identical_simulation_is_paid_once_in_a_scope():
    sim = _Sim()
    with request_scope():
        orch = ModuleOrchestrator(lambda *a: None)
        _run(orch, simulation=sim)
        _run(orch, simulation=sim)
    assert sim.calls == 1


def test_a_simulation_failure_is_reported_not_raised():
    reported = []
    out = _run(
        ModuleOrchestrator(lambda comp, exc: reported.append(comp)),
        simulation=_BrokenSim(),
    )
    assert isinstance(out, ModuleOutputs)
    assert out.simulation_result is None
    assert "simulation_module" in reported
