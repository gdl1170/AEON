from __future__ import annotations

import time
from typing import Dict, List

import numpy as np

from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import EvolutionaryMemory
from models.state import QuestionAnalysis


class LearningEvent:
    def __init__(self, event_type: str, description: str, impact: float) -> None:
        self.type = event_type
        self.description = description
        self.impact = impact
        self.timestamp = time.time()


class LearningEngine:
    def __init__(self, cognitive_engine: CognitiveEngine, memory: EvolutionaryMemory) -> None:
        self.cognitive = cognitive_engine
        self.memory = memory
        self.events: List[LearningEvent] = []
        self.learning_rate = 0.1
        self.curiosity_factor = 0.3

    def analyze_question(self, question: QuestionAnalysis) -> Dict:
        analysis = {
            "has_new_concepts": question.novelty > 0.5,
            "creates_links": question.complexity > 0.4,
            "highlights_gaps": question.novelty > 0.7,
            "requires_new_strategies": question.complexity > 0.6 and question.novelty > 0.5,
        }

        consolidated = self.memory.consolidated.search(question.embedding, top_k=3)

        known_similarities = []
        if consolidated:
            known_similarities = [np.dot(question.embedding, k.embedding) / (
                np.linalg.norm(question.embedding) * np.linalg.norm(k.embedding) + 1e-8
            ) for k in consolidated]

        is_known = bool(known_similarities) and max(known_similarities) > 0.6
        analysis["is_known"] = is_known
        analysis["known_similarities"] = known_similarities
        return analysis

    def process_learning(self, question: QuestionAnalysis, answer: str,
                         confidence: float, error: float) -> List[LearningEvent]:
        events = []
        analysis = self.analyze_question(question)

        if error > 0.3:
            event = LearningEvent(
                "structural_change",
                f"High error ({error:.2f}) triggered neural adaptation",
                error,
            )
            events.append(event)
            self.cognitive.learn_from_experience(question.embedding, error, 1.0 - confidence)
            self.cognitive.adapt_connections(error)

        if analysis["has_new_concepts"] and not analysis["is_known"]:
            event = LearningEvent(
                "knowledge_acquisition",
                f"New concepts detected in question: {question.content[:50]}...",
                question.novelty,
            )
            events.append(event)
            self.memory.ephemeral.add_hypothesis(
                f"New pattern from: {question.content[:100]}",
                question.embedding,
            )

        if analysis["creates_links"]:
            related = self.memory.consolidated.search(question.embedding, top_k=5)
            if len(related) >= 2:
                for i, item1 in enumerate(related):
                    for item2 in related[i + 1:]:
                        if item1.id and item2.id:
                            self.memory.consolidated.relate(
                                item1.id, item2.id,
                                strength=question.complexity * 0.5,
                            )
                event = LearningEvent(
                    "link_creation",
                    f"Created relations between {len(related)} knowledge items",
                    question.complexity,
                )
                events.append(event)

        if confidence < 0.3:
            self.learning_rate = min(0.5, self.learning_rate * 1.2)
            event = LearningEvent(
                "rate_adjustment",
                f"Increased learning rate to {self.learning_rate:.3f} due to low confidence",
                0.3,
            )
            events.append(event)
        else:
            self.learning_rate = max(0.05, self.learning_rate * 0.98)

        self.events.extend(events)
        if len(self.events) > 100:
            self.events = self.events[-50:]

        return events

    def get_learning_state(self) -> Dict:
        recent = self.events[-20:] if self.events else []
        return {
            "learning_rate": self.learning_rate,
            "curiosity_factor": self.curiosity_factor,
            "recent_events": [
                {"type": e.type, "description": e.description, "impact": e.impact}
                for e in recent
            ],
            "total_learning_events": len(self.events),
        }
