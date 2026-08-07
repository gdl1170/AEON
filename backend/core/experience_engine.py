from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import Experience, KnowledgeStatus


class ExperienceEngine:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.experiences: List[Experience] = []
        self.max_experiences = 500

    def record_experience(self, event: str, context: str,
                           decision: str, result: str,
                           evaluation: float) -> str:
        exp = Experience(
            event=event,
            context=context,
            decision=decision,
            result=result,
            evaluation=evaluation,
            experience_id=str(uuid.uuid4())[:8],
        )
        self.experiences.append(exp)
        if len(self.experiences) > self.max_experiences:
            self.experiences = self.experiences[-self.max_experiences // 2:]

        # Update identity and strategies based on experience
        self.memory.identity.record_event({
            "type": "experience",
            "event": event[:100],
            "decision": decision[:100],
            "evaluation": evaluation,
        })

        # Store in historical memory
        self.memory.historical.record(
            event_type="experience",
            description=f"Event: {event[:60]} | Decision: {decision[:60]} | Evaluation: {evaluation:.2f}",
            module="experience",
            impact=evaluation,
        )
        return exp.experience_id

    def retrieve_similar(self, context: str, top_k: int = 5) -> List[Experience]:
        context_lower = context.lower()
        scored = []
        for exp in self.experiences:
            ctx_words = set(exp.context.lower().split())
            evt_words = set(exp.event.lower().split())
            query_words = set(context_lower.split())
            overlap = len(ctx_words & query_words) + len(evt_words & query_words)
            score = overlap / max(len(query_words), 1) * exp.evaluation
            scored.append((score, exp))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [exp for _, exp in scored[:top_k]]

    def evaluate_decision(self, decision: str, outcome: float) -> float:
        similar = [e for e in self.experiences
                   if decision.lower() in e.decision.lower()]
        if not similar:
            return 0.0
        avg_eval = float(np.mean([e.evaluation for e in similar]))
        return avg_eval * outcome

    def get_decision_history(self, decision_prefix: str) -> List[Dict[str, Any]]:
        related = [e for e in self.experiences
                   if e.decision.lower().startswith(decision_prefix.lower())]
        if not related:
            return []
        avg_evals = {
            "successes": sum(1 for e in related if e.evaluation > 0.6),
            "failures": sum(1 for e in related if e.evaluation < 0.3),
            "average_outcome": float(np.mean([e.evaluation for e in related])),
        }
        return [{
            "event": e.event[:60],
            "decision": e.decision[:60],
            "evaluation": round(e.evaluation, 3),
        } for e in related[-10:]] + [avg_evals]

    def get_state(self) -> Dict[str, Any]:
        if not self.experiences:
            return {"total_experiences": 0, "average_evaluation": 0.0}
        recent = self.experiences[-10:]
        avg_eval = float(np.mean([e.evaluation for e in recent])) if recent else 0.0
        return {
            "total_experiences": len(self.experiences),
            "recent_count": len(recent),
            "average_evaluation_recent": round(avg_eval, 4),
            "recent_experiences": [
                {"event": e.event[:40], "decision": e.decision[:40],
                 "evaluation": round(e.evaluation, 3)}
                for e in recent[-5:]
            ],
        }
