from __future__ import annotations
import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional
from .document_processor import DocumentFragment
from .knowledge_models import SourceMetadata
from ..models.cognitive_object import CognitiveObject, ObjectType, SourceInfo


@dataclass
class CandidateConcept:
    label: str = ""
    object_type: ObjectType = ObjectType.CONCEPT
    confidence: float = 0.5
    importance: float = 0.3
    domain: str = ""
    context: str = ""
    fragment_id: str = ""
    properties: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "type": self.object_type.value,
            "confidence": self.confidence,
            "importance": self.importance,
            "domain": self.domain,
            "context": self.context[:100],
            "fragment_id": self.fragment_id,
        }


STOP_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
    "del", "della", "dei", "degli", "delle", "di", "da",
    "a", "al", "alla", "ai", "agli", "alle", "in", "nel",
    "nella", "nei", "negli", "nelle", "con", "che", "e", "è",
    "non", "si", "ha", "ho", "hanno", "sono", "era", "per",
    "the", "a", "an", "of", "in", "on", "at", "to", "for",
    "with", "and", "or", "is", "are", "was", "were", "have",
    "has", "had", "this", "that", "these", "those", "it",
}

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "psychology": ["mente", "cervello", "coscienza", "percezione", "memoria",
                   "apprendimento", "emozione", "cognizione", "mind", "brain",
                   "consciousness", "perception", "memory", "learning"],
    "philosophy": ["ontologia", "epistemologia", "metafisica", "etica",
                   "ragione", "verità", "realtà", "ontology", "epistemology",
                   "metaphysics", "ethics", "truth"],
    "computer_science": ["algoritmo", "rete", "dato", "software", "intelligenza",
                         "calcolo", "algorithm", "network", "data", "software",
                         "intelligence", "computation"],
    "linguistics": ["linguaggio", "grammatica", "sintassi", "semantica",
                    "parola", "lingua", "language", "grammar", "syntax",
                    "semantics", "word"],
    "biology": ["cellula", "dna", "gene", "evoluzione", "organismo",
                "specie", "cell", "dna", "gene", "evolution", "organism"],
}


class ConceptExtractor:

    def __init__(self):
        self.min_confidence: float = 0.2
        self.max_candidates_per_fragment: int = 10

    def extract(self, fragment: DocumentFragment, source_meta: SourceMetadata) -> list[CandidateConcept]:
        candidates: list[CandidateConcept] = []
        text = fragment.text

        phrases = self._extract_phrases(text)
        for phrase in phrases:
            candidate = CandidateConcept(
                label=phrase,
                object_type=ObjectType.CONCEPT,
                confidence=min(0.8, 0.3 + len(phrase.split()) * 0.05),
                importance=0.3,
                domain=self._detect_domain(text, phrase),
                context=text[:200],
                fragment_id=fragment.fragment_id,
                properties={"source_type": source_meta.source_type.value, "reliability": source_meta.reliability},
            )
            candidates.append(candidate)

        facts = self._extract_facts(text)
        for fact_label, fact_props in facts:
            candidate = CandidateConcept(
                label=fact_label,
                object_type=ObjectType.FACT,
                confidence=fact_props.get("confidence", 0.5),
                importance=0.4,
                domain=self._detect_domain(text, fact_label),
                context=text[:200],
                fragment_id=fragment.fragment_id,
                properties=fact_props,
            )
            candidates.append(candidate)

        candidates = [c for c in candidates if c.confidence >= self.min_confidence]
        candidates.sort(key=lambda x: x.confidence, reverse=True)

        return candidates[:self.max_candidates_per_fragment]

    def _extract_phrases(self, text: str) -> list[str]:
        text_lower = text.lower()
        sentences = re.split(r'[.!?]+', text_lower)
        phrases = set()

        for sentence in sentences:
            words = sentence.split()
            words = [w.strip(",;:()\"'") for w in words if w.strip(",;:()\"'") not in STOP_WORDS and len(w.strip(",;:()\"'")) > 2]

            for i in range(len(words) - 1):
                bigram = f"{words[i]} {words[i + 1]}"
                if len(bigram) > 5:
                    phrases.add(bigram)

            for i in range(len(words) - 2):
                trigram = f"{words[i]} {words[i + 1]} {words[i + 2]}"
                if len(trigram) > 8:
                    phrases.add(trigram)

        return list(phrases)

    def _extract_facts(self, text: str) -> list[tuple[str, dict]]:
        facts = []
        patterns = [
            (r"(?:is|è|sono|are)\s+(\w+(?:\s+\w+){0,3})\s+(?:defined|considerato|considered|un|una|a|an)?\s*(\w+(?:\s+\w+){0,2})", 0.6),
            (r"(?:consiste|consists|significa|means)\s+(?:in|di|of)?\s+(\w+(?:\s+\w+){0,4})", 0.5),
            (r"(\w+(?:\s+\w+){0,2})\s+(?:è un|è una|is a|is an)\s+(\w+(?:\s+\w+){0,2})", 0.7),
        ]
        for pattern, base_conf in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                if isinstance(match, tuple):
                    label = " ".join(match)
                else:
                    label = match
                facts.append((label, {"confidence": base_conf, "pattern": "extracted"}))
        return facts

    def _detect_domain(self, text: str, phrase: str) -> str:
        combined = (text + " " + phrase).lower()
        scores = {}
        for domain, keywords in DOMAIN_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in combined)
            if score > 0:
                scores[domain] = score
        if scores:
            return max(scores, key=scores.get)
        return "general"
