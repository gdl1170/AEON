from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from core.language.morphology import MorphologyLayer
from core.language.phonology import PhonologyLayer
from core.language.semantic_engine import SemanticEngine
from core.language.syntax_engine import SyntaxEngine
from core.language_learning import LanguageLearning
from core.semantic_graph import SemanticGraph


@dataclass
class LanguageState:
    phonology_level: int = 0
    morphology_level: int = 0
    syntax_level: int = 0
    semantic_level: int = 0
    grammar_rules: int = 0
    context_depth: int = 0
    total_utterances: int = 0
    vocabulary_size: int = 0

    def composite(self) -> float:
        vals = [
            self.phonology_level, self.morphology_level,
            self.syntax_level, self.semantic_level,
        ]
        return float(np.mean(vals)) / 10.0 if max(vals) > 0 else 0.0


class LanguageCognition:
    def __init__(self, semantic_graph: SemanticGraph,
                 memory: EvolutionaryMemory) -> None:
        self.phonology = PhonologyLayer()
        self.morphology = MorphologyLayer()
        self.syntax = SyntaxEngine()
        self.semantic = SemanticEngine(semantic_graph, memory, self.syntax)
        self.learning = LanguageLearning(self.morphology)
        self.graph = semantic_graph
        self.memory = memory
        self.state = LanguageState()
        self._context_history: List[Dict] = []

    def understand(self, text: str, context_embedding: np.ndarray) -> Dict:
        tokens = self.phonology.tokenize(text)
        self.state.phonology_level = min(10, self.state.phonology_level + 0.1)

        for token in tokens[:20]:
            self.morphology.analyze(token)
        self.state.morphology_level = min(10, self.state.morphology_level + 0.1)

        tree = self.syntax.parse(text)
        self.state.syntax_level = min(10, self.state.syntax_level + 0.1)

        meanings = self.semantic.resolve_sentence(text, context_embedding)
        self.state.semantic_level = min(10, self.state.semantic_level + 0.1)

        known_words = sum(1 for w, cid in meanings if cid is not None)
        self.state.vocabulary_size = len(self.semantic.word_meanings)
        self.state.total_utterances += 1

        for word, _ in meanings:
            root = self.morphology.learn_word(word)
            if root:
                concept = self.graph.find_concept(root)
                if concept is None:
                    self.graph.add_concept(
                        label=root, embedding=context_embedding,
                        source="language_understanding", confidence=0.5,
                    )

        result = {
            "tokens": tokens,
            "syntax_tree": tree.to_dict(),
            "meanings": [(w, cid) for w, cid in meanings],
            "intention": self.syntax.get_intention(tree),
            "vocabulary_matched": known_words,
            "total_tokens": len(tokens),
        }

        self._context_history.append({
            "timestamp": time.time(),
            "text": text[:60],
            "intention": result["intention"],
            "vocabulary_matched": known_words,
        })
        if len(self._context_history) > 100:
            self._context_history = self._context_history[-50:]

        return result

    def get_language_levels(self) -> Dict:
        return {
            "phonology": self.state.phonology_level,
            "morphology": self.state.morphology_level,
            "syntax": self.state.syntax_level,
            "semantic": self.state.semantic_level,
            "grammar_rules": self.state.grammar_rules,
            "context_depth": self.state.context_depth,
            "composite": round(self.state.composite(), 3),
        }

    def get_state(self) -> Dict:
        return {
            "state": self.get_language_levels(),
            "vocabulary_size": self.state.vocabulary_size,
            "total_utterances": self.state.total_utterances,
            "phonology": self.phonology.get_state(),
            "morphology": self.morphology.get_state(),
            "syntax": self.syntax.get_state(),
            "semantic": self.semantic.get_state(),
            "learning": self.learning.get_state(),
            "semantic_graph": self.graph.get_state(),
            "recent_context": self._context_history[-5:],
        }
