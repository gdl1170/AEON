"""Answers about AEON's live state must never be replayed from the cache.

Live probe 2026-11-07: "quanti neuroni hai?" returned cache_hit=True with 613
connections while the network held 855: the knowledge fingerprint does not
move when the neural network grows.
"""
import numpy as np
import pytest

from api.routes.ask import _UNCACHEABLE_RESPONSE_MODES, ResponseCache

EMB = np.linspace(-1.0, 1.0, 16)


@pytest.mark.parametrize("mode", sorted(_UNCACHEABLE_RESPONSE_MODES))
def test_self_state_answers_are_not_cached(mode):
    cache = ResponseCache()
    cache.put(EMB, {"answer": "x", "response_mode": mode}, "fp")
    assert cache.get(EMB, "fp") is None
    assert cache._entries == []


def test_the_three_self_state_modes_are_declared():
    assert _UNCACHEABLE_RESPONSE_MODES == {"self_reflection", "self_evolution", "source_evolution"}


@pytest.mark.parametrize("mode", ["domain_knowledge", "computational", "conversational", "no_knowledge", ""])
def test_other_answers_are_still_cached(mode):
    cache = ResponseCache()
    result = {"answer": "x", "response_mode": mode}
    cache.put(EMB, result, "fp")
    assert cache.get(EMB, "fp") is result


def test_a_cached_answer_still_needs_the_same_fingerprint():
    cache = ResponseCache()
    cache.put(EMB, {"answer": "x", "response_mode": "domain_knowledge"}, "fp1")
    assert cache.get(EMB, "fp2") is None
