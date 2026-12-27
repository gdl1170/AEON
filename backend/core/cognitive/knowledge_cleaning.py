"""Knowledge Cleaning.

Removes noise before consolidation: isolated words, meaningless brands, HTML
fragments, cookie banners, site menus, incomplete titles, contextless names.
Applies entity extraction, named-entity heuristics and semantic validation so
only meaningful content reaches the concept/relation layer.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any, Dict, List, Tuple

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.knowledge_cleaning")

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML_RE = re.compile(r"<[^>]+>|\.(?:html?|css|js)(?:\s|$)", re.IGNORECASE)
_LEGAL_RE = re.compile(
    r"©|copyright|tutti i diritti riservati|"
    r"\bp\.?\s*\.?\s*i?\s*\.?\s*v?\s*\.?\s*a\b|"
    r"\b(?:s\.?\s*\.?\s*r\.?\s*\.?\s*l|s\.?\s*\.?\s*p\.?\s*\.?\s*a)\b",
    re.IGNORECASE,
)
_COOKIE_RE = re.compile(
    r"cookie|informativa\s+(?:sulla\s+)?privacy|privacy\s+policy|accetta",
    re.IGNORECASE,
)
_SOCIAL_RE = re.compile(
    r"instagram|telegram|youtube|facebook|@\w+", re.IGNORECASE
)
_QA_RE = re.compile(
    r"^\s*(?:q|a|user|assistant|domanda|risposta|prompt)\s*[:：]"
)
_SELFREQ_RE = re.compile(
    r"cosa hai (?:imparato|appreso|in memoria|ricordi)|"
    r"cosa (?:sai|conosci|ricordi)|concetti (?:hai )?imparati|"
    r"quali concetti|che cosa (?:hai|sai)",
    re.IGNORECASE,
)
_SITE_HEADER_RE = re.compile(
    r"^\s*[\wà-ÿ'’.,&()/-]{1,60}?(?:\.it|\.com|\.net|\.org|\.info|\.eu)"
    r"\s*[:\-–—]",
    re.IGNORECASE,
)
_MENU_RE = re.compile(
    r"^(?:home|menu|sezioni|rubriche|ultim'?ora|primo piano|archivio|"
    r"abbonati|fai il login|registrati|iscriviti|newsletter|categorie|"
    r"accettare|gestisci)\s*$",
    re.IGNORECASE,
)
_ISOLATED_WORD_RE = re.compile(r"^\s*\w{1,2}\s*$")
_BRAND_RE = re.compile(
    r"\b(?:rti|gazzetta|sky|amazon|google|apple|microsoft|vodafone|"
    r"tim|wind|fastweb|netflix|spotify|samsung|huawei|xiaomi|oppo|"
    r"pirelli|enel|eni|snam|terna)\b",
    re.IGNORECASE,
)

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "l", "d", "di",
    "del", "della", "dei", "delle", "degli", "da", "dal", "dalla", "e", "ed",
    "o", "a", "ad", "in", "con", "per", "su", "che", "come", "cosa", "se",
    "ma", "anche", "più", "non", "tra", "fra", "era", "erano", "sta", "stava",
    "stato", "stata", "stati", "state", "tutto", "tutti", "tutte", "tutta",
    "questo", "questa", "questi", "queste", "quello", "quella", "quelli",
    "quelle", "oltre", "verso", "durante", "dopo", "prima", "ogni", "nessun",
    "nessuno", "nessuna", "molto", "molta", "molti", "molte", "poco", "poca",
    "pochi", "poche", "quindi", "allora", "perciò", "pero", "ovvero", "cioè",
    "invece", "ecco", "ancora", "sempre", "già", "poi", "appena", "quasi",
    "soltanto", "insieme", "oppure", "ultimo", "ultima", "ultimi", "ultime",
    "home", "news", "cerca", "accedi", "login", "registrati", "categoria",
    "categorie", "the", "and", "for", "with", "that", "this",
}

_VERB_MARKERS = (
    "è", "sono", "era", "diventa", "resta", "rimane", "ha", "hanno",
    "partecipa", "ha partecipato", "guida", "dirige", "sostiene",
    "promuove", "racconta", "spiega", "collega", "influenza", "causa",
    "provoca", "determina", "sorge", "avviene", "accade", "segue",
)

_ENTITY_HINTS = {
    "storico capitano": "persona",
    "capitano": "persona",
    "presidente": "persona",
    "allenatore": "persona",
    "commissario": "persona",
    "enclave": "luogo",
    "città": "luogo",
    "capitale": "luogo",
    "isola": "luogo",
    "regione": "luogo",
    "stato": "luogo",
    "vertice": "evento",
    "elezioni": "evento",
    "partita": "evento",
    "campagna": "evento",
    "società": "organizzazione",
    "azienda": "organizzazione",
    "club": "organizzazione",
    "squadra": "organizzazione",
    "governo": "organizzazione",
    "parlamento": "organizzazione",
    "commissione": "organizzazione",
    "memoria volatile": "oggetto",
    "processore": "oggetto",
}


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().strip()


def _clean_text(text: str) -> str:
    text = _norm_ws(text or "")
    text = re.sub(_URL_RE, "", text)
    text = re.sub(_HTML_RE, "", text)
    text = re.sub(_LEGAL_RE, "", text)
    text = re.sub(_COOKIE_RE, "", text)
    text = re.sub(_SOCIAL_RE, "", text)
    text = re.sub(_QA_RE, "", text)
    text = re.sub(_SELFREQ_RE, "", text)
    text = re.sub(_SITE_HEADER_RE, "", text)
    text = text.replace("|", " ")
    return _norm_ws(text.strip(" .;:-,!?()"))


class KnowledgeCleaner:
    """Deterministic cleaning + entity extraction + semantic validation."""

    # ── public API ────────────────────────────────────────────────

    def clean_text(self, text: str) -> str:
        return _clean_text(text)

    def clean_items(self, items: List[Any]) -> Tuple[List[Any], List[Any]]:
        cleaned: List[Any] = []
        rejected: List[Any] = []
        for item in items or []:
            content = _norm_ws(getattr(item, "content", "") or "")
            cleaned_content = _clean_text(content)
            if not self.semantic_validation(cleaned_content):
                rejected.append(item)
                continue
            try:
                item.content = cleaned_content
            except Exception as exc:
                log_silent_error("knowledge_cleaning", "internal", exc=exc)
            cleaned.append(item)
        return cleaned, rejected

    def is_noise(self, text: str) -> bool:
        return not self.semantic_validation(_clean_text(text))

    # ── semantic validation ───────────────────────────────────────

    def semantic_validation(self, text: str) -> bool:
        text = _norm_ws(text or "")
        if not text or len(text) < 15:
            return False
        if _URL_RE.search(text) or _HTML_RE.search(text):
            return False
        if _LEGAL_RE.search(text) or _COOKIE_RE.search(text):
            return False
        if _SOCIAL_RE.search(text) or _QA_RE.search(text):
            return False
        if _SELFREQ_RE.search(text) or _SITE_HEADER_RE.match(text):
            return False
        if _MENU_RE.match(text) or _ISOLATED_WORD_RE.match(text):
            return False
        words = [w for w in text.split() if w.lower() not in _STOPWORDS]
        if len(words) < 3:
            return False
        low = text.lower()
        has_verb = any(v in low for v in _VERB_MARKERS)
        has_entity = bool(self.extract_entities(text))
        if not has_verb and not has_entity:
            return False
        return True

    # ── entity extraction / NER heuristics ────────────────────────

    def extract_entities(self, text: str) -> List[Dict[str, str]]:
        entities: List[Dict[str, str]] = []
        seen: set = set()
        low = text.lower()
        for marker, etype in _ENTITY_HINTS.items():
            if marker in low:
                # entity = the proper noun near the marker
                idx = low.find(marker)
                before = text[:idx].strip(" .,;:()[]")
                name = before.split()[-1] if before.split() else ""
                if name and _norm(name) not in seen:
                    seen.add(_norm(name))
                    entities.append({"name": name, "type": etype})
        for m in re.finditer(r"[A-ZÀ-Ü][\w’'’-]*", text):
            tok = m.group(0)
            nk = _norm(tok)
            if len(nk) < 3 or nk in _STOPWORDS or nk in seen:
                continue
            prev = text[:m.start()].rstrip()
            if not prev or prev[-1] in ".!?;:":
                continue
            seen.add(nk)
            entities.append({"name": tok, "type": self._guess_type(tok, text)})
        return entities[:10]

    @staticmethod
    def _guess_type(name: str, text: str) -> str:
        low = text.lower()
        if any(k in low for k in ("ha partecipato", "presidente", "capitano",
                                  "allenatore", "commissario", "ha firmato",
                                  "ha incontrato", "ha visitato", "dirige",
                                  "guida", "sostiene")):
            return "persona"
        if any(k in low for k in ("enclave", "città", "capitale di", "isola",
                                  "regione", "confine", "frontiera")):
            return "luogo"
        return "entità"

    # ── noise statistics ──────────────────────────────────────────

    def statistics(self, items: List[Any]) -> Dict[str, Any]:
        cleaned, rejected = self.clean_items(items)
        return {
            "processed": len(items),
            "kept": len(cleaned),
            "rejected": len(rejected),
            "rejection_rate": round(len(rejected) / max(1, len(items)), 3),
            "rejected_samples": [
                _norm_ws(getattr(i, "content", ""))[:100] for i in rejected[:5]
            ],
        }
