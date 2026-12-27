"""Regression: attention recency must favour recently-updated objects.

Contract (TDD RED): the recency component of the attention score must
normalise against the most recently updated object in the set, so a
long-lived object touched just now outranks an older, stale one — with
vector similarity, importance and confidence held equal.
"""
from __future__ import annotations

import time

from aeon_core.models.cognitive_object import CognitiveObject, ObjectType
from aeon_core.neural.attention_network import AttentionNetwork


class _StubWorkspace:
    """No active vectors: query vector falls back to zeros (vec_sim == 0)."""

    def get_active(self, objects, min_score: float = 0.1):
        return []


def _obj(object_id: str, created_ago: float, updated_ago: float) -> CognitiveObject:
    now = time.time()
    return CognitiveObject(
        object_id=object_id,
        object_type=ObjectType.CONCEPT,
        label=object_id,
        vector=None,
        created=now - created_ago,
        updated=now - updated_ago,
    )


def test_recently_updated_longlived_object_outranks_stale_recent_one():
    net = AttentionNetwork()

    # Long-lived but touched just now.
    recent = _obj("recent", created_ago=100_000, updated_ago=0.0)
    # Young but last updated a while ago.
    stale = _obj("stale", created_ago=600, updated_ago=500)

    objects = {"recent": recent, "stale": stale}

    out = net.forward(_StubWorkspace(), objects, graph=None, memory=None)

    active_focus = out.metadata["attention_distribution"]["active_focus"]
    assert active_focus, "attention_distribution.active_focus must always be emitted"
    assert active_focus[0] == "recent", (
        f"recency bug: stale-first ordering {active_focus}"
    )
    assert "recent" in out.activations


def test_recency_normalisation_uses_max_updated_of_the_set():
    """Both objects updated at the same instant -> identical recency term;
    with equal importance/confidence neither may win on recency alone."""
    net = AttentionNetwork()
    now = time.time()
    a = CognitiveObject(
        object_id="a",
        object_type=ObjectType.CONCEPT,
        label="a",
        vector=None,
        created=now - 100_000,
        updated=now,
    )
    b = CognitiveObject(
        object_id="b",
        object_type=ObjectType.CONCEPT,
        label="b",
        vector=None,
        created=now - 1,
        updated=now,
    )
    out = net.forward(_StubWorkspace(), {"a": a, "b": b}, None, None)
    focus = out.metadata["attention_distribution"]["active_focus"]
    assert focus == ["a", "b"], f"stable insertion order expected, got {focus}"
