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


@dataclass
class SymbolProvenance:
    """Provenance of a significant change in a symbol's life (I-LANG-14).

    Every cognitive change on a symbol can be traced back to an experience,
    its source, the previous and new state, the reason and the timestamp.
    """

    experience: str
    source: str
    reason: str
    prior_state: str = ""
    new_state: str = ""
    timestamp: float = field(default_factory=time.time)
    confidence: float = 0.5

    def to_dict(self) -> Dict:
        return {
            "experience": self.experience[:80],
            "source": self.source,
            "reason": self.reason,
            "prior_state": self.prior_state[:80],
            "new_state": self.new_state[:80],
            "timestamp": self.timestamp,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class SymbolConceptLink:
    """Weighted, bidirectional symbol <-> concept association (I-LANG-5/6/7)."""

    concept_id: str
    weight: float = 0.3
    confidence: float = 0.3
    contexts: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "concept_id": self.concept_id,
            "weight": round(self.weight, 4),
            "confidence": round(self.confidence, 3),
            "contexts": self.contexts[-10:],
            "updated_at": self.updated_at,
        }


@dataclass
class ContextState:
    """Active context representation associated with a symbol occurrence."""

    symbol: str
    language: str
    context_text: str
    activation: float = 0.0
    context_vector_sample: List[float] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "language": self.language,
            "context_text": self.context_text[:120],
            "activation": round(self.activation, 3),
            "timestamp": self.timestamp,
        }


@dataclass
class LinguisticPattern:
    """A learned positional/contextual pattern with confidence (I-LANG grammar)."""

    pattern_type: str
    content: str
    language: str
    confidence: float = 0.0
    frequency: int = 1
    position_hint: int = -1
    provenance: List[str] = field(default_factory=list)
    last_seen: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "pattern_type": self.pattern_type,
            "content": self.content[:80],
            "language": self.language,
            "confidence": round(self.confidence, 3),
            "frequency": self.frequency,
            "position_hint": self.position_hint,
            "provenance": self.provenance[-10:],
        }


@dataclass
class LanguageSequence:
    """A learned ordered sequence of symbols with confidence."""

    symbols: List[str]
    language: str
    confidence: float = 0.0
    frequency: int = 1
    last_seen: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "symbols": self.symbols,
            "language": self.language,
            "confidence": round(self.confidence, 3),
            "frequency": self.frequency,
        }


@dataclass
class LanguageExperience:
    """One linguistic interaction: input -> prediction -> error -> doubt -> signal."""

    input_text: str
    language: str
    prediction: str = ""
    error: float = 0.0
    doubt: float = 0.0
    learning_signal: float = 0.0
    source: str = "experience"
    symbols: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    provenance: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "input_text": self.input_text[:120],
            "language": self.language,
            "prediction": self.prediction[:80],
            "error": round(self.error, 4),
            "doubt": round(self.doubt, 4),
            "learning_signal": round(self.learning_signal, 4),
            "source": self.source,
            "symbols": self.symbols[:20],
            "timestamp": self.timestamp,
            "provenance": self.provenance[-10:],
        }


@dataclass
class SymbolRecord:
    """Persistent record of a linguistic symbol in AEON's local substrate.

    Parola != concetto: one symbol can point to several concepts with
    different contextual weights, and several symbols can point to the same
    concept (multilingualism). Fields required by the Language Evolution spec:
    symbol, concept_ids (via concept_links), frequency, contexts, confidence,
    first_seen, last_seen, language, semantic_vector, relations,
    grammatical_roles, usage_history, evolution_history.
    """

    symbol: str
    language: str = "it"
    concept_links: List[SymbolConceptLink] = field(default_factory=list)
    frequency: int = 0
    contexts: List[str] = field(default_factory=list)
    confidence: float = 0.3
    activation: float = 0.0
    utility: float = 0.0
    first_seen: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    semantic_vector: List[float] = field(default_factory=list)
    relations: Dict[str, float] = field(default_factory=dict)
    grammatical_roles: Dict[str, float] = field(default_factory=dict)
    usage_history: List[float] = field(default_factory=list)
    evolution_history: List[SymbolProvenance] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "language": self.language,
            "concept_links": [cl.to_dict() for cl in self.concept_links],
            "frequency": self.frequency,
            "contexts": self.contexts[-30:],
            "confidence": round(self.confidence, 3),
            "activation": round(self.activation, 3),
            "utility": round(self.utility, 3),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "semantic_vector": list(self.semantic_vector),
            "relations": {k: round(v, 4) for k, v in self.relations.items()},
            "grammatical_roles": {k: round(v, 3) for k, v in self.grammatical_roles.items()},
            "usage_history": self.usage_history[-100:],
            "evolution_history": [p.to_dict() for p in self.evolution_history[-50:]],
        }
