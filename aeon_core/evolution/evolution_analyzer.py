from __future__ import annotations
from .evolution_memory import EvolutionMemory


class EvolutionAnalyzer:

    def __init__(self, memory: EvolutionMemory):
        self.memory = memory

    def growth_rate(self, window: int = 100) -> float:
        growth = self.memory.detect_growth(window)
        return growth.get("metrics", {}).get("avg_confidence_gain", 0.0)

    def regression_rate(self, window: int = 100) -> float:
        regression = self.memory.detect_regression(window)
        return regression.get("metrics", {}).get("avg_confidence_drop", 0.0)

    def stability_index(self, window: int = 50) -> float:
        recent = self.memory.events[-window:] if len(self.memory.events) >= window else self.memory.events
        if len(recent) < 2:
            return 1.0
        changes = sum(1 for e in recent if abs(e.impact) > 0.1)
        return 1.0 - min(1.0, changes / max(len(recent), 1))

    def learning_efficiency(self, window: int = 100) -> float:
        recent = self.memory.events[-window:] if len(self.memory.events) >= window else self.memory.events
        if not recent:
            return 0.0
        learning = sum(1 for e in recent if e.learning)
        return learning / max(len(recent), 1)

    def evolution_trajectory(self) -> dict:
        return {
            "growth_rate": self.growth_rate(),
            "regression_rate": self.regression_rate(),
            "stability": self.stability_index(),
            "learning_efficiency": self.learning_efficiency(),
            "total_events": len(self.memory.events),
        }

    def what_have_i_learned(self, n: int = 5) -> str:
        learnings = [e for e in self.memory.events if e.learning][-n:]
        if not learnings:
            return "Nessun apprendimento significativo registrato."
        lines = ["Apprendimenti recenti:\n"]
        for e in reversed(learnings):
            lines.append(f"- [{e.trigger}] {e.learning} (impact={e.impact:.2f}, cycle={e.cycle})")
        return "\n".join(lines)

    def what_errors_changed_my_model(self, n: int = 5) -> str:
        error_events = [
            e for e in self.memory.events
            if "error" in e.trigger.lower() or "prediction" in e.trigger.lower()
        ][-n:]
        if not error_events:
            return "Nessun errore significativo registrato."
        lines = ["Errori che hanno modificato il modello del mondo:\n"]
        for e in reversed(error_events):
            lines.append(f"- {e.cause} (impact={e.impact:.2f}, conf_change={e.confidence_change:+.2f})")
        return "\n".join(lines)
