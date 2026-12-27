"""/stream/state reports the same live values as the other UI sections.

Measured 2026-12-20 on an isolated copy of the live state: the top bar read
``concepts: 0`` and ``knowledge_growth: 0.0`` from /stream/state while
/aeon/cognitive_state reported 732 concepts and 0.6872 for the same state.
The route read ``state.total_concepts_formed`` (a field nothing writes) and
``progression.composite`` instead of the single producer ``core.live_metrics``.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from core.knowledge_acquisition_engine import authorized_write
from core.live_metrics import live_metrics
from core.state_manager import get_state


def test_stream_state_matches_the_single_producer_and_the_chat_panel():
    import main
    sm = get_state()
    with authorized_write("knowledge_acquisition_engine"):
        sm.knowledge_graph.add_node("StreamStateProbe", node_type="concept")
    with TestClient(main.app) as c:
        stream = c.get("/api/v1/stream/state").json()
        panel = c.get("/api/v1/aeon/cognitive_state").json()
    m = live_metrics(sm)
    assert m["kg_nodes"] > 0
    assert stream["concepts"] == m["kg_nodes"] == panel["total_concepts"]
    assert stream["neurons"] == m["neurons"]
    assert stream["connections"] == m["connections"]
    assert stream["interactions"] == m["questions"] == panel["total_interactions"]
    assert stream["knowledge_growth"] == round(m["knowledge_growth"], 4) == panel["knowledge_growth"]
