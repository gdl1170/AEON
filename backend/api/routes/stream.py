from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import AsyncIterator, Dict, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.event_bus import EventBus
from core.threadsafe_sse import bind_loop, fanout

log = logging.getLogger("aeon")
router = APIRouter()

_sse_clients: Dict[str, asyncio.Queue] = {}


class SSEManager:
    def __init__(self, event_bus: EventBus):
        self._event_bus = event_bus
        self._running = False
        self._bridge_registered = False

    def start(self):
        if self._running:
            return
        self._running = True
        if not self._bridge_registered:
            self._event_bus.add_bridge(self._bridge_handler)
            self._bridge_registered = True

    def stop(self):
        self._running = False

    def register_client(self, client_id: str, queue: asyncio.Queue):
        _sse_clients[client_id] = queue

    def unregister_client(self, client_id: str):
        _sse_clients.pop(client_id, None)

    def _bridge_handler(self, event):
        if not self._running:
            return
        if getattr(event, "type", "") == "system.tick":
            # Telemetry liveness pulse: keep it out of the cognitive timeline.
            return
        payload = {
            "event_id": event.id[:12],
            "type": event.type,
            "source": event.source,
            "priority": event.priority.value if hasattr(event.priority, "value") else "normal",
            "timestamp": event.timestamp,
            "target": event.target,
            "correlation_id": event.correlation_id[:12] if event.correlation_id else None,
            "data": {k: v for k, v in event.data.items() if isinstance(v, (str, int, float, bool, list, dict))},
        }
        msg = json.dumps(payload)
        fanout(_sse_clients, msg)

    async def stream_events(self, client_id: str) -> AsyncIterator[str]:
        bind_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        self.register_client(client_id, queue)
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
            self.unregister_client(client_id)


_sse_manager: Optional[SSEManager] = None


def _get_sse_manager() -> SSEManager:
    global _sse_manager
    if _sse_manager is None:
        event_bus = getattr(_sm, "event_bus", None)
        if event_bus is None:
            from core.event_bus import EventBus
            event_bus = EventBus()
            _sm.event_bus = event_bus
        _sse_manager = SSEManager(event_bus)
        _sse_manager.start()
    return _sse_manager


@router.get("/stream/cognitive")
async def stream_cognitive(request: Request):
    manager = _get_sse_manager()
    client_id = uuid.uuid4().hex[:12]
    return StreamingResponse(
        manager.stream_events(client_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/stream/state")
async def stream_state():
    state_data = _collect_full_state()
    return state_data


@router.get("/stream/statistics")
async def stream_statistics():
    manager = _get_sse_manager()
    event_bus = manager._event_bus
    stats = event_bus.get_statistics()
    return {
        "total_events": stats.get("total_events", 0),
        "subscribers": stats.get("subscribers", 0),
        "sources": stats.get("sources", {}),
        "event_types": stats.get("event_types", {}),
        "has_fabric_bridge": stats.get("has_fabric_bridge", False),
        "has_evolution_bridge": stats.get("has_evolution_bridge", False),
        "has_neural_bridge": stats.get("has_neural_bridge", False),
    }


@router.post("/stream/inject")
async def inject_test_event(_user: dict = Depends(require_poweruser)):
    manager = _get_sse_manager()
    event_bus = manager._event_bus
    event = event_bus.publish(
        event_type="concept.created",
        data={
            "concept": f"test_concept_{uuid.uuid4().hex[:6]}",
            "confidence": round(0.5 + 0.5 * (time.time() % 1), 2),
            "source": "inject_test",
        },
        source="frontend_test",
    )
    return {"injected": event.id[:12], "type": event.type}


def _collect_full_state() -> dict:
    from core.live_metrics import live_metrics

    gs = _sm
    s = gs.state
    # Counts from the single producer the other sections read (2026-12-20): the
    # top bar showed "Concepts 0" from total_concepts_formed, a field nothing writes.
    m = live_metrics(gs)
    growth = m["knowledge_growth"]
    return {
        "concepts": m["kg_nodes"],
        "neurons": m["neurons"],
        "connections": m["connections"],
        "interactions": m["questions"],
        "confidence": s.average_confidence,
        "doubt": s.average_doubt,
        "change_rate": s.change_rate,
        "identity_stability": s.identity_stability,
        "autonomy_level": s.autonomy_level,
        "curiosity": getattr(gs.curiosity_engine, 'curiosity_score', s.curiosity_state.curiosity_score if hasattr(s.curiosity_state, 'curiosity_score') else 0.0),
        # verified / concepts in the graph, as /aeon/cognitive_state reports it
        "knowledge_growth": round(growth, 4) if growth is not None else 0.0,
        "memory_size": len(getattr(gs.memory.consolidated, 'items', {})),
        "goals": len(getattr(gs.goal_manager, 'goals', [])),
        "completed_goals": len(getattr(gs.goal_manager, 'completed_goals', [])),
    }
