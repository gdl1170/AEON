from __future__ import annotations
from typing import Optional
from .self_model import SelfModel


class SelfAnalysis:

    def __init__(self, model: SelfModel):
        self.model = model

    def my_limitations(self) -> str:
        if not self.model.limitations:
            return "Nessuna limitazione identificata."
        lines = ["Limitazioni identificate:"]
        for lim in self.model.limitations:
            lines.append(f"- {lim}")
        return "\n".join(lines)

    def my_errors(self) -> str:
        if not self.model.failure_patterns:
            return "Nessun pattern di errore ricorrente."
        lines = ["Pattern di errore frequenti:"]
        for fp in self.model.failure_patterns[-5:]:
            lines.append(f"- {fp.get('pattern', '')} (count: {fp.get('count', 1)})")
        return "\n".join(lines)

    def reliable_domains(self) -> list[str]:
        if not self.model.knowledge_profile:
            return []
        return [d for d, v in self.model.knowledge_profile.items() if v >= 0.7]

    def cautious_domains(self) -> list[str]:
        if not self.model.confidence_profile:
            return []
        return [d for d, v in self.model.confidence_profile.items() if v < 0.4]

    def update_from_experience(self, domain: str, success: bool, error: float):
        if domain not in self.model.knowledge_profile:
            self.model.knowledge_profile[domain] = 0.5
        if domain not in self.model.confidence_profile:
            self.model.confidence_profile[domain] = 0.5

        alpha = 0.1
        if success:
            self.model.knowledge_profile[domain] += alpha * (1.0 - self.model.knowledge_profile[domain])
        else:
            self.model.knowledge_profile[domain] -= alpha * self.model.knowledge_profile[domain]

        self.model.confidence_profile[domain] = max(0.0, min(1.0,
            self.model.confidence_profile[domain] + alpha * (1.0 - error - self.model.confidence_profile[domain])
        ))

    def record_failure(self, pattern: str, domain: str, context: dict):
        for fp in self.model.failure_patterns:
            if fp["pattern"] == pattern and fp["domain"] == domain:
                fp["count"] = fp.get("count", 1) + 1
                fp["last_context"] = context
                return
        self.model.failure_patterns.append({
            "pattern": pattern,
            "domain": domain,
            "count": 1,
            "last_context": context,
        })

    def summary(self) -> dict:
        return {
            "capabilities": len(self.model.capabilities),
            "limitations": len(self.model.limitations),
            "failure_patterns": len(self.model.failure_patterns),
            "reliable_domains": self.reliable_domains(),
            "cautious_domains": self.cautious_domains(),
            "learning_rate": self.model.learning_rate,
        }
