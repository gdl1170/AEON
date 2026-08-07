from __future__ import annotations
from typing import Optional
from .evolution_event import EvolutionEvent


class EvolutionMemory:

    def __init__(self, max_events: int = 5000):
        self.events: list[EvolutionEvent] = []
        self.max_events = max_events

    def record_transition(
        self,
        previous_state: dict,
        new_state: dict,
        trigger: str = "",
        cause: str = "",
        impact: float = 0.0,
        learning: str = "",
        confidence_change: float = 0.0,
        cycle: int = 0,
    ) -> EvolutionEvent:
        event = EvolutionEvent(
            previous_state=previous_state,
            new_state=new_state,
            trigger=trigger,
            cause=cause,
            impact=impact,
            learning=learning,
            confidence_change=confidence_change,
            cycle=cycle,
        )
        self.events.append(event)
        if len(self.events) > self.max_events:
            self.events.pop(0)
        return event

    def compare_states(self, event: EvolutionEvent) -> dict:
        return event.delta()

    def detect_growth(self, window: int = 50) -> dict:
        recent = self.events[-window:] if len(self.events) >= window else self.events
        if not recent:
            return {"growth": False, "metrics": {}}

        confidence_trend = []
        impact_trend = []
        learning_count = 0

        for e in recent:
            if e.confidence_change > 0:
                confidence_trend.append(e.confidence_change)
            impact_trend.append(e.impact)
            if e.learning:
                learning_count += 1

        return {
            "growth": (sum(confidence_trend) / max(len(confidence_trend), 1)) > 0.02 if confidence_trend else False,
            "metrics": {
                "avg_confidence_gain": sum(confidence_trend) / max(len(confidence_trend), 1) if confidence_trend else 0.0,
                "avg_impact": sum(impact_trend) / max(len(impact_trend), 1),
                "learning_events": learning_count,
                "total_in_window": len(recent),
            },
        }

    def detect_regression(self, window: int = 50) -> dict:
        recent = self.events[-window:] if len(self.events) >= window else self.events
        if not recent:
            return {"regression": False, "metrics": {}}

        confidence_trend = []
        high_negative_impact = 0

        for e in recent:
            if e.confidence_change < 0:
                confidence_trend.append(e.confidence_change)
            if e.impact < -0.3:
                high_negative_impact += 1

        avg_drop = sum(confidence_trend) / max(len(confidence_trend), 1) if confidence_trend else 0.0
        return {
            "regression": avg_drop < -0.05 or high_negative_impact > len(recent) * 0.3,
            "metrics": {
                "avg_confidence_drop": abs(avg_drop),
                "high_negative_impacts": high_negative_impact,
                "total_in_window": len(recent),
            },
        }

    def extract_learning_pattern(self, window: int = 100) -> dict:
        recent = self.events[-window:] if len(self.events) >= window else self.events
        if not recent:
            return {"patterns": [], "summary": ""}

        triggers = {}
        causes = {}
        learnings = []

        for e in recent:
            triggers[e.trigger] = triggers.get(e.trigger, 0) + 1
            causes[e.cause] = causes.get(e.cause, 0) + 1
            if e.learning:
                learnings.append(e.learning)

        top_trigger = max(triggers, key=triggers.get) if triggers else ""
        top_cause = max(causes, key=causes.get) if causes else ""

        return {
            "patterns": [
                {"type": "most_common_trigger", "value": top_trigger, "count": triggers.get(top_trigger, 0)},
                {"type": "most_common_cause", "value": top_cause, "count": causes.get(top_cause, 0)},
                {"type": "learning_count", "value": len(learnings)},
            ],
            "summary": f"Most common trigger: {top_trigger}. Most common cause: {top_cause}. {len(learnings)} learning events.",
        }

    def recent_events(self, n: int = 10) -> list[EvolutionEvent]:
        return self.events[-n:]

    def events_by_trigger(self, trigger: str) -> list[EvolutionEvent]:
        return [e for e in self.events if e.trigger == trigger]

    def stats(self) -> dict:
        if not self.events:
            return {"total_events": 0}
        confs = [e.confidence_change for e in self.events]
        impacts = [e.impact for e in self.events]
        return {
            "total_events": len(self.events),
            "avg_confidence_change": sum(confs) / len(confs),
            "avg_impact": sum(impacts) / len(impacts),
            "learning_events": sum(1 for e in self.events if e.learning),
            "growth": self.detect_growth(),
            "regression": self.detect_regression(),
        }

    def to_dict(self) -> list[dict]:
        return [e.to_dict() for e in self.events[-100:]]

    @classmethod
    def from_dict(cls, data: list[dict]) -> EvolutionMemory:
        mem = cls()
        for edata in data:
            mem.events.append(EvolutionEvent(
                event_id=edata.get("event_id", uuid.uuid4().hex[:12]),
                timestamp=edata.get("timestamp", time.time()),
                previous_state=edata.get("previous_state", {}),
                new_state=edata.get("new_state", {}),
                trigger=edata.get("trigger", ""),
                cause=edata.get("cause", ""),
                impact=edata.get("impact", 0.0),
                learning=edata.get("learning", ""),
                confidence_change=edata.get("confidence_change", 0.0),
                cycle=edata.get("cycle", 0),
            ))
        return mem
