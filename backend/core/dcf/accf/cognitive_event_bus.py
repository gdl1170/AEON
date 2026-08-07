from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from typing import Any, Callable, Optional

from core.dcf.accf.config import ACCFConfig
from core.dcf.accf.models import (
    BaseEvent, EventPriority, EventStatus,
    ThinkingEvent, TellingEvent, ThinkingEventType, TellingEventType,
)

log = logging.getLogger("accf.event_bus")


class ACCFEventBus:
    def __init__(self, config: Optional[ACCFConfig] = None) -> None:
        self._config = config or ACCFConfig()
        self._thinking_subscribers: dict[str, list[Callable]] = defaultdict(list)
        self._telling_subscribers: dict[str, list[Callable]] = defaultdict(list)
        self._wildcard_subscribers: list[Callable] = []
        self._thinking_history: list[ThinkingEvent] = []
        self._telling_history: list[TellingEvent] = []
        self._external_bridges: list[Callable] = []
        self._lock = asyncio.Lock()

    def subscribe_thinking(self, event_type: Optional[str], callback: Callable) -> None:
        key = event_type or "*"
        self._thinking_subscribers[key].append(callback)

    def subscribe_telling(self, event_type: Optional[str], callback: Callable) -> None:
        key = event_type or "*"
        self._telling_subscribers[key].append(callback)

    def subscribe_all(self, callback: Callable) -> None:
        self._wildcard_subscribers.append(callback)

    def add_bridge(self, bridge: Callable) -> None:
        self._external_bridges.append(bridge)

    async def publish_thinking(self, event: ThinkingEvent) -> None:
        async with self._lock:
            self._thinking_history.append(event)
            if len(self._thinking_history) > self._config.max_thinking_history:
                self._thinking_history = self._thinking_history[
                    -(self._config.max_thinking_history // 2):
                ]

        await self._dispatch_thinking(event)

    async def publish_telling(self, event: TellingEvent) -> None:
        async with self._lock:
            self._telling_history.append(event)
            if len(self._telling_history) > self._config.max_telling_history:
                self._telling_history = self._telling_history[
                    -(self._config.max_telling_history // 2):
                ]

        await self._dispatch_telling(event)

    async def _dispatch_thinking(self, event: ThinkingEvent) -> None:
        tasks = []
        for cb in self._thinking_subscribers.get(event.event_type.value, []):
            tasks.append(self._safe_call(cb, event))
        for cb in self._thinking_subscribers.get("*", []):
            tasks.append(self._safe_call(cb, event))
        for cb in self._wildcard_subscribers:
            tasks.append(self._safe_call(cb, event))
        for bridge in self._external_bridges:
            tasks.append(self._safe_call(bridge, event))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _dispatch_telling(self, event: TellingEvent) -> None:
        tasks = []
        for cb in self._telling_subscribers.get(event.event_type.value, []):
            tasks.append(self._safe_call(cb, event))
        for cb in self._telling_subscribers.get("*", []):
            tasks.append(self._safe_call(cb, event))
        for cb in self._wildcard_subscribers:
            tasks.append(self._safe_call(cb, event))
        for bridge in self._external_bridges:
            tasks.append(self._safe_call(bridge, event))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _safe_call(self, cb: Callable, event: Any) -> None:
        try:
            if asyncio.iscoroutinefunction(cb):
                await cb(event)
            else:
                cb(event)
        except Exception:
            log.exception("Error in ACCF event bus callback")

    def get_thinking_history(
        self,
        event_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ThinkingEvent]:
        events = self._thinking_history
        if event_type:
            events = [e for e in events if e.event_type.value == event_type]
        return events[offset:offset + limit]

    def get_telling_history(
        self,
        event_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TellingEvent]:
        events = self._telling_history
        if event_type:
            events = [e for e in events if e.event_type.value == event_type]
        return events[offset:offset + limit]

    def query_thinking(
        self,
        types: Optional[list[str]] = None,
        min_confidence: float = 0.0,
        priority: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> list[ThinkingEvent]:
        results = self._thinking_history
        if types:
            results = [e for e in results if e.event_type.value in types]
        if min_confidence > 0:
            results = [e for e in results if e.confidence >= min_confidence]
        if priority:
            results = [e for e in results if e.priority.value == priority]
        if status:
            results = [e for e in results if e.status.value == status]
        return results[-limit:]

    def get_statistics(self) -> dict[str, Any]:
        return {
            "thinking_count": len(self._thinking_history),
            "telling_count": len(self._telling_history),
            "thinking_subscribers": sum(len(v) for v in self._thinking_subscribers.values()),
            "telling_subscribers": sum(len(v) for v in self._telling_subscribers.values()),
            "bridges": len(self._external_bridges),
        }

    async def inject_thinking_event(
        self,
        event_type: ThinkingEventType,
        title: str = "",
        description: str = "",
        confidence: float = 0.0,
        priority: EventPriority = EventPriority.MEDIUM,
        source: str = "",
        workspace_id: str = "",
        metadata: Optional[dict] = None,
    ) -> ThinkingEvent:
        event = ThinkingEvent(
            event_type=event_type,
            title=title,
            description=description,
            confidence=confidence,
            priority=priority,
            source=source,
            workspace_id=workspace_id,
            metadata=metadata or {},
        )
        await self.publish_thinking(event)
        return event

    async def inject_telling_event(
        self,
        event_type: TellingEventType,
        title: str = "",
        description: str = "",
        narrative_text: str = "",
        confidence: float = 0.0,
        priority: EventPriority = EventPriority.MEDIUM,
        source: str = "",
        metrics: Optional[dict] = None,
    ) -> TellingEvent:
        event = TellingEvent(
            event_type=event_type,
            title=title,
            description=description,
            narrative_text=narrative_text,
            confidence=confidence,
            priority=priority,
            source=source,
            metrics=metrics or {},
        )
        await self.publish_telling(event)
        return event

    def to_dict(self) -> dict:
        return {"thinking_count": len(self._thinking_history), "telling_count": len(self._telling_history)}

    @classmethod
    def from_dict(cls, data: dict, config: Optional[ACCFConfig] = None) -> ACCFEventBus:
        return cls(config=config)
