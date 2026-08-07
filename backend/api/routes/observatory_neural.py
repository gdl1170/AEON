"""Neural Observatory API (Fase 1: event monitoring, Fase 2: cognitive metrics).

Fase 1 exposes the activity recorded by ``NeuralObservatoryService``.
Fase 2 layers activation/memory/reasoning metrics on top of that same raw
event stream (see ``core.neural_metrics``). Purely read-only: no engine
module is touched. All routes are additive.

Endpoints:
  GET /observatory/activity        -> most recent neural activity (filterable)
  GET /observatory/stats           -> aggregated statistics
  GET /observatory/modules         -> per-module aggregates
  GET /observatory/stream          -> SSE stream of new neural activity
  GET /observatory/metrics/summary    -> combined activation/memory/reasoning
  GET /observatory/metrics/activation
  GET /observatory/metrics/memory
  GET /observatory/metrics/reasoning
  GET /observatory/metrics/stream  -> SSE stream of metric snapshots
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import AsyncIterator, Dict, Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from api.routes._shared import _sm
from core.threadsafe_sse import bind_loop, fanout

log = logging.getLogger("aeon")
router = APIRouter()

_sse_queues: Dict[str, asyncio.Queue] = {}
_metrics_queues: Dict[str, asyncio.Queue] = {}
_metrics_engine = None
_metrics_subscribed = False

# Metrics snapshot is expensive (scans the observatory history); the SSE
# trigger fires on every event, so the snapshot+frame is recomputed at most
# once per second and cached in between.
_SNAPSHOT_THROTTLE = 1.0
_last_snapshot_ts = 0.0
_last_snapshot_msg = ""


def _get_service():
    """Return the shared NeuralObservatoryService bound to the EventBus,
    creating and starting it on first use (lazy, mirrors _get_sse_manager)."""
    svc = getattr(_sm, "neural_observatory", None)
    if svc is None:
        from core.neural_observatory import NeuralObservatoryService
        svc = NeuralObservatoryService(event_bus=getattr(_sm, "event_bus", None))
        try:
            setattr(_sm, "neural_observatory", svc)
        except Exception:
            pass
    if not getattr(svc, "is_running", False):
        svc.start()
    return svc


def _get_metrics_engine():
    """Lazy shared NeuralMetricsEngine bound to the observatory service,
    subscribed once so its lifetime counters / SSE fan-out stay fresh."""
    global _metrics_engine, _metrics_subscribed
    if _metrics_engine is None:
        from core.neural_metrics import NeuralMetricsEngine
        svc = _get_service()
        _metrics_engine = NeuralMetricsEngine(svc)
        if not _metrics_subscribed:
            try:
                svc.subscribe(_metrics_engine.note)
                svc.subscribe(_trigger_metrics_stream)
                _metrics_subscribed = True
            except Exception:
                log.debug("NeuralMetrics: subscription failed", exc_info=True)
    return _metrics_engine


def _snapshot() -> Dict:
    return _get_metrics_engine().snapshot()


def _metrics_frame() -> str:
    """Metrics SSE frame, recomputed at most once per second and cached."""
    global _last_snapshot_ts, _last_snapshot_msg
    now = time.monotonic()
    if not _last_snapshot_msg or (now - _last_snapshot_ts) >= _SNAPSHOT_THROTTLE:
        try:
            # Same envelope as the initial frame in _stream_metrics, so the
            # frontend (neuralStore) can parse every update via `data.data`.
            _last_snapshot_msg = json.dumps({"type": "metrics", "data": _snapshot()})
        except Exception:
            log.debug("NeuralMetrics: snapshot failed", exc_info=True)
        _last_snapshot_ts = now
    return _last_snapshot_msg


def _trigger_metrics_stream(event) -> None:
    """On each new activity event, fan-out a fresh metrics snapshot to
    every connected /observatory/metrics/stream client."""
    if not _metrics_queues:
        return
    msg = _metrics_frame()
    if msg:
        fanout(_metrics_queues, msg)


async def _stream_metrics(client_id: str) -> AsyncIterator[str]:
    bind_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    _metrics_queues[client_id] = queue
    # Initial snapshot immediately so a fresh client has data right away.
    payload = {"type": "metrics", "client_id": client_id, "data": _snapshot()}
    yield f"data: {json.dumps(payload)}\n\n"
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield f"data: {msg}\n\n"
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        _metrics_queues.pop(client_id, None)


@router.get("/observatory/activity")
async def observatory_activity(
    limit: int = Query(default=100, ge=1, le=500),
    module: Optional[str] = Query(default=None, alias="module_name"),
    region: Optional[str] = Query(default=None, alias="cognitive_region"),
    event_type: Optional[str] = None,
):
    svc = _get_service()
    events = svc.activity(
        limit=limit,
        module_name=module,
        cognitive_region=region,
        event_type=event_type,
    )
    return {
        "service": "neural_observatory",
        "total": len(events),
        "events": [e.to_dict() for e in events],
    }


@router.get("/observatory/stats")
async def observatory_stats(window: int = Query(default=200, ge=1, le=5000)):
    svc = _get_service()
    return {"service": "neural_observatory", "stats": svc.stats(window=window)}


@router.get("/observatory/modules")
async def observatory_modules():
    svc = _get_service()
    return {
        "service": "neural_observatory",
        "modules": svc.modules(),
        "regions": svc.regions(),
    }


def _broadcast(event) -> None:
    """Fan-out a recorded event to every connected SSE client."""
    if not _sse_queues:
        return
    msg = json.dumps(event.to_dict())
    fanout(_sse_queues, msg)


async def _stream_events(client_id: str) -> AsyncIterator[str]:
    bind_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=256)
    _sse_queues[client_id] = queue
    yield f"data: {json.dumps({'type': 'connected', 'client_id': client_id})}\n\n"
    try:
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield f"data: {msg}\n\n"
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        _sse_queues.pop(client_id, None)


@router.get("/observatory/stream")
async def observatory_stream(request: Request):
    svc = _get_service()
    svc.subscribe(_broadcast)
    client_id = uuid.uuid4().hex[:12]
    return StreamingResponse(
        _stream_events(client_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Fase 2: Cognitive Metrics ───────────────────────────────────────────────


@router.get("/observatory/metrics/summary")
async def observatory_metrics_all():
    """Combined activation + memory + reasoning metrics."""
    eng = _get_metrics_engine()
    return {"service": "neural_metrics", "metrics": eng.snapshot()}


@router.get("/observatory/metrics/activation")
async def observatory_metrics_activation():
    eng = _get_metrics_engine()
    return {"service": "neural_metrics", "activation": eng.activation()}


@router.get("/observatory/metrics/memory")
async def observatory_metrics_memory():
    eng = _get_metrics_engine()
    return {"service": "neural_metrics", "memory": eng.memory()}


@router.get("/observatory/metrics/reasoning")
async def observatory_metrics_reasoning():
    eng = _get_metrics_engine()
    return {"service": "neural_metrics", "reasoning": eng.reasoning()}


@router.get("/observatory/metrics/stream")
async def observatory_metrics_stream(request: Request):
    _get_metrics_engine()  # ensure subscription is active
    client_id = uuid.uuid4().hex[:12]
    return StreamingResponse(
        _stream_metrics(client_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
