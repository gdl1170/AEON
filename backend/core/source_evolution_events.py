"""Source-evolution event bridge (non-protected orchestrator layer).

Publishes canonical source-evolution events onto the shared EventBus so the
Source Evolution graph, the SSE stream and the observatory stay in sync with
real cognitive mutations. No fabricated data: every field comes from the
actual pipeline state.

Canonical payload (per event):
    event_id, timestamp, source_id, entity_id, entity_type, previous_state,
    new_state, provenance, confidence
"""
from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional


def _bus() -> Any:
    try:
        from core.state_manager import get_state
        state = get_state()
        return getattr(state, "event_bus", None)
    except Exception:
        return None


def _norm_confidence(confidence: Any) -> Optional[float]:
    if confidence is None:
        return None
    try:
        c = float(confidence)
    except (TypeError, ValueError):
        return None
    return round(max(0.0, min(1.0, c)), 4)


def _norm_provenance(provenance: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for p in provenance or []:
        if hasattr(p, "to_dict"):
            out.append(p.to_dict())
        elif isinstance(p, dict):
            out.append(dict(p))
        else:
            out.append({"source": str(p)})
    return out


def publish(
    event_type: str,
    *,
    source_id: str = "",
    entity_id: str = "",
    entity_type: str = "",
    previous_state: str = "",
    new_state: str = "",
    confidence: Any = None,
    provenance: Any = None,
    extra: Optional[Dict[str, Any]] = None,
    bus: Any = None,
) -> Any:
    """Publish a canonical source-evolution event onto the shared EventBus.

    No-op when the bus is not wired; never raises.
    """
    bus = bus or _bus()
    if bus is None:
        return None
    payload: Dict[str, Any] = {
        "event_id": uuid.uuid4().hex[:12],
        "timestamp": time.time(),
        "source_id": source_id or "",
        "entity_id": entity_id or "",
        "entity_type": entity_type or "",
        "previous_state": previous_state or "",
        "new_state": new_state or "",
        "confidence": _norm_confidence(confidence),
        "provenance": _norm_provenance(provenance),
    }
    if extra:
        payload.update(extra)
    try:
        return bus.publish(event_type, payload, source="source_evolution_events")
    except Exception:
        return None
