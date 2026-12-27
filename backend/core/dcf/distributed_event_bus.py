from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

from core.dcf.models import MessageType
from core.error_handling import log_silent_error

if TYPE_CHECKING:  # annotation-only names; no runtime import
    from core.dcf.network_manager import DCMessage

log = logging.getLogger("aeon.dcf.event_bus")


class DistributedEventBus:
    def __init__(self, config: object, network_manager: object, registry: object):
        self._config = config
        self._network = network_manager
        self._registry = registry
        self._local_handlers: Dict[str, List[Callable]] = {}
        self._dcf_events: List[dict] = []
        self._max_history = 10000

    def publish_dcf_event(
        self,
        event_type: str,
        data: dict,
        source: str = "dcf",
    ):
        event = {
            "type": event_type,
            "data": data,
            "source": source,
            "timestamp": time.time(),
        }
        self._dcf_events.append(event)
        if len(self._dcf_events) > self._max_history:
            self._dcf_events = self._dcf_events[-self._max_history // 2 :]

        handlers = self._local_handlers.get(event_type, []) + self._local_handlers.get("*", [])
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                log.warning("DCF event handler error for %s", event_type, exc_info=True)

    def on_dcf_event(self, event_type: str, handler: Callable):
        self._local_handlers.setdefault(event_type, []).append(handler)

    def on_peer_connected(self, handler: Callable):
        self.on_dcf_event("peer.connected", handler)

    def on_peer_disconnected(self, handler: Callable):
        self.on_dcf_event("peer.disconnected", handler)

    def on_knowledge_received(self, handler: Callable):
        self.on_dcf_event("knowledge.received", handler)

    def on_knowledge_accepted(self, handler: Callable):
        self.on_dcf_event("knowledge.accepted", handler)

    def on_knowledge_rejected(self, handler: Callable):
        self.on_dcf_event("knowledge.rejected", handler)

    def on_artifact_shared(self, handler: Callable):
        self.on_dcf_event("artifact.shared", handler)

    def on_trust_updated(self, handler: Callable):
        self.on_dcf_event("trust.updated", handler)

    def on_evolution_shared(self, handler: Callable):
        self.on_dcf_event("evolution.shared", handler)

    def on_capability_updated(self, handler: Callable):
        self.on_dcf_event("capability.updated", handler)

    def on_sync_started(self, handler: Callable):
        self.on_dcf_event("sync.started", handler)

    def on_sync_completed(self, handler: Callable):
        self.on_dcf_event("sync.completed", handler)

    def on_sync_failed(self, handler: Callable):
        self.on_dcf_event("sync.failed", handler)

    def query_events(
        self, event_type: Optional[str] = None, limit: int = 100
    ) -> List[dict]:
        if event_type:
            results = [e for e in self._dcf_events if e["type"] == event_type]
        else:
            results = list(self._dcf_events)
        return results[-limit:]

    def get_statistics(self) -> dict:
        type_counts = {}
        for e in self._dcf_events:
            type_counts[e["type"]] = type_counts.get(e["type"], 0) + 1
        return {
            "total_events": len(self._dcf_events),
            "event_types": dict(sorted(type_counts.items(), key=lambda x: -x[1])[:20]),
            "subscribers": len(self._local_handlers),
        }

    def handle_peer_message(self, message: DCMessage):
        if message.message_type == MessageType.ARTIFACT_SHARE:
            for artifact in message.artifacts:
                self.publish_dcf_event(
                    "knowledge.received",
                    {
                        "artifact_id": artifact.artifact_id,
                        "artifact_type": artifact.artifact_type.value,
                        "source_id": artifact.source_id,
                        "domain": artifact.domain,
                        "confidence": artifact.confidence,
                    },
                    source=f"peer:{message.source_id}",
                )

        elif message.message_type == MessageType.HEARTBEAT:
            self.publish_dcf_event(
                "peer.heartbeat",
                {"peer_id": message.source_id, "timestamp": message.timestamp},
            )

        event_map = {
            MessageType.ARTIFACT_SHARE: "artifact.shared",
            MessageType.ARTIFACT_ACK: "artifact.accepted",
            MessageType.ARTIFACT_REJECT: "artifact.rejected",
            MessageType.EVOLUTION_SHARE: "evolution.shared",
            MessageType.CAPABILITY_SHARE: "capability.shared",
            MessageType.STRATEGY_SHARE: "strategy.shared",
        }
        mapped = event_map.get(message.message_type)
        if mapped:
            self.publish_dcf_event(mapped, message.payload, source=f"peer:{message.source_id}")

    def bridge_to_event_bus(self, event_bus: Any):
        def bridge(event: dict):
            try:
                event_bus.publish(
                    event["type"],
                    event["data"],
                    source=event["source"],
                )
            except Exception as exc:
                log_silent_error("distributed_event_bus", "internal", exc=exc)

        self.on_dcf_event("*", bridge)
