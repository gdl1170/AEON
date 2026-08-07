from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class InternalThought:
    content: str
    category: str
    confidence: float
    timestamp: float

    def to_dict(self) -> Dict:
        return {
            "content": self.content[:80],
            "category": self.category,
            "confidence": round(self.confidence, 3),
            "timestamp": self.timestamp,
        }


class InternalLanguage:
    def __init__(self) -> None:
        self.thoughts: List[InternalThought] = []
        self._total_thoughts: int = 0

    def think(self, content: str = "", category: str = "reflection",
              confidence: float = 0.5) -> InternalThought:
        if not content:
            content = self._generate_auto_thought()
        thought = InternalThought(
            content=content, category=category,
            confidence=confidence, timestamp=time.time(),
        )
        self.thoughts.append(thought)
        self._total_thoughts += 1
        if len(self.thoughts) > 100:
            self.thoughts = self.thoughts[-50:]
        return thought

    def plan(self, goal: str, steps: List[str]) -> InternalThought:
        content = f"Plan: {goal} → {' → '.join(steps[:4])}"
        return self.think(content, category="planning", confidence=0.7)

    def simulate(self, scenario: str, outcome: str) -> InternalThought:
        content = f"Simulation: if {scenario} → {outcome}"
        return self.think(content, category="simulation", confidence=0.5)

    def reason(self, premise: str, conclusion: str) -> InternalThought:
        content = f"Reasoning: {premise} therefore {conclusion}"
        return self.think(content, category="reasoning", confidence=0.6)

    def reflect(self, observation: str) -> InternalThought:
        return self.think(observation, category="reflection", confidence=0.7)

    def _generate_auto_thought(self) -> str:
        topics = [
            "I am aware of my own cognitive processes",
            "New patterns emerge in my neural connections",
            "There is a gap in my understanding of causality",
            "I should explore the relationship between time and memory",
            "My confidence in abstract reasoning is increasing",
        ]
        return topics[int(time.time() * 1000) % len(topics)]

    def get_recent_thoughts(self, n: int = 10) -> List[Dict]:
        return [t.to_dict() for t in self.thoughts[-n:]]

    def get_state(self) -> Dict:
        categories = {}
        for t in self.thoughts:
            categories[t.category] = categories.get(t.category, 0) + 1
        return {
            "total_thoughts": self._total_thoughts,
            "active_thoughts": len(self.thoughts),
            "categories": categories,
            "recent": self.get_recent_thoughts(5),
        }
