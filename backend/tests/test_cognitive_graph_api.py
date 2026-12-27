"""HTTP smoke tests for the /api/v1/cognitive-graph endpoints (live app)."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _client():
    from main import app
    return TestClient(app)


def test_cognitive_graph_state_endpoint():
    client = _client()
    r = client.get("/api/v1/cognitive-graph/state")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "nodes" in body and "edges" in body
    assert isinstance(body["nodes"], list)
    assert isinstance(body["edges"], list)


def test_cognitive_graph_unprocessed_endpoint():
    client = _client()
    r = client.get("/api/v1/cognitive-graph/unprocessed")
    assert r.status_code == 200, r.text
    body = r.json()
    assert "unprocessed_backlog" in body
    assert isinstance(body["segments"], list)


def test_cognitive_graph_lineage_unknown_entity():
    client = _client()
    r = client.get("/api/v1/cognitive-graph/lineage/__does_not_exist__")
    assert r.status_code == 404
    assert r.json().get("detail") == "entity not found"
