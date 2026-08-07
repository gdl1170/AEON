from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory


# Operative/function words that must never become curiosity topics.
# A query surface word like "parlami", "dimmi" or "cos'è" is not a
# concept; curiosity must be grounded on the active concept only.
_OPERATIVE_STOPWORDS = frozenset({
    "parlami", "dimmi", "spiegami", "raccontami", "descrivi", "illustrami",
    "fammi", "sapere", "parla", "spiega", "racconta", "conosci", "sai",
    "puoi", "informazioni", "vorrei", "potresti", "cos", "cosa", "cos'è",
    "cos'e", "che", "chi", "quale", "quali", "quanto", "quanta", "quanti",
    "come", "dove", "quando", "perche", "perché", "qual", "tell", "explain",
    "describe", "what", "which", "how", "where", "when", "why", "about",
    "can", "you", "know", "do", "does", "di", "del", "della", "dei", "degli",
    "delle", "il", "lo", "la", "le", "i", "gli", "un", "uno", "una", "con",
    "per", "su", "tra", "fra", "da", "in", "e", "è", "non", "se", "mi", "ti",
    "si", "ci", "vi", "nel", "nella", "allo", "all", "sull", "sulla",
    "sul", "dall", "dalla",
})


class CuriosityEngine:
    def __init__(self, memory: EvolutionaryMemory, embed_fn=None, cmc: Optional[Any] = None) -> None:
        self.memory = memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.cmc = cmc
        self.curiosity_score = 0.3
        self.internal_questions: List[Dict[str, Any]] = []
        self.knowledge_gaps: List[Dict[str, Any]] = []
        self.cognitive_experiments: List[Dict[str, Any]] = []
        self.total_questions_generated = 0

        self._max_value_candidates = 0
        self._max_value_chosen = 0
        self._info_value_metrics: Dict[str, float] = {
            "uncertainty": 0.0,
            "gap_size": 0.0,
            "coverage": 0.0,
            "contradiction": 0.0,
        }

    def bind_cmc(self, cmc: Any) -> None:
        """Connect the CMC so question value can be scored against unresolved
        conflicts, confidence and latent/weak memories (section 12)."""
        self.cmc = cmc

    def compute_curiosity(self, novelty: float, knowledge_gaps: List[str],
                           importance: float, goal_priority: float,
                           error: Optional[float] = None,
                           doubt: Optional[float] = None) -> float:
        """Weighted curiosity score.

        When a prediction error is available it becomes the principal driver
        (surprise = error + doubt), per the cognitive-loop spec: surprise is
        what the system most wants to reduce. Without an error signal the
        weights fall back to the original novelty/gap/importance mix.
        """
        error = float(error or 0.0)
        doubt = float(doubt or 0.0)
        info_gain = self.estimate_information_gain(
            prediction_error=error, uncertainty=doubt, novelty=novelty,
            relevance=importance,
        )
        if error > 0.0:
            novelty_factor = min(1.0, novelty) * 0.20
            gap_factor = min(1.0, len(knowledge_gaps) * 0.1) * 0.10
            importance_factor = importance * 0.05
            goal_factor = goal_priority * 0.05
            error_factor = min(1.0, max(0.0, error - 0.3)) * 0.30
            doubt_factor = min(1.0, max(0.0, doubt - 0.4)) * 0.20
            ig_factor = info_gain * 0.10
        else:
            novelty_factor = novelty * 0.25
            gap_factor = min(1.0, len(knowledge_gaps) * 0.1) * 0.25
            importance_factor = importance * 0.2
            goal_factor = goal_priority * 0.15
            error_factor = 0.0
            doubt_factor = 0.0
            ig_factor = 0.0

        self.curiosity_score = float(np.clip(
            novelty_factor + gap_factor + importance_factor + goal_factor
            + error_factor + doubt_factor + ig_factor,
            0.05, 0.95,
        ))
        return self.curiosity_score

    def estimate_information_gain(self, prediction_error: float = 0.0,
                                  uncertainty: float = 0.0,
                                  novelty: float = 0.0,
                                  relevance: float = 0.0,
                                  cost: float = 0.0) -> float:
        """Replaceable proxy for expected information gain.

        Real Bayesian information gain is not implemented (out of scope); this
        deterministic proxy prefers observations with high prediction error
        (most to learn), high residual uncertainty and novelty, minus a
        curiosity cost, so the function can be swapped later without touching
        the curiosity engine's callers.
        """
        error_term = 0.5 * min(1.0, max(0.0, float(prediction_error)))
        unc_term = 0.3 * min(1.0, max(0.0, float(uncertainty)))
        nov_term = 0.2 * min(1.0, max(0.0, float(novelty)))
        rel_term = 0.1 * min(1.0, max(0.0, float(relevance)))
        cost_penalty = 0.25 * min(1.0, max(0.0, float(cost)))
        return float(np.clip(error_term + unc_term + nov_term + rel_term
                             - cost_penalty, 0.0, 1.0))

    def generate_internal_questions(self, context_embedding: np.ndarray,
                                     context_text: str, max_questions: int = 3,
                                     strict_sources: bool = False,
                                     grounded_topics: Optional[List[str]] = None) -> List[str]:
        """Generate curiosity questions.

        Additive grounding filter (default off, behavior unchanged):
        - strict_sources=True  -> episodic/temporary memory items are excluded;
          curiosity is grounded only on consolidated/learning-signal sources.
        - grounded_topics=[...] -> topics come from knowledge gaps, candidate
          knowledge, missing relations or source conflicts — never from plain
          episodic patterns.
        """
        items = self.memory.retrieve(context_embedding, top_k=8)
        if strict_sources or grounded_topics:
            items = self._grounded_items(items)
        questions = []
        templates = [
            ("Why is {topic} important?",
             "explanation"),
            ("How does {topic} relate to what I already know?",
             "connection"),
            ("What are the underlying principles of {topic}?",
             "principles"),
            ("What evidence supports {topic}?",
             "evidence"),
            ("What would happen if {topic} were different?",
             "counterfactual"),
            ("How can I verify {topic}?",
             "verification"),
            ("Which of my beliefs about {topic} conflict with each other?",
             "conflict"),
            ("What part of {topic} am I least sure about?",
             "uncertainty"),
            ("When did {topic} change and what caused it?",
             "temporal_change"),
            ("In which contexts have I seen {topic} before?",
             "context_mapping"),
        ]

        topics = set()
        if grounded_topics:
            for t in (grounded_topics or [])[:5]:
                if str(t).strip():
                    topics.add(str(t).strip())
        else:
            # Default grounding: the active concept of the query is the only
            # topic source. Global episodic memory and unrelated recent
            # patterns never introduce curiosity topics (a query about
            # Python must not generate curiosity about other domains).
            for t in self._derive_query_topics(context_text):
                topics.add(t)
        # Memory items are used for information value only; they never
        # introduce topics from unrelated domains.

        candidates = []
        for topic in topics:
            for template, intent in templates:
                q = template.format(topic=topic)
                value, source = self._information_value(topic, items)
                candidates.append((value, q, topic, intent, source))

        self._max_value_candidates = len(candidates)

        candidates.sort(key=lambda c: c[0], reverse=True)
        chosen = candidates[:max_questions] if candidates else []
        self._max_value_chosen = len(chosen)

        import random
        if not chosen:
            for topic in list(topics)[:max_questions]:
                template = random.choice(templates)[0]
                q = template.format(topic=topic)
                questions.append(q)
                self.internal_questions.append({
                    "question": q,
                    "topic": topic,
                    "timestamp": time.time(),
                    "curiosity_at_generation": self.curiosity_score,
                    "information_value": 0.0,
                })
        else:
            for value, q, topic, intent, source in chosen:
                questions.append(q)
                self.internal_questions.append({
                    "question": q,
                    "topic": topic,
                    "timestamp": time.time(),
                    "curiosity_at_generation": self.curiosity_score,
                    "information_value": round(float(value), 4),
                    "value_source": source,
                })

        self.total_questions_generated += len(questions)
        if len(self.internal_questions) > 100:
            self.internal_questions = self.internal_questions[-50:]
        return questions[:max_questions]

    def _derive_query_topics(self, context_text: str, limit: int = 3) -> List[str]:
        """Grounding rule: curiosity topics come from the active concept of
        the query only. Operative/function words and stopwords are filtered
        out; the remaining terms are the query's concept candidates."""
        topics: List[str] = []
        for raw in re.findall(r"[a-zA-ZÀ-ù][a-zA-ZÀ-ù0-9_\-'.]*", context_text or ""):
            w = raw.strip(".,;:!?")
            if not w or len(w) < 4:
                continue
            if w.lower() in _OPERATIVE_STOPWORDS:
                continue
            if w.lower() not in topics:
                topics.append(w.lower())
            if len(topics) >= limit:
                break
        return topics

    def _grounded_items(self, items: List[Any]) -> List[Any]:
        """Filter memory items for grounded curiosity generation.

        Excludes episodic/temporary sources (conversations, caches,
        user statements, hypotheses): plain episodic patterns must never
        be the origin of new curiosity. Keeps consolidated/evidence and
        learning-signal sources."""
        from core.cognitive.typing import classify_source
        kept: List[Any] = []
        for item in items:
            source = str(getattr(item, "source", "") or "")
            if not source:
                continue
            kind = classify_source(source)
            if kind in ("evidence", "learning_signal"):
                kept.append(item)
        return kept

    def _information_value(self, topic: str, items: List[Any]) -> tuple:
        """Scores how much information asking about `topic` would extract.
        Combines uncertainty, gap size, coverage and contradictions. Legacy
        random behaviour is replaced by the max-information-value rule of
        section 12 while keeping the API contract unchanged."""
        uncertainty = gap_size = coverage = contradiction = 0.0
        related = [i for i in items if topic.lower() in i.content.lower()]
        if not related:
            gap_size = 1.0
            uncertainty = 0.5
            value = 0.85 * self._value_weights()["gap_size"] + 0.5 * self._value_weights()["uncertainty"]
        else:
            confidence = float(np.mean([getattr(i, "confidence", 0.5) for i in related]))
            uncertainty = max(0.0, 1.0 - confidence)
            coverage = min(1.0, len(related) / 4.0)
            gap_size = max(0.0, 1.0 - coverage)
            if self.cmc is not None:
                try:
                    unresolved = [c for c in self.cmc.get_conflicts(unresolved_only=True)]
                    if unresolved:
                        contradiction = min(1.0, len(unresolved) / 5.0)
                except Exception:
                    contradiction = 0.0
            value = (
                uncertainty * self._value_weights()["uncertainty"]
                + gap_size * self._value_weights()["gap_size"]
                + (1.0 - coverage) * self._value_weights()["coverage"]
                + contradiction * self._value_weights()["contradiction"]
            )

        self._info_value_metrics["uncertainty"] = round(
            self._info_value_metrics["uncertainty"] + uncertainty, 4)
        self._info_value_metrics["gap_size"] = round(
            self._info_value_metrics["gap_size"] + gap_size, 4)
        self._info_value_metrics["coverage"] = round(
            self._info_value_metrics["coverage"] + coverage, 4)
        self._info_value_metrics["contradiction"] = round(
            self._info_value_metrics["contradiction"] + contradiction, 4)
        return min(1.0, value), {
            "uncertainty": round(uncertainty, 4),
            "gap_size": round(gap_size, 4),
            "coverage": round(coverage, 4),
            "contradiction": round(contradiction, 4),
        }

    def _value_weights(self) -> Dict[str, float]:
        return {
            "uncertainty": 0.35,
            "gap_size": 0.30,
            "coverage": 0.20,
            "contradiction": 0.15,
        }

    def identify_knowledge_gaps(self, question_embedding: np.ndarray,
                                 question_text: str) -> List[str]:
        items = self.memory.retrieve(question_embedding, top_k=5)
        if not items:
            gap = f"No knowledge about: {question_text[:50]}"
            self.knowledge_gaps.append({"gap": gap, "identified_at": time.time()})
            return [gap]

        max_sim = max(
            float(np.dot(question_embedding, item.embedding) / (
                np.linalg.norm(question_embedding) * np.linalg.norm(item.embedding) + 1e-8
            )) for item in items
        )
        gaps = []
        if max_sim < 0.3:
            gaps.append(f"Very limited knowledge on {question_text[:40]}")
        if len(items) < 3:
            gaps.append(f"Only {len(items)} related items found — need more sources")
        if all(item.confidence < 0.5 for item in items):
            gaps.append("Low confidence in related knowledge items")

        for gap in gaps:
            self.knowledge_gaps.append({"gap": gap, "identified_at": time.time()})

        if len(self.knowledge_gaps) > 100:
            self.knowledge_gaps = self.knowledge_gaps[-50:]
        return gaps

    def propose_cognitive_experiment(self, hypothesis: str, expected_outcome: str) -> str:
        experiment = {
            "id:": f"exp_{int(time.time())}",
            "hypothesis": hypothesis,
            "expected_outcome": expected_outcome,
            "status": "proposed",
            "created_at": time.time(),
        }
        self.cognitive_experiments.append(experiment)
        if len(self.cognitive_experiments) > 50:
            self.cognitive_experiments = self.cognitive_experiments[-25:]
        return experiment["id:"]

    def get_state(self) -> Dict[str, Any]:
        return {
            "curiosity_score": round(float(self.curiosity_score), 4),
            "total_questions_generated": self.total_questions_generated,
            "active_gaps": len(self.knowledge_gaps),
            "recent_questions": [q["question"] for q in self.internal_questions[-5:]],
            "recent_gaps": [g["gap"] for g in self.knowledge_gaps[-5:]],
            "experiments_count": len(self.cognitive_experiments),
            "question_selection": {
                "strategy": "max_information_value",
                "information_gain": "proxy",
                "candidates_evaluated": self._max_value_candidates,
                "questions_selected": self._max_value_chosen,
                "value_weights": self._value_weights(),
                "aggregate_signal": self._info_value_metrics,
            },
        }
