"""Metriche pure dell'harness di valutazione retrieval (F-07)."""

from scripts.retrieval_eval import compute_metrics


def test_precision_recall_hit_and_mrr_on_partial_hit():
    m = compute_metrics(["a", "x", "b", "y", "z"], ["a", "b", "c"], k=5)
    assert m["precision_at_k"] == 0.4
    assert m["recall_at_k"] == 0.6667
    assert m["hit_at_k"] is True
    assert m["mrr"] == 1.0


def test_metrics_zero_when_nothing_relevant_is_retrieved():
    m = compute_metrics(["x", "y", "z", "w", "v"], ["a"], k=5)
    assert m["precision_at_k"] == 0.0
    assert m["recall_at_k"] == 0.0
    assert m["hit_at_k"] is False
    assert m["mrr"] == 0.0


def test_mrr_uses_rank_of_first_relevant_and_ignores_items_beyond_k():
    m = compute_metrics(["x", "a", "y", "b"], ["a", "b"], k=3)
    assert m["precision_at_k"] == round(1 / 3, 4)
    assert m["recall_at_k"] == 0.5
    assert m["mrr"] == 0.5


def test_empty_relevant_set_marks_out_of_corpus_leakage():
    m = compute_metrics(["x", "y"], [], k=5)
    assert m["precision_at_k"] is None
    assert m["recall_at_k"] is None
    assert m["leaked"] is True
    m2 = compute_metrics([], [], k=5)
    assert m2["leaked"] is False
