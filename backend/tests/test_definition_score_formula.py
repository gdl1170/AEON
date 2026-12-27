"""Definition score formula contract (G3).

The ``Punteggio euristico della risposta`` shown in ``COSA HO APPRESO`` is a
HEURISTIC proxy derived from answer length + answer confidence — NOT a
demonstrated semantic coherence. These tests pin the exact arithmetic so the
rendered label and the number can never drift apart into a false claim.

Producer ``ErrorEvaluator._check_internal_consistency``::

    words == []           -> 0.1
    is_fallback           -> 0.15 + confidence * 0.3 * 0.2
    else                  -> clip(0.4 + min(1, wc/40)*0.3 + confidence*0.3,
                                  0.1, 0.95)

    error = 1 - internal_consistency            (appended, one entry per ask)

Report ``KnowledgeSummary.internal_consistency_score``::

    1 - mean(error_history[-INTERNAL_CONSISTENCY_WINDOW:])
    None when there is no history (an absent measurement, never 0).
"""

import numpy as np
import pytest

from core.cognitive.knowledge_summarizer import (
    INTERNAL_CONSISTENCY_WINDOW,
    KnowledgeSummary,
)
from core.error_evaluator import ErrorEvaluator

EMB = np.zeros(4)


def _evaluate(answer, confidence):
    ev = ErrorEvaluator()
    error, _doubt, consistency = ev.evaluate(EMB, answer, confidence)
    return ev, error, consistency


def _words(n):
    return " ".join(["parola"] * n)


# ── per-answer formula ────────────────────────────────────────────────────

def test_window_constant_is_five():
    assert INTERNAL_CONSISTENCY_WINDOW == 5


def test_length_score_linear_then_capped_at_40_words():
    # 0.4 + (wc/40)*0.3 + confidence*0.3, confidence held at 0.0
    _, e20, c20 = _evaluate(_words(20), 0.0)
    _, e40, c40 = _evaluate(_words(40), 0.0)
    _, e80, c80 = _evaluate(_words(80), 0.0)
    assert c20 == pytest.approx(0.55)       # 0.4 + 0.5*0.3
    assert c40 == pytest.approx(0.70)       # 0.4 + 1.0*0.3
    assert c80 == pytest.approx(0.70)       # capped length score
    assert e20 == pytest.approx(1.0 - 0.55)


def test_confidence_term_is_linear():
    _, _, c0 = _evaluate(_words(40), 0.0)
    _, _, c5 = _evaluate(_words(40), 0.5)
    assert c0 == pytest.approx(0.70)
    assert c5 == pytest.approx(0.85)        # + 0.5*0.3


def test_score_is_clipped_to_ceiling():
    # 0.4 + 0.3 + 0.95*0.3 = 0.985 -> clipped to 0.95
    _, error, consistency = _evaluate(_words(40), 0.95)
    assert consistency == pytest.approx(0.95)
    assert error == pytest.approx(0.05)


def test_fallback_phrase_uses_the_low_branch():
    _, _, c = _evaluate("non ho informazioni su questo argomento", 0.5)
    # 0.15 + (0.5*0.3)*0.2 = 0.18
    assert c == pytest.approx(0.18)


def test_empty_answer_scores_the_floor():
    _, _, c = _evaluate("", 0.9)
    assert c == pytest.approx(0.1)


# ── report derivation: window, mean, boundaries, absence ──────────────────

def test_report_value_is_one_minus_mean_of_last_window():
    ev = ErrorEvaluator()
    for i in range(7):
        ev.evaluate(EMB, _words(10 + i), 0.1 * i)
    assert len(ev.error_history) == 7
    window = ev.error_history[-INTERNAL_CONSISTENCY_WINDOW:]
    summary = KnowledgeSummary(evaluator=ev)
    assert summary.internal_consistency_score() == pytest.approx(
        1.0 - float(np.mean(window))
    )


def test_window_smaller_than_five_uses_all_entries():
    ev = ErrorEvaluator()
    for i in range(3):
        ev.evaluate(EMB, _words(10 + i), 0.2)
    assert len(ev.error_history) == 3
    summary = KnowledgeSummary(evaluator=ev)
    assert summary.internal_consistency_score() == pytest.approx(
        1.0 - float(np.mean(ev.error_history[-3:]))
    )


def test_no_history_is_none_never_zero():
    assert KnowledgeSummary(evaluator=ErrorEvaluator()).internal_consistency_score() is None
    assert KnowledgeSummary(evaluator=None).internal_consistency_score() is None


def test_boundary_error_values_span_the_unit_interval():
    ev = ErrorEvaluator()
    ev.error_history = [0.0] * 5
    assert KnowledgeSummary(evaluator=ev).internal_consistency_score() == pytest.approx(1.0)
    ev.error_history = [1.0] * 5
    assert KnowledgeSummary(evaluator=ev).internal_consistency_score() == pytest.approx(0.0)

    ev.error_history = [0.0, 1.0, 0.0, 1.0, 0.0]
    assert KnowledgeSummary(evaluator=ev).internal_consistency_score() == pytest.approx(0.6)


def test_report_value_is_deterministic_and_order_stable():
    ev = ErrorEvaluator()
    for i in range(6):
        ev.evaluate(EMB, _words(20 + i), 0.3)
    summary = KnowledgeSummary(evaluator=ev)
    values = {summary.internal_consistency_score() for _ in range(5)}
    assert len(values) == 1
