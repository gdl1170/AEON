"""No handler swallows an error without saying so.

The pipeline is fail-open by design: a decorative component that explodes must
not cost the user their answer. What it must not do is disappear. Six of the
twenty-two handlers in ``process()`` used to end in a ``log.debug``: the answer
shipped, confidence was untouched, and nothing outside the log file could tell
that a component had failed.

Two contracts:

1. structural — every ``except`` in ``process()`` reports either to the
   execution trace (phase failure) or to the request ledger (component
   failure). The test parses the source, so a new silent handler fails CI
   instead of quietly shipping.
2. behavioural — a component failure lands in the request ledger with the
   fields the report promises, and the answer survives.
"""

import ast
import inspect
import textwrap

import numpy as np

from core.cognitive_router import CognitiveRouter
from core.pipeline.request_context import request_scope

REQUIRED_EVENT_FIELDS = {
    "request_id", "phase", "component", "exception_type", "failure_policy",
    "degraded", "fallback_used", "confidence_impact", "recovered",
}

#: Handlers that legitimately do not report: they re-raise, or they translate
#: an exception into a deterministic result without masking it.
REPORTING_CALLS = {"fail", "_note_component_failure"}


def _process_source() -> str:
    return textwrap.dedent(inspect.getsource(CognitiveRouter.process))


def _calls_in(node):
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            name = getattr(func, "attr", None) or getattr(func, "id", None)
            if name:
                yield name


def test_every_handler_in_process_reports_or_reraises():
    tree = ast.parse(_process_source())
    silent = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        names = set(_calls_in(node))
        raises = any(isinstance(n, ast.Raise) for n in ast.walk(node))
        if names & REPORTING_CALLS or raises:
            continue
        silent.append(node.lineno)
    assert silent == [], f"silent handlers at relative lines {silent}"


def test_a_component_failure_is_recorded_and_the_answer_survives(monkeypatch):
    class _ExplodingCRE:
        def build(self, **kwargs):
            raise RuntimeError("cre exploded")

    router = CognitiveRouter()
    router._cre = _ExplodingCRE()

    with request_scope() as ctx:
        result = router.process(query="Parlami della Terra", embedding=np.zeros(384))
        events = list(ctx.degradations)

    assert result["answer"] is not None
    assert events, "the CRE failure was not recorded"
    event = [e for e in events if e["component"] == "cognitive_response_builder"][0]
    assert set(event) == REQUIRED_EVENT_FIELDS
    assert event["exception_type"] == "RuntimeError"
    assert event["degraded"] is False          # answer intact
    assert event["recovered"] is True
    # A decorative component must not lower the confidence claim.
    assert result["degradation_cap"] == 1.0


# ── The /ask handler obeys the same rule ─────────────────────────────────

def test_every_handler_in_ask_sync_reports_or_reraises():
    """The request handler must not swallow either.

    ``_ask_sync`` enriches the response with optional steps (curiosity gaps,
    observatory metrics, language analysis). A failure there is allowed to be
    non-fatal, but it must be attributable.
    """
    from api.routes import ask as askmod

    source = textwrap.dedent(inspect.getsource(askmod._ask_sync))
    tree = ast.parse(source)
    silent = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        names = set(_calls_in(node))
        raises = any(isinstance(n, ast.Raise) for n in ast.walk(node))
        if names & {"_note_optional_failure", "record_degradation"} or raises:
            continue
        silent.append(node.lineno)
    assert silent == [], f"silent handlers at relative lines {silent}"


def test_an_optional_step_failure_is_attributed_and_harmless():
    from api.routes.ask import _note_optional_failure
    from core.pipeline.request_context import request_scope

    with request_scope() as ctx:
        _note_optional_failure("language_analysis", RuntimeError("boom"))
        events = list(ctx.degradations)

    assert len(events) == 1
    event = events[0]
    assert event["component"] == "language_analysis"
    assert event["exception_type"] == "RuntimeError"
    assert event["degraded"] is False     # the answer is untouched
    assert event["recovered"] is True
