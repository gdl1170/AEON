"""Query Normalizer: normalizes queries before gap detection and reasoning.

Handles:
- Italian/English stop-word removal
- Grammar fragment normalization
- Self-query detection
- Concept extraction from normalized form
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple


STOPWORDS_IT = {
    "cosa", "come", "quando", "dove", "perche", "chi", "quali", "qual",
    "qualche", "quale", "quanto", "quanta", "quanti", "quante",
    "sai", "puoi", "dimmi", "spiega", "racconta", "conosci",
    "informazioni", "informazione", "dettagli", "dettaglio",
    "the", "what", "how", "when", "where", "why", "who", "which",
    "tell", "explain", "describe", "know", "about", "can",
    "di", "del", "della", "dei", "delle", "degli", "allo", "alla",
    "ai", "alle", "agli", "dal", "dalla", "dai", "dalle", "dagli",
    "nel", "nella", "nei", "nelle", "negli",
    "un", "una", "uno", "il", "lo", "la", "le", "i", "gli",
    "e", "ee", "ha", "hai", "sono", "che", "non", "su", "per", "con",
    "ma", "anche", "come", "gia", "ancora", "se", "o", "ed",
    "adesso", "ora", "poi", "dopo", "prima", "oggi", "ieri",
    "molto", "poco", "tanto", "troppo", "abbastanza",
    "questo", "questa", "quello", "quella", "questi", "quelle",
    "io", "tu", "lui", "lei", "noi", "voi", "loro",
    "mio", "tuo", "suo", "nostro", "vostro",
    "fare", "dire", "andare", "venire", "dare", "stare",
    "essere", "avere", "potere", "dovere", "volere",
    "sempre", "mai", "solo", "proprio", "tutto", "niente",
    "bene", "male", "meglio", "peggio",
}

STOPWORDS_EN = {
    "what", "how", "when", "where", "why", "who", "which",
    "tell", "explain", "describe", "know", "about", "can",
    "the", "a", "an", "is", "are", "was", "were", "be", "been",
    "do", "does", "did", "have", "has", "had",
    "i", "you", "he", "she", "it", "we", "they",
    "my", "your", "his", "her", "its", "our", "their",
    "this", "that", "these", "those",
    "and", "or", "but", "not", "no", "yes",
    "in", "on", "at", "to", "for", "of", "with", "by",
    "from", "into", "about", "like", "as",
    "very", "much", "more", "most", "some", "any",
    "all", "every", "each", "both", "few",
    "if", "then", "else", "so", "than",
}

ALL_STOPWORDS = STOPWORDS_IT | STOPWORDS_EN


class QueryNormalizer:
    """Normalizes queries for better concept extraction and gap detection."""

    SELF_INDICATORS = {
        "aeon", " sistema", "network", "rete", "neurone", "neuroni",
        "evolutiv", "cognitiv", "capacit", "memoria interna",
        "stato interno", "self", "tuoi", "tue", "tuo",
        "imparando", "apprendimento", "funzionamento",
    }

    def normalize(self, query: str) -> Tuple[str, List[str], bool]:
        normalized = query.lower().strip()
        normalized = re.sub(r"[^\w\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()

        is_self_query = self._detect_self_query(normalized)

        words = normalized.split()
        content_words = [w for w in words if w not in ALL_STOPWORDS and len(w) > 2]

        return normalized, content_words, is_self_query

    def extract_core_concept(self, query: str) -> str:
        _, content_words, _ = self.normalize(query)
        if content_words:
            return "_".join(content_words[:4])
        return query.lower().strip()[:50]

    def _detect_self_query(self, normalized: str) -> bool:
        for indicator in self.SELF_INDICATORS:
            if indicator in normalized:
                return True
        if any(w in normalized for w in ["aeon", "stesso", "self", "tuoi", "tue"]):
            return True
        return False

    def normalize_for_gap_detection(
        self, query: str, available_concepts: Optional[List[str]] = None
    ) -> List[str]:
        _, content_words, _ = self.normalize(query)

        if not content_words:
            return []

        if available_concepts:
            gaps = []
            for word in content_words:
                found = False
                for concept in available_concepts:
                    if word in concept.lower() or concept.lower() in word:
                        found = True
                        break
                if not found:
                    gaps.append(word)
            return gaps

        return content_words
