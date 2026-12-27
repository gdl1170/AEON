from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from itertools import product
from typing import List, Optional, Tuple

from core.relation_verbalizer import is_yes_no_question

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
    r"(?:cosa|che\s+cosa)\s+si\s+s[ae]\s+(?:di|su|del|della|sul|sulla)\s+",
    r"quali\s+.*\s+conosci\s+per\s+",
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

# ── "what is/are" interrogative marker (position-free, accent-optional) ──
# Recognises the elided form ("cos'è", "cos'e", "che cos'è") AND the analytic
# form ("che cosa è", "cosa è", "cosa sono"). The former surface list matched
# only "cos'<è>" followed by whitespace, so the analytic phrasing and the
# interrogative at end-of-query ("Vantora, cos'è?") were never recognised.
# This is the morphology of the same copular interrogative — not a blacklist.
#
# ASCII typing is the same morphology, not a typo to reject:
#   cos'e'  ("è" rendered as "e'")     cos e  (apostrophe omitted)
#   cosa e  ("è" rendered as a bare "e")
# A bare "e" is also the Italian conjunction, so the analytic variant accepts
# it only when it is NOT followed by another interrogative ("cosa e dove…").
_COSA_ELIDED = r"cos(?:['’]\s*[èe]['’]?|\s+e(?!\s+(?:sin|cos|tan)\b))"
_COSA_ANALYTIC = (
    r"cosa\s+(?:è|sono|e(?!\s+(?:dove|quando|come|perch[eé]|chi|qual[e]?|"
    r"cosa|sin|cos|tan)\b))"
)
# Identity interrogative: "chi è X?" / "chi e' X?" asks the same copula of a
# named entity ("what is X?" for a person or thing). The unaccented form
# REQUIRES the accent apostrophe so the conjunction in "chi e cosa…" is not
# swallowed as a copula.
_CHI_MARKER = r"chi\s+(?:è|e['’])"
_COSA_MARKER = r"(?:" + _COSA_ELIDED + r"|" + _COSA_ANALYTIC + r")"
_COSA_MARKER_PATTERN = r"(?:che\s+)?" + _COSA_MARKER + r"\b"
# "cosa è/sono" governed by a preposition ("a cosa è collegato X", "di cosa è
# fatto X") is the interrogative *object*, not the identity copula: the relation
# extractors own that shape, so the analytic copula is guarded. The elided
# "cos'è" is never preceded by a bare preposition.
_ANALYTIC_COPULA = (
    r"(?<!a )(?<!ad )(?<!di )(?<!da )(?<!con )(?<!su )(?<!per )(?<!in )(?<!tra )(?<!fra )"
    + _COSA_ANALYTIC
)
_COSA_MARKER_GUARDED = r"(?:" + _COSA_ELIDED + r"|" + _ANALYTIC_COPULA + r")"

# ── Explanation query patterns: "spiegami cos'è Python" ──
_EXPLANATION_QUERY_PATTERNS: List[str] = [
    r"spiegami\s+",
    r"spiega\s+",
    r"mi\s+spieghi\s+",
    r"puoi\s+spiegarmi\s+",
    r"parlami\s+(di|del|della|dello|delle|dei|su)",
    r"parlami\s+",
    _COSA_MARKER_PATTERN,
    _CHI_MARKER,
    r"cosa\s+significa\s+",
    r"(?:che|qual[ei])\s+relazione\s+(?:ha|ci\s+[èe]|c'[èe])\s+",
    r"(?:con\s+chi|con\s+che\s+cosa)\s+[èe]\s+in\s+relazione",
    r"(?:a\s+cosa|a\s+chi)\s+[èe]\s+(?:collegat|legat|associat|conness)",
    r"chi\s+ha\s+(?:creato|fondato|inventato|sviluppato|progettato|scritto|ideato)",
    r"chi\s+[èe]\s+(?:lo\s+|il\s+|la\s+|l')?(?:sviluppatore|creatore|fondatore|inventore|autore|ideatore)",
    r"qual[e]?\s+[èe]\s+(?:l'|il\s+|la\s+|lo\s+)?[a-zà-ÿ]+\s+di\s+",
    r"di\s+cosa\s+fa\s+parte",
    r"cosa\s+(?:contiene|comprende|include)",
    r"(?:differenza|differenze)\s+tra",
    r"\bconfronta\b",
    r"\bparagona\b",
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
    r"(?:conosci|sai|si\s+s[ae]|conoscenza\s+hai|conoscenze\s+hai|parlami|spiegami|spiega|cos'[èe]|che\s+cos'[èe])"
    r"\s+(?:di|su|per|sul|sulla|sullo|sull'|del|della|dello|dell'|il|la|lo|un|una|a\s+proposito\s+di|riguardo)\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_RELATION = re.compile(
    r"(?:che|qual[ei])\s+relazione\s+(?:ha|ci\s+[èe]|c'[èe])\s+(?:tra\s+|fra\s+|con\s+)?\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]*?)(?:\s+(?:con|tra|fra|e|and|with)\s+|\s*$)"
)
_DOMAIN_IN_RELATION = re.compile(
    r"in\s+relazione\s+(?:con\s+|a\s+|di\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_LINK = re.compile(
    r"(?:collegat|legat|associat|conness)\w*\s+"
    r"(?:a\s+|ad\s+|con\s+|al\s+|alla\s+)?\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_CREATION_VERB = re.compile(
    r"(?:creato|fondato|inventato|sviluppato|progettato|scritto|ideato)\s+"
    r"(?:da\s+)?([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_ROLE = re.compile(
    r"(?:sviluppatore|creatore|fondatore|inventore|autore|ideatore)\s+"
    r"(?:di\s+|del\s+|della\s+|dello\s+|dell')?\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_POSSESSIVE = re.compile(
    r"\b(?:opera|libro|capitale|moneta|lingua|popolazione|presidente|padre|"
    r"madre|nazione|paese|città|regione|fondatore|creatore|inventore|"
    r"sviluppatore|autore|ideatore)\s+di\s+"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_PARTE = re.compile(
    r"fa\s+parte\s+"
    r"(?:la\s+|il\s+|lo\s+|l'|le\s+|i\s+|gli\s+|del\s+|della\s+|dello\s+|dell')?\s*"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_CONTIENE = re.compile(
    r"(?:contiene|comprende|include)\s+"
    r"(?:la\s+|il\s+|lo\s+|l'|le\s+|i\s+|gli\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_COMPARE = re.compile(
    r"(?:differenza\s+tra|differenze\s+tra|confronta|paragona)\s+"
    r"(?:il\s+|la\s+|lo\s+|l'|un\s+|una\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_SPIEGA = re.compile(
    r"(?:spiegami|spiega|mi\s+spieghi|puoi\s+spiegarmi)\s+(?:cos'[èe]\s+|che\s+cos'[èe]\s+|che\s+cosa\s+[èe]\s+|il\s+concetto\s+(?:di\s+)?|il\s+termine\s+(?:di\s+)?)?"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
_DOMAIN_AFTER_COSA = re.compile(
    r"(?:" + _COSA_MARKER_GUARDED + r"\b|cosa\s+significa)\s*(?:['’]\s*)?"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+|i\s+|gli\s+|le\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
# Identity interrogative follow form: "chi è X?" → X. Kept as a low-priority
# extractor (see the ordering note in ``_extract_domain``) so role/creation
# shapes ("chi è lo sviluppatore di X") still resolve to X, never to the role.
_DOMAIN_AFTER_CHI = re.compile(
    r"chi\s+(?:è|e['’])\s*"
    r"(?:il\s+|la\s+|lo\s+|l'\s*|un\s+|una\s+|i\s+|gli\s+|le\s+)?"
    r"([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40})"
)
# Fronted domain: "Vantora, cos'è?" / "Vantora cos'è?" — the entity precedes
# the interrogative instead of following it. Anchored at the start and tied to
# a following marker so it cannot swallow an arbitrary leading phrase.
_DOMAIN_BEFORE_COSA = re.compile(
    r"^\s*(?:che\s+)?([A-Za-zÀ-ÿ][\w.\-+#'/ ]{1,40}?)\s*[,;:]?\s+"
    r"(?:che\s+)?" + _COSA_MARKER_GUARDED + r"\b"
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
            for m in _DOMAIN_BEFORE_COSA.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_RELATION.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_IN_RELATION.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_LINK.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_CREATION_VERB.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_ROLE.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_POSSESSIVE.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_PARTE.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_CONTIENE.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_COMPARE.finditer(normalized):
                candidates.append(m.group(1))
            for m in _DOMAIN_AFTER_PARLA.finditer(normalized):
                candidates.append(m.group(1))
            for m in _CREATION_AFTER_KEYWORD.finditer(normalized):
                candidates.append(m.group(1))
            # Lowest priority: the identity interrogative "chi è X?" is the
            # same copula as "cos'è X?". Added last so role/creation shapes
            # ("chi è lo sviluppatore di X") resolve to X, not to the role.
            for m in _DOMAIN_AFTER_CHI.finditer(normalized):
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


# ── Italian singular/plural matching ────────────────────────────────────────
#
# "le foglie" must reach a node called "foglia". The rule is general morphology,
# never a lexicon, and stays conservative on purpose: it only swaps the final
# number ending of a word of at least four letters, a variant is used only after
# the exact form failed, it must match a node that already exists, and two
# different nodes matching the same variant resolve to nothing. It cannot create
# or infer a concept.
_NUMBER_MIN_CHARS = 4
_NUMBER_ENDINGS = (
    ("cie", ("cia",)), ("gie", ("gia",)),
    ("che", ("ca",)), ("ghe", ("ga",)),
    ("chi", ("co",)), ("ghi", ("go",)),
    ("cia", ("cie", "ce")), ("gia", ("gie", "ge")),
    ("ca", ("che",)), ("ga", ("ghe",)),
    ("co", ("chi", "ci")), ("go", ("ghi", "gi")),
    ("e", ("a", "i")), ("i", ("o", "e")), ("a", ("e",)), ("o", ("i",)),
)


def italian_number_variants(token: str) -> tuple:
    """Other number forms of ``token``: ``foglie`` -> ``foglia``, ``foglii``.

    Candidates only: a caller must check them against what really exists.
    """
    word = str(token or "").casefold()
    if len(word) < _NUMBER_MIN_CHARS or not word.isalpha():
        return ()
    for ending, replacements in _NUMBER_ENDINGS:
        if word.endswith(ending):
            stem = word[: -len(ending)]
            return tuple(stem + r for r in replacements)
    return ()


def same_word_or_number_variant(left: str, right: str) -> bool:
    """True when two words are equal or differ only by their number ending."""
    a, b = str(left or "").casefold(), str(right or "").casefold()
    return a == b or b in italian_number_variants(a) or a in italian_number_variants(b)


def find_node_by_number_variant(knowledge_graph, tokens) -> object:
    """The one node whose label is ``tokens`` up to number endings, else None."""
    find_node = getattr(knowledge_graph, "find_node", None)
    words = [str(t) for t in (tokens or []) if str(t)]
    if not callable(find_node) or not words or len(words) > _BARE_MAX_TOKENS:
        return None
    options = [(w,) + italian_number_variants(w) for w in words]
    found = {}
    for combo in product(*options):
        if list(combo) == words:
            continue
        node = find_node(" ".join(combo))
        if node is not None:
            found[str(getattr(node, "id", id(node)))] = node
    return next(iter(found.values())) if len(found) == 1 else None


# ── Bare-concept resolution ─────────────────────────────────────────────────
#
# A concept name on its own ("python", "Ultimate Raspberry") is a natural way
# to ask about a concept, but it carries no interrogative for the classifier
# above, so it used to fall through to the generic memory path.  This resolver
# is the narrow bridge to the Knowledge Graph.  It is deliberately strict:
#
#   * the WHOLE query must be a short noun phrase (1–3 tokens);
#   * it must carry no question marker and no verb of asking;
#   * it must resolve EXACTLY (label or alias, case-insensitive) to an existing
#     node — nothing is inferred, nothing is fuzzy-matched;
#   * the resolved node must have something to say (at least one edge, or be
#     verified), so an isolated stub never hijacks the conversation.
#
# A phrase that does not satisfy every condition stays unresolved and the
# caller keeps its previous behaviour.  Conversational fillers are therefore
# never converted into knowledge queries by accident.

_BARE_MAX_TOKENS = 3
_BARE_MAX_CHARS = 60
_BARE_LEADING_ARTICLES = {
    "il", "lo", "la", "l'", "i", "gli", "le", "un", "uno", "una", "un'",
    "the", "a", "an",
}
# Words that mean the user is ASKING something: the interrogative path owns
# those queries, and this resolver must never shadow it.
_BARE_INTERROGATIVES = {
    "cos", "cosa", "che", "chi", "come", "perche", "perché", "quando", "dove",
    "quale", "quali", "quanto", "quanta", "spiega", "spiegami", "parlami",
    "dimmi", "sai", "conosci", "significa", "definizione", "significato",
    "what", "who", "how", "why", "when", "where", "which", "explain", "tell",
}


def resolve_bare_concept(query: str, knowledge_graph) -> str:
    """Resolve a bare concept name to an existing Knowledge Graph label.

    Returns the node label when the whole query is a short noun phrase that
    resolves exactly to a node with content; returns ``""`` otherwise (read
    only, never mutates the graph).
    """
    if knowledge_graph is None:
        return ""

    text = (query or "").strip().strip("?!.,;:").strip()
    if not text or len(text) > _BARE_MAX_CHARS:
        return ""
    if any(ch in text for ch in "=?@#/\n\t") or "http" in text.lower():
        return ""

    tokens = text.split()
    if not 1 <= len(tokens) <= _BARE_MAX_TOKENS:
        return ""
    lowered = [t.strip("\"'").lower() for t in tokens]
    if any(t in _BARE_INTERROGATIVES for t in lowered):
        return ""

    find_node = getattr(knowledge_graph, "find_node", None)
    if not callable(find_node):
        return ""

    node = find_node(text)
    if node is None and lowered[0] in _BARE_LEADING_ARTICLES and len(tokens) > 1:
        node = find_node(" ".join(tokens[1:]))
    if node is None:
        bare_words = lowered[1:] if lowered[0] in _BARE_LEADING_ARTICLES and len(lowered) > 1 else lowered
        node = find_node_by_number_variant(knowledge_graph, bare_words)
    if node is None:
        return ""

    node_id = getattr(node, "id", None)
    edges = []
    get_edges = getattr(knowledge_graph, "get_edges", None)
    if callable(get_edges) and node_id is not None:
        try:
            edges = get_edges(node_id) or []
        except Exception:
            edges = []
    if not edges and not bool(getattr(node, "verified", False)):
        return ""

    label = (
        getattr(node, "label", None)
        or getattr(node, "name", None)
        or text
    )
    return str(label)


# ── Question-entity resolution ──────────────────────────────────────────────
#
# A wh-question ("Chi ha dipinto la Gioconda?", "Qual è la capitale della
# Francia?") carries an interrogative, so the classifier above recognises the
# PATTERN but the extractor returns no domain: the wh-frames modelled there are
# identity/copula shapes only.  The query then fell through to the generic
# memory path and the Knowledge Graph was never consulted, even when the entity
# and the answer relation were already in the graph.
#
# This resolver is the narrow bridge for that case.  It is deliberately strict
# and read-only:
#
#   * it only fires on a QUESTION (a question mark or an interrogative token) —
#     greetings and statements keep their previous behaviour;
#   * the entity must appear VERBATIM in the query as a token-bounded span
#     matching an existing KG label or alias — nothing fuzzy, nothing inferred;
#   * the resolved node must have something to say (at least one edge, or be
#     verified), so an isolated stub never hijacks the conversation;
#   * a label made only of interrogative/function words is never an entity;
#   * if two different nodes tie as the longest match, the answer is "" —
#     ambiguity fails closed instead of picking one.

_ENTITY_MAX_QUERY_CHARS = 300
_ENTITY_MIN_LABEL_CHARS = 3
_ENTITY_MAX_LABEL_TOKENS = 5
_ENTITY_TOKEN_RE = re.compile(r"[0-9a-zàáâäèéêëìíîïòóôöùúûü']+")
_ENTITY_FUNCTION_TOKENS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l", "the",
    "a", "an", "di", "del", "dello", "della", "dei", "degli", "delle",
    "da", "dal", "dallo", "dalla", "dai", "dagli", "dalle", "in", "nel",
    "nello", "nella", "nei", "negli", "nelle", "con", "su", "sul", "sullo",
    "sulla", "sui", "sugli", "sulle", "per", "tra", "fra", "e", "ed", "o",
    "è", "e'", "sono", "era", "erano", "ha", "hanno", "si", "ci", "ne",
} | _BARE_INTERROGATIVES

# Conversational turns that must never be resolved to a graph entity, even when
# a node happens to carry one of their words as a label ("come stai" with a
# node called "stai").  Deliberately tiny and about the conversation, not about
# any corpus: this is the same hygiene the 13 interrogative forms already have.
_SOCIAL_QUERIES = {
    "ciao", "salve", "buongiorno", "buonasera", "buonanotte", "grazie",
    "grazie mille", "ok", "va bene", "come stai", "come va", "come stai tu",
    "stai bene", "tutto bene", "chi sei", "chi sei tu", "cosa sei",
    "cosa fai", "cosa sai fare", "come ti chiami", "come funzioni",
    "what can you do", "who are you", "how are you",
}
_SOCIAL_SEPARATORS = re.compile(r"[\s!?.,;:…]+")

# Mechanism / procedure questions ("perché ...", "come funziona ...") are not
# questions ABOUT an entity: they ask how or why something happens and have
# their own certified paths (causal inference, composition).  Resolving their
# entity would replace a mechanism answer with an entity profile, so they are
# excluded by shape, not by a corpus lexicon.
_ENTITY_CAUSAL_TOKENS = {
    "perché", "perche", "perchè", "perche'", "why", "poiché",
}
_ENTITY_CAUSAL_PHRASES = ("come mai", "per quale motivo", "per quale ragione",
                          "in che modo", "in che modo")
_ENTITY_PROCEDURE_PREFIXES = ("come funziona", "come funzionano", "come si ",
                              "come fare", "how does", "how do", "how to",
                              "how can")


def _is_mechanism_question(text: str) -> bool:
    low = _SOCIAL_SEPARATORS.sub(" ", (text or "").casefold()).strip()
    tokens = set(low.split())
    if tokens & _ENTITY_CAUSAL_TOKENS:
        return True
    if any(phrase in low for phrase in _ENTITY_CAUSAL_PHRASES):
        return True
    return any(low.startswith(prefix) for prefix in _ENTITY_PROCEDURE_PREFIXES)


def _is_social_query(text: str) -> bool:
    low = _SOCIAL_SEPARATORS.sub(" ", (text or "").casefold()).strip()
    return low in _SOCIAL_QUERIES


_ASKED_CATEGORY_MARKERS = frozenset({
    "che", "quale", "quali", "quanto", "quanta", "quanti", "quante", "what", "which",
})


def _entity_cased_tokens(text: str) -> list:
    """The words of ``_entity_tokens`` with their original case, aligned 1:1."""
    out = []
    for raw in re.findall(_ENTITY_TOKEN_RE.pattern, text or "", re.IGNORECASE):
        for part in raw.split("'"):
            if part:
                out.append(part)
    return out


def _entity_tokens(text: str) -> list:
    """Lower-case word tokens, with elided articles split at the apostrophe.

    ``dell'Italia`` yields ``["dell", "italia"]`` so that a label ``Italia`` is
    found as its own token; a label ``L'Aquila`` yields ``["l", "aquila"]``.
    """
    out = []
    for raw in _ENTITY_TOKEN_RE.findall((text or "").casefold()):
        for part in raw.split("'"):
            if part:
                out.append(part)
    return out


def _entity_node_has_content(node, knowledge_graph) -> bool:
    if bool(getattr(node, "verified", False)):
        return True
    node_id = getattr(node, "id", None)
    get_edges = getattr(knowledge_graph, "get_edges", None)
    if not callable(get_edges) or node_id is None:
        return False
    try:
        return bool(get_edges(node_id) or [])
    except Exception:
        return False


def _entity_surfaces(node):
    label = getattr(node, "label", None) or getattr(node, "name", None) or ""
    if not label:
        return []
    out = [str(label)]
    for alias in getattr(node, "aliases", None) or []:
        alias = str(alias or "").strip()
        if alias:
            out.append(alias)
    return out


_POLAR_COPULA_TOKENS = frozenset({"è", "e'", "sono", "era", "fu", "is", "are", "was"})


_COMPARISON = re.compile(
    r"(?:\bdifferenz[ae]\b.*?\btra\s+(?P<a>.+?)\s+ed?\s+(?P<b>.+?)"
    r"|^\s*(?:confronta|paragona)\s+(?P<c>.+?)\s+(?:con|e|ed)\s+(?P<d>.+?))\s*[?!.]*\s*$",
    re.IGNORECASE)
_RELATION_BETWEEN = re.compile(
    r"\b(?:rapport[oi]|relazion[ei]|legam[ei]|collegament[oi])\b.*?\b(?:tra|fra)\s+(.+?)\s+ed?\s+(.+?)\s*[?!.]*\s*$",
    re.IGNORECASE)
_TERM_ARTICLE = re.compile(r"^(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un)['’]\s*)", re.IGNORECASE)


def comparison_terms(query: str) -> Optional[Tuple[str, str]]:
    """The two things a comparison question asks about, or None."""
    match = _COMPARISON.search(str(query or ""))
    if match is None:
        return None
    first, second = (_TERM_ARTICLE.sub("", t.strip()) for t in match.groups() if t)
    return (first, second) if first and second else None


def related_terms(query: str) -> Optional[Tuple[str, str]]:
    """The two things of "Che rapporto c'è tra X e Y?", or None."""
    match = _RELATION_BETWEEN.search(str(query or ""))
    if match is None:
        return None
    first, second = (_TERM_ARTICLE.sub("", t.strip()) for t in match.groups())
    return (first, second) if first and second else None


def resolve_question_entity(query: str, knowledge_graph) -> str:
    """Resolve the entity a wh-question is ABOUT to an existing KG label.

    Returns the node label, or ``""`` when the query is not a question, when no
    label/alias occurs verbatim in it, when the node carries no content, or when
    two different nodes tie as the longest match.  Read-only: never mutates the
    graph and never infers an entity that is not literally named.
    """
    if knowledge_graph is None:
        return ""

    text = (query or "").strip()
    if not text or len(text) > _ENTITY_MAX_QUERY_CHARS:
        return ""

    query_tokens = _entity_tokens(text)
    if not query_tokens:
        return ""
    cased = _entity_cased_tokens(text)
    if len(cased) != len(query_tokens):
        cased = query_tokens
    if not (text.endswith("?") or any(t in _BARE_INTERROGATIVES for t in query_tokens)):
        return ""
    if _is_social_query(text) or _is_mechanism_question(text):
        return ""

    nodes = getattr(knowledge_graph, "nodes", None)
    if isinstance(nodes, dict):
        values = nodes.values()
    elif isinstance(nodes, (list, tuple)):
        values = nodes
    else:
        return ""

    candidates = []

    for node in values:
        if not _entity_node_has_content(node, knowledge_graph):
            continue
        label = str(getattr(node, "label", None) or getattr(node, "name", None) or "")
        for surface in _entity_surfaces(node):
            phrase = _entity_tokens(surface)
            if not phrase or len(phrase) > _ENTITY_MAX_LABEL_TOKENS:
                continue
            if len(surface.strip()) < _ENTITY_MIN_LABEL_CHARS:
                continue
            if all(tok in _ENTITY_FUNCTION_TOKENS for tok in phrase):
                continue
            span = len(phrase)
            at = next(
                (i for i in range(len(query_tokens) - span + 1)
                 if query_tokens[i:i + span] == phrase),
                None,
            )
            if at is None:
                continue
            # "usa" is the verb unless it is written as the country.
            if phrase == ["usa"] and cased[at] == "usa":
                continue
            # The noun after an interrogative determiner is the category asked
            # ("In che linguaggio è scritto il Quorbit?"), never the subject.
            if at > 0 and query_tokens[at - 1] in _ASKED_CATEGORY_MARKERS:
                continue
            chars = sum(len(tok) for tok in phrase)
            # A name written with a capital is the question's subject before a
            # common noun of the same length ("Il Quorbit è il linguaggio…").
            proper = int(cased[at][:1].isupper())
            candidates.append((label, span, (proper, chars), at))

    polar = is_yes_no_question(query)
    # A polar copula question names its subject before the copula and the
    # class it asks about after it ("Python è un linguaggio di
    # programmazione?" is about Python, not about the class).  When a label
    # is named before the copula, labels after it are not the subject.
    if polar:
        copula_at = next(
            (i for i, tok in enumerate(query_tokens) if tok in _POLAR_COPULA_TOKENS),
            None,
        )
        if copula_at is not None:
            before = [c for c in candidates if c[3] + c[1] <= copula_at]
            if before:
                candidates = before

    # A polar question asserts something about the name it opens with: "Il
    # Velmora attraversa Tirsenna?" is about the Velmora even though
    # "Tirsenna" is longer. A proper name still precedes a common noun.
    if polar and candidates:
        label, _, _, _ = max(
            candidates, key=lambda c: (c[2][0], -c[3], c[1], c[2][1]))
        return label

    best_span = 0
    best_chars = (0, 0)
    best_label = ""
    best_at = len(query_tokens)
    ambiguous = False
    for label, span, chars, at in candidates:
        if span > best_span or (span == best_span and chars > best_chars):
            best_span, best_chars, best_label, best_at = span, chars, label, at
            ambiguous = False
        elif span == best_span and chars == best_chars and label != best_label:
            ambiguous = True
            if at < best_at:
                best_label, best_at = label, at

    # A polar question names its subject first ("Lo Zibberio è il Quandrix?").
    if ambiguous and polar:
        return best_label
    if best_label or ambiguous:
        return "" if ambiguous else best_label
    return _question_entity_by_number_variant(query_tokens, values, knowledge_graph)


def _question_entity_by_number_variant(query_tokens, nodes, knowledge_graph) -> str:
    """Second pass, only when no label occurs verbatim: "le foglie" -> foglia.

    Same guards as the exact pass. Every label word must match a query word up
    to its number ending, the longest match wins and a tie resolves to nothing.
    """
    best_span = 0
    labels = set()
    for node in nodes:
        if not _entity_node_has_content(node, knowledge_graph):
            continue
        label = str(getattr(node, "label", None) or getattr(node, "name", None) or "")
        for surface in _entity_surfaces(node):
            phrase = _entity_tokens(surface)
            span = len(phrase)
            if not phrase or span > _ENTITY_MAX_LABEL_TOKENS or span < best_span:
                continue
            if phrase == ["usa"] or any(tok in _ENTITY_FUNCTION_TOKENS for tok in phrase):
                continue
            if not any(
                all(same_word_or_number_variant(a, b)
                    for a, b in zip(query_tokens[i:i + span], phrase))
                and not (i > 0 and query_tokens[i - 1] in _ASKED_CATEGORY_MARKERS)
                for i in range(len(query_tokens) - span + 1)
            ):
                continue
            if span > best_span:
                best_span, labels = span, set()
            labels.add(label)
    return next(iter(labels)) if len(labels) == 1 else ""
