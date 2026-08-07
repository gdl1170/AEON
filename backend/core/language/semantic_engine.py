from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from core.language.syntax_engine import SyntaxEngine, SyntaxNode
from core.semantic_graph import SemanticGraph, ConceptNode


@dataclass
class MeaningRecord:
    word: str
    concept_id: Optional[str]
    confidence: float
    updated_at: float

    def to_dict(self) -> Dict:
        return {
            "word": self.word,
            "concept_id": self.concept_id,
            "confidence": round(self.confidence, 3),
            "updated_at": self.updated_at,
        }


class SemanticEngine:
    def __init__(self, semantic_graph: SemanticGraph,
                 memory: EvolutionaryMemory,
                 syntax: SyntaxEngine) -> None:
        self.graph = semantic_graph
        self.memory = memory
        self.syntax = syntax
        self.word_meanings: Dict[str, MeaningRecord] = {}
        self._total_resolved: int = 0

    def resolve(self, word: str, context_embedding: np.ndarray) -> Optional[str]:
        word = word.lower().strip()
        if word in self.word_meanings:
            rec = self.word_meanings[word]
            rec.confidence = min(1.0, rec.confidence + 0.02)
            rec.updated_at = time.time()
            return rec.concept_id

        concept_id = self._find_or_create_concept(word, context_embedding)
        self.word_meanings[word] = MeaningRecord(
            word=word, concept_id=concept_id,
            confidence=0.7 if concept_id else 0.3,
            updated_at=time.time(),
        )
        self._total_resolved += 1
        return concept_id

    def _find_or_create_concept(self, word: str,
                                 context_embedding: np.ndarray) -> Optional[str]:
        items = self.memory.retrieve(context_embedding, top_k=5)
        if items:
            best = max(items, key=lambda x: x.confidence)
            concept_id = self.graph.add_concept(
                label=word,
                embedding=best.embedding,
                source="semantic",
                confidence=best.confidence * 0.7,
                context=best.content[:100],
            )
            return concept_id

        concept_id = self.graph.add_concept(
            label=word,
            embedding=context_embedding,
            source="semantic",
            confidence=0.4,
            context=f"initial meaning from word: {word}",
        )
        return concept_id

    def resolve_sentence(self, sentence: str,
                         context_embedding: np.ndarray) -> List[Tuple[str, Optional[str]]]:
        tree = self.syntax.parse(sentence)
        words = [c.text for c in tree.children]
        results = []
        for word in words:
            cid = self.resolve(word, context_embedding)
            results.append((word, cid))
        return results

    def update_meaning(self, word: str, new_confidence: float) -> None:
        if word in self.word_meanings:
            self.word_meanings[word].confidence = max(0.1, min(1.0, new_confidence))
            self.word_meanings[word].updated_at = time.time()

    def get_state(self) -> Dict:
        return {
            "words_mapped": len(self.word_meanings),
            "total_resolved": self._total_resolved,
            "recent_meanings": [
                {"word": w, "confidence": round(m.confidence, 3), "concept": m.concept_id}
                for w, m in list(self.word_meanings.items())[-15:]
            ],
        }
