from __future__ import annotations

import logging
import re

log = logging.getLogger("aeon")

# Markers that indicate a response drifted to a different domain.
# If the answer to a domain query contains these without the queried
# domain, the response is considered off-topic and must be blocked.
_OFF_DOMAIN_MARKERS = [
    "meteo", "meteorologico", "ansa", "notizie di cronaca", "traffico",
    "tim ", "ram ", "vodafone", "windtre", "telecomando",
    "bollettino", "allerta", "previsioni del tempo",
]

_OFF_DOMAIN_PATTERNS = [
    re.compile(r"\b(meteo|meteorolog)\w*", re.IGNORECASE),
    re.compile(r"\b(ansapress|ansa\.it|ansa )", re.IGNORECASE),
    re.compile(r"\b(ram|vram)\b", re.IGNORECASE),
    re.compile(r"\btim\b", re.IGNORECASE),
    re.compile(r"\b(vodafone|windtre|iliad)\b", re.IGNORECASE),
    re.compile(r"\bprevisioni?\s+del\s+tempo\b", re.IGNORECASE),
]


class DomainAnswerValidator:
    """Validates that an answer is relevant to the queried domain.

    Rules (pure rule-based, no LLM):
        1. The answer must contain the queried domain (or a synonym found
           in the profile) somewhere in its text.
        2. If the answer contains strong off-domain markers (meteo, ANSA,
           RAM, Tim, telecom operators, weather bulletins) the response is
           blocked regardless of domain presence.
    """

    def __init__(self):
        self._stopwords = set()
        for m in _OFF_DOMAIN_MARKERS:
            for w in m.split():
                self._stopwords.add(w.strip())

    def validate(self, query: str, answer: str,
                 domain: str, related: list = None) -> dict:
        """Return a validation verdict for a domain answer.

        Returns dict with keys: valid (bool), reason (str),
        contains_domain (bool), off_domain (bool).
        """
        answer_l = (answer or "").lower()
        _query_l = (query or "").lower()
        domain_l = (domain or "").strip().lower()

        # 1. Off-domain marker detection (strong blockers)
        for pattern in _OFF_DOMAIN_PATTERNS:
            if pattern.search(answer_l):
                return {
                    "valid": False,
                    "reason": (
                        "Risposta deviata fuori dominio (contenuto estraneo "
                        "rilevato). Risposta bloccata per garantire la "
                        "pertinenza alla domanda."
                    ),
                    "contains_domain": bool(domain_l and domain_l in answer_l),
                    "off_domain": True,
                }

        # 2. Domain containment (word-boundary aware, no substring false positives)
        domain_tokens = [t for t in re.findall(r"[a-zà-ÿ]+", domain_l) if len(t) > 2]
        contains = False
        if domain_l:
            if re.search(rf"\b{re.escape(domain_l)}\b", answer_l):
                contains = True
            elif len(domain_tokens) >= 2 and all(
                re.search(rf"\b{re.escape(t)}\b", answer_l) for t in domain_tokens
            ):
                contains = True
            elif re.search(rf"\b{re.escape(domain_l)}", answer_l) and len(domain_l) > 3:
                # prefix match only for longer domains ("pythonista" → "python")
                contains = True
        if not contains and related:
            related_l = [str(r).lower() for r in related]
            # A domain answer may legitimately discuss related concepts;
            # require at least a partial lexical bridge to the query.
            for token in domain_tokens:
                if token in " ".join(related_l):
                    contains = True
                    break

        if not contains:
            return {
                "valid": False,
                "reason": (
                    "La risposta non contiene riferimenti al dominio richiesto. "
                    "Bloccata: per evitare di rispondere a un'altra domanda."
                ),
                "contains_domain": False,
                "off_domain": False,
            }

        return {
            "valid": True,
            "reason": "Risposta pertinente al dominio richiesto.",
            "contains_domain": True,
            "off_domain": False,
        }
