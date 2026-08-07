from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple

from .models import RelevanceIntent

# ── Intent keyword maps ──

_METACOGNITION_KEYWORDS: List[str] = [
    "cambiare idea", "cambiamento", "revisione", "convinzione", "credenza",
    "metacognizione", "pensiero", "dubbio", "certezza", "prospettiva",
    "opinione", "punto di vista", "change your mind", "change mind",
    "belief", "revision", "conviction", "meta-cognition", "metacognition",
    "credi", "pensi", "ritieni", "riflessione", "consapevolezza",
]

_EXPLANATION_KEYWORDS: List[str] = [
    "come funziona", "come fa", "spiegami", "cos'è", "che cos'è",
    "descrivi", "definisci", "significa", "how does", "how it works",
    "explain", "describe", "define", "what is", "meaning of",
    "funziona", "funzionamento", "meccanismo", "processo",
]

_DEFINITION_KEYWORDS: List[str] = [
    "definisci", "definizione", "significato", "meaning", "definition",
    "cos'è", "cosa significa", "what does", "what is the meaning",
]

_REASONING_KEYWORDS: List[str] = [
    "perché", "perche", "why", "causa", "effetto", "quindi",
    "conseguenza", "motivo", "ragione", "reason", "cause", "effect",
    "therefore", "because", "since", "due to",
]

_COMPARISON_KEYWORDS: List[str] = [
    "confronta", "differenza", "simile", "diverso", "meglio", "peggio",
    "versus", "vs", "compare", "difference", "similar", "better", "worse",
]

_PLANNING_KEYWORDS: List[str] = [
    "piano", "pianifica", "strategia", "obiettivo", "goal", "plan",
    "progetto", "futuro", "next step", "dovrei", "consigli",
]

_CREATIVE_KEYWORDS: List[str] = [
    "crea", "immagina", "inventa", "storia", "racconto", "poesia",
    "create", "imagine", "invent", "story", "poem", "design a",
]

_LEARNING_KEYWORDS: List[str] = [
    "impara", "memorizza", "studia", "learn", "study", "memorize",
    "acquisisci", "conoscenza", "knowledge",
]

_REFLECTION_KEYWORDS: List[str] = [
    "rifletti", "ripensa", "valuta", "cosa ne pensi", "giudizio",
    "reflect", "evaluate", "what do you think", "consider",
]

_TOPIC_SIGNATURES: Dict[str, List[str]] = {
    "belief_revision": [
        "cambiare idea", "revisione", "convinzione", "credenza",
        "evidenza", "prova", "cambiamento", "change mind", "belief",
        "opinione", "punto di vista",
    ],
    "music_instruments": [
        "violino", "violin", "viola", "violoncello", "strumento",
        "musica", "music", "orchestra", "archetto",
    ],
    "grammar_language": [
        "grammatica", "grammar", "linguaggio", "language",
        "sostantivo", "verbo", "aggettivo", "noun", "verb",
        "viola", "violetto", "violinista",
    ],
    "astronomy": [
        "pianeta", "stella", "sistema solare", "galassia", "spazio",
        "planet", "star", "solar system", "galaxy", "space",
    ],
}


class ContextAnalyzer:
    """Analyzes query context to determine intent and topic domain.

    Extracts:
    - Query intent (metacognition, explanation, reasoning, etc.)
    - Topic domain (belief_revision, music_instruments, astronomy, etc.)
    - Key concepts and entities
    """

    _INTENT_PRIORITY = [
        (RelevanceIntent.REFLECTION, _REFLECTION_KEYWORDS),
        (RelevanceIntent.METACOGNITION, _METACOGNITION_KEYWORDS),
        (RelevanceIntent.PLANNING, _PLANNING_KEYWORDS),
        (RelevanceIntent.CREATIVE, _CREATIVE_KEYWORDS),
        (RelevanceIntent.LEARNING, _LEARNING_KEYWORDS),
        (RelevanceIntent.COMPARISON, _COMPARISON_KEYWORDS),
        (RelevanceIntent.REASONING, _REASONING_KEYWORDS),
        (RelevanceIntent.DEFINITION, _DEFINITION_KEYWORDS),
        (RelevanceIntent.EXPLANATION, _EXPLANATION_KEYWORDS),
    ]

    def analyze_intent(self, query: str) -> RelevanceIntent:
        """Classify the query into a relevance intent category."""
        query_lower = query.lower().strip()

        for intent, keywords in self._INTENT_PRIORITY:
            for kw in keywords:
                if kw in query_lower:
                    return intent

        return RelevanceIntent.GENERAL

    def analyze_topic(self, query: str) -> str:
        """Extract the topic domain from the query."""
        query_lower = query.lower().strip()

        best_topic = ""
        best_score = 0

        for topic, keywords in _TOPIC_SIGNATURES.items():
            score = 0
            for kw in keywords:
                if kw in query_lower:
                    # Penalize shorter keyword matches to avoid noise
                    weight = len(kw) / max(len(query_lower), 1)
                    score += 1.0 + weight
            if score > best_score:
                best_score = score
                best_topic = topic

        return best_topic

    def extract_topic_keywords(self, query: str) -> List[str]:
        """Extract key noun phrases from the query."""
        query_lower = query.lower().strip()
        stop_words = {
            "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
            "dei", "degli", "delle", "un", "uno", "una", "con", "su",
            "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
            "perche", "perché", "quale", "quali", "the", "a", "an", "is",
            "are", "was", "were", "do", "does", "did", "what", "which",
            "how", "where", "when", "why", "di", "a", "da", "in", "e",
            "è", "non", "se", "mi", "ti", "si", "ci", "vi", "ha", "hai",
            "ho", "hanno", "sono", "sia", "fosse", "era", "stato",
            "può", "puoi", "possiamo", "possono", "mi", "ti", "lo",
        }
        words = query_lower.split()
        keywords = []
        for w in words:
            clean = w.strip(".,!?;:()[]{}\"'")
            if len(clean) > 2 and clean not in stop_words:
                keywords.append(clean)
        return keywords[:10]

    def get_relevance_signals(self, query: str) -> Dict:
        """Return all signals for the query."""
        intent = self.analyze_intent(query)
        topic = self.analyze_topic(query)
        keywords = self.extract_topic_keywords(query)
        return {
            "intent": intent,
            "topic": topic,
            "keywords": keywords,
        }
