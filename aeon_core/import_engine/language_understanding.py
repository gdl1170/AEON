from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class LanguageUnderstandingResult:
    sentences: List[str] = field(default_factory=list)
    tokens: List[str] = field(default_factory=list)
    entities: List[Dict[str, str]] = field(default_factory=list)
    language: str = "it"
    sentence_count: int = 0
    word_count: int = 0
    avg_confidence: float = 0.5


class LanguageUnderstanding:
    def __init__(self):
        self.min_word_length: int = 2
        self.max_word_length: int = 100

    def process(self, text: str) -> LanguageUnderstandingResult:
        result = LanguageUnderstandingResult()

        if not text or not text.strip():
            return result

        sentences = self._split_sentences(text)
        result.sentences = sentences
        result.sentence_count = len(sentences)

        tokens = self._tokenize(text)
        result.tokens = tokens
        result.word_count = len(tokens)

        entities = self._extract_entities(text)
        result.entities = entities

        language = self._detect_language(text)
        result.language = language

        result.avg_confidence = min(0.9, 0.3 + len(tokens) * 0.001)

        return result

    def _split_sentences(self, text: str) -> List[str]:
        text = re.sub(r"\s+", " ", text).strip()
        sentences = re.split(r"(?<=[.!?])\s+", text)
        return [s.strip() for s in sentences if len(s.strip()) > self.min_word_length]

    def _tokenize(self, text: str) -> List[str]:
        text = re.sub(r"[^\w\s'àáèéìíòóùúÀÁÈÉÌÍÒÓÙÚ]", " ", text)
        tokens = text.split()
        return [t for t in tokens if self.min_word_length <= len(t) <= self.max_word_length]

    def _extract_entities(self, text: str) -> List[Dict[str, str]]:
        entities: List[Dict[str, str]] = []

        capitalized = re.findall(r"\b[A-Z][a-zà-ú]+\b", text)
        seen = set()
        for ent in capitalized:
            if ent.lower() not in seen and len(ent) > 1:
                seen.add(ent.lower())
                entities.append({"text": ent, "type": "NOUN"})

        acronyms = re.findall(r"\b[A-Z]{2,}\b", text)
        for acr in acronyms:
            entities.append({"text": acr, "type": "ACRONYM"})

        numbers = re.findall(r"\b\d+(?:[.,]\d+)+\b", text)
        for num in numbers:
            entities.append({"text": num, "type": "NUMERIC"})

        return entities

    def _detect_language(self, text: str) -> str:
        italian_stopwords = {
            "il", "lo", "la", "gli", "le", "un", "uno", "una", "del", "della",
            "di", "che", "è", "sono", "ha", "ho", "hai", "con", "su", "per",
            "tra", "fra", "e", "o", "ma", "se", "come", "più", "da", "dai",
            "dagli", "dalle", "nel", "nella", "negli", "nelle", "sul", "sulla",
        }
        english_stopwords = {
            "the", "a", "an", "is", "are", "was", "were", "be", "been",
            "have", "has", "had", "do", "does", "did", "will", "would",
            "shall", "should", "may", "might", "can", "could", "of", "in",
            "on", "at", "to", "for", "with", "by", "from", "as", "into",
            "through", "during", "before", "after", "and", "but", "or",
            "if", "because", "so", "than", "that", "this", "these", "those",
        }
        tokens_lower = set(t.lower() for t in self._tokenize(text))
        it_count = len(tokens_lower & italian_stopwords)
        en_count = len(tokens_lower & english_stopwords)
        if it_count > en_count:
            return "it"
        return "en"
