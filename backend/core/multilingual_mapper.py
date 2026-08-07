from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from models.language_models import MultilingualMapping


@dataclass
class MultilingualMapperState:
    languages: List[str] = field(default_factory=lambda: ["it", "en"])
    total_mappings: int = 0
    avg_confidence: float = 0.7
    concept_count: int = 0
    last_sync: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "languages": self.languages,
            "total_mappings": self.total_mappings,
            "avg_confidence": round(self.avg_confidence, 3),
            "concept_count": self.concept_count,
        }


class MultilingualMapper:
    """
    Multilinguismo concettuale: il concetto e centrale,
    le parole sono rappresentazioni linguistiche.

             CONCEPT
           /    |    \
      cane    dog    chien
    """

    def __init__(self):
        self.state = MultilingualMapperState()
        self.concept_central: Dict[str, Dict[str, str]] = {}
        self.mappings: List[MultilingualMapping] = []

    def add_mapping(self, concept_id: str, language: str, word: str,
                    confidence: float = 0.5) -> None:
        if concept_id not in self.concept_central:
            self.concept_central[concept_id] = {}
        self.concept_central[concept_id][language] = word
        if language not in self.state.languages:
            self.state.languages.append(language)
        self.state.total_mappings = sum(len(v) for v in self.concept_central.values())
        self.state.concept_count = len(self.concept_central)
        confs = [m.confidence for m in self.mappings] if self.mappings else [confidence]
        self.state.avg_confidence = float(sum(confs) / len(confs))

    def add_mapping_pair(self, concept_id: str,
                          lang_a: str, word_a: str,
                          lang_b: str, word_b: str,
                          confidence: float = 0.7) -> None:
        self.add_mapping(concept_id, lang_a, word_a, confidence)
        self.add_mapping(concept_id, lang_b, word_b, confidence)
        mapping = MultilingualMapping(
            concept_id=concept_id,
            language_a=lang_a, word_a=word_a,
            language_b=lang_b, word_b=word_b,
            confidence=confidence,
        )
        self.mappings.append(mapping)

    def get_word(self, concept_id: str, language: str) -> Optional[str]:
        if concept_id in self.concept_central:
            return self.concept_central[concept_id].get(language)
        return None

    def get_concept(self, word: str, language: str) -> Optional[str]:
        for cid, langs in self.concept_central.items():
            if langs.get(language, "").lower() == word.lower():
                return cid
        return None

    def translate(self, word: str, from_lang: str, to_lang: str) -> Optional[str]:
        cid = self.get_concept(word, from_lang)
        if cid:
            return self.get_word(cid, to_lang)
        return None

    def get_all_for_concept(self, concept_id: str) -> Dict[str, str]:
        return self.concept_central.get(concept_id, {})

    def get_state(self) -> Dict:
        return self.state.to_dict()

    def to_dict(self) -> Dict:
        mappings_list = [
            {
                "concept_id": cid,
                "words": langs,
            }
            for cid, langs in self.concept_central.items()
        ]
        return {
            "state": self.state.to_dict(),
            "concept_map": mappings_list[:100],
            "mappings_count": len(mappings_list),
        }