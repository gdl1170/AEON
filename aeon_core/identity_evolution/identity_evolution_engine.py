from __future__ import annotations
from typing import Optional
from .identity_history import IdentityHistory


class IdentityEvolutionEngine:

    def __init__(self):
        self.history: list[IdentityHistory] = []
        self.max_history: int = 2000

    def record_change(self, event_type: str, description: str,
                      previous_state: dict, new_state: dict,
                      impact: float = 0.0, cycle: int = 0) -> IdentityHistory:
        entry = IdentityHistory(
            event_type=event_type,
            description=description,
            previous_state=previous_state,
            new_state=new_state,
            impact=impact,
            cycle=cycle,
        )
        self.history.append(entry)
        if len(self.history) > self.max_history:
            self.history.pop(0)
        return entry

    def by_type(self, event_type: str) -> list[IdentityHistory]:
        return [h for h in self.history if h.event_type == event_type]

    def recent(self, n: int = 10) -> list[IdentityHistory]:
        return self.history[-n:]

    def high_impact(self, threshold: float = 0.3) -> list[IdentityHistory]:
        return [h for h in self.history if abs(h.impact) >= threshold]

    def what_was_i_before(self) -> str:
        if len(self.history) < 2:
            return "Non ci sono abbastanza eventi per descrivere il mio stato precedente."
        first = self.history[0]
        return f"Ciclo {first.cycle}: {first.description} (impact={first.impact:.2f})"

    def what_have_i_become(self) -> str:
        recent_changes = self.recent(5)
        if not recent_changes:
            return "Non ho registrato cambiamenti recenti."
        lines = ["Cambiamenti recenti nella mia identità:"]
        for h in reversed(recent_changes):
            lines.append(f"- {h.description} [{h.event_type}] (impact={h.impact:.2f})")
        return "\n".join(lines)

    def what_experiences_transformed_me(self) -> str:
        transformative = [h for h in self.history if abs(h.impact) > 0.5]
        if not transformative:
            return "Nessuna esperienza trasformativa registrata."
        lines = ["Esperienze che mi hanno trasformato:"]
        for h in transformative[-5:]:
            lines.append(f"- {h.description} (impact={h.impact:.2f}, cycle={h.cycle})")
        return "\n".join(lines)

    def stats(self) -> dict:
        return {
            "total_events": len(self.history),
            "by_type": {
                "belief_change": len(self.by_type("belief_change")),
                "goal_change": len(self.by_type("goal_change")),
                "capability_change": len(self.by_type("capability_change")),
                "value_change": len(self.by_type("value_change")),
                "learning": len(self.by_type("learning")),
            },
            "high_impact": len(self.high_impact()),
        }
