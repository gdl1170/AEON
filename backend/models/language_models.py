from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class LanguageToken:
    symbol: str
    pos: str = "unknown"
    lemma: str = ""
    meaning_vector: List[float] = field(default_factory=list)
    grammar_properties: Dict[str, Any] = field(default_factory=dict)
    concept_links: List[str] = field(default_factory=list)
    semantic_relations: Dict[str, List[str]] = field(default_factory=dict)
    confidence: float = 0.5
    usage_history: List[float] = field(default_factory=list)
    language: str = "it"
    first_seen: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    frequency: int = 0
    embedding: Optional[List[float]] = None
    categories: List[str] = field(default_factory=list)
    definition: str = ""
    translation: str = ""
    token_type: str = "word"

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "pos": self.pos,
            "lemma": self.lemma,
            "grammar_properties": self.grammar_properties,
            "concept_links": self.concept_links,
            "semantic_relations": self.semantic_relations,
            "confidence": round(self.confidence, 3),
            "usage_count": self.frequency,
            "language": self.language,
            "categories": self.categories,
            "definition": self.definition,
            "translation": self.translation,
            "first_seen": self.first_seen,
            "last_used": self.last_used,
        }

    def use(self) -> None:
        self.frequency += 1
        self.last_used = time.time()
        self.usage_history.append(time.time())
        if len(self.usage_history) > 100:
            self.usage_history = self.usage_history[-100:]

    def decay_confidence(self, factor: float = 0.01) -> None:
        days_since_use = (time.time() - self.last_used) / 86400
        if days_since_use > 30:
            decay = min(factor * (days_since_use - 30), 0.5)
            self.confidence = max(0.1, self.confidence - decay)

    def strengthen(self, amount: float = 0.05) -> None:
        self.confidence = min(1.0, self.confidence + amount)


@dataclass
class LanguageConcept:
    symbol: str
    language: str = "it"
    concept_vector: List[float] = field(default_factory=lambda: [0.0] * 64)
    semantic_links: List[str] = field(default_factory=list)
    context_history: List[Dict[str, Any]] = field(default_factory=list)
    usage_frequency: int = 0
    confidence: float = 0.3
    experience_links: List[str] = field(default_factory=list)
    abstraction_level: float = 0.0
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    meaning: str = ""

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "language": self.language,
            "semantic_links": self.semantic_links[:10],
            "usage_frequency": self.usage_frequency,
            "confidence": round(self.confidence, 3),
            "abstraction_level": round(self.abstraction_level, 3),
            "meaning": self.meaning[:80] if self.meaning else "",
        }


@dataclass
class SemanticEvolutionTrace:
    symbol: str
    old_meaning: str
    new_meaning: str
    experience_source: str
    confidence: float
    timestamp: float = field(default_factory=time.time)
    old_vector: Optional[List[float]] = None
    new_vector: Optional[List[float]] = None

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "old_meaning": self.old_meaning[:60],
            "new_meaning": self.new_meaning[:60],
            "experience": self.experience_source[:60],
            "confidence": round(self.confidence, 3),
            "timestamp": self.timestamp,
        }


@dataclass
class LanguageAcquisitionState:
    dictionary_size: int = 0
    grammar_rules: int = 0
    semantic_links: int = 0
    active_languages: List[str] = field(default_factory=lambda: ["it", "en"])
    language_confidence: Dict[str, float] = field(default_factory=lambda: {"it": 0.7, "en": 0.6})
    learned_terms: int = 0
    total_utterances_processed: int = 0
    total_words_learned: int = 0
    grammar_evolution_count: int = 0
    semantic_evolution_count: int = 0
    multilingual_mappings: int = 0
    composite_language_score: float = 0.5
    vocabulary_growth_rate: float = 0.0
    grammar_accuracy: float = 0.7
    semantic_coherence: float = 0.6
    current_language: str = "it"
    last_learning_time: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "dictionary_size": self.dictionary_size,
            "grammar_rules": self.grammar_rules,
            "semantic_links": self.semantic_links,
            "active_languages": self.active_languages,
            "language_confidence": self.language_confidence,
            "learned_terms": self.learned_terms,
            "total_utterances_processed": self.total_utterances_processed,
            "total_words_learned": self.total_words_learned,
            "grammar_evolution_count": self.grammar_evolution_count,
            "semantic_evolution_count": self.semantic_evolution_count,
            "multilingual_mappings": self.multilingual_mappings,
            "composite_language_score": round(self.composite_language_score, 3),
            "vocabulary_growth_rate": round(self.vocabulary_growth_rate, 4),
            "grammar_accuracy": round(self.grammar_accuracy, 3),
            "semantic_coherence": round(self.semantic_coherence, 3),
            "current_language": self.current_language,
        }


@dataclass
class GrammarProduction:
    lhs: str
    rhs: List[str]
    probability: float
    description: str = ""
    confidence: float = 0.5
    usage_count: int = 0

    def to_dict(self) -> Dict:
        return {
            "lhs": self.lhs,
            "rhs": self.rhs,
            "probability": round(self.probability, 3),
            "description": self.description,
            "confidence": round(self.confidence, 3),
            "usage_count": self.usage_count,
        }


@dataclass
class GrammarRule:
    name: str
    description: str
    confidence: float
    category: str = "syntax"
    usage_count: int = 0
    last_applied: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "description": self.description,
            "confidence": round(self.confidence, 3),
            "category": self.category,
            "usage_count": self.usage_count,
        }


@dataclass
class MultilingualMapping:
    concept_id: str
    language_a: str
    word_a: str
    language_b: str
    word_b: str
    confidence: float
    created_at: float = field(default_factory=time.time)
    usage_count: int = 0

    def to_dict(self) -> Dict:
        return {
            "concept_id": self.concept_id,
            "language_a": self.language_a,
            "word_a": self.word_a,
            "language_b": self.language_b,
            "word_b": self.word_b,
            "confidence": round(self.confidence, 3),
            "usage_count": self.usage_count,
        }


@dataclass
class ConceptNode:
    id: str
    label: str
    vector: List[float]
    relations: List[Dict[str, Any]] = field(default_factory=list)
    experience_ids: List[str] = field(default_factory=list)
    abstraction_level: float = 0.0
    confidence: float = 0.5
    language_symbols: Dict[str, str] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    internal_symbol: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label,
            "relations": self.relations[:8],
            "abstraction_level": round(self.abstraction_level, 3),
            "confidence": round(self.confidence, 3),
            "language_symbols": self.language_symbols,
            "experience_count": len(self.experience_ids),
            "has_internal_symbol": self.internal_symbol is not None,
        }