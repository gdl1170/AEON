from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import islice
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class ExtractedConcept:
    label: str = ""
    domain: str = "general"
    confidence: float = 0.5
    frequency: int = 1
    sentences: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "domain": self.domain,
            "confidence": self.confidence,
            "frequency": self.frequency,
        }


@dataclass
class ExtractedRelation:
    subject: str = ""
    predicate: str = ""
    object: str = ""
    confidence: float = 0.5
    source_sentence: str = ""

    def to_dict(self) -> dict:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "confidence": self.confidence,
        }


@dataclass
class ExtractedAttribute:
    entity: str = ""
    attribute: str = ""
    value: str = ""
    confidence: float = 0.5


@dataclass
class ConceptExtractionResult:
    concepts: List[ExtractedConcept] = field(default_factory=list)
    relations: List[ExtractedRelation] = field(default_factory=list)
    attributes: List[ExtractedAttribute] = field(default_factory=list)
    domain: str = "general"


class ConceptExtractor:
    def __init__(self):
        self.min_concept_freq: int = 1
        self.domain_keywords: Dict[str, Set[str]] = {
            "scienza": {"fisica", "chimica", "biologia", "esperimento", "teoria", "laboratorio", "molecola", "atomo", "gene", "cellula", "energia", "fotosintesi", "dna", "proteina", "enzima", "reazione", "elettrone", "protone", "neutrone"},
            "matematica": {"numero", "equazione", "funzione", "teorema", "calcolo", "algebra", "geometria", "derivata", "integrale", "matrice", "vettore", "probabilità"},
            "informatica": {"algoritmo", "dato", "software", "rete", "programma", "codice", "computer", "linguaggio", "database", "server", "api", "framework", "neural"},
            "filosofia": {"essere", "conoscenza", "verità", "etica", "mente", "coscienza", "ragione", "esperienza", "realtà", "concetto", "giudizio"},
            "psicologia": {"comportamento", "cognizione", "percezione", "memoria", "emozione", "apprendimento", "motivazione", "personalità"},
            "linguistica": {"lingua", "parola", "sintassi", "grammatica", "significato", "suono", "segno", "linguaggio", "semantica"},
        }

    def extract(self, text: str, sentences: List[str]) -> ConceptExtractionResult:
        result = ConceptExtractionResult()

        concepts = self._extract_concepts(text, sentences)
        result.concepts = concepts

        relations = self._extract_relations(sentences, concepts)
        result.relations = relations

        attributes = self._extract_attributes(sentences, concepts)
        result.attributes = attributes

        domain = self._detect_domain(text, concepts)
        result.domain = domain

        return result

    def _extract_concepts(self, text: str, sentences: List[str]) -> List[ExtractedConcept]:
        raw_text = text.lower()
        candidates: Dict[str, Dict] = {}

        bigrams = re.findall(r"\b([A-Za-zà-ú]+)\s+([A-Za-zà-ú]+)\b", text)
        for w1, w2 in bigrams:
            phrase = f"{w1} {w2}"
            if len(w1) > 2 and len(w2) > 2:
                candidates[phrase.lower()] = {
                    "label": phrase, "frequency": candidates.get(phrase.lower(), {}).get("frequency", 0) + 1
                }

        trigrams = re.findall(r"\b([A-Za-zà-ú]+)\s+([A-Za-zà-ú]+)\s+([A-Za-zà-ú]+)\b", text)
        for words in trigrams:
            phrase = " ".join(words)
            if all(len(w) > 2 for w in words):
                candidates[phrase.lower()] = {
                    "label": phrase, "frequency": candidates.get(phrase.lower(), {}).get("frequency", 0) + 1
                }

        capitalized = re.findall(r"\b[A-Z][a-zà-ú]+(?:\s+[A-Z][a-zà-ú]+)*\b", text)
        for phrase in capitalized:
            if len(phrase) > 3:
                candidates[phrase.lower()] = {
                    "label": phrase, "frequency": candidates.get(phrase.lower(), {}).get("frequency", 0) + 1
                }

        concepts = []
        for key, info in candidates.items():
            if info["frequency"] >= self.min_concept_freq:
                domain = self._detect_domain_for_concept(info["label"])
                confidence = min(0.95, 0.3 + 0.1 * info["frequency"])
                concepts.append(ExtractedConcept(
                    label=info["label"],
                    domain=domain,
                    confidence=confidence,
                    frequency=info["frequency"],
                ))

        concepts.sort(key=lambda c: c.frequency, reverse=True)
        concepts = concepts[:50]
        # Only for the concepts kept: on a book this was minutes of work, thrown away.
        lowered = [s.lower() for s in sentences]
        for concept in concepts:
            label = concept.label.lower()
            hits = (s for s, low in zip(sentences, lowered) if label in low)
            concept.sentences = list(islice(hits, 3))
        return concepts

    def _extract_relations(self, sentences: List[str], concepts: List[ExtractedConcept]) -> List[ExtractedRelation]:
        relations: List[ExtractedRelation] = []
        concept_labels = set(c.label.lower() for c in concepts)

        relation_patterns = [
            (r"\b(.+?)\s+(?:è|sono|siamo)\s+(.+?)\b", "IS_A"),
            (r"\b(.+?)\s+(?:ha|hanno|possiede|contiene)\s+(.+?)\b", "HAS"),
            (r"\b(.+?)\s+(?:usa|utilizza|impiega)\s+(.+?)\b", "USES"),
            (r"\b(.+?)\s+(?:produce|genera|crea)\s+(.+?)\b", "PRODUCES"),
            (r"\b(.+?)\s+(?:causa|provoca|porta a)\s+(.+?)\b", "CAUSES"),
            (r"\b(.+?)\s+(?:trasforma|converte|modifica)\s+(.+?)\b", "TRANSFORMS"),
            (r"\b(.+?)\s+(?:fa parte di|appartiene a)\s+(.+?)\b", "PART_OF"),
            (r"\b(.+?)\s+(?:dipende da)\s+(.+?)\b", "DEPENDS_ON"),
            (r"\b(.+?)\s+(?:è composto da|consiste in)\s+(.+?)\b", "COMPOSED_OF"),
        ]

        for sentence in sentences:
            for pattern, predicate in relation_patterns:
                matches = re.findall(pattern, sentence, re.IGNORECASE)
                for subj, obj in matches:
                    subj = subj.strip()
                    obj = obj.strip()
                    if len(subj) > 2 and len(obj) > 2:
                        relations.append(ExtractedRelation(
                            subject=subj,
                            predicate=predicate,
                            object=obj,
                            confidence=0.6,
                            source_sentence=sentence,
                        ))

        verb_pattern = re.compile(r"\b(.+?)\s+(?:è|era|sono|erano|viene|vengono|può|possono)\s+(.+?)\s+(?:da|con|per|in|di)\s+(.+?)\b", re.IGNORECASE)
        for sentence in sentences:
            m = verb_pattern.search(sentence)
            if m:
                subj, verb, obj = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
                if len(subj) > 2 and len(obj) > 2:
                    relations.append(ExtractedRelation(
                        subject=subj,
                        predicate=verb.upper(),
                        object=obj,
                        confidence=0.4,
                        source_sentence=sentence,
                    ))

        seen = set()
        unique_relations = []
        for r in relations:
            key = (r.subject.lower(), r.predicate, r.object.lower())
            if key not in seen:
                seen.add(key)
                unique_relations.append(r)
        return unique_relations[:30]

    def _extract_attributes(self, sentences: List[str], concepts: List[ExtractedConcept]) -> List[ExtractedAttribute]:
        attributes: List[ExtractedAttribute] = []
        concept_labels = set(c.label.lower() for c in concepts)

        attr_patterns = [
            (r"\b(.+?)\s+(?:ha|hanno)\s+(?:una\s+|un\s+)?([a-zà-ú]+)\s+(.+?)\b", "value"),
            (r"\b(.+?)\s+(?:è|sono)\s+(.+?)\b", "is"),
        ]

        for sentence in sentences:
            for pattern, mode in attr_patterns:
                matches = re.findall(pattern, sentence, re.IGNORECASE)
                for match in matches:
                    entity = match[0].strip()
                    attr = match[1].strip() if mode == "is" else match[1].strip()
                    value = match[2].strip() if mode == "value" else ""
                    if entity.lower() in concept_labels or any(c.lower() in entity.lower() for c in concept_labels):
                        attributes.append(ExtractedAttribute(
                            entity=entity,
                            attribute=attr,
                            value=value,
                            confidence=0.5,
                        ))

        return attributes[:20]

    def _detect_domain(self, text: str, concepts: List[ExtractedConcept]) -> str:
        text_lower = text.lower()
        scores: Dict[str, int] = {}
        for domain, keywords in self.domain_keywords.items():
            score = sum(1 for kw in keywords if kw in text_lower)
            for c in concepts:
                if c.domain == domain:
                    score += c.frequency
            if score > 0:
                scores[domain] = score
        if not scores:
            return "general"
        return max(scores, key=scores.get)

    def _detect_domain_for_concept(self, label: str) -> str:
        label_lower = label.lower()
        for domain, keywords in self.domain_keywords.items():
            if any(kw in label_lower for kw in keywords):
                return domain
        return "general"
