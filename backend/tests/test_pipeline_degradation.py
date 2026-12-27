"""Fail-open must be loud: a phase that explodes cannot leave the answer intact.

The router catches a failing phase and keeps going (fail-open, deliberate: a
partial answer beats no answer). What it never did was *say so*. The
confidence claim was computed as if every phase had produced its output, so an
answer built without its evidence phase could still be labelled
medium/high confidence.

Two contracts here:

1. ``failed_pipeline_phases`` reads the trace the router already writes and
   names the modules that failed.
2. ``degradation_confidence_cap`` turns that list into a ceiling. A failed
   evidence phase caps below the 0.40 medium threshold; a failed advisory
   phase only caps the top; nothing failed means no cap at all.
"""

import numpy as np
import pytest

from core.cognitive_router import (
    CognitiveRouter,
    apply_degradation_cap,
    degradation_confidence_cap,
    failed_pipeline_phases,
)

# ── Contract 1: read the trace the router already writes ──────────────────

def test_failed_pipeline_phases_names_the_failed_modules():
    trace = {
        "pipeline": [
            {"module": "language_engine", "status": "completed"},
            {"module": "knowledge_graph", "status": "failed", "reason": "boom"},
            {"module": "reasoning", "status": "failed"},
            {"module": "knowledge_graph", "status": "failed"},
        ]
    }
    assert failed_pipeline_phases(trace) == ["knowledge_graph", "reasoning"]


def test_failed_pipeline_phases_tolerates_a_missing_trace():
    assert failed_pipeline_phases(None) == []
    assert failed_pipeline_phases({}) == []


def test_a_completed_pipeline_reports_nothing():
    trace = {"pipeline": [{"module": "reasoning", "status": "completed"}]}
    assert failed_pipeline_phases(trace) == []


# ── Contract 2: the cap ──────────────────────────────────────────────────

def test_no_failure_means_no_cap():
    assert degradation_confidence_cap([]) == 1.0


def test_advisory_failure_caps_softer_than_evidence_failure():
    assert degradation_confidence_cap(["what_if"]) > degradation_confidence_cap(
        ["knowledge_grounding"]
    )


def test_evidence_failure_caps_below_the_medium_threshold():
    # ResponseModeSelector calls >= 0.40 MEDIUM. An answer whose grounding
    # phase never ran has no evidence to justify that label.
    assert degradation_confidence_cap(["knowledge_grounding"]) <= 0.40


# ── Contract 2b: the capped pair stays a pair ────────────────────────────

def test_capping_confidence_rederives_doubt():
    confidence, doubt = apply_degradation_cap(0.90, 0.10, 0.35)
    assert confidence == 0.35
    assert confidence + doubt == pytest.approx(1.0)


def test_an_unbound_cap_leaves_the_pair_untouched():
    # Not "recomputed to 1 - confidence": a healthy run must stay bit-identical.
    assert apply_degradation_cap(0.60, 0.40, 1.0) == (0.60, 0.40)
    assert apply_degradation_cap(0.20, 0.80, 0.35) == (0.20, 0.80)


# ── Contract 3: the payload says it ──────────────────────────────────────

def _router_whose_phase_explodes(monkeypatch, method: str):
    from core.cognitive_router import CognitiveRouter

    router = CognitiveRouter()

    def boom(*args, **kwargs):
        raise RuntimeError("phase exploded")

    monkeypatch.setattr(router, method, boom)
    return router


def test_a_failed_phase_reaches_the_result_and_caps_confidence(monkeypatch):
    router = _router_whose_phase_explodes(monkeypatch, "_run_knowledge_graph")
    result = router.process(query="Parlami della Terra", embedding=np.zeros(384))

    assert result["degraded"] is True
    assert "knowledge_graph" in result["degraded_phases"]
    assert result["degradation_cap"] <= 0.40
    assert result["confidence"] <= result["degradation_cap"]
    # confidence and doubt are complementary. Leaving the doubt computed
    # before the cap would ship "0.35 confidenza / 0.05 dubbio" — a pair that
    # sums to 0.40 and reads as certainty.
    assert result["confidence"] + result["doubt"] == pytest.approx(1.0)


@pytest.mark.parametrize("query", [
    "ciao",                            # conversational early exit
    "cosa sai di te?",                 # self-knowledge early exit
    "cosa conosci di Python?",         # domain-knowledge early exit
    "Parlami della Terra",             # full pipeline
])
def test_every_return_path_publishes_the_degradation_contract(query):
    """A caller must not have to know which branch answered to read the state.

    The early exits return before the final assembly; before this contract only
    the full pipeline carried ``degraded``/``degradation_cap``, so a consumer
    reading them would hit KeyError on every chat, self-knowledge or domain
    answer.
    """
    result = CognitiveRouter().process(query=query, embedding=np.zeros(384))
    for key in ("degraded", "degraded_phases", "degradation_cap",
                "degradation_reason"):
        assert key in result, f"{key} missing on {result.get('response_mode')}"


def test_a_healthy_pipeline_is_not_labelled_degraded():
    from core.cognitive_router import CognitiveRouter

    result = CognitiveRouter().process(
        query="Parlami della Terra", embedding=np.zeros(384)
    )

    assert result["degraded"] is False
    assert result["degraded_phases"] == []
    assert result["degradation_cap"] == 1.0
