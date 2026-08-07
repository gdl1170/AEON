from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject


DOMAIN_PATTERNS: dict[str, list[str]] = {
    "linguistics": ["linguaggio", "lingua", "parola", "grammatica", "sintassi",
                    "semantica", "significato", "vocabolario", "language", "word",
                    "grammar", "syntax", "semantic", "meaning"],
    "mathematics": ["numero", "matematica", "algebra", "geometria", "calcolo",
                    "statistica", "logica", "equazione", "math", "number",
                    "algebra", "geometry", "equation", "logic"],
    "computer_science": ["computer", "software", "algoritmo", "dati", "rete",
                         "programmazione", "intelligenza", "calcolo", "algorithm",
                         "data", "software", "network", "programming"],
    "psychology": ["mente", "psicologia", "cognizione", "percezione", "memoria",
                   "apprendimento", "emozione", "coscienza", "mind", "psychology",
                   "cognition", "perception", "memory", "consciousness"],
    "philosophy": ["filosofia", "ontologia", "etica", "verità", "realtà",
                   "conoscenza", "ragione", "esistenza", "philosophy", "ontology",
                   "ethics", "truth", "reality", "knowledge"],
    "biology": ["biologia", "cellula", "dna", "gene", "evoluzione", "organismo",
                "specie", "vita", "biology", "cell", "dna", "gene", "evolution",
                "organism", "species"],
    "physics": ["fisica", "energia", "forza", "moto", "gravità", "atomo",
                "meccanica", "fisica quantistica", "physics", "energy", "force",
                "gravity", "atom", "quantum"],
    "neuroscience": ["neurone", "cervello", "sinapsi", "neuro", "corteccia",
                     "neural", "plasticità", "neuron", "brain", "synapse",
                     "neural", "plasticity", "cortex"],
    "literature": ["letteratura", "romanzo", "poesia", "libro", "scrittore",
                   "racconto", "letteratura", "literature", "novel", "poetry",
                   "book", "writer", "story"],
    "history": ["storia", "storico", "antico", "medievale", "moderno",
                "civilizzazione", "history", "historical", "ancient", "medieval",
                "civilization"],
}


class DomainClassifier:

    def __init__(self):
        self.default_domain: str = "general"
        self.confidence_threshold: float = 0.2

    def classify(self, obj: CognitiveObject) -> str:
        text = (obj.label + " " + " ".join(str(v) for v in obj.properties.values())).lower()
        scores: dict[str, float] = {}

        for domain, keywords in DOMAIN_PATTERNS.items():
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scores[domain] = score / max(len(keywords) * 0.3, 1)

        if obj.domain and obj.domain != "general":
            scores[obj.domain] = scores.get(obj.domain, 0) + 0.5

        if not scores:
            return self.default_domain

        best = max(scores, key=scores.get)
        return best if scores[best] >= self.confidence_threshold else self.default_domain

    def classify_all(self, objects: list[CognitiveObject]) -> dict[str, list[CognitiveObject]]:
        domains: dict[str, list[CognitiveObject]] = {}
        for obj in objects:
            dom = self.classify(obj)
            if dom not in domains:
                domains[dom] = []
            domains[dom].append(obj)
        return domains

    def domain_keywords(self, domain: str) -> list[str]:
        return DOMAIN_PATTERNS.get(domain, [])

    def known_domains(self) -> list[str]:
        return list(DOMAIN_PATTERNS.keys())
