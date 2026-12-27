"""``concept_profile`` must work for a concept that HAS registered sources.

Root cause (measured 2026-11-14): ``concept_profile`` put the LIST of source
labels under ``profile["sources"]`` and handed the profile to
``maturation_state``, which read that key as a COUNT (``int(p.get("sources")
or 0)``). An empty list is falsy, so a concept with no source worked and every
concept with at least one source raised ``TypeError``. The five
``/knowledge-reuse`` profile routes and ``evolutionary_continuity`` call it.
"""
from __future__ import annotations

import tempfile
from types import SimpleNamespace

import pytest

from core.knowledge_reuse import KnowledgeReuseStore


def _store(sources):
    store = KnowledgeReuseStore(data_dir=tempfile.mkdtemp(prefix="kr_profile_"))
    node = SimpleNamespace(id="n1", label="Alpha", confidence=0.6,
                           sources=list(sources), facts=[], examples=[],
                           conversation_uses=0, created_at=None)
    store._graph = SimpleNamespace(
        nodes={"n1": node}, edges=[],
        find_node=lambda label: node if label.lower() == "alpha" else None)
    return store


@pytest.mark.parametrize("sources", [
    ["file:manual.pdf"],
    ["file:manual.pdf", "web:https://example.org/a"],
    ["file:a", "file:b", "file:c"],
])
def test_profile_of_a_sourced_concept_does_not_raise(sources):
    profile = _store(sources).concept_profile("Alpha")
    assert profile["sources"] == sources          # the labels stay available
    assert profile["source_count"] == len(sources)
    factor = profile["maturation"]["factors"]["cross_source_support"]
    assert factor == round(min(1.0, len(sources) / 2.0), 4)


def test_profile_without_sources_is_unchanged():
    profile = _store([]).concept_profile("Alpha")
    assert profile["source_count"] == 0
    assert profile["maturation"]["factors"]["cross_source_support"] == 0.0


def test_the_same_source_listed_twice_is_one_source():
    store = _store(["file:a", "file:a"])
    m = store.concept_profile("Alpha")["maturation"]
    assert m["factors"]["cross_source_support"] == 0.5


def test_maturation_state_still_accepts_a_plain_count():
    store = _store([])
    two = store.maturation_state("Alpha", {"confidence": 0.6, "sources": 2})
    lst = store.maturation_state("Alpha", {"confidence": 0.6,
                                           "sources": ["file:a", "web:b"]})
    assert two["factors"]["cross_source_support"] == 1.0
    assert two["score"] == lst["score"]


def test_more_sources_never_lower_the_score():
    store = _store([])
    scores = [store.maturation_state("Alpha", {"confidence": 0.6, "sources": n})["score"]
              for n in (0, 1, 2, 3)]
    assert scores == sorted(scores)
    assert scores[0] < scores[1] < scores[2]
