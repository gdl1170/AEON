"""M7 — FASE M7.5: realtime contract (SSE + fallback polling).

Contratto reale verificato:
- SSE vero (text/event-stream): /api/v1/stream/cognitive,
  /api/v1/observatory/stream, /api/v1/observatory/metrics/stream.
- Fallback polling HTTP (JSON): /api/v1/stream/state, /api/v1/stream/statistics.
- WebSocket: non nel contratto reale (WS_URL default vuoto, nessun consumer).

Gli stream SSE sono testati via generator asincroni diretti (il pattern già
usato in test_neural_observatory), perché un TestClient HTTP sincrono blocca
su StreamingResponse non terminante.
"""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

import main
from api.routes.observatory_neural import _metrics_queues, _stream_events, _stream_metrics


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


# ── HTTP surface ───────────────────────────────────────────────────────────
def test_stream_cognitive_is_sse_route(client):
    spec = client.get("/openapi.json").json()
    p = spec["paths"].get("/api/v1/stream/cognitive", {})
    assert "get" in p


def test_stream_state_is_json(client):
    # Fallback polling: JSON puro, non SSE.
    r = client.get("/api/v1/stream/state")
    assert r.status_code == 200
    d = r.json()
    for key in ("concepts", "neurons", "connections", "interactions", "confidence"):
        assert key in d


def test_stream_statistics_is_json(client):
    r = client.get("/api/v1/stream/statistics")
    assert r.status_code == 200
    d = r.json()
    assert "total_events" in d
    assert "subscribers" in d


def test_stream_inject(client):
    r = client.post("/api/v1/stream/inject")
    assert r.status_code == 200
    d = r.json()
    assert d["type"] == "concept.created"
    assert d["injected"]


# ── SSE generators (direct, async) ─────────────────────────────────────────
@pytest.mark.asyncio
async def test_stream_cognitive_generator_connected():
    from api.routes.stream import _get_sse_manager

    manager = _get_sse_manager()
    gen = manager.stream_events("m7-cog")
    try:
        frame = await asyncio.wait_for(anext(gen), timeout=5.0)
        assert frame.startswith("data: ")
        payload = json.loads(frame[len("data: "):])
        assert payload["type"] == "connected"
        assert payload["client_id"] == "m7-cog"
    finally:
        await gen.aclose()


@pytest.mark.asyncio
async def test_stream_cognitive_receives_injected_event():
    from api.routes.stream import _get_sse_manager

    manager = _get_sse_manager()
    gen = manager.stream_events("m7-inject")
    try:
        first = await asyncio.wait_for(anext(gen), timeout=5.0)
        assert "connected" in first
        # pubblica un evento reale sul bus
        manager._event_bus.publish(
            event_type="concept.created",
            data={"concept": "m7_probe", "confidence": 0.9, "source": "m7"},
            source="m7_test",
        )
        deadline = asyncio.get_event_loop().time() + 8.0
        seen = False
        while asyncio.get_event_loop().time() < deadline:
            frame = await asyncio.wait_for(anext(gen), timeout=5.0)
            if frame.startswith("data: "):
                payload = json.loads(frame[len("data: "):])
                if payload.get("type") == "concept.created":
                    seen = True
                    break
        assert seen, "injected concept.created event not received on cognitive stream"
    finally:
        await gen.aclose()


@pytest.mark.asyncio
async def test_observatory_stream_generator_connected():
    gen = _stream_events("m7-obs")
    try:
        frame = await asyncio.wait_for(anext(gen), timeout=5.0)
        assert frame.startswith("data: ")
        payload = json.loads(frame[len("data: "):])
        assert payload["type"] == "connected"
        assert payload["client_id"] == "m7-obs"
    finally:
        await gen.aclose()


@pytest.mark.asyncio
async def test_observatory_metrics_stream_generator():
    _metrics_queues.pop("m7-metrics", None)
    gen = _stream_metrics("m7-metrics")
    try:
        frame = await asyncio.wait_for(anext(gen), timeout=5.0)
        assert frame.startswith("data: ")
        payload = json.loads(frame[len("data: "):])
        assert payload["type"] == "metrics"
        assert "data" in payload
    finally:
        await gen.aclose()
        _metrics_queues.pop("m7-metrics", None)


# ── WebSocket: fuori dal contratto reale ───────────────────────────────────
def test_websocket_not_in_contract(client):
    spec = client.get("/openapi.json").json()
    ws_paths = [p for p in spec["paths"] if "ws" in p.lower() or "socket" in p.lower()]
    assert ws_paths == [], f"unexpected ws paths: {ws_paths}"
