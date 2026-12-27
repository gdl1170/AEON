"""Panels that stayed at zero while their data existed."""
import asyncio
from types import SimpleNamespace

from api.routes import _shared, accf, algebra


class _Thought:
    def to_dict(self):
        return {"thought_id": "tick_1", "content": "8 neuroni attivi", "confidence": 0.6,
                "timestamp": 1.0, "source": "cognitive_tick"}


def test_the_thinking_feed_lists_the_thoughts_of_the_tick(monkeypatch):
    monkeypatch.setattr(_shared, "_sm", SimpleNamespace(runtime=SimpleNamespace(
        awake_thoughts=[_Thought()], state=SimpleNamespace(total_internal_thoughts=41))))
    out = asyncio.run(accf.get_thinking_live(limit=5, offset=0, event_type=None))
    assert out["events"][0]["description"] == "8 neuroni attivi"
    assert out["total"] >= 41


def test_the_algebra_state_is_measured_before_any_operator_runs(monkeypatch):
    monkeypatch.setattr(algebra, "live_metrics", lambda sm: {
        "kg_nodes": 3179, "kg_edges": 1914, "knowledge_growth": 0.8, "open_gaps": 7,
        "identity_stability": 1.0, "concepts_formed": {"active": 12}})
    monkeypatch.setattr(algebra, "fitness", lambda m: {"understanding_depth": 0.6, "overall": 0.7})
    state = algebra._measured_state()
    assert state.knowledge_space["total_items"] == 3179
    assert state.cognitive_fitness["overall"] == 0.7
