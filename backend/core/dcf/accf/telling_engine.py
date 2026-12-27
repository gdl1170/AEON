from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

from core.dcf.accf.cognitive_event_bus import ACCFEventBus
from core.dcf.accf.config import ACCFConfig
from core.dcf.accf.models import (
    Discovery,
    EventPriority,
    LearningEvent,
    NarrativeEvent,
    TellingEvent,
    TellingEventType,
    TellingState,
)
from core.dcf.accf.narrative_generator import NarrativeGenerator

log = logging.getLogger("accf.telling")


class TellingEngine:
    def __init__(
        self,
        config: Optional[ACCFConfig] = None,
        event_bus: Optional[ACCFEventBus] = None,
        narrative_generator: Optional[NarrativeGenerator] = None,
    ) -> None:
        self._config = config or ACCFConfig()
        self._event_bus = event_bus or ACCFEventBus()
        self._narrative = narrative_generator or NarrativeGenerator()
        self._learnings: list[LearningEvent] = []
        self._discoveries: list[Discovery] = []
        self._narratives: list[NarrativeEvent] = []
        self._state = TellingState()
        self._running = False
        self._task: Optional[asyncio.Task] = None

    @property
    def state(self) -> TellingState:
        return self._state

    @property
    def learnings(self) -> list[LearningEvent]:
        return list(self._learnings)

    @property
    def discoveries(self) -> list[Discovery]:
        return list(self._discoveries)

    @property
    def narratives(self) -> list[NarrativeEvent]:
        return list(self._narratives)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._telling_loop())
        log.info("Telling Engine started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        log.info("Telling Engine stopped")

    async def _telling_loop(self) -> None:
        while self._running:
            try:
                self._update_state()
                await asyncio.sleep(self._config.telling_tick_interval)
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Telling Engine tick error")

    def _update_state(self) -> None:
        self._state.total_learnings = len(self._learnings)
        self._state.total_discoveries = len(self._discoveries)
        self._state.last_narrative = self._narratives[-1].narrative_text if self._narratives else ""

    async def publish_telling_event(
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
        final_narrative = narrative_text or (
            self._narrative.generate_telling_narrative(
                TellingEvent(
                    event_type=event_type,
                    title=title,
                    description=description,
                    confidence=confidence,
                )
            )
            if self._config.narrative_enabled else ""
        )

        event = await self._event_bus.inject_telling_event(
            event_type=event_type,
            title=title,
            description=description,
            narrative_text=final_narrative,
            confidence=confidence,
            priority=priority,
            source=source or "telling_engine",
            metrics=metrics,
        )
        event.narrative_text = final_narrative
        log.debug("[TELL] %s", final_narrative or title)

        if event_type == TellingEventType.LEARNING:
            self._learnings.append(LearningEvent(
                concept=title,
                description=description,
                accuracy_after=confidence,
                module=source or "",
            ))
        elif event_type == TellingEventType.DISCOVERY:
            self._discoveries.append(Discovery(
                content=description or title,
                confidence=confidence,
                source_module=source or "",
            ))
        return event

    def add_learning(self, concept: str, description: str = "",
                     accuracy_before: float = 0.0,
                     accuracy_after: float = 0.0,
                     module: str = "") -> LearningEvent:
        event = LearningEvent(
            concept=concept,
            description=description,
            accuracy_before=accuracy_before,
            accuracy_after=accuracy_after,
            module=module,
        )
        self._learnings.append(event)
        return event

    def add_discovery(self, content: str, confidence: float = 0.0,
                      source_module: str = "") -> Discovery:
        discovery = Discovery(
            content=content,
            confidence=confidence,
            source_module=source_module,
        )
        self._discoveries.append(discovery)
        return discovery

    def generate_narrative(self, period_events: list[dict],
                           metrics: dict[str, Any]) -> NarrativeEvent:
        text = self._narrative.generate_story(period_events, metrics)
        event = NarrativeEvent(
            narrative_text=text,
            period_start=time.time() - 3600,
            period_end=time.time(),
            events_summarized=len(period_events),
            metrics=metrics,
        )
        self._narratives.append(event)
        self._state.last_narrative = text
        return event

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        results = []
        q = query.lower()
        for l in self._learnings[-200:]:
            if q in l.concept.lower() or q in l.description.lower():
                results.append({
                    "type": "learning",
                    "id": l.id,
                    "content": l.description or l.concept,
                    "timestamp": l.timestamp,
                })
        for d in self._discoveries[-200:]:
            if q in d.content.lower():
                results.append({
                    "type": "discovery",
                    "id": d.id,
                    "content": d.content,
                    "timestamp": d.timestamp,
                })
        return results[:limit]

    def get_state(self) -> dict[str, Any]:
        return {
            "state": {
                "total_learnings": self._state.total_learnings,
                "total_discoveries": self._state.total_discoveries,
                "knowledge_base_size": self._state.knowledge_base_size,
                "relations_count": self._state.relations_count,
                "evolution_score": self._state.evolution_score,
                "last_narrative": self._state.last_narrative,
            },
            "learnings": [
                {"id": l.id, "concept": l.concept, "description": l.description,
                 "accuracy_before": l.accuracy_before, "accuracy_after": l.accuracy_after,
                 "module": l.module, "timestamp": l.timestamp}
                for l in self._learnings[-50:]
            ],
            "discoveries": [
                {"id": d.id, "content": d.content, "event_type": d.event_type,
                 "confidence": d.confidence, "source_module": d.source_module,
                 "timestamp": d.timestamp}
                for d in self._discoveries[-50:]
            ],
            "narratives": [
                {"id": n.id, "narrative_text": n.narrative_text,
                 "period_start": n.period_start, "period_end": n.period_end,
                 "events_summarized": n.events_summarized,
                 "metrics": n.metrics, "timestamp": n.timestamp}
                for n in self._narratives[-20:]
            ],
        }

    def to_dict(self) -> dict:
        return {
            "learnings": [l.__dict__ for l in self._learnings],
            "discoveries": [d.__dict__ for d in self._discoveries],
            "narratives": [n.__dict__ for n in self._narratives],
            "state": self._state.__dict__,
        }

    @classmethod
    def from_dict(cls, data: dict, config: Optional[ACCFConfig] = None,
                  event_bus: Optional[ACCFEventBus] = None,
                  narrative: Optional[NarrativeGenerator] = None) -> TellingEngine:
        engine = cls(config=config, event_bus=event_bus, narrative_generator=narrative)
        for l_data in data.get("learnings", []):
            engine._learnings.append(LearningEvent(**l_data))
        for d_data in data.get("discoveries", []):
            engine._discoveries.append(Discovery(**d_data))
        for n_data in data.get("narratives", []):
            engine._narratives.append(NarrativeEvent(**n_data))
        if "state" in data:
            engine._state = TellingState(**data["state"])
        return engine
