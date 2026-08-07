from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .cognitive_event import CognitiveEvent, EventSource, MemoryUpdateInfo
from .cognitive_event_types import ErrorEventType, LearningEventType


@dataclass
class MetacognitionResult:
    events: List[CognitiveEvent] = field(default_factory=list)
    coherence_score: float = 1.0
    conflict_count: int = 0
    knowledge_gaps: List[str] = field(default_factory=list)
    reflection: str = ""


class MetacognitionModule:
    def __init__(self):
        self.max_contradictions_per_cycle: int = 10

    def evaluate(self, events: List[CognitiveEvent],
                 previous_coherence: float = 1.0) -> MetacognitionResult:
        result = MetacognitionResult()

        contradictions = [e for e in events if e.type == "CONTRADICTION_DETECTED"]
        result.conflict_count = len(contradictions)

        total_events = len(events)
        if total_events > 0:
            conflict_ratio = result.conflict_count / total_events
            result.coherence_score = max(0.0, 1.0 - conflict_ratio * 2)
            result.coherence_score = (result.coherence_score + previous_coherence) / 2
        else:
            result.coherence_score = previous_coherence

        result.events.append(CognitiveEvent(
            event_id="meta_001",
            type="KNOWLEDGE_UPDATED",
            source=EventSource(origin="metacognition"),
            input=f"Coerenza: {result.coherence_score:.3f}",
            concepts=[],
            confidence=result.coherence_score,
            memory_update=MemoryUpdateInfo(working=True, semantic=True, episodic=True),
        ))

        result.knowledge_gaps = self._detect_gaps(events)

        result.reflection = self._generate_reflection(result)

        return result

    def _detect_gaps(self, events: List[CognitiveEvent]) -> List[str]:
        domains_seen: Dict[str, int] = {}
        for event in events:
            for concept in event.concepts:
                if concept:
                    domains_seen[concept] = domains_seen.get(concept, 0) + 1

        gaps = []
        for concept, count in domains_seen.items():
            if count <= 1:
                gaps.append(f"Concept '{concept}' appare una sola volta, potrebbe necessitare approfondimento")

        return gaps[:5]

    def _generate_reflection(self, result: MetacognitionResult) -> str:
        parts = []
        parts.append(f"Valutazione metacognitiva completata.")
        parts.append(f"Coerenza: {result.coherence_score:.3f}")
        parts.append(f"Conflitti: {result.conflict_count}")

        if result.knowledge_gaps:
            parts.append(f"Gap cognitivi: {len(result.knowledge_gaps)}")

        if result.coherence_score < 0.5:
            parts.append("Attenzione: bassa coerenza rilevata, necessaria revisione.")
        elif result.coherence_score > 0.8:
            parts.append("Buona coerenza. La conoscenza è ben integrata.")

        return " | ".join(parts)
