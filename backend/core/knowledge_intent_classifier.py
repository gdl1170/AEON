from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

log = logging.getLogger("aeon")


class KnowledgeIntentCategory(str, Enum):
    """Cognitive intent categories for knowledge-related queries.

    - EVOLUTION_QUERY: how AEON's knowledge changed over time
    - DOMAIN_QUERY: what AEON knows about a specific domain
    - CREATION_QUERY: compose structured knowledge artifacts (courses, paths)
    - EXPLANATION_QUERY: explain a specific concept using known knowledge
    """

    EVOLUTION_QUERY = "evolution_query"
    DOMAIN_QUERY = "domain_query"
    CREATION_QUERY = "creation_query"
    EXPLANATION_QUERY = "explanation_query"


@dataclass
class KnowledgeIntentResult:
    category: KnowledgeIntentCategory
    domain: Optional[str] = None
    confidence: float = 0.0
    matched_pattern: str = ""
    evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "category": self.category.value if isinstance(self.category, KnowledgeIntentCategory) else self.category,
            "domain": self.domain,
            "confidence": round(float(self.confidence), 4),
            "matched_pattern": self.matched_pattern,
            "evidence": list(self.evidence),
        }


# ── Domain query patterns: "cosa conosci di Python?" ──
_DOMAIN_QUERY_PATTERNS: List[str] = [
    r"cosa\s+conosci\s+(di|su|sul|sulla|sullo|sull'|riguardo)",
    r"che\s+cosa\s+conosci\s+(di|su|sul|sulla|sullo|sull'|riguardo)",
    r"cosa\s+sai\s+(di|su|sul|sulla|sullo|sull'|riguardo)",
    r"che\s+cosa\s+sai\s+(di|su|sul|sulla|sullo|sull'|riguardo)",
    r"cosa\s+ne\s+sai\s+(di|su)",
    r"quanto\s+conosci",
    r"che\s+conoscenza\s+hai\s+(di|su|del|della|sul|sulla)",
    r"che\s+conoscenze\s+hai\s+(di|su|del|della|sul|sulla)",
    r"quali\s+conoscenze\s+hai\s+(di|su|del|della|sul|sulla)",
    r"conosci\s+(qualcosa|qualcosa\s+d)?",
    r"what\s+do\s+you\s+know\s+(about|regarding)",
    r"what\s+do\s+you\s+know\s+on",
    r"what\s+knowledge\s+do\s+you\s+have\s+(about|on)",
    r"tell\s+me\s+what\s+you\s+know\s+about",
    r"how\s+much\s+do\s+you\s+know\s+about",
]

# ── Creation query patterns: "puoi creare un corso Python?" ──
_CREATION_QUERY_PATTERNS: List[str] = [
    r"(puoi|potresti|riesci|puoi\s+tu|sapresti)\s+(creare|costruire|fare|generare|preparare|progettare|organizzare|realizzare|sviluppare|scrivere)\s+(un\s+|una\s+)?(corso|percorso|programma|curriculum|piano\s+di\s+studio|guida|tutorial|lezioni|modulo)",
    r"crea\s+(un\s+|una\s+)?(corso|percorso|programma|curriculum|guida)",
    r"creami\s+(un\s+|una\s+)?(corso|percorso|programma|guida)",
    r"fai\s+(un\s+|una\s+)?corso",
    r"(puoi|potresti|sapresti)\s+(insegnarmi|insegnare|insegnare\s+mi|mi\s+insegni|insegni)\s+",
    r"can\s+you\s+(teach|train|tutor)\s+me\s+",
    r"can\s+you\s+(create|build|make|design|draft)\s+(a\s+)?(course|learning\s+path|curriculum|guide)",
    r"create\s+(a\s+)?(course|learning\s+path|curriculum|guide)",
    r"design\s+(a\s+)?(course|learning\s+path|curriculum)",
]

# ── Explanation query patterns: "spiegami cos'è Python" ──
_EXPLANATION_QUERY_PATTERNS: List[str] = [
    r"spiegami\s+",
    r"spiega\s+",
    r"mi\s+spieghi\s+",
    r"puoi\s+spiegarmi\s+",
    r"parlami\s+(di|del|della|dello|delle|dei|su)",
    r"parlami\s+",
    r"cos'[èe]\s+",
    r"che\s+cos'[èe]\s+",
    r"cosa\s+significa\s+",
    r"explain\s+",
    r"can\s+you\s+explain\s+",
    r"what\s+is\s+(a|an|the)\s+",
]

# ── Evolution query patterns: "come sei cambiato?" ──
_EVOLUTION_QUERY_PATTERNS: List[str] = [
    r"come\s+(sei|ti\s+sei)\s+(cambiato|cambiata|evoluto|evoluta|trasformato|sviluppato|modificato)",
    r"come\s+stai\s+(evolvendo|evolvendo\s+tu)",
    r"quanto\s+sei\s+evoluto",
    r"cosa\s+hai\s+(imparato|appreso)\s+(di\s+nuovo)?\s*(ultimamente|recentemente|oggi)?$",
    r"cosa\s+hai\s+(imparato|appreso)\s+(di\s+nuovo)",
    r"che\s+cosa\s+hai\s+(imparato|appreso)",
    r"cosa\s+hai\s+(imparato|appreso)\s+(da|nelle|in)\s+quest",
    r"come\s+[èe]\s+cambiata\s+la\s+tua\s+conoscenza",
    r"what\s+have\s+you\s+(learned|learnt)\s+(lately|recently|new)?$",
    r"how\s+have\s+you\s+(changed|evolved)",
    r"how\s+is\s+your\s+knowledge\s+evolving",
]

# ── Domain extraction ──
_DOMAIN_AFTER_PREPOSITION = re.compile(
    r"(?:conosci|sai|conoscenza\s+hai|conoscenze\s+hai|parlami|spiegami|spiega|cos'[èe]|che\s+cos'[èe])"
    r"\s+(?:di|su|sul|sulla|sullo|sull'|del|della|dello|dell'|il|la|lo|un|una|a\s+proposito\s+di|riguardo)\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_SPIEGA = re.compile(
    r"(?:spiegami|spiega|mi\s+spieghi|puoi\s+spiegarmi)\s+(?:cos'[èe]\s+|che\s+cos'[èe]\s+|che\s+cosa\s+[èe]\s+|il\s+concetto\s+(?:di\s+)?|il\s+termine\s+(?:di\s+)?)?"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_COSA = re.compile(
    r"(?:cos'[èe]\s+|che\s+cos'[èe]\s+|cosa\s+significa\s+)"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_PARLA = re.compile(
    r"parlami\s+(?:del\s+|della\s+|dello\s+|dell'\s*|di\s+|su\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_QUANTO = re.compile(
    r"quanto\s+conosci\s+"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+|il\s+linguaggio\s+|linguaggio\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_CREATION_AFTER_KEYWORD = re.compile(
    r"(?:corso|percorso|programma|curriculum|guida|piano\s+di\s+studio|tutorial|lezioni)\s+(?:di|su|sul|sulla|sullo|sull'|in|del|della|dello|dell')?\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_TEACH = re.compile(
    r"(?:insegnarmi|insegnare\s+mi|insegnare|mi\s+insegni|insegni)\s+"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+|a\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_TEACH_AFTER = re.compile(
    r"(?:teach|train|tutor)\s+me\s+"
    r"(?:the\s+|a\s+|an\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_TOPIC_PATTERN = re.compile(r"\b([A-Za-zÀ-ÿ][\w.\-+#'/]{1,40})\b")

# Stop words / conversational filler that must never be treated as domains
_STOP_DOMAINS = {
    "questo", "quello", "questi", "quelli", "cosa", "cos", "come", "che",
    "tu", "te", "te", "voi", "io", "me", "mia", "tua", "un", "una", "il",
    "la", "lo", "gli", "le", "i", "di", "da", "in", "su", "per", "con",
    "this", "that", "you", "me", "your", "what", "about", "on", "and",
    "the", "a", "an", "sapere", "dire", "bene", "tutto", "nulla", "niente",
    "qualcosa", "poco", "molto", "altro", "ok", "corso", "corsi", "guida",
}

# Italian conjugation to lemmatize common verbs in extracted topics
_LEMMATIZE_MAP = {
    "sono": "essere", "sei": "essere", "e": "essere", "è": "essere",
    "faccio": "fare", "fai": "fare", "fanno": "fare",
    "posso": "potere", "puoi": "potere",
    "so": "sapere", "sai": "sapere", "sanno": "sapere",
    "ho": "avere", "hai": "avere", "hanno": "avere",
    "voglio": "volere", "vuoi": "volere",
    "penso": "pensare", "pensi": "pensare",
}


class KnowledgeIntentClassifier:
    """Classifies knowledge-oriented queries and extracts the target domain.

    Categories:
        - DOMAIN_QUERY:     "cosa conosci di Python?"  → profile of known knowledge
        - CREATION_QUERY:   "puoi creare un corso Python?" → compose a course
        - EXPLANATION_QUERY: "spiegami cos'è Python"   → explain using known knowledge
        - EVOLUTION_QUERY:  "come sei cambiato?"       → knowledge evolution over time

    Pure rule-based: no generative LLM involved. The domain is extracted from
    the query itself and is validated against stop words before being accepted.
    """

    def __init__(self, concept_space=None):
        self._concept_space = concept_space

    # ── Public API ──

    def classify(self, query: str) -> KnowledgeIntentResult:
        """Classify a query into a knowledge intent with domain extraction."""
        if not query or not query.strip():
            return KnowledgeIntentResult(
                category=KnowledgeIntentCategory.DOMAIN_QUERY, confidence=0.0
            )
        normalized = self._normalize(query)

        for category, patterns in (
            (KnowledgeIntentCategory.CREATION_QUERY, _CREATION_QUERY_PATTERNS),
            (KnowledgeIntentCategory.EXPLANATION_QUERY, _EXPLANATION_QUERY_PATTERNS),
            (KnowledgeIntentCategory.DOMAIN_QUERY, _DOMAIN_QUERY_PATTERNS),
            (KnowledgeIntentCategory.EVOLUTION_QUERY, _EVOLUTION_QUERY_PATTERNS),
        ):
            matched_pattern, confidence = self._match_patterns(normalized, patterns)
            if matched_pattern:
                domain = self._extract_domain(normalized, category)
                evidence = [matched_pattern]
                if domain:
                    evidence.append(f"dominio: {domain}")
                return KnowledgeIntentResult(
                    category=category,
                    domain=domain,
                    confidence=confidence,
                    matched_pattern=matched_pattern,
                    evidence=evidence,
                )

        return KnowledgeIntentResult(
            category=KnowledgeIntentCategory.EXPLANATION_QUERY,
            confidence=0.15,
            matched_pattern="",
            evidence=["nessun pattern riconosciuto"],
        )

    def is_knowledge_query(self, query: str) -> bool:
        """True if the query is a domain, creation or explanation query."""
        result = self.classify(query)
        return result.category in (
            KnowledgeIntentCategory.DOMAIN_QUERY,
            KnowledgeIntentCategory.CREATION_QUERY,
            KnowledgeIntentCategory.EXPLANATION_QUERY,
        ) and result.confidence >= 0.3

    # ── Internals ──

    @staticmethod
    def _normalize(query: str) -> str:
        return re.sub(r"\s+", " ", query.lower().strip())

    def _match_patterns(self, normalized: str, patterns: List[str]) -> tuple:
        for pattern in patterns:
            match = re.search(pattern, normalized)
            if match:
                confidence = min(0.95, 0.55 + len(pattern) / 200.0)
                return pattern, confidence
        return None, 0.0

    def _extract_domain(self, normalized: str, category: KnowledgeIntentCategory) -> Optional[str]:
        candidates: List[str] = []
        if category == KnowledgeIntentCategory.CREATION_QUERY:
            match = _CREATION_AFTER_KEYWORD.search(normalized)
            if match:
                candidates.append(match.group(1))
            for m in _DOMAIN_AFTER_TEACH.finditer(normalized):
                candidates.append(m.group(1))
            for m in _TEACH_AFTER.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_PREPOSITION.finditer(normalized):
                candidates.append(m.group(1))
        elif category == KnowledgeIntentCategory.EXPLANATION_QUERY:
            for m in _DOMAIN_AFTER_PREPOSITION.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_SPIEGA.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_COSA.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_PARLA.finditer(normalized):
                candidates.append(m.group(1))
            for m in _CREATION_AFTER_KEYWORD.finditer(normalized):
                candidates.append(m.group(1))
        else:  # DOMAIN_QUERY
            for m in _DOMAIN_AFTER_PREPOSITION.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_QUANTO.finditer(normalized):
                candidates.append(m.group(1))

        for candidate in candidates:
            domain = self._clean_domain(candidate)
            if domain:
                return domain
        return None

    @staticmethod
    def _clean_domain(raw: str) -> Optional[str]:
        """Strip punctuation, trailing noise and stop words from a candidate domain."""
        domain = raw.strip().strip(".,;:!?()\"'")
        domain = re.split(r"[,.;!?]| e | and | or ", domain, maxsplit=1)[0].strip()
        if len(domain) < 2:
            return None
        if domain.lower() in _STOP_DOMAINS:
            return None
        domain = re.sub(r"^l['’]\s*", "", domain, flags=re.IGNORECASE)
        domain = re.sub(r"^delle?\s+|^del\s+|^dello?\s+|^dei\s+|^degli\s+", "", domain, flags=re.IGNORECASE)
        words = domain.split()
        if not words:
            return None
        lemmatized = [_LEMMATIZE_MAP.get(w, w) for w in words]
        if lemmatized[0].lower() in _STOP_DOMAINS:
            if len(words) == 1:
                return None
            words = words[1:]
        if len(words) > 1 and words[0].lower() in {
            "studio", "linguaggio", "concetto", "argomento", "tema", "ambito", "settore", "campo",
            "course", "topic", "subject", "language",
        }:
            words = words[1:]
        while len(words) > 1 and words[0].lower() in {
            "di", "del", "della", "dello", "delle", "dei", "su", "sul", "sulla", "in",
            "of", "the", "a", "an", "about", "on",
        }:
            words = words[1:]
        domain = " ".join(words)
        if len(domain) < 2:
            return None
        return domain[:60]
