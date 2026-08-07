from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class GeneratedHypothesis:
    id: str
    statement: str
    source_concepts: List[str]
    generation_method: str
    confidence: float
    plausibility: float
    novelty: float
    created_at: float
    validated: bool = False
    validation_result: Optional[float] = None


class KnowledgeGenerationEngine:
    def __init__(self, embed_fn: Callable):
        self.embed_fn = embed_fn
        self.hypotheses: Dict[str, GeneratedHypothesis] = {}
        self.generation_history: List[Dict[str, Any]] = []
        self.total_hypotheses_generated: int = 0
        self.total_validated: int = 0
        self.total_confirmed: int = 0

    def generate_from_combination(self, concepts_a: np.ndarray,
                                  concepts_b: np.ndarray,
                                  label_a: str = "", label_b: str = "") -> Optional[str]:
        combined = (concepts_a + concepts_b) / 2
        combined = combined / (np.linalg.norm(combined) + 1e-8)

        novelty = float(1.0 - max(
            self._cosine_sim(combined, concepts_a),
            self._cosine_sim(combined, concepts_b),
        ))

        statement = f"Combination of {label_a or 'A'} and {label_b or 'B'}"
        return self._register_hypothesis(
            statement=statement,
            source_concepts=[label_a or "unknown_a", label_b or "unknown_b"],
            method="combination",
            confidence=0.3 + novelty * 0.3,
            novelty=novelty,
        )

    def generate_from_analogy(self, source_concept: np.ndarray,
                              target_domain: np.ndarray,
                              source_label: str = "",
                              target_label: str = "") -> Optional[str]:
        analogical = source_concept * 0.7 + target_domain * 0.3
        analogical = analogical / (np.linalg.norm(analogical) + 1e-8)

        novelty = float(self._cosine_sim(analogical, target_domain))
        novelty = 1.0 - max(0, min(1, novelty))

        statement = f"Analogical transfer from {source_label or 'source'} to {target_label or 'target'}"
        return self._register_hypothesis(
            statement=statement,
            source_concepts=[source_label or "source", target_label or "target"],
            method="analogy",
            confidence=0.25 + novelty * 0.2,
            novelty=novelty,
        )

    def generate_from_abduction(self, observation: np.ndarray,
                                known_concepts: List[Tuple[np.ndarray, str]],
                                context: str = "") -> Optional[str]:
        if not known_concepts:
            return None

        best_explanation = None
        best_score = -1
        for vec, label in known_concepts:
            sim = self._cosine_sim(observation, vec)
            score = sim * 0.7 + 0.3
            if score > best_score:
                best_score = score
                best_explanation = label

        if best_explanation is None:
            return None

        novelty = 1.0 - best_score
        statement = f"Abductive explanation: {context[:40]} may be explained by {best_explanation}"
        return self._register_hypothesis(
            statement=statement,
            source_concepts=[best_explanation],
            method="abduction",
            confidence=max(0.2, best_score * 0.6),
            novelty=novelty,
        )

    def generate_from_speculation(self, base_concept: np.ndarray,
                                  base_label: str = "",
                                  domain: str = "") -> Optional[str]:
        noise = np.random.randn(*base_concept.shape) * 0.15
        speculative = base_concept + noise
        speculative = speculative / (np.linalg.norm(speculative) + 1e-8)

        novelty = min(1.0, float(np.linalg.norm(noise)) / 2.0)
        plausibility = max(0.1, 1.0 - novelty)

        statement = f"Speculative extension of {base_label or 'concept'} in {domain or 'general'} domain"
        return self._register_hypothesis(
            statement=statement,
            source_concepts=[base_label or "unknown"],
            method="speculation",
            confidence=plausibility * 0.4,
            novelty=min(1.0, novelty),
        )

    def _register_hypothesis(self, statement: str,
                             source_concepts: List[str],
                             method: str, confidence: float,
                             novelty: float) -> str:
        hid = str(uuid.uuid4())[:8]
        plausibility = min(1.0, confidence * 0.5 + (1 - novelty) * 0.5)

        self.hypotheses[hid] = GeneratedHypothesis(
            id=hid, statement=statement,
            source_concepts=source_concepts,
            generation_method=method,
            confidence=min(1.0, confidence),
            plausibility=plausibility,
            novelty=min(1.0, novelty),
            created_at=time.time(),
        )
        self.total_hypotheses_generated += 1
        self.generation_history.append({
            "time": time.time(),
            "hypothesis_id": hid,
            "method": method,
            "confidence": round(confidence, 3),
            "novelty": round(novelty, 3),
        })
        if len(self.generation_history) > 200:
            self.generation_history = self.generation_history[-100:]
        return hid

    def validate_hypothesis(self, hypothesis_id: str,
                            evidence_vector: np.ndarray) -> float:
        hyp = self.hypotheses.get(hypothesis_id)
        if hyp is None:
            return 0.0

        hyp_emb = self.embed_fn(hyp.statement)

        support = max(0.0, self._cosine_sim(hyp_emb, evidence_vector))
        hyp.validated = True
        hyp.validation_result = support
        self.total_validated += 1

        if support > 0.5:
            self.total_confirmed += 1

        return support

    def get_active_hypotheses(self, min_confidence: float = 0.1) -> List[Dict[str, Any]]:
        return [
            {
                "id": h.id,
                "statement": h.statement[:80],
                "method": h.generation_method,
                "confidence": round(h.confidence, 3),
                "plausibility": round(h.plausibility, 3),
                "novelty": round(h.novelty, 3),
                "validated": h.validated,
                "validation": round(h.validation_result, 3) if h.validation_result else None,
            }
            for h in self.hypotheses.values()
            if h.confidence >= min_confidence
        ]

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_hypotheses_generated": self.total_hypotheses_generated,
            "total_validated": self.total_validated,
            "total_confirmed": self.total_confirmed,
            "active_hypotheses": len(self.get_active_hypotheses()),
            "total_hypotheses": len(self.hypotheses),
            "avg_confidence": float(np.mean([h.confidence for h in self.hypotheses.values()]))
            if self.hypotheses else 0.0,
            "avg_novelty": float(np.mean([h.novelty for h in self.hypotheses.values()]))
            if self.hypotheses else 0.0,
            "methods_used": list(set(h.generation_method for h in self.hypotheses.values())),
            "recent_generations": self.generation_history[-10:],
        }

    @staticmethod
    def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
        if a.size == 0 or b.size == 0:
            return 0.0
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))
