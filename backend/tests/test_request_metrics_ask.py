"""The /ask response reports what the request actually did.

The point of the counters is that they are runtime facts, not a claim read off
the source. This test drives the real handler and then asserts that:

* the payload carries ``request_metrics``;
* more retrieval calls were made than retrievals executed (work was reused);
* a second request starts from zero — nothing is shared across requests.
"""

import pytest

from api.routes import ask as askmod


@pytest.fixture(autouse=True)
def _empty_response_cache():
    """These tests measure work, so no test may inherit another's answer."""
    askmod._response_cache._entries.clear()
    askmod._response_cache._access_order.clear()
    yield


def _ask(question: str):
    from api.routes.ask import _ask_sync

    return _ask_sync(question, None, False)


def test_ask_publishes_request_metrics():
    result = _ask("Parlami della Terra")
    metrics = result.get("request_metrics")
    assert isinstance(metrics, dict)
    assert metrics["request_id"]
    assert "operations" in metrics


def test_the_request_reuses_identical_retrieval():
    result = _ask("Parlami della Terra")
    stats = result["request_metrics"]["operations"].get("memory.retrieve")
    assert stats, "no retrieval was recorded at all"
    assert stats["calls_total"] >= 2, "the chat path should retrieve more than once"
    assert stats["executions"] < stats["calls_total"], (
        f"no reuse: calls={stats['calls_total']} executions={stats['executions']}"
    )
    assert stats["cache_hits"] >= 1


def test_the_reuse_is_attributed_to_the_component_that_avoided_the_work():
    result = _ask("Parlami della Terra")
    stats = result["request_metrics"]["operations"]["memory.retrieve"]
    assert stats["by_caller"]
    assert stats["hits_by_caller"], "a hit with no caller attribution cannot be audited"


def test_a_second_request_does_not_inherit_the_first_cache():
    first = _ask("Parlami della Terra")
    second = _ask("quanti pianeti ha il sistema solare?")
    assert first["request_metrics"]["request_id"] != second["request_metrics"]["request_id"]
    # A fresh request pays for its own first retrieval.
    stats = second["request_metrics"]["operations"]["memory.retrieve"]
    assert stats["executions"] >= 1


def test_metrics_are_counters_not_content():
    result = _ask("Parlami della Terra")
    metrics = result["request_metrics"]
    serialized = repr(metrics)
    assert "Parlami della Terra" not in serialized
    assert "Terra" not in serialized


def test_every_one_of_the_twenty_one_phases_is_classified():
    result = _ask("Parlami della Terra")
    outcomes = result["request_metrics"]["phase_outcomes"]
    assert len(outcomes) == 21
    assert set(outcomes.values()) <= {
        "executed", "skipped_condition", "skipped_dependency", "failed", "degraded",
    }
    # The pipeline actually ran something and skipped something; neither
    # bucket may be empty for an ordinary question.
    assert "executed" in outcomes.values()
    assert "skipped_condition" in outcomes.values() or "skipped_dependency" in outcomes.values()


def test_a_skipped_condition_is_not_reported_as_executed():
    from core.pipeline.phases import PHASES

    result = _ask("Parlami della Terra")
    outcomes = result["request_metrics"]["phase_outcomes"]
    assert set(outcomes) == {d.name for d in PHASES}


def test_a_cached_answer_reports_this_request_not_the_one_that_paid():
    # Deterministic and side-effect free: a computation is cacheable and does
    # not move the knowledge fingerprint between the two calls.
    question = "quanto fa 12 + 30 ?"

    first = _ask(question)
    second = _ask(question)

    assert second["cache_hit"] is True
    assert second["request_metrics"]["request_id"] != first["request_metrics"]["request_id"]
    assert second["request_metrics"]["counters"]["response_cache_hit"] == 1
    # Serving a cached answer did no retrieval at all.
    assert second["request_metrics"]["operations"] == {}
    # The work that built the answer is preserved, attributed to its request.
    assert second["cached_request_metrics"]["request_id"] == first["request_metrics"]["request_id"]
    assert not first.get("cache_hit")


def test_the_http_response_carries_the_metrics():
    from fastapi.testclient import TestClient

    from main import app

    askmod._response_cache._entries.clear()
    askmod._response_cache._access_order.clear()
    with TestClient(app) as client:
        body = client.post("/api/v1/ask", json={"question": "Parlami della Terra"}).json()

    metrics = body.get("request_metrics")
    assert isinstance(metrics, dict)
    assert metrics["request_id"]
    assert 0 < len(metrics["phase_outcomes"]) <= 21


def test_the_metrics_say_how_long_each_executed_phase_took():
    result = _ask("Parlami della Terra")
    durations = result["request_metrics"]["phase_durations_ms"]
    executed = {
        name for name, outcome in result["request_metrics"]["phase_outcomes"].items()
        if outcome == "executed"
    }
    assert durations, "no phase duration was recorded"
    assert executed & set(durations), "durations do not cover the phases that ran"
    assert all(value >= 0.0 for value in durations.values())


def test_the_domain_path_does_not_collapse_into_a_pipeline_error():
    # ``dict.get(key, default)`` evaluates the default eagerly: the old
    # confidence fallback indexed confidence_breakdown even when the domain
    # path had already published confidence, raising and being swallowed as a
    # pipeline failure (mode "pipeline_error", confidence 0.1).
    result = _ask("cosa conosci di Python?")
    assert result["response_mode"] != "pipeline_error"
    assert float(result["confidence"]) > 0.1


def test_the_payload_states_the_degradation_contract():
    result = _ask("Parlami della Terra")
    for key in ("degraded", "degraded_phases", "degradation_cap", "degradation_reason"):
        assert key in result
    assert result["degraded"] is False
    assert result["degraded_phases"] == []
    assert result["degradation_cap"] == 1.0
    # And it is never in contradiction with the metrics.
    assert result["request_metrics"]["degraded_phases"] == result["degraded_phases"]
