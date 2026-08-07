from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from core.language.morphology import MorphologyLayer


@dataclass
class GrammarRule:
    pattern: str
    confidence: float
    frequency: int
    last_used: float


@dataclass
class LearnedSymbol:
    symbol: str
    meaning: str
    confidence: float
    learned_at: float
    usage_count: int


class LanguageLearning:
    def __init__(self, morphology: MorphologyLayer) -> None:
        self.morphology = morphology
        self.symbols: Dict[str, LearnedSymbol] = {}
        self.grammar_rules: Dict[str, GrammarRule] = {}
        self._new_words: List[str] = []
        self._learning_rate: float = 0.1

        self._init_grammar()

    def _init_grammar(self) -> None:
        rules = [
            ("subject_verb_object", 0.7),
            ("question_inversion", 0.6),
            ("negation_placement", 0.5),
            ("adjective_noun_order", 0.6),
            ("article_noun_agreement", 0.5),
        ]
        for pattern, conf in rules:
            self.grammar_rules[pattern] = GrammarRule(
                pattern=pattern, confidence=conf,
                frequency=1, last_used=time.time(),
            )

    def learn_symbol(self, symbol: str, meaning: str = "",
                     confidence: float = 0.3) -> None:
        symbol = symbol.strip().lower()
        if not symbol:
            return
        if symbol in self.symbols:
            self.symbols[symbol].confidence = min(
                1.0, self.symbols[symbol].confidence + self._learning_rate
            )
            self.symbols[symbol].usage_count += 1
            self.symbols[symbol].last_used = time.time()
        else:
            self.symbols[symbol] = LearnedSymbol(
                symbol=symbol, meaning=meaning,
                confidence=confidence,
                learned_at=time.time(), usage_count=1,
            )
            self._new_words.append(symbol)
            if len(self._new_words) > 50:
                self._new_words = self._new_words[-25:]

    def learn_word(self, word: str, root: Optional[str] = None) -> str:
        return self.morphology.learn_word(word, root)

    def update_grammar(self, pattern: str, success: bool) -> None:
        if pattern in self.grammar_rules:
            rule = self.grammar_rules[pattern]
            if success:
                rule.confidence = min(1.0, rule.confidence + 0.05)
            else:
                rule.confidence = max(0.1, rule.confidence - 0.02)
            rule.frequency += 1
            rule.last_used = time.time()
        else:
            self.grammar_rules[pattern] = GrammarRule(
                pattern=pattern, confidence=0.4 if success else 0.2,
                frequency=1, last_used=time.time(),
            )

    def get_new_words(self, since: float = 0) -> List[str]:
        if since == 0:
            return list(self._new_words)
        return [w for w in self._new_words
                if w in self.symbols and self.symbols[w].learned_at >= since]

    def get_state(self) -> Dict:
        return {
            "symbols_learned": len(self.symbols),
            "grammar_rules": len(self.grammar_rules),
            "new_words_count": len(self._new_words),
            "recent_new_words": self._new_words[-10:],
            "learning_rate": round(self._learning_rate, 3),
            "grammar": [
                {"rule": r.pattern, "confidence": round(r.confidence, 3), "frequency": r.frequency}
                for r in sorted(self.grammar_rules.values(), key=lambda x: -x.confidence)[:10]
            ],
        }
