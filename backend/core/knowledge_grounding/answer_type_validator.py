from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .models import AnswerType, AnswerTypeValidation, GroundingDomain

# ── Domain keyword signatures ──
_DOMAIN_SIGNATURES: Dict[GroundingDomain, List[str]] = {
    GroundingDomain.ASTRONOMY: [
        "pianeta", "stella", "sistema solare", "galassia", "spazio",
        "satellite", "orbita", "sole", "luna", "mercurio", "venere",
        "terra", "marte", "giove", "saturno", "urano", "nettuno",
        "planet", "star", "solar system", "galaxy", "space",
        "satellite", "orbit", "sun", "moon", "astronomia",
    ],
    GroundingDomain.TECHNOLOGY: [
        "computer", "rete", "software", "hardware", "AI", "intelligenza artificiale",
        "algoritmo", "programma", "dato", "digitale", "internet", "web",
        "protocollo", "tcp", "ip", "arp", "http", "server", "client",
        "algorithm", "network", "digital", "communication",
        "llm", "chatbot", "machine learning", "deep learning",
        "riconoscimento", "traduzione", "speech",
    ],
    GroundingDomain.BIOLOGY: [
        "cellula", "dna", "gene", "proteina", "organismo", "specie",
        "evoluzione", "ecosistema", "biodiversità",
        "cell", "dna", "gene", "protein", "organism", "species",
    ],
    GroundingDomain.PHYSICS: [
        "forza", "energia", "moto", "gravità", "relatività",
        "fisica", "atomo", "particella", "meccanica",
        "force", "energy", "motion", "gravity", "physics",
    ],
    GroundingDomain.METACOGNITION: [
        "convinzione", "credenza", "cambiare idea", "revisione", "metacognizione",
        "pensiero", "dubbio", "certezza", "prospettiva", "opinione",
        "belief", "change mind", "revision", "metacognition",
    ],
    GroundingDomain.LANGUAGE: [
        "grammatica", "lingua", "parola", "verbo", "sostantivo",
        "aggettivo", "dizionario", "vocabolario",
        "grammar", "language", "word", "dictionary",
    ],
    GroundingDomain.MUSIC: [
        "violino", "viola", "musica", "strumento", "orchestra",
        "melodia", "armonia", "nota", "violin", "music",
    ],
    GroundingDomain.PSYCHOLOGY: [
        "mente", "cervello", "comportamento", "emozione", "cognizione",
        "percezione", "memoria", "apprendimento",
        "mind", "brain", "behavior", "emotion", "cognition",
    ],
}

# ── Answer type patterns ──
_NUMBER_QUESTION_PATTERNS: List[str] = [
    r"quanti\s+\w+(?:\s+\w+)*\s+(ha|contiene|ci\s+sono)",
    r"quante\s+\w+(?:\s+\w+)*\s+(ha|contiene|ci\s+sono)",
    r"how\s+many\s+\w+\s+(does|are|is)",
    r"quanto\s+[èe]\s+(grande|lontano|lungo|pesa)",
    r"how\s+(far|big|large|small|long|many|much)",
    r"quale\s+[èe]\s+la\s+(distanza|dimensione|massa)",
]

_DEFINITION_QUESTION_PATTERNS: List[str] = [
    r"cos'[èe]\s+(il|la|lo|l'|un|una)",
    r"cos'[èe]\s+\w{2,}",
    r"che\s+cos'[èe]\s+(il|la|lo|l')",
    r"definisci",
    r"what\s+is\s+(a|an|the)",
    r"define",
    r"meaning\s+of",
]

_EXPLANATION_QUESTION_PATTERNS: List[str] = [
    r"come\s+funziona",
    r"come\s+fa",
    r"spiegami",
    r"raccontami",
    r"parlami",
    r"cosa\s+ti\s+(farebbe|fa|rende)",
    r"perch[èée]",
    r"how\s+(does|is|are)",
    r"explain",
    r"why\s+(does|is|are|do|did)",
]

_LIST_QUESTION_PATTERNS: List[str] = [
    r"quali\s+sono",
    r"elenca",
    r"lista\s+(di|dei|delle)",
    r"list\s+(of|the)",
    r"what\s+are\s+(the|all)",
]

_COMPARISON_QUESTION_PATTERNS: List[str] = [
    r"confronta",
    r"differenza\s+(tra|fra)",
    r"compare",
    r"difference\s+between",
    r"vs\.?\s",
]


class AnswerTypeValidator:
    """Validates that retrieved knowledge matches the expected answer type.

    Steps:
    1. Detect expected answer type from query
    2. Detect domain from query
    3. Validate that retrieved items match expected type and domain
    """

    def analyze_query(self, query: str) -> AnswerTypeValidation:
        """Determine the expected answer type and domain from the query."""
        q_lower = query.lower().strip()

        answer_type = self._detect_answer_type(q_lower)
        domain = self._detect_domain(q_lower)
        valid = answer_type != AnswerType.UNKNOWN

        return AnswerTypeValidation(
            expected=answer_type,
            detected=answer_type,
            domain=domain,
            valid=valid,
            reason=f"expected {answer_type.value} in domain '{domain}'",
        )

    def validate_item(self, item: Any, expected: AnswerType,
                       domain: str) -> Tuple[bool, str]:
        """Validate that a single item matches expected answer type and domain."""
        content = getattr(item, 'content', '') or ''
        content_lower = content.lower()

        type_valid = self._check_type_match(content_lower, expected)
        if not type_valid:
            return False, f"content does not match expected answer type '{expected.value}'"

        domain_valid = self._check_domain_match(content_lower, domain)
        if not domain_valid and domain not in ("", "general", "unknown"):
            return False, f"content domain does not match expected domain '{domain}'"

        return True, ""

    def _detect_answer_type(self, q_lower: str) -> AnswerType:
        if any(re.search(p, q_lower) for p in _NUMBER_QUESTION_PATTERNS):
            return AnswerType.NUMBER
        if any(re.search(p, q_lower) for p in _DEFINITION_QUESTION_PATTERNS):
            return AnswerType.DEFINITION
        if any(re.search(p, q_lower) for p in _EXPLANATION_QUESTION_PATTERNS):
            return AnswerType.EXPLANATION
        if any(re.search(p, q_lower) for p in _LIST_QUESTION_PATTERNS):
            return AnswerType.LIST
        if any(re.search(p, q_lower) for p in _COMPARISON_QUESTION_PATTERNS):
            return AnswerType.COMPARISON
        return AnswerType.UNKNOWN

    def _detect_domain(self, q_lower: str) -> str:
        best_domain = "unknown"
        best_score = 0
        for domain, keywords in _DOMAIN_SIGNATURES.items():
            score = sum(1 for kw in keywords if kw in q_lower)
            if score > best_score:
                best_score = score
                best_domain = domain.value
        return best_domain

    def _check_type_match(self, content_lower: str,
                           expected: AnswerType) -> bool:
        if expected == AnswerType.NUMBER:
            has_digit = bool(re.search(r'\b\d+\b', content_lower))
            has_number_word = bool(re.search(
                r'\b(uno|una|due|tre|quattro|cinque|'
                r'sei|sette|otto|nove|dieci)\b', content_lower))
            return has_digit or has_number_word

        if expected == AnswerType.DEFINITION:
            def_signals = [
                "è un", "è una", "is a", "is an", "definizione",
                "definition", "si definisce", "indica",
            ]
            return any(s in content_lower for s in def_signals)

        if expected == AnswerType.EXPLANATION:
            expl_signals = [
                "funziona", "consiste", "processo", "procedura",
                "meccanismo", "si basa", "attraverso", "fasi",
                "associa", "risolve", "traduce", "instrada",
                "utilizza", "converte", "trasmette", "invia",
                "comunicazione", "digitale", "riconoscimento",
                "traduzione", "automatica", "vocale",
                "revisione", "convinzioni", "cambiare",
                "conoscenze", "aggiornamento",
                "protocollo", "indirizzi", "rete", "broadcast",
                "assistenti", "virtuali", "chatbot", "llm",
                "works", "consists", "process", "mechanism",
                "steps", "associates", "resolves", "translates",
            ]
            return any(s in content_lower for s in expl_signals)

        return True

    def _check_domain_match(self, content_lower: str,
                             domain: str) -> bool:
        if domain in ("unknown", "general", ""):
            return True
        try:
            d = GroundingDomain(domain)
        except ValueError:
            return True
        keywords = _DOMAIN_SIGNATURES.get(d, [])
        if not keywords:
            return True
        return any(kw in content_lower for kw in keywords)
