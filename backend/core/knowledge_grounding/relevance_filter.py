from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from core.utils import safe_confidence

from .answer_type_validator import AnswerTypeValidator
from .models import (
    AnswerType,
    RelevanceScore,
)

log = logging.getLogger("aeon")

# ── Source reliability ──
_SOURCE_RELIABILITY: Dict[str, float] = {
    "experience": 0.6,
    "web": 0.4,
    "consolidated": 0.8,
    "stable": 0.9,
    "hypothesis": 0.3,
    "knowledge_graph": 0.85,
    "scientific": 0.95,
    "grammar": 0.3,
    "dictionary": 0.3,
    "test_scientific": 0.95,
}

# ── Topic signatures for answer_usefulness ──
_TOPIC_USEFULNESS: Dict[str, List[str]] = {
    "AI_digital_communication": [
        "intelligenza artificiale", "AI", "artificial intelligence",
        "comunicazione digitale", "digital communication",
        "llm", "large language model", "chatbot", "assistente virtuale",
        "traduzione automatica", "machine translation",
        "riconoscimento vocale", "speech recognition",
        "moderazione", "contenuti", "agente intelligente",
        "natural language", "nlp", "text generation",
    ],
    "belief_revision": [
        "cambiare idea", "revisione", "convinzione", "credenza",
        "evidenza", "prova", "aggiornamento", "belief", "opinione",
    ],
    "astronomy_planets": [
        "pianeta", "pianeti", "sistema solare", "mercurio", "venere",
        "terra", "marte", "giove", "saturno", "urano", "nettuno",
        "planet", "solar system", "orbita",
    ],
    "network_protocols": [
        "arp", "tcp", "ip", "protocollo", "rete", "osi", "mac",
        "broadcast", "router", "indirizzo", "protocolli di rete",
    ],
}

# ── Noise patterns ──
_NOISE_PATTERNS: List[str] = [
    r"\bsostantivo\b",
    r"\bverbo\b.*\bconiuga",
    r"\bdeclinazion",
    r"\bgrammatica\b",
    r"\besercizi\s+di\s+grammatica\b",
    r"\bpreposizione\b",
    r"\barticolo\s+determinativo\b",
]


class RelevanceFilter:
    """Enhanced relevance filter with answer_usefulness dimension.

    Scores each retrieved item across 6 dimensions:
    - semantic_similarity
    - intent_alignment
    - topic_match
    - source_quality
    - temporal_fit
    - answer_usefulness
    """

    def __init__(self, answer_validator: Optional[AnswerTypeValidator] = None):
        self._validator = answer_validator or AnswerTypeValidator()

    def score(self, item: Any, query: str, query_lower: str,
              keywords: List[str], intent: AnswerType,
              domain: str) -> RelevanceScore:
        content = getattr(item, 'content', '') or ''
        source = getattr(item, 'source', '') or ''
        item_conf = safe_confidence(getattr(item, 'confidence', 0.5))
        content_lower = content.lower()

        score = RelevanceScore()
        score.semantic_similarity = self._semantic_sim(
            content_lower, keywords)
        score.intent_alignment = self._intent_align(
            content_lower, intent)
        score.topic_match = self._topic_match(
            content_lower, query_lower, domain)
        score.source_quality = self._source_quality(source, item_conf)
        score.temporal_fit = self._temporal_fit(item)
        score.answer_usefulness = self._answer_usefulness(
            content_lower, query_lower, domain)

        return score

    def _semantic_sim(self, content: str, keywords: List[str]) -> float:
        if not keywords:
            return 0.5
        matches = sum(1 for kw in keywords if kw in content)
        return min(1.0, matches / max(len(keywords), 1) * 1.5)

    def _intent_align(self, content: str, intent: AnswerType) -> float:
        if intent == AnswerType.NUMBER:
            has_num = bool(re.search(r'\b\d+\b', content))
            return 0.9 if has_num else 0.2
        if intent == AnswerType.DEFINITION:
            signals = ["è un", "è una", "is a", "definizione", "si definisce"]
            return 0.8 if any(s in content for s in signals) else 0.3
        if intent == AnswerType.EXPLANATION:
            signals = ["funziona", "consiste", "processo", "meccanismo"]
            return 0.8 if any(s in content for s in signals) else 0.3
        return 0.6

    def _topic_match(self, content: str, query: str, domain: str) -> float:
        if domain in ("unknown", "general", ""):
            query_words = set(re.findall(r'\b\w{4,}\b', query))
            content_words = set(re.findall(r'\b\w{4,}\b', content))
            overlap = query_words & content_words
            return min(1.0, len(overlap) / max(len(query_words), 1) * 1.5) if query_words else 0.5

        from .answer_type_validator import _DOMAIN_SIGNATURES
        from .models import GroundingDomain
        try:
            d = GroundingDomain(domain)
        except ValueError:
            return 0.5
        keywords = _DOMAIN_SIGNATURES.get(d, [])
        if not keywords:
            return 0.5
        matches = sum(1 for kw in keywords if kw in content)
        return min(1.0, matches * 0.15)

    def _source_quality(self, source: str, confidence: float) -> float:
        source_score = _SOURCE_RELIABILITY.get(source.lower(), 0.5)
        return min(1.0, (source_score + confidence) / 2)

    def _temporal_fit(self, item: Any) -> float:
        return 0.8

    def _answer_usefulness(self, content: str, query: str,
                            domain: str) -> float:
        """How useful is this content for answering the specific query.

        Penalizes content that mentions tangentially related topics
        but misses the core query subject.
        """
        query_lower = query.lower()

        # Check if content directly addresses the query subject
        for topic, signals in _TOPIC_USEFULNESS.items():
            topic_in_query = any(s in query_lower for s in signals)
            topic_in_content = any(s in content for s in signals)
            if topic_in_query and not topic_in_content:
                return 0.15
            if topic_in_query and topic_in_content:
                return 0.9

        return 0.5

    def detect_noise(self, content: str) -> float:
        """Check if content contains noise patterns."""
        for pattern in _NOISE_PATTERNS:
            if re.search(pattern, content):
                return 0.4
        return 0.0
