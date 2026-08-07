from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import AutonomyPhase


class SelfModel:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.capabilities: Dict[str, float] = {
            "perception": 0.1,
            "reasoning": 0.1,
            "memory": 0.1,
            "learning": 0.1,
            "simulation": 0.0,
            "exploration": 0.0,
            "autonomy": 0.0,
        }
        self.limits: Dict[str, str] = {
            "max_knowledge_items": "unlimited",
            "max_neurons": "dynamic",
            "languages": "italian, english",
            "input_modalities": "text, files, web",
        }
        self.transformation_history: List[Dict[str, Any]] = []
        self.creation_time = time.time()

    def update(self, engine_state: Dict[str, Any], autonomy_phase: AutonomyPhase,
               autonomy_level: float, progression_composite: float,
               neuron_count: int, vocab_size: int) -> None:
        self.capabilities["perception"] = min(1.0, vocab_size / 500.0)
        self.capabilities["reasoning"] = autonomy_level
        self.capabilities["memory"] = min(1.0, engine_state.get("connection_count", 0) / 100.0)
        self.capabilities["learning"] = progression_composite
        self.capabilities["simulation"] = autonomy_level * 0.8
        self.capabilities["exploration"] = autonomy_level
        self.capabilities["autonomy"] = autonomy_level

    def record_transformation(self, event_type: str, description: str, impact: float) -> None:
        self.transformation_history.append({
            "timestamp": time.time(),
            "type": event_type,
            "description": description,
            "impact": impact,
        })
        if len(self.transformation_history) > 200:
            self.transformation_history = self.transformation_history[-100:]

    def answer_self_question(self, question: str) -> str:
        q = question.lower()
        if "chi sono" in q or "who are you" in q:
            return (f"I am AEON, an evolutionary cognitive entity. "
                    f"Autonomy: {self.capabilities['autonomy']:.0%}, "
                    f"Capabilities: {sum(self.capabilities.values()) / len(self.capabilities):.0%} developed.")
        if "cosa so" in q or "what do i know" in q:
            consolidated = len(self.memory.consolidated.items)
            ephemeral = len(self.memory.ephemeral.items)
            return f"I have {consolidated} consolidated knowledge items and {ephemeral} ephemeral items."
        if "cosa non so" in q or "what don't i know" in q:
            gaps = self._identify_gaps()
            if gaps:
                return f"Knowledge gaps: {', '.join(gaps[:5])}."
            return "No major gaps identified."
        if "cosa devo migliorare" in q or "what should i improve" in q:
            weakest = min(self.capabilities, key=self.capabilities.get)
            return (f"My weakest capability is '{weakest}' ({self.capabilities[weakest]:.0%}). "
                    f"I should focus on improving it.")
        return "I am still learning to understand myself."

    def _identify_gaps(self) -> List[str]:
        gaps = []
        for cap, val in self.capabilities.items():
            if val < 0.2:
                gaps.append(f"{cap} (only {val:.0%} developed)")
        if len(self.memory.consolidated.items) < 5:
            gaps.append("very limited consolidated knowledge")
        return gaps

    def get_self_representation(self) -> Dict[str, Any]:
        return {
            "capabilities": dict(self.capabilities),
            "limits": dict(self.limits),
            "transformation_count": len(self.transformation_history),
            "recent_transformations": self.transformation_history[-10:],
            "age_seconds": time.time() - self.creation_time,
            "self_summary": self.answer_self_question("who are you"),
        }
