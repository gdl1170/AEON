"""Panel values that must follow AEON's evolution (2026-11-13).

Measured on the live server: /aeon/cognitive_state reported total_concepts 0
(KG had 571 nodes), total_interactions 0 (26 questions answered) and a
constant knowledge_growth 0.5; /internal/thoughts reported 0 thoughts while
the cognitive tick had produced 6305. The routes read objects nothing feeds.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import api.routes.state as state_routes
from core.state_manager import get_state


class _Thought:
    def __init__(self, i, ts, resolved=False):
        self.d = {"thought_id": f"tick_{i}", "content": f"t{i}", "source": "cognitive_tick",
                  "confidence": 0.5, "category": "self_evaluation", "timestamp": ts,
                  "resolved": resolved}

    def to_dict(self):
        return dict(self.d)


def _kg(n_nodes, n_verified):
    nodes = {i: SimpleNamespace(verified=i < n_verified) for i in range(n_nodes)}
    return SimpleNamespace(nodes=nodes)


def test_cognitive_state_counts_come_from_the_live_graph_and_questions(monkeypatch):
    monkeypatch.setattr(state_routes, "knowledge_graph", _kg(10, 4))
    monkeypatch.setattr(get_state().state, "total_questions", 7, raising=False)
    out = asyncio.run(state_routes.aeon_cognitive_state())
    assert out["total_concepts"] == 10
    assert out["verified_concepts"] == 4
    assert out["knowledge_growth"] == 0.4
    assert out["total_interactions"] == 7


def test_cognitive_state_moves_when_the_graph_grows(monkeypatch):
    monkeypatch.setattr(get_state().state, "total_questions", 1, raising=False)
    monkeypatch.setattr(state_routes, "knowledge_graph", _kg(2, 1))
    before = asyncio.run(state_routes.aeon_cognitive_state())
    monkeypatch.setattr(state_routes, "knowledge_graph", _kg(5, 4))
    monkeypatch.setattr(get_state().state, "total_questions", 2, raising=False)
    after = asyncio.run(state_routes.aeon_cognitive_state())
    assert after["total_concepts"] > before["total_concepts"]
    assert after["knowledge_growth"] > before["knowledge_growth"]
    assert after["total_interactions"] > before["total_interactions"]


def test_empty_graph_reports_zero_not_a_default(monkeypatch):
    monkeypatch.setattr(state_routes, "knowledge_graph", _kg(0, 0))
    out = asyncio.run(state_routes.aeon_cognitive_state())
    assert out["total_concepts"] == 0
    assert out["knowledge_growth"] == 0.0


def test_internal_thoughts_include_the_cognitive_tick(monkeypatch):
    runtime = SimpleNamespace(
        awake_thoughts=[_Thought(1, 100.0), _Thought(2, 200.0, resolved=True), _Thought(3, 300.0)],
        state=SimpleNamespace(total_internal_thoughts=6305),
    )
    monkeypatch.setattr(get_state(), "runtime", runtime, raising=False)
    out = asyncio.run(state_routes.internal_thoughts())
    assert out["total_generated"] >= 6305
    assert out["sources"]["cognitive_tick"] == 6305
    ids = [t["thought_id"] for t in out["recent_thoughts"]]
    assert ids[:3] == ["tick_3", "tick_2", "tick_1"]  # newest first
    assert out["active_thoughts"] >= 2


def test_internal_thoughts_without_runtime_still_answers(monkeypatch):
    monkeypatch.setattr(get_state(), "runtime", None, raising=False)
    out = asyncio.run(state_routes.internal_thoughts())
    assert out["sources"]["cognitive_tick"] == 0
    assert isinstance(out["recent_thoughts"], list)
