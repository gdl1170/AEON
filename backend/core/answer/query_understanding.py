"""Query understanding — deterministico, zero-LLM (spec R12-I01/I03).

Decompone la query in: intent (factual / relational / causal / temporal /
procedural / diagnostic / multi_hop / contradiction / unknown), entita
candidate risolte SOLO dal registry KG, relazioni attese (aliases verso
relazioni canoniche di RELATION_TAXONOMY), vincoli temporali, negazione,
concepts/attributes residue.

Deterministico: stessa query + stesso registry -> stessa struttura byte.
Mai inventa: se l'entita non e nel registry, resta non risolta (e a valle
la risposta puo essere UNKNOWN, abstention onesta, mai invenzione).
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional

INTENT_KEYWORDS = {
    "factual": ["cos'è", "cos'e", "che cos'è", "che cos'e", "chi è", "chi e",
                "definisci", "che cosa è", "che cosa e", "cos è"],
    "relational": ["relazione", "legame", "collegamento", "collegato",
                   "correlato", "dipende da", "usa", "utilizza", "legato a"],
    "causal": ["perché", "perche", "causa", "provoca", "determina", "porta a"],
    "temporal": ["quando", "prima di", "dopo", "da quando", "storicamente",
                 "nel tempo"],
    "procedural": ["come si", "come faccio", "procedura", "passi", "istruzioni"],
    "diagnostic": ["perch", "diagnosi", "problema", "errore", "bug"],
    "multi_hop": ["relazione tra", "come sono collegati", "in che modo"],
    "contradiction": ["contraddizione", "conflitto", "incoerenza"],
}

ANSWER_MODE_BY_INTENT = {
    "factual": "direct",
    "relational": "direct",
    "causal": "causal",
    "temporal": "direct",
    "procedural": "procedural",
    "diagnostic": "diagnostic",
    "multi_hop": "explanatory",
    "contradiction": "comparative",
    "unknown": "direct",
}

STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "di", "a", "da",
    "in", "con", "su", "per", "tra", "fra", "che", "e", "o", "ma", "se",
    "come", "quale", "quali", "cosa", "cos'è", "cos'e", "del", "dello", "della",
    "dei", "degli", "delle", "mi", "ti", "si", "ci", "vi", "l", "è", "e'",
    "ne", "al", "allo", "alla", "ai", "agli", "alle", "dal", "dallo", "dalla",
    "viene", "vengono", "può", "puo", "posso", "essere", "sono", "nel", "nella",
    "qual", "quanti", "quante",
}

# Alias linguistici (IT) verso relazioni CANONICHE della RELATION_TAXONOMY.
# Scan in ordine di lunghezza descrescente per preferire le forme lunghe.
RELATION_ALIASES = {
    "written_in": "written_in",
    "written in": "written_in",
    "scritto in": "written_in",
    "scritta in": "written_in",
    "scritti in": "written_in",
    "scritte in": "written_in",
    "implementato in": "implemented_in",
    "implementata in": "implemented_in",
    "dipende da": "depends_on",
    "richiede": "requires",
    "è parte di": "part_of",
    "e parte di": "part_of",
    "fa parte di": "part_of",
    "parte di": "part_of",
    "contiene": "contains",
    "contraddice": "contradicts",
    "usa": "uses",
    "utilizza": "uses",
    "causato da": "caused_by",
    "causa": "causes",
    "provoca": "causes",
    "produce": "produces",
    "prodotto da": "produced_by",
    "produce da": "produced_by",
    "sostiene": "supports",
    "supporta": "supports",
    "si basa su": "based_on",
    "basato su": "based_on",
    "deriva da": "derived_from",
    "segue": "follows",
    "precede": "precedes",
    "opposto a": "opposes",
    "stesso di": "same_as",
    "stessa di": "same_as",
    "uguale a": "same_as",
}

NEGATION_WORDS = {"non", "no", "not", "mai", "senza", "niente", "nulla",
                  "neppure", "nemmeno"}

_TEMPORAL_TOKENS = {
    "storicamente", "prima", "dopo", "nel tempo", "da quando", "adesso",
    "oggi", "attuale", "storico", "obsoleto", "nuovo", "vecchio",
}


class QueryPlan:
    """Contratto canonico di comprensione query (spec R12 §5).

    Campi esistenti (back-compat) + campi R12 (constraints, negation,
    normalized, concepts, attributes, resolved_entities, answer_mode).
    """

    __slots__ = (
        "intent", "entities", "relations", "temporal", "raw", "tokens",
        "normalized", "concepts", "attributes", "negation", "constraints",
        "resolved_entities", "unresolved_entities", "answer_mode",
    )

    def __init__(
        self,
        intent: str = "unknown",
        entities: Optional[List[str]] = None,
        relations: Optional[List[str]] = None,
        temporal: Optional[str] = None,
        raw: str = "",
        tokens: Optional[List[str]] = None,
        normalized: str = "",
        concepts: Optional[List[str]] = None,
        attributes: Optional[List[str]] = None,
        negation: bool = False,
        constraints: Optional[List[str]] = None,
        resolved_entities: Optional[List[str]] = None,
        unresolved_entities: Optional[List[str]] = None,
        answer_mode: str = "direct",
    ):
        self.intent = intent
        self.entities = entities or []
        self.relations = relations or []
        self.temporal = temporal
        self.raw = raw
        self.tokens = tokens or []
        self.normalized = normalized
        self.concepts = concepts or []
        self.attributes = attributes or []
        self.negation = negation
        self.constraints = constraints or []
        self.resolved_entities = resolved_entities or []
        self.unresolved_entities = unresolved_entities or []
        self.answer_mode = answer_mode

    def to_dict(self) -> dict:
        return {
            "intent": self.intent,
            "entities": list(self.entities),
            "relations": list(self.relations),
            "temporal": self.temporal,
            "raw": self.raw,
            "tokens": list(self.tokens),
            "normalized": self.normalized,
            "concepts": list(self.concepts),
            "attributes": list(self.attributes),
            "negation": self.negation,
            "constraints": list(self.constraints),
            "resolved_entities": list(self.resolved_entities),
            "unresolved_entities": list(self.unresolved_entities),
            "answer_mode": self.answer_mode,
        }


def _intent_of(q: str) -> str:
    ql = q.lower().strip()
    # Priorita definita (non ordine-dict): i pattern piu specifici vincono.
    # "contradiction" > multi_hop > "causa"/"perche" > diagnostico (provoca/
    # errore/bug SENZA perche: un "perche" e sempre causale) > temporale >
    # procedurale > relazionale > factual. "in che modo"/"come sono collegati"
    # (multi_hop) precede "collegato" (relational).
    for intent in ("contradiction", "multi_hop", "causal", "diagnostic",
                   "temporal", "procedural", "relational", "factual"):
        for kw in INTENT_KEYWORDS[intent]:
            if kw in ql:
                return intent
    return "factual"


def _resolve_entities(q: str, registry: Optional[List[str]]) -> List[str]:
    if not registry:
        return []
    ql = q.lower()
    found = []
    for node in sorted(registry, key=lambda s: (-len(str(s)), str(s))):
        if not isinstance(node, str):
            continue
        nl = node.lower().strip()
        if nl and nl in ql:
            found.append(node)
    known = set()
    ordered = []
    for node in found:
        nl = node.lower()
        if nl not in known:
            known.add(nl)
            ordered.append(node)
    return ordered


def _resolve_relations(q: str) -> List[str]:
    """Aliases linguistici verso relazioni canoniche della RELATION_TAXONOMY.

    Scansione deterministica: aliases ordinati per lunghezza descrescente, poi
    menzioni dirette dei nomi canonici (ad es. "written_in").
    """
    ql = (q or "").lower().strip()
    found: List[str] = []
    seen = set()
    aliases = sorted(RELATION_ALIASES, key=len, reverse=True)
    for alias in aliases:
        # Word-boundary matching: evita che "legato a" matchi dentro
        # "collegato a" o che "usa" matchi dentro "usato da".
        if re.search(r"\b" + re.escape(alias) + r"\b", ql):
            rel = RELATION_ALIASES[alias]
            if rel not in seen:
                seen.add(rel)
                found.append(rel)
    # Menzione diretta di una relazione canonica (es. "written_in" in inglese).
    canonical_names = {
        "written_in", "used_by", "used by", "implements", "implemented_in",
        "depends_on", "requires", "part_of", "contains", "contradicts",
        "causes", "caused_by", "evidence_for", "evidence_against", "same_as",
    }
    for name in sorted(canonical_names, key=len, reverse=True):
        if re.search(r"\b" + re.escape(name) + r"\b", ql) and name not in seen:
            seen.add(name)
            found.append(name.replace(" ", "_"))
    return found


def _detect_negation(q: str) -> bool:
    words = set(q.lower().split())
    return bool(words & NEGATION_WORDS)


def _detect_temporal(q: str) -> Optional[str]:
    ql = q.lower()
    for t in sorted(_TEMPORAL_TOKENS, key=len, reverse=True):
        if t in ql:
            return t
    return None


def _extract_concepts(q: str, entities: List[str]) -> List[str]:
    """Contenuto lessicale residuo (dopo stopwords), ordinato per lunghezza."""
    low = q.lower()
    for ent in entities:
        low = low.replace(ent.lower(), " ")
    words = [w.strip(".,;:!?()'’\"") for w in low.split()]
    concepts = [w for w in words if len(w) >= 3 and w not in STOPWORDS]
    # dedup preservando ordine
    seen = set()
    out = []
    for w in concepts:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return sorted(out, key=len, reverse=True)


def _extract_attributes(q: str, concepts: List[str]) -> List[str]:
    """Vincoli/attributi semplici: testi dopo pattern comparativi/condizionali."""
    ql = q.lower()
    attributes = []
    for marker in ("che sia ", "che sono ", "che è ", "senza ", "oltre a "):
        idx = ql.find(marker)
        if idx >= 0:
            rest = ql[idx + len(marker):].split()
            if rest:
                attributes.append(rest[0].strip(".,;:!?"))
    return attributes


def _detect_constraints(q: str) -> List[str]:
    """Vincoli espliciti (condizioni attesa/confronto) per il retrieval."""
    ql = q.lower()
    constraints = []
    if "prima di" in ql or "dopo " in ql:
        constraints.append("temporal_bounded")
    if "più di" in ql or "piu di" in ql or "meno di" in ql:
        constraints.append("magnitude_bounded")
    if "senza " in ql:
        constraints.append("exclusion")
    return constraints


def understand(query: str, kg_nodes: Optional[List[str]] = None) -> QueryPlan:
    q = (query or "").strip()
    entities = _resolve_entities(q, kg_nodes)
    relations = _resolve_relations(q)
    intent = _intent_of(q)
    # Contradiction implicita per relazioni opposte esplicite.
    if not intent == "contradiction" and any(
        r in ("evidence_against", "contradicts") for r in relations
    ):
        intent = "contradiction"
    normalized = " ".join(q.lower().split())
    concepts = _extract_concepts(q, entities)
    return QueryPlan(
        intent=intent,
        entities=entities,
        relations=relations,
        temporal=_detect_temporal(q),
        raw=q,
        tokens=[t.lower() for t in q.split()],
        normalized=normalized,
        concepts=concepts,
        attributes=_extract_attributes(q, concepts),
        negation=_detect_negation(q),
        constraints=_detect_constraints(q),
        answer_mode=ANSWER_MODE_BY_INTENT.get(intent, "direct"),
    )