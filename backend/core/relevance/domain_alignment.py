from __future__ import annotations

import logging
import re
from typing import Dict, List, Tuple

from core.error_handling import log_silent_error
from core.relevance.models import AlignmentScore

log = logging.getLogger("aeon")

_DOMAIN_KEYWORDS: Dict[str, List[str]] = {
    "astronomy": [
        "sole", "luna", "stella", "pianeta", "orbita", "galassia", "universo",
        "sistema solare", "marte", "giove", "saturno", "venere", "mercurio",
        "nettuno", "urano", "asteroide", "cometa", "meteorite", "costellazione",
        "telescopio", "spazio", "cosmo", "astronomia", "planet", "star", "galaxy",
        "solar", "orbit", "asteroid", "comet", "constellation", "telescope",
        "sun", "moon", "earth", "mars", "jupiter", "saturn", "venus", "mercury",
        "neptune", "uranus", "pluto",
        # Keywords match whole words, so the inflected forms a domain text
        # actually uses are part of the lexicon instead of being found by
        # substring (the substring rule is what read "startup" as "star").
        "stelle", "pianeti", "orbite", "orbitano", "galassie", "comete",
        "asteroidi", "meteoriti", "costellazioni",
    ],
    "technology": [
        "computer", "software", "hardware", "algoritmo", "programmazione",
        "database", "server", "protocollo", "tcp", "ip", "http", "socket",
        "ethernet", "arp", "dns", "router", "switch", "packet", "pacchetto",
        "bit", "byte", "memoria", "processore", "cpu", "gpu",
        "network", "protocol", "algorithm", "programming",
        "data", "api", "rest", "lan", "wan", "broadband",
    ],
    "artificial_intelligence": [
        "rete neurale", "intelligenza artificiale", "machine learning",
        "deep learning", "neural network", "artificial intelligence",
        "apprendimento automatico", "reti neurali", "rete neuronale",
        "reti neuronali", "algoritmo genetico", "reinforcement learning",
        "natural language processing", "computer vision", "nlp",
        "large language model", "llm", "transformer", "bert", "gpt",
        "ragionamento automatico", "sistema esperto", "knowledge graph",
        "reti neurali artificiali", "perceptron", "backpropagation",
        "tensorflow", "pytorch", "rete neurale artificiale",
    ],
    "biology": [
        "dna", "rna", "cellula", "gene", "proteina", "organismo", "evoluzione",
        "specie", "ecosistema", "fotosintesi", "mitosi", "meiosi", "cromosoma",
        "enzima", "batterio", "virus", "tessuto", "organo", "biologia",
        "cell", "gene", "protein", "organism", "evolution", "species",
        "ecosystem", "photosynthesis", "chromosome", "enzyme", "bacteria",
    ],
    "physics": [
        "forza", "energia", "moto", "gravità", "elettromagnetismo", "atomo",
        "particella", "quanto", "relatività", "termodinamica", "meccanica",
        "onda", "frequenza", "velocità", "accelerazione", "massa", "fisica",
        "force", "energy", "motion", "gravity", "electromagnetism", "atom",
        "particle", "quantum", "relativity", "thermodynamics", "mechanics",
        "wave", "frequency", "velocity", "acceleration", "mass", "physics",
    ],
    "chemistry": [
        "elemento", "composto", "reazione", "molecola", "atomo", "legame",
        "acido", "base", "ph", "ossidazione", "riduzione", "catalizzatore",
        "soluzione", "gas", "liquido", "solido", "chimica", "tavola periodica",
        "element", "compound", "reaction", "molecule", "bond", "acid",
        "base", "oxidation", "reduction", "catalyst", "solution", "chemistry",
    ],
    "history": [
        "storia", "guerra", "rivoluzione", "impero", "civiltà", "secolo",
        "antico", "medioevo", "rinascimento", "storico", "battaglia",
        "history", "war", "revolution", "empire", "civilization", "century",
        "ancient", "medieval", "renaissance", "battle", "king", "queen",
    ],
    "geography": [
        "geografia", "continente", "oceano", "mare", "fiume", "montagna",
        "nazione", "capitale", "città", "popolazione", "clima", "cartografia",
        "geography", "continent", "ocean", "sea", "river", "mountain",
        "country", "capital", "city", "population", "climate", "map",
    ],
    "mathematics": [
        "numero", "equazione", "teorema", "funzione", "derivata", "integrale",
        "algebra", "geometria", "calcolo", "statistica", "probabilità",
        "matematica", "math", "number", "equation", "theorem", "function",
        "derivative", "integral", "algebra", "geometry", "calculus",
        "statistics", "probability", "matrix", "vector",
    ],
    "computer_science": [
        "programmazione", "algoritmo", "struttura dati", "complessità",
        "linguaggio", "compilatore", "sistema operativo", "rete",
        "programming", "algorithm", "data structure", "complexity",
        "language", "compiler", "operating system", "network", "tcp/ip",
        "socket programming", "sorting", "graph", "tree", "hash",
    ],
    "general": [],
    "unknown": [],
}

_DOMAIN_ALIASES: Dict[str, str] = {
    "networking": "technology",
    "reti": "technology",
    "computer networks": "technology",
    "reti di calcolatori": "technology",
    "informatica": "computer_science",
    "scienza": "general",
    "science": "general",
    "ai": "artificial_intelligence",
    "ml": "artificial_intelligence",
    "deep learning": "artificial_intelligence",
}

# Letters that make a domain keyword part of a longer word. Keywords are words,
# not byte sequences: without this guard "startup" is astronomy ("star") and
# "equipaggio" is technology ("ip").
_WORD_CHARS = r"0-9a-zàèéìòù"
_KEYWORD_PATTERNS: Dict[str, "re.Pattern[str]"] = {}


def _keyword_in(keyword: str, text_lower: str) -> bool:
    """True when ``keyword`` occurs in ``text_lower`` on word boundaries."""
    pattern = _KEYWORD_PATTERNS.get(keyword)
    if pattern is None:
        pattern = re.compile(
            rf"(?<![{_WORD_CHARS}]){re.escape(keyword)}(?![{_WORD_CHARS}])"
        )
        _KEYWORD_PATTERNS[keyword] = pattern
    return pattern.search(text_lower) is not None


class DomainAlignment:
    def __init__(self, ontology=None, knowledge_graph=None):
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph

    def classify(self, text: str) -> Tuple[str, float]:
        text_lower = text.lower()
        best_domain = "unknown"
        best_score = 0.0

        for domain, keywords in _DOMAIN_KEYWORDS.items():
            score = 0.0
            matches = 0
            for kw in keywords:
                if _keyword_in(kw, text_lower):
                    matches += 1
                    score += 1.0
            if matches > 0:
                score = score / (matches + 2)
                if score > best_score:
                    best_score = score
                    best_domain = domain

        alias = _DOMAIN_ALIASES.get(text_lower.strip())
        if alias:
            best_domain = alias
            best_score = max(best_score, 0.6)

        if self._ontology and hasattr(self._ontology, 'classify_domain'):
            try:
                ont_domain, ont_conf = self._ontology.classify_domain(text)
                if ont_conf > best_score:
                    best_domain = str(ont_domain).lower()
                    best_score = ont_conf
            except Exception as exc:
                log_silent_error("domain_alignment", "internal", exc=exc)

        return best_domain, min(1.0, best_score)

    def align(self, query_domain: str, document_domain: str) -> AlignmentScore:
        qd = query_domain.lower().strip()
        dd = document_domain.lower().strip()

        if qd == dd:
            return AlignmentScore(score=1.0, compatible=True, explanation="same domain")

        compatible_pairs = {
            ("astronomy", "physics"): 0.6,
            ("physics", "astronomy"): 0.6,
            ("physics", "chemistry"): 0.5,
            ("chemistry", "physics"): 0.5,
            ("biology", "chemistry"): 0.4,
            ("chemistry", "biology"): 0.4,
            ("computer_science", "technology"): 0.7,
            ("technology", "computer_science"): 0.7,
            ("mathematics", "physics"): 0.5,
            ("physics", "mathematics"): 0.5,
            ("history", "geography"): 0.3,
            ("geography", "history"): 0.3,
            ("artificial_intelligence", "technology"): 0.5,
            ("technology", "artificial_intelligence"): 0.5,
            ("artificial_intelligence", "computer_science"): 0.7,
            ("computer_science", "artificial_intelligence"): 0.7,
        }

        if (qd, dd) in compatible_pairs:
            score = compatible_pairs[(qd, dd)]
            return AlignmentScore(
                score=score, compatible=True,
                explanation=f"related domain: {qd} ~ {dd}",
            )

        return AlignmentScore(
            score=0.0, compatible=False,
            explanation=f"domain mismatch: {qd} != {dd}",
        )

    def get_domains(self, text: str) -> List[str]:
        domains = []
        text_lower = text.lower()
        for domain, keywords in _DOMAIN_KEYWORDS.items():
            for kw in keywords:
                if _keyword_in(kw, text_lower):
                    if domain not in domains:
                        domains.append(domain)
                    break
        return domains[:5]
