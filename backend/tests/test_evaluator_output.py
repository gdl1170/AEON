import numpy as np

from core.error_evaluator import ErrorEvaluator


def test_evaluate_full_returns_evaluator_output():
    evaluator = ErrorEvaluator()
    emb = np.random.randn(64)
    output = evaluator.evaluate_full(emb, "test answer", 0.7)
    assert output.confidence == 0.7
    assert output.verdict in ("certain", "probable", "doubtful", "needs_verification")
    assert output.confidence_label in ("alta", "media", "bassa")
    assert output.doubt_explanation != ""
    assert output.improvement_suggestion != ""


def test_confidence_label_high():
    evaluator = ErrorEvaluator()
    assert evaluator._get_confidence_label(0.9) == "alta"
    assert evaluator._get_confidence_label(0.7) == "media"
    assert evaluator._get_confidence_label(0.3) == "bassa"


def test_doubt_explanation_low_confidence():
    evaluator = ErrorEvaluator()
    explanation = evaluator._get_doubt_explanation(0.7, 0.3, 0.5)
    assert "confidenza" in explanation


def test_improvement_suggestion_high_doubt():
    evaluator = ErrorEvaluator()
    suggestion = evaluator._get_improvement_suggestion(0.7, 0.6)
    assert "Carica documenti" in suggestion


def test_improvement_suggestion_low_doubt():
    evaluator = ErrorEvaluator()
    suggestion = evaluator._get_improvement_suggestion(0.2, 0.1)
    assert "sufficiente" in suggestion or "continua" in suggestion


def test_evaluate_full_doubt_explanation():
    evaluator = ErrorEvaluator()
    emb = np.random.randn(64)
    output = evaluator.evaluate_full(emb, "short", 0.2)
    assert len(output.doubt_explanation) > 0
    assert output.confidence_label == "bassa"


def test_feedback_updates_quality():
    evaluator = ErrorEvaluator()
    emb = np.random.randn(64)
    evaluator.evaluate_full(emb, "answer", 0.7)
    assert len(evaluator.feedback_log) == 0
    evaluator.receive_feedback("q1", 4.0)
    assert len(evaluator.feedback_log) == 1
    assert evaluator.feedback_log[0]["rating"] == 4.0
