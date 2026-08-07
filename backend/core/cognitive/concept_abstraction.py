"""Concept Abstraction Layer.

Separates the levels TOKEN → TERM → CONCEPT → KNOWLEDGE and transforms raw
memory elements into structured, validated concept records. Every learned
element is represented as:

    {
        concept_id,
        name,
        definition,
        category,
        importance,
        confidence,
        source,
        relations,
        examples
    }

A bare token ("RAM") is not a concept: it becomes one only when it carries a
definition, a category and at least a semantic anchor (relation or example).
"""

from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import logging

log = logging.getLogger("aeon.concept_abstraction")

TOKEN = "token"
TERM = "term"
CONCEPT = "concept"
KNOWLEDGE = "knowledge"

_ID_PATTERN = re.compile(
    r"\b(?:concept|relation|experience|belief|exp|item|node|edge|thought|"
    r"hypothesis|revision|k|id)[_-][0-9a-zA-Z]{2,}\b"
)
_HTML_RE = re.compile(r"<[^>]+>", re.IGNORECASE)
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)

_CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "politica europea": ["politica", "vertice", "governo", "elezioni",
                         "presidente", "parlamento", "unione europea",
                         "commissione", "europeo", "consiglio", "meloni",
                         "schlein", "tajani", "salvini", "lega", "pd"],
    "calcio": ["calcio", "milan", "inter", "juventus", "serie a", "coppa",
               "capitano", "gol", "stadio", "partita", "baresi", "allenatore",
               "roma", "napoli", "sportmediaset", "supercoppa"],
    "cronaca": ["cronaca", "incidente", "omicidio", "furto", "tribunale",
                "polizia", "indagine", "procura", "sentenza", "reato"],
    "migrazione": ["migrazion", "ceuta", "melilla", "profughi", "rifugiati",
                   "frontiera", "sbarchi", "clandestin", "asilo", "flussi"],
    "economia": ["economia", "mercato", "inflazione", "borsa", "azienda",
                 "finanza", "banche", "debito", "crescita", "export"],
    "scienza e tecnologia": ["scienza", "tecnologia", "software", "app",
                             "internet", "intelligenza artificiale", "fisica",
                             "biologia", "ricerca", "tutorial", "android",
                             "e-mail", "web", "video"],
    "cultura": ["cultura", "arte", "libri", "film", "musica", "cinema",
                "mostra", "letteratura", "autore"],
    "sport": ["sport", "olimpiadi", "tennis", "basket", "f1", "motogp",
              "ciclismo", "atletica"],
    "computer hardware": ["ram", "cpu", "memoria volatile", "hardware",
                          "processore", "scheda", "gpu", "ssd", "hard disk"],
    "attualità italiana": ["italia", "milano", "roma", "napoli", "torino",
                           "governo italiano", "parlamento italiano"],
}

_CATEGORY_FALLBACK = "conoscenza generale"

_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "di", "del", "della", "dei", "delle",
    "degli", "un", "uno", "una", "e", "ed", "o", "a", "ad", "da", "dal",
    "dalla", "in", "con", "per", "su", "che", "come", "cosa", "se", "ma",
    "anche", "non", "più", "piu", "tra", "fra", "era", "erano", "sta",
    "stava", "stato", "stata", "stati", "state", "tutto", "tutti", "tutte",
    "tutta", "questo", "questa", "questi", "queste", "quello", "quella",
    "quelli", "quelle", "oltre", "verso", "durante", "dopo", "prima", "ogni",
    "nessun", "nessuno", "nessuna", "molto", "molta", "molti", "molte",
    "poco", "poca", "pochi", "poche", "quindi", "allora", "perciò", "pero",
    "ovvero", "cioè", "invece", "ecco", "ancora", "sempre", "già", "poi",
    "appena", "quasi", "soltanto", "insieme", "oppure", "ultimo", "ultima",
    "ultimi", "ultime", "home", "news", "cerca", "accedi", "login",
    "registrati", "categoria", "categorie", "the", "and", "for", "with",
}


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().strip()


class AbstractionLevel(Enum):
    TOKEN = "token"
    TERM = "term"
    CONCEPT = "concept"
    KNOWLEDGE = "knowledge"


@dataclass
class ConceptRecord:
    concept_id: str
    name: str
    definition: str = ""
    category: str = ""
    importance: float = 0.0
    confidence: float = 0.0
    source: str = "memory"
    relations: List[Dict[str, str]] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept_id": self.concept_id,
            "name": self.name,
            "definition": self.definition,
            "category": self.category,
            "importance": round(float(self.importance), 3),
            "confidence": round(float(self.confidence), 3),
            "source": self.source,
            "relations": self.relations[:8],
            "examples": self.examples[:5],
        }


class ConceptAbstractionLayer:
    """Turns raw memory elements into structured concept records.

    Level separation:
        TOKEN     -> isolated word without context ("RAM")
        TERM      -> recurring word with frequency but no definition
        CONCEPT   -> word/phrase with definition, category, relations
        KNOWLEDGE -> concept whose relations are validated and consolidated
    """

    def __init__(self) -> None:
        self._id_counter = 0

    # ── level classification ─────────────────────────────────────

    @staticmethod
    def classify(name: str, definition: str = "", relations: Optional[List] = None,
                 occurrences: int = 0) -> AbstractionLevel:
        name = _norm_ws(name or "")
        if not name or len(name) < 3:
            return AbstractionLevel.TOKEN
        has_def = len(_norm_ws(definition)) >= 8
        has_rels = bool(relations)
        if has_def and has_rels and occurrences >= 2:
            return AbstractionLevel.KNOWLEDGE
        if has_def and has_rels:
            return AbstractionLevel.CONCEPT
        if occurrences >= 2 or has_def:
            return AbstractionLevel.TERM
        return AbstractionLevel.TOKEN

    # ── public API ────────────────────────────────────────────────

    def build_concept(
        self,
        name: str,
        definition: str = "",
        category: str = "",
        importance: float = 0.0,
        confidence: float = 0.0,
        source: str = "memory",
        relations: Optional[List[Dict[str, str]]] = None,
        examples: Optional[List[str]] = None,
    ) -> ConceptRecord:
        name = self._clean_name(name)
        if not category:
            category = self._category_for(name)
        self._id_counter += 1
        return ConceptRecord(
            concept_id=f"concept_{self._id_counter:06d}",
            name=name,
            definition=_norm_ws(definition)[:200],
            category=category,
            importance=round(float(np.clip(importance, 0.0, 1.0)), 3),
            confidence=round(float(np.clip(confidence, 0.0, 1.0)), 3),
            source=source,
            relations=[r for r in (relations or []) if self._valid_relation(r)][:8],
            examples=[_norm_ws(e)[:120] for e in (examples or []) if _norm_ws(e)][:5],
        )

    def abstraction_from_items(
        self,
        items: List[Any],
        relations: Optional[List[Dict[str, Any]]] = None,
        concept_pool: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[ConceptRecord]:
        """Build concept records from memory items (documents/statements)."""
        statements: List[str] = []
        for item in items or []:
            content = _norm_ws(getattr(item, "content", "") or "")
            if content and not _URL_RE.search(content) and not _HTML_RE.search(content):
                statements.append(content)

        pool: Dict[str, Dict[str, Any]] = {}
        for s in statements:
            for noun in self._proper_nouns(s):
                key = _norm(noun)
                if key not in pool:
                    pool[key] = {
                        "name": noun, "occurrences": 0, "confidence": 0.0,
                        "examples": [], "source": "experience",
                    }
                pool[key]["occurrences"] += 1
                pool[key]["confidence"] = min(0.95, pool[key]["confidence"] + 0.1)
                pool[key]["examples"].append(s[:140])
        for key, meta in (concept_pool or {}).items():
            name = meta.get("label", "") or meta.get("name", "")
            if not name:
                continue
            nk = _norm(name)
            if nk not in pool:
                pool[nk] = {
                    "name": name, "occurrences": meta.get("occurrences", 1),
                    "confidence": float(meta.get("confidence", 0.6)),
                    "examples": [], "source": meta.get("origin", "concept_formation"),
                }
            else:
                pool[nk]["occurrences"] += int(meta.get("occurrences", 0))

        rels = [r for r in (relations or []) if isinstance(r, dict)]
        records: List[ConceptRecord] = []
        for key, meta in pool.items():
            name = meta["name"]
            definition = self._definition_for(name, statements)
            level = self.classify(name, definition, self._relations_for(name, rels),
                                  meta["occurrences"])
            if level in (AbstractionLevel.TOKEN, AbstractionLevel.TERM):
                continue
            records.append(self.build_concept(
                name=name,
                definition=definition,
                importance=self._importance(meta["occurrences"], len(statements)),
                confidence=float(meta["confidence"]),
                source=meta["source"],
                relations=self._relations_for(name, rels),
                examples=meta["examples"],
            ))
        records.sort(key=lambda c: (c.importance, c.confidence), reverse=True)
        return records

    # ── helpers ───────────────────────────────────────────────────

    @staticmethod
    def _clean_name(name: str) -> str:
        name = _norm_ws(name or "").strip(".,;:!?()[]{}\"'")
        name = re.sub(_ID_PATTERN, "", name)
        name = _norm_ws(name)
        return name[:80]

    @staticmethod
    def _proper_nouns(text: str) -> List[str]:
        nouns: List[str] = []
        seen = set()
        for m in re.finditer(r"[A-ZÀ-Ü][\w’'’-]*", text):
            tok = m.group(0)
            low = _norm(tok)
            if len(low) < 3 or low in _STOPWORDS or low in seen:
                continue
            prev = text[:m.start()].rstrip()
            if not prev or prev[-1] in ".!?;:":
                continue
            seen.add(low)
            nouns.append(tok)
        return nouns[:8]

    @staticmethod
    def _definition_for(name: str, statements: List[str]) -> str:
        low_name = _norm(name)
        best = ""
        for s in statements:
            if low_name in _norm(s):
                cand = s
                if len(cand) > len(best):
                    best = cand
        return best[:200]

    @staticmethod
    def _category_for(name: str) -> str:
        low = _norm(name)
        for category, keywords in _CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw in low:
                    return category
        return _CATEGORY_FALLBACK

    @staticmethod
    def _relations_for(name: str, relations: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        out: List[Dict[str, str]] = []
        low = _norm(name)
        for r in relations:
            source = _norm_ws(r.get("source", ""))
            target = _norm_ws(r.get("target", ""))
            rel = _norm_ws(r.get("relation", ""))
            if not source or not rel or source.lower() == target.lower():
                continue
            if _norm(source) == low or (target and _norm(target) == low):
                out.append({
                    "source": source,
                    "relation": rel,
                    "target": target,
                })
        return out[:8]

    @staticmethod
    def _valid_relation(r: Dict[str, str]) -> bool:
        source = _norm_ws(r.get("source", ""))
        relation = _norm_ws(r.get("relation", ""))
        target = _norm_ws(r.get("target", ""))
        if not source or not relation:
            return False
        if source.lower() == target.lower():
            return False
        if len(relation) < 3 or len(source) < 3:
            return False
        return True

    @staticmethod
    def _importance(occurrences: int, n_statements: int) -> float:
        freq = min(1.0, occurrences / max(3, int(n_statements / 2)))
        return round(float(np.clip(0.4 * freq + 0.3 * min(1.0, occurrences / 4.0), 0.0, 1.0)), 3)


class ConceptQualityValidator:
    """A concept is real only when it carries semantic substance.

    Rejects bare tokens: no definition, no category and no relation/example.
    """

    @staticmethod
    def validate(concept: ConceptRecord) -> Tuple[float, bool, List[str]]:
        issues: List[str] = []
        if not concept.name or len(concept.name) < 3:
            issues.append("nome concetto mancante o troppo corto")
        if len(_norm_ws(concept.definition)) < 8:
            issues.append("definizione mancante o insufficiente")
        if not concept.category or concept.category == _CATEGORY_FALLBACK:
            issues.append("categoria non determinata")
        if not concept.relations and not concept.examples:
            issues.append("nessun ancoraggio semantico (relazioni o esempi)")
        if concept.confidence <= 0.0:
            issues.append("confidenza nulla")
        level = ConceptAbstractionLayer.classify(
            concept.name, concept.definition, concept.relations, 2)
        if level not in (AbstractionLevel.CONCEPT, AbstractionLevel.KNOWLEDGE):
            issues.append("il concetto è ancora un semplice token/termine")
        ok = not issues
        score = concept.confidence
        if ok:
            score = min(0.95, 0.5 + 0.2 * int(bool(concept.definition)) +
                        0.15 * int(bool(concept.relations)) +
                        0.1 * int(bool(concept.examples)))
        else:
            score = min(score, 0.30)
        return round(float(np.clip(score, 0.0, 1.0)), 3), ok, issues

    @staticmethod
    def validate_batch(concepts: List[ConceptRecord]) -> List[ConceptRecord]:
        return [c for c in concepts if ConceptQualityValidator.validate(c)[1]]
