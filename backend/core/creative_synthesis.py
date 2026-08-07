from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

import numpy as np


class CreativityType(str, Enum):
    COMBINATORIAL = "combinatorial"
    EXPLORATORY = "exploratory"
    TRANSFORMATIONAL = "transformational"
    ANALOGICAL = "analogical"
    EMERGENT = "emergent"


@dataclass
class CreativeIdea:
    id: str
    description: str
    creativity_type: str
    novelty: float
    utility: float
    coherence: float
    sources: List[str]
    confidence: float = 0.5
    timestamp: float = field(default_factory=time.time)
    elaboration: str = ""
    tags: List[str] = field(default_factory=list)

    @property
    def fitness(self) -> float:
        return self.novelty * 0.4 + self.utility * 0.3 + self.coherence * 0.3

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "description": self.description[:80],
            "type": self.creativity_type,
            "novelty": round(self.novelty, 3),
            "utility": round(self.utility, 3),
            "coherence": round(self.coherence, 3),
            "fitness": round(self.fitness, 3),
            "confidence": round(self.confidence, 3),
            "sources": self.sources[:3],
        }


class CreativeSynthesis:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.ideas: List[CreativeIdea] = []
        self._concept_pool: Dict[str, np.ndarray] = {}

    def combinatorial(self, concepts: List[Tuple[str, np.ndarray]],
                       ontology=None, knowledge_graph=None) -> CreativeIdea:
        if len(concepts) < 2:
            return self._null_idea("Need at least 2 concepts")
        combined_emb = float(np.mean([c[1] for c in concepts], axis=0)) if len(concepts) > 0 else np.zeros(384)
        names = [c[0] for c in concepts]
        desc = f"Combination: {' + '.join(names[:3])}"
        novelty = self._estimate_novelty(combined_emb)
        utility = min(1.0, len(concepts) * 0.15)
        coherence = self._estimate_coherence(concepts, knowledge_graph)
        idea = CreativeIdea(
            id=str(uuid.uuid4())[:8], description=desc,
            creativity_type=CreativityType.COMBINATORIAL.value,
            novelty=novelty, utility=utility, coherence=coherence,
            sources=names, tags=names[:3],
        )
        self.ideas.append(idea)
        self._trim()
        return idea

    def analogical(self, source_concept: str, target_domain: str,
                    source_emb: np.ndarray, target_emb: np.ndarray,
                    knowledge_graph=None) -> CreativeIdea:
        sim = float(np.dot(source_emb, target_emb) / (
            np.linalg.norm(source_emb) * np.linalg.norm(target_emb) + 1e-8
        ))
        desc = f"Analogy: {source_concept} → {target_domain}"
        novelty = 1.0 - abs(sim - 0.5) * 2
        utility = min(1.0, sim * 0.5 + 0.3)
        coherence = sim
        idea = CreativeIdea(
            id=str(uuid.uuid4())[:8], description=desc,
            creativity_type=CreativityType.ANALOGICAL.value,
            novelty=novelty, utility=utility, coherence=coherence,
            sources=[source_concept, target_domain],
        )
        self.ideas.append(idea)
        self._trim()
        return idea

    def _estimate_novelty(self, embedding: np.ndarray) -> float:
        if not self._concept_pool:
            self._concept_pool["_seed"] = embedding
            return 0.8
        max_sim = 0.0
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return 0.5
        for existing_emb in self._concept_pool.values():
            existing_norm = np.linalg.norm(existing_emb)
            if existing_norm > 1e-8:
                sim = float(np.dot(embedding, existing_emb) / (emb_norm * existing_norm))
                max_sim = max(max_sim, sim)
        return max(0.0, 1.0 - max_sim)

    def _estimate_coherence(self, concepts: List[Tuple[str, np.ndarray]],
                             knowledge_graph=None) -> float:
        if len(concepts) < 2:
            return 0.5
        similarities = []
        for i in range(len(concepts)):
            for j in range(i + 1, len(concepts)):
                ni, emb_i = concepts[i]
                _, emb_j = concepts[j]
                norm_i = np.linalg.norm(emb_i)
                norm_j = np.linalg.norm(emb_j)
                if norm_i > 1e-8 and norm_j > 1e-8:
                    sim = float(np.dot(emb_i, emb_j) / (norm_i * norm_j))
                    similarities.append(sim)
        return float(np.mean(similarities)) if similarities else 0.5

    def _null_idea(self, reason: str) -> CreativeIdea:
        return CreativeIdea(
            id=str(uuid.uuid4())[:8], description=f"No idea generated: {reason}",
            creativity_type=CreativityType.EMERGENT.value,
            novelty=0.0, utility=0.0, coherence=0.0,
            sources=[], confidence=0.0,
        )

    def _trim(self) -> None:
        if len(self.ideas) > 300:
            self.ideas = sorted(self.ideas, key=lambda i: i.fitness, reverse=True)[:200]

    def get_best_ideas(self, top_k: int = 10) -> List[CreativeIdea]:
        return sorted(self.ideas, key=lambda i: i.fitness, reverse=True)[:top_k]

    def get_statistics(self) -> Dict:
        types = {}
        for i in self.ideas:
            types[i.creativity_type] = types.get(i.creativity_type, 0) + 1
        return {
            "total_ideas": len(self.ideas),
            "types": types,
            "avg_fitness": round(float(np.mean([i.fitness for i in self.ideas])), 3) if self.ideas else 0,
            "best_idea": self.get_best_ideas(1)[0].to_dict() if self.ideas else None,
            "recent": [i.to_dict() for i in sorted(self.ideas, key=lambda x: x.timestamp, reverse=True)[:10]],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
