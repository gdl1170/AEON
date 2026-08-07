from __future__ import annotations
from typing import Optional
from .autobiographical_event import AutobiographicalEvent


class AutobiographicalMemory:

    def __init__(self, max_events: int = 2000):
        self.events: list[AutobiographicalEvent] = []
        self.max_events = max_events

    def record(self, event_type: str, description: str, context: dict = None,
               impact: float = 0.0, cycle: int = 0) -> AutobiographicalEvent:
        event = AutobiographicalEvent(
            event_type=event_type,
            description=description,
            context=context or {},
            impact=impact,
            cycle=cycle,
        )
        self.events.append(event)
        if len(self.events) > self.max_events:
            self.events.pop(0)
        return event

    def by_type(self, event_type: str) -> list[AutobiographicalEvent]:
        return [e for e in self.events if e.event_type == event_type]

    def recent(self, n: int = 10) -> list[AutobiographicalEvent]:
        return self.events[-n:]

    def high_impact(self, threshold: float = 0.5) -> list[AutobiographicalEvent]:
        return [e for e in self.events if abs(e.impact) >= threshold]

    def how_have_i_changed(self) -> str:
        identity_changes = self.by_type("identity_change")
        if not identity_changes:
            return "Non ho registrato cambiamenti significativi nella mia identità."
        lines = ["Cambiamenti nella mia identità:"]
        for e in identity_changes[-5:]:
            lines.append(f"- {e.description} (impact={e.impact:.2f}, cycle={e.cycle})")
        return "\n".join(lines)

    def what_experiences_changed_me(self) -> str:
        learning = self.by_type("learning")
        if not learning:
            return "Nessuna esperienza di apprendimento significativa."
        lines = ["Esperienze che mi hanno modificato:"]
        for e in learning[-5:]:
            lines.append(f"- {e.description} (impact={e.impact:.2f}, cycle={e.cycle})")
        return "\n".join(lines)

    def what_errors_changed_my_behavior(self) -> str:
        errors = self.by_type("major_error")
        if not errors:
            return "Nessun errore significativo registrato."
        lines = ["Errori che hanno cambiato il mio comportamento:"]
        for e in errors[-5:]:
            lines.append(f"- {e.description} (impact={e.impact:.2f}, cycle={e.cycle})")
        return "\n".join(lines)

    def stats(self) -> dict:
        return {
            "total_events": len(self.events),
            "by_type": {
                "important": len(self.by_type("important")),
                "learning": len(self.by_type("learning")),
                "identity_change": len(self.by_type("identity_change")),
                "major_error": len(self.by_type("major_error")),
                "successful_strategy": len(self.by_type("successful_strategy")),
            },
            "high_impact": len(self.high_impact()),
        }
