from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.concept_validation")


_NOISE_TOKENS = {
    "tim", "sie", "mostra", "interni", "durante", "nuovo", "nuova", "nuovi",
    "post", "per", "con", "senza", "oltre", "verso", "sotto", "sopra",
    "dopo", "prima", "quindi", "inoltre", "tuttavia", "perché", "perche",
    "anche", "solo", "ogni", "ogni", "molto", "poco", "troppo", "più", "piu",
    "meno", "ecco", "così", "cosi", "allora", "quello", "questa", "questo",
    "questi", "queste", "quelli", "quelle", "when", "while", "then", "also",
    "with", "from", "into", "after", "before", "under", "over", "through",
    "about", "because", "however", "therefore", "always", "never", "often",
    "sometimes", "already", "still", "again", "show", "shows", "display",
    "click", "press", "enter", "select", "open", "close", "page", "click",
    "button", "menu", "toolbar", "tab", "window",
    "della", "dello", "delle", "dei", "degli", "del", "dal", "dalla",
    "dallo", "dalle", "dai", "dagli", "al", "alla", "allo", "alle", "ai",
    "agli", "nel", "nella", "nello", "nelle", "nei", "negli", "sul",
    "sulla", "sullo", "sulle", "sui", "sugli", "non", "si", "ci", "vi",
    "ne", "che", "se", "tra", "fra", "a", "ad", "da", "di", "in", "su",
    "una", "un", "uno", "un'", "alcuni", "alcune", "ogni", "tutti", "tutte",
    "questo", "questi",
    # Italian definite/indefinite articles (the root cause of "La" becoming
    # a node) and pronouns: a capitalized article is still an article.
    "il", "lo", "la", "i", "gli", "le", "l'", "the", "an",
    "io", "tu", "lui", "lei", "noi", "voi", "loro", "egli", "ella",
    "esso", "essa", "essi", "esse", "you", "he", "she", "we", "they",
    "me", "him", "her", "us", "them",
}

_GENERIC_NOUNS = {
    "cosa", "parte", "modo", "caso", "punto", "tipo", "stato", "processo",
    "sistema", "elemento", "componente", "oggetto", "valore", "dato", "dati",
    "informazione", "informazioni", "contenuto", "attività", "attivita",
    "area", "campo", "contesto", "struttura", "thing", "stuff",
    "item", "way", "kind", "type", "part", "case", "point", "data", "info",
}

_VERB_PATTERNS = [
    r"^(essere|avere|fare|dire|andare|venire|potere|volere|dare|vedere|sapere|stare|parlare|pensare|trovare|chiedere|portare|lasciare|mettere|sembrare|prendere|uscire|chiamare|arrivare|passare|dovere|tornare|uscire|cercare|trovare|capire|rendere|perdere|scrivere|leggere|creare|usare|utilizzare|mostrare|produrre|fornire|ottenere|cambiare|sviluppare|costruire|lavorare|studiare|imparare|insegnare|rispondere|vedere|guardare|ascoltare|sentire|aprire|chiudere|iniziare|finire|continuare|rimanere|diventare|succedere|esistere|seguire|ricordare|dimenticare|aiutare|provare|aspettare|sperare|immaginare|supporre|aumentare|diminuire|gestire|migliorare|funzionare|definire|rappresentare|contenere|comporre|descrivere|identificare|misurare|calcolare|confrontare|collegare|trasformare|convertire|valutare|analizzare|verificare|controllare|installare|eseguire|compilare|interpretare|importare|esportare|implementare|integrare|migrare|deploy|render|get|set|add|remove|update|delete|create|make|use|have|be|do|say|go|can|will|see|know|think|find|ask|call|put|take|come|look|give|tell|work|start|show|open|close|run|build|write|read|learn|teach|help|try|wait|hope|increase|decrease|manage|improve|function|define|represent|contain|describe|identify|measure|calculate|compare|connect|transform|convert|evaluate|analyze|check|install|execute|compile|interpret|import|export|implement|supportare|supporta|contiene|contengono|migliora|migliorano|semplifica|semplificano|gestisce|gestiscono|fornisce|forniscono|produce|producono|permette|permettono|consente|consentono|mostra|mostrano|serve|servono|aiuta|aiutano|richiede|richiedono|viene|vengono|consiste|costituisce)\w*$",
]

_FORBIDDEN_SUBSTRINGS = [
    "www.", "http://", "https://", "href=", "lorem", "example.com",
    "javascript:", "function()", "{", "}", "nullptr",
]


class ConceptValidationLayer:
    """Semantic filter applied BEFORE a node enters the Knowledge Graph.

    Answers the question: "does this element really represent knowledge?"
    Five criteria (spec v6.x section 3): semantic stability, document
    independence, reusable meaning, possible relations, future utility.
    """

    def __init__(
        self,
        min_score: float = 0.55,
        min_length: int = 2,
        max_length: int = 60,
        stopwords: Optional[set] = None,
        known_types: Optional[List[str]] = None,
    ):
        self.min_score = min_score
        self.min_length = min_length
        self.max_length = max_length
        self.stopwords = set(stopwords or _NOISE_TOKENS)
        self.known_types = known_types or [
            "concept", "language", "library", "class", "function", "module",
            "framework", "protocol", "algorithm", "data_structure", "tool",
            "technology", "standard", "paradigm", "package", "object", "type",
        ]

    # ── Public API ──

    def validate(self, label: str, context: Optional[str] = None) -> Dict[str, Any]:
        """Validate a candidate concept label. Returns score + flags + decision."""
        label = self._clean(label)
        if not label:
            return self._result(label, 0.0, ["vuoto"])
        if len(label) < self.min_length:
            return self._result(label, 0.0, ["troppo corto"])
        if len(label) > self.max_length:
            return self._result(label, 0.2, ["troppo lungo"])
        if any(b in label.lower() for b in _FORBIDDEN_SUBSTRINGS):
            return self._result(label, 0.0, ["token di rumore"])

        flags: List[str] = []
        scores: List[float] = []

        stability = self._semantic_stability(label)
        independence = self._document_independence(label, context)
        reusability = self._reusable_meaning(label)
        relations = self._relation_potential(label)
        utility = self._future_utility(label)

        scores = [stability, independence, reusability, relations, utility]
        if stability < 0.4:
            flags.append("stabilità bassa")
        if independence < 0.4:
            flags.append("dipendente dal documento")
        if reusability < 0.4:
            flags.append("significato non riutilizzabile")
        if relations < 0.4:
            flags.append("poche relazioni possibili")
        if utility < 0.4:
            flags.append("utilità futura incerta")

        score = 0.30 * stability + 0.20 * independence + 0.20 * reusability \
            + 0.15 * relations + 0.15 * utility
        result = self._result(label, round(score, 3), flags)
        # semantic stability is a gate: noise tokens can never become concepts
        if stability < 0.4:
            result["accepted"] = False
        return result

    def is_valid(self, label: str, context: Optional[str] = None) -> bool:
        return self.validate(label, context)["accepted"]

    def filter(self, candidates: List[str],
               context: Optional[str] = None) -> List[Dict[str, Any]]:
        out = []
        for c in candidates:
            v = self.validate(c, context)
            if v["accepted"]:
                out.append(v)
        return out

    # ── Criteria ──

    def _semantic_stability(self, label: str) -> float:
        """Criterio 1: the label is a stable lexical form, not a verb, not noise."""
        low = label.lower()
        tokens = [w for w in re.findall(r"[A-Za-zÀ-ÿ']+", low)]
        if len(tokens) >= 2 and len({t for t in tokens}) < 2:
            return 0.1
        if tokens and tokens[0] in self.stopwords:
            return 0.1
        if len(tokens) >= 2 and tokens[-1] in self.stopwords:
            return 0.1
        if tokens and any(re.search(p, t) for t in tokens for p in _VERB_PATTERNS):
            return 0.1
        if low in self.stopwords or low in _GENERIC_NOUNS:
            return 0.1
        if any(re.search(p, low) for p in _VERB_PATTERNS):
            return 0.15
        if label[0].islower() and len(label) <= 4:
            return 0.3
        if label[0].isupper():
            # A capitalized article/pronoun is still noise: the uppercase
            # bonus must never override a stopword ("La", "The", "Sie").
            if low in self.stopwords:
                return 0.1
            return 0.9
        return 0.6

    def _document_independence(self, label: str,
                               context: Optional[str] = None) -> float:
        """Criterio 2: the meaning must not depend on a single document."""
        if not context:
            return 0.7
        n = self._count_in_context(label, context)
        if n >= 5:
            return 0.95
        if n >= 2:
            return 0.8
        if n == 1:
            return 0.55
        return 0.35

    @staticmethod
    def _count_in_context(label: str, context: str) -> int:
        """Count occurrences including simple plural/verbal inflections."""
        low = label.lower()
        stem = low[:-1] if len(low) > 5 and low[-1] in ("i", "e") else low
        if len(stem) <= 3:
            return context.lower().count(low)
        return sum(
            1 for w in re.findall(r"[A-Za-zÀ-ÿ']+", context.lower())
            if w == low or (w.startswith(stem) and len(w) <= len(low) + 2)
        )

    def _reusable_meaning(self, label: str) -> float:
        """Criterio 3: the label denotes a reusable, generalizable meaning."""
        low = label.lower()
        if any(w in low for w in ("python", "java", "javascript", "c++", "rust",
                                  "sql", "html", "css", "linux", "docker")):
            return 0.95
        if re.search(r"^\w+ing$", low) and len(low) > 6:
            return 0.45
        if " " in label and all(w[0].isupper() for w in label.split()):
            return 0.85
        return 0.65

    def _relation_potential(self, label: str) -> float:
        """Criterio 4: the concept can participate in relations (has/has_a/supports...)."""
        low = label.lower()
        if label[0].isupper() and len(label) > 2:
            return 0.85
        if any(t in low for t in self.known_types):
            return 0.9
        return 0.55

    def _future_utility(self, label: str) -> float:
        """Criterio 5: expected to be queried again later."""
        if re.search(r"^[A-ZÀ-Ý][a-zà-öø-ÿ]+$", label):
            return 0.85
        if " " in label and len(label) > 6:
            return 0.8
        return 0.5

    # ── Helpers ──

    @staticmethod
    def _clean(label: str) -> str:
        label = unicodedata.normalize("NFKC", label or "")
        label = label.strip().strip(".,;:!?()\"'[]{}*_#-")
        label = re.sub(r"\s+", " ", label)
        return label

    @staticmethod
    def _result(label: str, score: float, flags: List[str]) -> Dict[str, Any]:
        return {
            "label": label,
            "score": round(float(score), 3),
            "accepted": score >= 0.55,
            "flags": list(flags),
        }
