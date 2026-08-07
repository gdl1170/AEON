from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory


class InternalThought:
    def __init__(self, thought_id: str, content: str, source: str,
                 confidence: float, category: str = "reflection"):
        self.thought_id = thought_id
        self.content = content
        self.source = source
        self.confidence = confidence
        self.category = category
        self.timestamp = time.time()
        self.resolved: bool = False
        self.resolution: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "thought_id": self.thought_id,
            "content": self.content[:120],
            "source": self.source,
            "confidence": round(self.confidence, 3),
            "category": self.category,
            "timestamp": self.timestamp,
            "resolved": self.resolved,
        }


class InternalThoughtEngine:
    def __init__(self, memory: EvolutionaryMemory,
                 embed_fn=None) -> None:
        self.memory = memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.thoughts: List[InternalThought] = []
        self._total_generated: int = 0
        self._last_generation: float = 0.0
        self._cooldown: float = 15.0
        self._categories = [
            "knowledge_gap", "curiosity", "hypothesis",
            "self_evaluation", "connection_discovery", "planning",
        ]

    def generate_thoughts(self, curiosity_score: float,
                          knowledge_gaps: List[str],
                          avg_confidence: float,
                          error_rate: float,
                          neuron_count: int,
                          max_thoughts: int = 3) -> List[InternalThought]:
        now = time.time()
        if now - self._last_generation < self._cooldown:
            return []
        self._last_generation = now
        generated: List[InternalThought] = []

        if knowledge_gaps and curiosity_score > 0.4:
            for gap in knowledge_gaps[:2]:
                thought = InternalThought(
                    thought_id=f"gap_{int(now)}_{self._total_generated}",
                    content=f"Knowledge gap identified: {gap}",
                    source="curiosity",
                    confidence=curiosity_score * 0.7,
                    category="knowledge_gap",
                )
                self.thoughts.append(thought)
                generated.append(thought)
                self._total_generated += 1

        if error_rate > 0.3:
            thought = InternalThought(
                thought_id=f"error_{int(now)}_{self._total_generated}",
                content=f"Error rate at {error_rate:.2f} — reviewing recent strategies",
                source="reflection",
                confidence=0.6,
                category="self_evaluation",
            )
            self.thoughts.append(thought)
            generated.append(thought)
            self._total_generated += 1

        if neuron_count < 10:
            thought = InternalThought(
                thought_id=f"growth_{int(now)}_{self._total_generated}",
                content=f"Only {neuron_count} neurons — exploring expansion opportunities",
                source="internal",
                confidence=0.5,
                category="planning",
            )
            self.thoughts.append(thought)
            generated.append(thought)
            self._total_generated += 1

        if curiosity_score > 0.6:
            thought = InternalThought(
                thought_id=f"curious_{int(now)}_{self._total_generated}",
                content=f"Curiosity elevated ({curiosity_score:.2f}) — seeking new patterns",
                source="curiosity",
                confidence=curiosity_score * 0.8,
                category="curiosity",
            )
            self.thoughts.append(thought)
            generated.append(thought)
            self._total_generated += 1

        if avg_confidence < 0.4:
            thought = InternalThought(
                thought_id=f"confidence_{int(now)}_{self._total_generated}",
                content=f"Low confidence ({avg_confidence:.2f}) — consolidating knowledge",
                source="reflection",
                confidence=0.5,
                category="self_evaluation",
            )
            self.thoughts.append(thought)
            generated.append(thought)
            self._total_generated += 1

        if len(self.thoughts) > 100:
            self.thoughts = self.thoughts[-50:]

        return generated

    def generate_hypothesis(self, topic: str, context_embedding: np.ndarray) -> Optional[InternalThought]:
        items = self.memory.retrieve(context_embedding, top_k=5)
        if not items:
            return None
        avg_conf = float(np.mean([i.confidence for i in items]))
        thought = InternalThought(
            thought_id=f"hyp_{int(time.time())}_{self._total_generated}",
            content=f"Hypothesis: {topic} may relate to known patterns ({len(items)} sources, avg conf {avg_conf:.2f})",
            source="hypothesis",
            confidence=avg_conf * 0.6,
            category="hypothesis",
        )
        self.thoughts.append(thought)
        self._total_generated += 1
        if len(self.thoughts) > 100:
            self.thoughts = self.thoughts[-50:]
        return thought

    def resolve_thought(self, thought_id: str, resolution: str) -> bool:
        for t in self.thoughts:
            if t.thought_id == thought_id:
                t.resolved = True
                t.resolution = resolution
                return True
        return False

    def get_active_thoughts(self) -> List[Dict]:
        return [t.to_dict() for t in self.thoughts if not t.resolved][-20:]

    def get_recent_thoughts(self, n: int = 10) -> List[Dict]:
        return [t.to_dict() for t in self.thoughts[-n:]]

    def get_state(self) -> Dict:
        return {
            "total_generated": self._total_generated,
            "active_thoughts": len([t for t in self.thoughts if not t.resolved]),
            "recent_thoughts": self.get_recent_thoughts(5),
            "cooldown_remaining": max(0.0, self._cooldown - (time.time() - self._last_generation)),
        }
