from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory


class ExplorationModule:
    def __init__(self, memory: EvolutionaryMemory, embed_fn=None) -> None:
        self.memory = memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.exploration_level = 0.3
        self.curiosity_factor = 0.3
        self.base_exploration = 0.3
        self.exploration_history: List[Dict[str, Any]] = []
        self.discovered_topics: List[str] = []
        self.total_explorations = 0

    def compute_exploration(self, novelty: float, error: float, doubt: float,
                             avg_confidence: float, autonomy_level: float) -> float:
        novelty_boost = novelty * 0.3
        error_boost = max(0, error - 0.3) * 0.2
        doubt_boost = max(0, doubt - 0.4) * 0.2
        confidence_penalty = (1.0 - avg_confidence) * 0.1
        autonomy_boost = autonomy_level * 0.2

        self.exploration_level = float(np.clip(
            self.base_exploration + novelty_boost + error_boost +
            doubt_boost + confidence_penalty + autonomy_boost,
            0.05, 0.95,
        ))
        return self.exploration_level

    def should_explore(self, question_embedding: np.ndarray) -> bool:
        items = self.memory.retrieve(question_embedding, top_k=3)
        if not items:
            return True
        max_sim = max(
            float(np.dot(question_embedding, item.embedding) / (
                np.linalg.norm(question_embedding) * np.linalg.norm(item.embedding) + 1e-8
            )) for item in items
        )
        return (1.0 - max_sim) > (1.0 - self.exploration_level)

    def get_exploration_questions(self, base_question: str,
                                   embedding: np.ndarray, max_questions: int = 3) -> List[str]:
        questions = []
        items = self.memory.retrieve(embedding, top_k=10)

        related_topics = set()
        for item in items:
            words = [w for w in item.content.split() if len(w) > 5 and w.isalpha()]
            for w in words[:3]:
                related_topics.add(w)

        templates = [
            "Tell me more about {}",
            "How does {} relate to this?",
            "What are the implications of {}?",
            "Can you elaborate on {}?",
            "What is the connection between {} and this topic?",
        ]

        for topic in list(related_topics)[:max_questions]:
            import random
            template = random.choice(templates)
            questions.append(template.format(topic))

        if not questions:
            questions.append(f"What are the key aspects of {base_question[:50]}?")
            questions.append(f"What else should I know about {base_question[:30]}?")

        self.total_explorations += len(questions)
        return questions[:max_questions]

    def discover_topic(self, topic: str, embedding: np.ndarray) -> None:
        if topic and topic not in self.discovered_topics:
            self.discovered_topics.append(topic)
            self.exploration_history.append({
                "timestamp": time.time(),
                "topic": topic[:100],
                "exploration_level": self.exploration_level,
            })

    def get_state(self) -> Dict[str, Any]:
        return {
            "exploration_level": round(float(self.exploration_level), 4),
            "curiosity_factor": round(float(self.curiosity_factor), 4),
            "discovered_topics_count": len(self.discovered_topics),
            "recent_discoveries": self.discovered_topics[-10:],
            "total_explorations": self.total_explorations,
        }
