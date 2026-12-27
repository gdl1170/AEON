from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from core.utils import safe_confidence

from .context_analyzer import ContextAnalyzer
from .models import RelevanceIntent, RelevanceScore

log = logging.getLogger("aeon")

# ── Source reliability scores ──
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

# ── Noise signatures (content patterns likely irrelevant to reasoning) ──
_NOISE_SIGNATURES: List[str] = [
    r"\bviola\b.*\bvioletto\b",
    r"\bvioletto\b.*\bviola\b",
    r"\bcolor[ei]\b.*\bviola\b",
    r"\bsostantivo\b",
    r"\bverbo\b.*\bconiuga",
    r"\bdeclinazion",
    r"\bgrammatica\b",
    r"\bscheda\s+grammaticale\b",
    r"\besercizi\s+di\s+grammatica\b",
    r"\bconsecutio\s+temporum\b",
    r"\bpreposizione\b",
    r"\barticolo\s+determinativo\b",
]


class RelevanceScorer:
    """Scores each retrieved item for relevance to the query.

    Uses five dimensions:
    - semantic_similarity (lexical overlap with query)
    - intent_match (matches query intent category)
    - topic_alignment (same domain as query)
    - source_quality (historical reliability of source)
    - contextual_fit (matches conversation context)
    - noise_penalty (penalizes known irrelevant patterns)
    """

    def __init__(self, context_analyzer: Optional[ContextAnalyzer] = None):
        self._analyzer = context_analyzer or ContextAnalyzer()

    def score(self, item: Any, query: str, query_signals: Dict,
              intent: RelevanceIntent = RelevanceIntent.UNKNOWN) -> RelevanceScore:
        score = RelevanceScore()
        content = getattr(item, 'content', '') or ''
        source = getattr(item, 'source', '') or ''
        item_conf = safe_confidence(getattr(item, 'confidence', 0.5))
        content_lower = content.lower()
        query_lower = query.lower().strip()

        # 1. Semantic similarity — lexical overlap
        score.semantic_similarity = self._compute_semantic_similarity(
            content_lower, query_lower, query_signals.get("keywords", []))

        # 2. Intent match
        q_intent = query_signals.get("intent", RelevanceIntent.UNKNOWN)
        score.intent_match = self._compute_intent_match(
            content_lower, q_intent, intent)

        # 3. Topic alignment
        q_topic = query_signals.get("topic", "")
        score.topic_alignment = self._compute_topic_alignment(
            content_lower, q_topic)

        # 4. Source quality
        score.source_quality = self._compute_source_quality(source, item_conf)

        # 5. Contextual fit
        score.contextual_fit = self._compute_contextual_fit(
            content_lower, query_lower, query_signals)

        # 6. Noise penalty
        score.noise_penalty = self._detect_noise(content_lower)

        return score

    def _compute_semantic_similarity(self, content: str, query: str,
                                      keywords: List[str]) -> float:
        """Lexical overlap between content and query keywords."""
        if not keywords:
            query_words = set(re.findall(r'\b\w{3,}\b', query))
            keywords = list(query_words)

        if not keywords:
            return 0.5

        matches = sum(1 for kw in keywords if kw in content)
        ratio = matches / max(len(keywords), 1)

        return min(1.0, ratio * 1.5)

    def _compute_intent_match(self, content: str,
                               query_intent: RelevanceIntent,
                               item_intent: RelevanceIntent = RelevanceIntent.UNKNOWN) -> float:
        """How well the content matches the query's intent.

        Different intents favor different content patterns:
        - metacognition: belief, evidence, revision, change
        - explanation: how it works, mechanism, process
        """
        if query_intent == RelevanceIntent.UNKNOWN:
            return 0.5

        intent_signals: Dict[RelevanceIntent, List[str]] = {
            RelevanceIntent.METACOGNITION: [
                "convinzione", "credenza", "belief", "evidenza", "evidence",
                "revisione", "revision", "cambiamento", "change",
                "opinione", "opinion", "punto di vista", "perspective",
                "decisione", "decision", "dubbio", "doubt",
            ],
            RelevanceIntent.EXPLANATION: [
                "funziona", "works", "meccanismo", "mechanism",
                "processo", "process", "procedura", "procedure",
                "componente", "component", "parte", "part",
            ],
            RelevanceIntent.DEFINITION: [
                "è un", "è una", "is a", "is an", "definizione", "definition",
                "significa", "means", "indica", "refers",
            ],
            RelevanceIntent.REASONING: [
                "quindi", "therefore", "perché", "because", "causa", "cause",
                "effetto", "effect", "conseguenza", "consequence",
            ],
            RelevanceIntent.COMPARISON: [
                "simile", "similar", "diverso", "different", "confronto",
                "comparison", "entrambi", "both", "invece", "whereas",
            ],
            RelevanceIntent.COUNT: [
                "contiene", "contains", "elementi", "elements",
                "numero", "number", "totale", "total",
            ],
            RelevanceIntent.LIST: [
                "elenco", "list", "sono", "are", "include", "includes",
            ],
            RelevanceIntent.REFLECTION: [
                "riflessione", "reflection", "considerazione", "consideration",
                "consapevolezza", "awareness", "apprendimento", "learning",
            ],
            RelevanceIntent.GENERAL: [
                "concetto", "concept", "idea", "informazione", "information",
            ],
        }

        signals = intent_signals.get(query_intent, [])
        if not signals:
            return 0.5

        matches = sum(1 for s in signals if s in content)
        if matches == 0:
            return 0.1

        return min(1.0, 0.2 + matches * 0.15)

    def _compute_topic_alignment(self, content: str, query_topic: str) -> float:
        """Check if content belongs to the same topic domain as the query."""
        if not query_topic:
            return 0.5

        from .context_analyzer import _TOPIC_SIGNATURES
        topic_keywords = _TOPIC_SIGNATURES.get(query_topic, [])

        if not topic_keywords:
            return 0.5

        matches = sum(1 for kw in topic_keywords if kw in content)
        if matches == 0:
            return 0.1

        return min(1.0, 0.2 + matches * 0.2)

    def _compute_source_quality(self, source: str, confidence: float) -> float:
        """Score based on source reliability."""
        source_score = _SOURCE_RELIABILITY.get(source.lower(), 0.5)
        return min(1.0, (source_score + confidence) / 2)

    def _compute_contextual_fit(self, content: str, query: str,
                                 query_signals: Dict) -> float:
        """Score how well the content fits the query context."""
        keywords = query_signals.get("keywords", [])
        if not keywords:
            return 0.5

        # Check if any key concept from query appears in content
        key_concepts = [k for k in keywords if len(k) > 2]
        if not key_concepts:
            return 0.5

        matches = sum(1 for kc in key_concepts if kc in content)
        if matches == 0:
            return 0.2

        return min(1.0, 0.3 + matches * 0.2)

    def _detect_noise(self, content: str) -> float:
        """Detect if content contains noise patterns."""
        penalty = 0.0
        for pattern in _NOISE_SIGNATURES:
            if re.search(pattern, content):
                penalty += 0.4
        return min(1.0, penalty)
