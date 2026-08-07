from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.language.syntax_engine import SyntaxEngine
from core.language_cognition import LanguageCognition
from core.semantic_graph import SemanticGraph


@dataclass
class GenerationStep:
    stage: str
    content: str
    confidence: float

    def to_dict(self) -> Dict:
        return {"stage": self.stage, "content": self.content[:60], "confidence": round(self.confidence, 3)}


class LanguageGenerator:
    def __init__(self, language: LanguageCognition, semantic_graph: SemanticGraph) -> None:
        self.language = language
        self.graph = semantic_graph
        self._generation_history: List[Dict] = []

    def generate(self, cognitive_state: np.ndarray,
                 concepts: List[str],
                 intention: str = "statement",
                 max_words: int = 50) -> Tuple[str, List[GenerationStep]]:
        steps: List[GenerationStep] = []
        steps.append(GenerationStep("concept_extraction", f"concepts: {concepts[:3]}", 0.8))

        sorted_concepts = self._rank_concepts(cognitive_state, concepts)
        steps.append(GenerationStep("semantic_ranking", f"top: {sorted_concepts[:2]}", 0.7))

        structure = self._build_logical_structure(intention, sorted_concepts[:5])
        steps.append(GenerationStep("logical_structure", structure["description"], 0.75))

        syntax_tree = self._apply_syntax(structure, intention)
        steps.append(GenerationStep("syntax", syntax_tree["description"], 0.7))

        sentence = self._assemble_sentence(syntax_tree, sorted_concepts, intention, max_words)
        steps.append(GenerationStep("generation", sentence[:60], 0.8))

        record = {
            "timestamp": time.time(),
            "concepts": concepts[:5],
            "intention": intention,
            "generated": sentence[:80],
            "steps": [s.to_dict() for s in steps],
        }
        self._generation_history.append(record)
        if len(self._generation_history) > 100:
            self._generation_history = self._generation_history[-50:]

        return sentence, steps

    def _rank_concepts(self, cognitive_state: np.ndarray,
                        concepts: List[str]) -> List[str]:
        scored = []
        for concept_label in concepts:
            node = self.graph.find_concept(concept_label)
            if node is not None:
                sim = float(np.dot(cognitive_state, node.embedding) / (
                    np.linalg.norm(cognitive_state) * np.linalg.norm(node.embedding) + 1e-8
                ))
                scored.append((sim * node.confidence, concept_label))
            else:
                scored.append((0.3, concept_label))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [c for _, c in scored]

    def _build_logical_structure(self, intention: str,
                                  concepts: List[str]) -> Dict:
        if intention == "information_seeking":
            return {
                "type": "question",
                "description": f"Query about {concepts[0] if concepts else 'topic'}",
                "template": "question",
            }
        if intention == "confirmation":
            return {
                "type": "affirmation",
                "description": f"Confirming {concepts[0] if concepts else 'statement'}",
                "template": "affirmation",
            }
        return {
            "type": "statement",
            "description": f"Statement about {', '.join(concepts[:3])}",
            "template": "statement",
        }

    def _apply_syntax(self, structure: Dict, intention: str) -> Dict:
        subject = "I"
        if structure["template"] == "question":
            return {"type": "interrogative", "description": f"{subject} query structure", "subject": subject}
        elif structure["template"] == "affirmation":
            return {"type": "declarative", "description": f"{subject} affirmation", "subject": subject}
        return {"type": "declarative", "description": f"{subject} statement", "subject": subject}

    def _assemble_sentence(self, syntax_tree: Dict, concepts: List[str],
                            intention: str, max_words: int) -> str:
        if not concepts:
            return "I don't have enough information to form a response."
        subject = syntax_tree.get("subject", "I")
        if intention == "information_seeking":
            parts = [f"Tell me about {concepts[0]}" if concepts else "Tell me more"]
            if len(concepts) > 1:
                parts.append(f" and {concepts[1]}")
        elif intention == "confirmation":
            parts = [f"Yes, {concepts[0]}" if concepts else "Yes, that is correct"]
        else:
            parts = [f"Based on my understanding, {concepts[0]}" if concepts else subject]
            if len(concepts) > 1:
                parts.append(f" relates to {concepts[1]}")
                if len(concepts) > 2:
                    parts.append(f" and {concepts[2]}")
        sentence = " ".join(parts)
        words = sentence.split()
        if len(words) > max_words:
            sentence = " ".join(words[:max_words]) + "..."
        if not sentence.endswith((".", "!", "?")):
            sentence += "."
        return sentence

    def get_state(self) -> Dict:
        return {
            "total_generations": len(self._generation_history),
            "recent": [
                {"concepts": r["concepts"], "intention": r["intention"],
                 "generated": r["generated"], "steps": r["steps"]}
                for r in self._generation_history[-5:]
            ],
        }
