"""Confidence has one aggregation point, and it runs before the mode.

The router used to assemble the published ``confidence_breakdown`` in two
steps: the engine's numbers before the mode selection, then a second merge
*after* it. Two consequences, both real:

* the selector decided on a breakdown that was not yet complete;
* the abstention override could lower ``confidence`` to 0.39 while the
  published ``confidence_breakdown["overall"]`` still said 0.72 — the answer
  told two different stories about its own certainty.

These tests pin the invariants, not the implementation: the selector sees the
whole breakdown, and the number in the payload is the number the pipeline
claims.
"""

import numpy as np
import pytest

from core.cognitive_router import CognitiveRouter, sync_breakdown_overall


def _process(router, query="Parlami della Terra"):
    return router.process(query=query, embedding=np.zeros(384))


# ── One aggregation point, before the decision ───────────────────────────

def test_the_mode_selector_receives_the_supplemental_components(monkeypatch):
    router = CognitiveRouter()
    seen = {}
    original = router._response_mode_selector.select

    def spy(breakdown, **kwargs):
        seen["components"] = dict(getattr(breakdown, "component_scores", {}) or {})
        return original(breakdown=breakdown, **kwargs)

    monkeypatch.setattr(router._response_mode_selector, "select", spy)
    _process(router)

    # These four are produced by _compute_confidence_breakdown. Before the
    # fix they were merged after the selector had already decided.
    for key in ("source", "evidence", "coherence", "reasoning"):
        assert key in seen["components"], f"{key} merged after the mode decision"


# ── The published number is the claimed number ───────────────────────────

def test_the_synced_breakdown_reports_the_claimed_confidence():
    cb = {"overall": 0.72, "source_quality": 0.8}
    synced = sync_breakdown_overall(cb, 0.39)
    assert synced["overall"] == 0.39
    assert synced["source_quality"] == 0.8


def test_syncing_is_a_no_op_when_they_already_agree():
    cb = {"overall": 0.35}
    assert sync_breakdown_overall(cb, 0.35)["overall"] == 0.35


def test_syncing_tolerates_a_missing_breakdown():
    assert sync_breakdown_overall(None, 0.4) is None


@pytest.mark.parametrize("query", [
    "Parlami della Terra",
    "quanti pianeti ha il sistema solare?",
    "cosa conosci di Python?",
    "ciao",
])
def test_every_answer_publishes_a_breakdown_that_matches_its_confidence(query):
    result = _process(CognitiveRouter(), query=query)
    cb = result.get("confidence_breakdown")
    if not isinstance(cb, dict) or "overall" not in cb:
        pytest.skip("this path publishes no breakdown")
    assert cb["overall"] == pytest.approx(result["confidence"], abs=1e-3)
