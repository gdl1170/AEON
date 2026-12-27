"""Abstract Reasoning Layer (ARL) — formazione e valutazione di concetti astratti.

Il modulo crea un livello tra l'acquisizione informativa e il reasoning:

    Information Layer
            ↓
    Abstract Reasoning Layer
            ↓
    CandidateKnowledgeStore
            ↓
    Validation
            ↓
    Knowledge Graph

L'ARL NON scrive mai direttamente nel Knowledge Graph: produce ipotesi
concettuali (AbstractConcept) che vengono sottoposte al CandidateKnowledgeStore
nello stato "candidate" e attendono la validazione del normale ciclo
Esperienza → Astrazione → Candidato → Validazione → Consolidamento.

Architettura ibrida:
    1. NeuralPatternNetwork   — riconoscimento di strutture, analogie tra
                               domini, emergenza di pattern;
    2. SymbolicReasoningEngine — coerenza logica, verifica inferenze,
                               individuazione contraddizioni;
    3. ConceptSynthesizer      — trasforma i pattern in candidati concettuali.

Ogni concetto astratto contiene: origine, principi utilizzati, analogie
individuate, confidence, livello di astrazione e stato di validazione.

È un modulo di sola scrittura per la generazione di candidati (via l'API
pubblica della Knowledge Acquisition Engine): non tocca internamente
KnowledgeAcquisitionEngine, Knowledge Graph, Candidate Validation,
Reasoning Engine né Neural Plasticity.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")

# Livello di astrazione di un concetto (dall'osservazione al principio universale).
class AbstractionLevel(IntEnum):
    CONCRETE = 1       # osservazione diretta, dato isolato
    CATEGORICAL = 2    # raggruppamento di osservazioni in una categoria
    STRUCTURAL = 3     # struttura o relazione tra elementi
    SYSTEMIC = 4       # comportamento di sistema (teoria dei sistemi, causalità)
    UNIVERSAL = 5      # principio/modello universale (matematico, filosofico)


LEVEL_LABELS: Dict[int, str] = {
    AbstractionLevel.CONCRETE.value: "osservazione concreta",
    AbstractionLevel.CATEGORICAL.value: "categoria",
    AbstractionLevel.STRUCTURAL.value: "struttura",
    AbstractionLevel.SYSTEMIC.value: "modello sistemico",
    AbstractionLevel.UNIVERSAL.value: "principio universale",
}


@dataclass
class AbstractConcept:
    """Ipotesi concettuale prodotta dall'ARL (stato: candidate).

    Non è conoscenza validata: è un candidato concettuale in attesa di
    validazione nel normale ciclo cognitivo.
    """

    label: str
    origin: List[str] = field(default_factory=list)          # domini/fonti origine
    principles: List[str] = field(default_factory=list)       # principi utilizzati
    analogies: List[str] = field(default_factory=list)        # analogie individuate
    confidence: float = 0.5
    abstraction_level: int = AbstractionLevel.CATEGORICAL.value
    validation_state: str = "candidate"
    evidence: List[str] = field(default_factory=list)
    source: str = "abstract_reasoning"
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __post_init__(self) -> None:
        if not self.label or not str(self.label).strip():
            raise ValueError("AbstractConcept requires a non-empty label")
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.abstraction_level = max(
            AbstractionLevel.CONCRETE.value,
            min(AbstractionLevel.UNIVERSAL.value, int(self.abstraction_level)),
        )

    @property
    def needs_validation(self) -> str:
        return "validazione"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "origin": self.origin[:8],
            "principles": self.principles[:8],
            "analogies": self.analogies[:8],
            "confidence": round(self.confidence, 3),
            "abstraction_level": self.abstraction_level,
            "abstraction_level_label": LEVEL_LABELS.get(
                self.abstraction_level, str(self.abstraction_level)),
            "validation_state": self.validation_state,
            "evidence": self.evidence[:10],
            "source": self.source,
            "created_at": round(self.created_at, 3),
        }

    def render(self) -> Dict[str, Any]:
        """Rappresentazione richiesta (spec §output): origine, principi,
        analogie, confidence, livello di astrazione, stato di validazione."""
        return {
            "concetto_candidato": self.label,
            "origine": self.origin[:8],
            "principi_utilizzati": self.principles[:8],
            "analogie_individuate": self.analogies[:8],
            "confidence": round(self.confidence, 3),
            "livello_astrazione": LEVEL_LABELS.get(
                self.abstraction_level, str(self.abstraction_level)),
            "stato": self.validation_state,
            "necessita": self.needs_validation,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "AbstractConcept | None":
        if not data or not str(data.get("label", "")).strip():
            return None
        try:
            return cls(
                label=str(data["label"]).strip(),
                origin=[str(o) for o in (data.get("origin") or [])],
                principles=[str(p) for p in (data.get("principles") or [])],
                analogies=[str(a) for a in (data.get("analogies") or [])],
                confidence=float(data.get("confidence", 0.5)),
                abstraction_level=int(data.get("abstraction_level", 2)),
                validation_state=str(data.get("validation_state", "candidate")),
                evidence=[str(e) for e in (data.get("evidence") or [])],
                source=str(data.get("source", "abstract_reasoning")),
                created_at=float(data.get("created_at", time.time())),
                id=str(data.get("id", uuid.uuid4().hex[:12])),
            )
        except (TypeError, ValueError):
            return None


# ── Relazione astratta (candidate) ───────────────────────────────────────────
@dataclass
class AbstractRelation:
    """Relazione astratta costruita dall'ARL (stato: candidate).

    Predicati ammessi dalla tassonomia del Knowledge Graph (RELATION_TAXONOMY):
    is_a, part_of, causes, affects, depends_on, same_as, supports, produces,
    associated_with, related, has_property, has, improves, enables, etc.

    Come gli AbstractConcept, una relazione astratta NON è conoscenza
    consolidata: è un candidato in attesa di validazione.
    """

    subject: str
    predicate: str
    object: str
    principle: str = "formal logic"
    confidence: float = 0.5
    abstraction_level: int = AbstractionLevel.STRUCTURAL.value
    validation_state: str = "candidate"
    evidence: List[str] = field(default_factory=list)
    source: str = "abstract_reasoning"
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __post_init__(self) -> None:
        if not self.subject or not str(self.subject).strip():
            raise ValueError("AbstractRelation requires a non-empty subject")
        if not self.object or not str(self.object).strip():
            raise ValueError("AbstractRelation requires a non-empty object")
        self.predicate = str(self.predicate or "related").strip().lower()
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.abstraction_level = max(
            AbstractionLevel.CONCRETE.value,
            min(AbstractionLevel.UNIVERSAL.value, int(self.abstraction_level)),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "principle": self.principle,
            "confidence": round(self.confidence, 3),
            "abstraction_level": self.abstraction_level,
            "abstraction_level_label": LEVEL_LABELS.get(
                self.abstraction_level, str(self.abstraction_level)),
            "validation_state": self.validation_state,
            "evidence": self.evidence[:10],
            "source": self.source,
            "created_at": round(self.created_at, 3),
        }

    def render(self) -> Dict[str, Any]:
        return {
            "relazione_candidata": f"{self.subject} {self.predicate} {self.object}",
            "soggetto": self.subject,
            "predicato": self.predicate,
            "oggetto": self.object,
            "principio_utilizzato": self.principle,
            "confidence": round(self.confidence, 3),
            "livello_astrazione": LEVEL_LABELS.get(
                self.abstraction_level, str(self.abstraction_level)),
            "stato": self.validation_state,
            "necessita": "validazione",
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "AbstractRelation | None":
        if not isinstance(data, dict) or not data.get("subject") or not data.get("object"):
            return None
        try:
            return cls(
                subject=str(data["subject"]).strip(),
                predicate=str(data.get("predicate", "related")),
                object=str(data["object"]).strip(),
                principle=str(data.get("principle", "formal logic")),
                confidence=float(data.get("confidence", 0.5)),
                abstraction_level=int(data.get("abstraction_level", 3)),
                validation_state=str(data.get("validation_state", "candidate")),
                evidence=[str(e) for e in (data.get("evidence") or [])],
                source=str(data.get("source", "abstract_reasoning")),
                created_at=float(data.get("created_at", time.time())),
                id=str(data.get("id", uuid.uuid4().hex[:12])),
            )
        except (TypeError, ValueError):
            return None


# ── Componente 1: Neural Pattern Network ─────────────────────────────────────

@dataclass
class Pattern:
    """Struttura emergente: insieme di membri che condividono una struttura."""

    kind: str
    features: List[str]
    members: List[str]
    domains: List[str]
    strength: float
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "features": self.features[:10],
            "members": self.members[:10],
            "domains": self.domains[:8],
            "strength": round(self.strength, 3),
        }


@dataclass
class Analogy:
    """Analogia strutturale tra due domini diversi."""

    source: str
    target: str
    shared_features: List[str]
    strength: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "shared_features": self.shared_features[:8],
            "strength": round(self.strength, 3),
        }

    def describe(self) -> str:
        return f"{self.source} ↔ {self.target} ({', '.join(self.shared_features[:3])})"


_STOP = {
    "della", "delle", "dei", "degli", "dello", "del", "di", "da", "in", "e",
    "ed", "o", "a", "ad", "il", "lo", "la", "i", "gli", "le", "un", "uno",
    "una", "con", "per", "che", "come", "the", "and", "for", "with", "of",
    "to", "is", "are",
}

_SYSTEMIC_FEATURES = {
    "sistema", "sistemi", "rete", "reti", "feedback", "retroazione",
    "emergenza", "adattivo", "adattivi", "autorganizzazione",
    "auto-organizzazione", "ciclo", "cicli", "dinamico", "dinamici",
}

_CAUSAL_FEATURES = {"causa", "causale", "causali", "effetto", "effetti", "causalità"}


class NeuralPatternNetwork:
    """Riconosce strutture, analogie e pattern emergenti tra elementi informativi."""

    def __init__(self, min_shared_features: int = 2,
                 similarity_threshold: float = 0.55) -> None:
        self.min_shared_features = max(1, int(min_shared_features))
        self.similarity_threshold = float(similarity_threshold)

    # ── tokenizzazione / features ──

    @staticmethod
    def _tokenize(label: str) -> List[str]:
        import re
        tokens = re.findall(r"[a-zà-ü0-9']+", (label or "").lower())
        return [t for t in tokens if t not in _STOP and len(t) >= 3]

    def _features_of(self, item: Dict[str, Any]) -> List[str]:
        feats = [str(f).strip().lower() for f in (item.get("features") or []) if f]
        if not feats:
            feats = self._tokenize(str(item.get("label", item.get("content", ""))))
        # entrambe le fonti concorrono senza duplicati
        out: List[str] = []
        for f in feats:
            if f and f not in out:
                out.append(f)
        return out[:20]

    # ── similarità ──

    @staticmethod
    def _jaccard(a: List[str], b: List[str]) -> float:
        if not a or not b:
            return 0.0
        union = set(a) | set(b)
        if not union:
            return 0.0
        return len(set(a) & set(b)) / len(union)

    @staticmethod
    def _cosine(a: Any, b: Any) -> float:
        if a is None or b is None:
            return 0.0
        import numpy as np
        try:
            x = np.asarray(a, dtype=np.float64).ravel()
            y = np.asarray(b, dtype=np.float64).ravel()
            if x.size == 0 or y.size == 0:
                return 0.0
            if x.size != y.size:
                return 0.0
            nx = np.linalg.norm(x)
            ny = np.linalg.norm(y)
            if nx == 0 or ny == 0:
                return 0.0
            return float(np.dot(x, y) / (nx * ny))
        except Exception:
            return 0.0

    def _items(self, raw_items: List[Any]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for it in raw_items or []:
            if isinstance(it, dict):
                item = dict(it)
            else:
                item = {"label": getattr(it, "label", None) or getattr(it, "content", ""),
                        "domain": getattr(it, "domain", None) or getattr(it, "source", "")}
                item["features"] = getattr(it, "features", None)
                item["embedding"] = getattr(it, "embedding", None)
            label = str(item.get("label", item.get("content", ""))).strip()
            if not label:
                continue
            item["label"] = label
            item["domain"] = str(item.get("domain") or "osservazione").strip()
            item["features"] = self._features_of(item)
            item["_id"] = item.get("id") or item.get("_id") or label
            out.append(item)
        return out

    # ── strutture emergenti ──

    def detect_structures(self, raw_items: List[Any]) -> List[Pattern]:
        items = self._items(raw_items)
        patterns: List[Pattern] = []
        if not items:
            return patterns
        if len(items) == 1:
            it = items[0]
            feats = it["features"]
            kind = self._classify(feats)
            patterns.append(Pattern(
                kind=kind,
                features=feats,
                members=[it["label"]],
                domains=[it["domain"]],
                strength=0.6 if feats else 0.3,
            ))
            return patterns

        used: set = set()
        for i, a in enumerate(items):
            if a["_id"] in used:
                continue
            group = [a]
            for b in items[i + 1:]:
                if b["_id"] in used:
                    continue
                sim = max(
                    self._jaccard(a["features"], b["features"]),
                    self._cosine(a.get("embedding"), b.get("embedding")),
                )
                if sim >= self.similarity_threshold:
                    group.append(b)
                    used.add(b["_id"])
            used.add(a["_id"])
            if len(group) == 1:
                feats = a["features"]
                patterns.append(Pattern(
                    kind=self._classify(feats),
                    features=feats,
                    members=[a["label"]],
                    domains=[a["domain"]],
                    strength=0.4,
                ))
                continue
            shared = self._shared_features([g["features"] for g in group])
            if len(shared) < self.min_shared_features:
                continue
            members = list({g["label"] for g in group})
            domains = list({g["domain"] for g in group})
            coverage = min(1.0, len(shared) / max(1, self.min_shared_features))
            strength = min(1.0, 0.5 + 0.15 * (len(group) - 1) + 0.2 * coverage)
            patterns.append(Pattern(
                kind=self._classify(shared + self._all_features(group)),
                features=shared,
                members=members,
                domains=domains,
                strength=strength,
            ))
        return patterns

    @staticmethod
    def _shared_features(vectors: List[List[str]]) -> List[str]:
        if not vectors:
            return []
        common = set(vectors[0])
        for v in vectors[1:]:
            common &= set(v)
        return sorted(common)

    @staticmethod
    def _all_features(items: List[Dict[str, Any]]) -> List[str]:
        out: List[str] = []
        for it in items:
            for f in it["features"]:
                if f not in out:
                    out.append(f)
        return out

    @classmethod
    def _classify(cls, features: List[str]) -> str:
        feats = {f for f in features if f}
        if feats & _CAUSAL_FEATURES:
            return "causal"
        if feats & _SYSTEMIC_FEATURES:
            return "systemic"
        if len(feats) >= 3:
            return "structural"
        return "categorical"

    # ── analogie tra domini ──

    def find_analogies(self, raw_items: List[Any]) -> List[Analogy]:
        items = self._items(raw_items)
        analogies: List[Analogy] = []
        if len(items) < 2:
            return analogies
        seen: set = set()
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                da, db = a["domain"], b["domain"]
                if da == db:
                    continue
                key = tuple(sorted((da, db)))
                if key in seen:
                    continue
                shared = sorted(set(a["features"]) & set(b["features"]))
                if len(shared) < self.min_shared_features:
                    continue
                seen.add(key)
                strength = min(
                    1.0,
                    0.4 + 0.15 * len(shared)
                    + 0.1 * max(self._cosine(a.get("embedding"),
                                             b.get("embedding")), 0.0),
                )
                analogies.append(Analogy(
                    source=da,
                    target=db,
                    shared_features=shared,
                    strength=min(0.95, strength),
                ))
        analogies.sort(key=lambda an: an.strength, reverse=True)
        return analogies[:10]


# ── Componente 2: Symbolic Reasoning Engine ──────────────────────────────────

class SymbolicReasoningEngine:
    """Verifica coerenza logica, inferenze e contraddizioni delle astrazioni."""

    def check_coherence(self, concept: AbstractConcept) -> Dict[str, Any]:
        issues: List[str] = []
        if not concept.label or len(concept.label.strip()) < 2:
            issues.append("label_non_valido")
        if not concept.origin:
            issues.append("origine_mancante")
        if concept.analogies and not concept.origin:
            issues.append("analogia_senza_origine")
        if concept.confidence < 0.0 or concept.confidence > 1.0:
            issues.append("confidence_fuori_range")
        if len(set(concept.origin)) == 1 and len(concept.analogies) > 0:
            issues.append("analogia_monodominio")
        score = max(0.1, 1.0 - 0.2 * len(issues))
        return {"coherent": not issues, "score": round(score, 3), "issues": issues}

    def verify_inference(self, concept: AbstractConcept,
                         knowledge: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Verifica l'inferenza contro conoscenza esistente (fatti/candidati).
        Conoscenza contraddittoria o duplicata abbassa la confidenza."""
        if not knowledge:
            return {"verified": True, "adjustment": 0.0, "issues": []}
        label = concept.label.strip().lower()
        issues: List[str] = []
        adjustment = 0.0
        for fact in knowledge:
            subj = str(fact.get("subject", "") or "").lower()
            obj = str(fact.get("object", "") or "").lower()
            pred = str(fact.get("predicate", "") or "").lower()
            if subj != label and obj != label:
                continue
            if pred in ("contradicts", "opposes", "evidence_against"):
                issues.append("conoscenza_contraddittoria")
                adjustment = min(adjustment, -0.25)
            elif pred in ("same_as", "evidence_for", "supports"):
                issues.append("conoscenza_duplicata")
                adjustment = min(adjustment, -0.05)
        return {
            "verified": not issues,
            "adjustment": round(adjustment, 3),
            "issues": issues,
        }

    def detect_contradictions(self, concepts: List[AbstractConcept]) -> List[Dict[str, Any]]:
        contradictions: List[Dict[str, Any]] = []
        for i, a in enumerate(concepts):
            for b in concepts[i + 1:]:
                if a.label.strip().lower() == b.label.strip().lower():
                    contradictions.append({
                        "type": "duplicato",
                        "labels": [a.label, b.label],
                        "note": "stesso concetto generato più volte",
                    })
        return contradictions


# ── Componente 2b: Formal Logic Engine ───────────────────────────────────────

# Regole di inferenza formale (modus ponens): se una premessa contiene una
# feature A e vale la regola "A → B", la conclusione B viene ipotizzata.
# Ogni relazione prodotta è un candidato, mai conoscenza consolidata.
_IMPLICATION_RULES: Dict[str, List[Dict[str, str]]] = {
    "systemic": [
        {"premise": "feedback", "conclusion": "retroazione", "predicate": "has_property"},
        {"premise": "emergenza", "conclusion": "proprietà emergente", "predicate": "has_property"},
        {"premise": "adattivo", "conclusion": "risposta alle perturbazioni", "predicate": "has_property"},
    ],
    "causal": [
        {"premise": "causa", "conclusion": "effetto", "predicate": "causes"},
        {"premise": "innesco", "conclusion": "reazione a catena", "predicate": "causes"},
    ],
    "structural": [
        {"premise": "componente", "conclusion": "struttura", "predicate": "part_of"},
        {"premise": "membro", "conclusion": "insieme", "predicate": "part_of"},
    ],
}

_TRANSITIVE_PREDICATES = {"is_a", "part_of", "causes", "same_as", "depends_on"}


class FormalLogicEngine:
    """Applica logica formale: inferenze (modus ponens), transitività e
    verifiche di coerenza sulle astrazioni. Produce solo relazioni candidate."""

    def apply_modus_ponens(self, items: List[Dict[str, Any]],
                           source: str = "") -> List[AbstractRelation]:
        """Se un elemento presenta la premessa di una regola, deriva la
        conclusione come relazione candidata (soggetto → predicate → oggetto)."""
        relations: List[AbstractRelation] = []
        for item in items or []:
            label = str(item.get("label", "")).strip()
            features = {str(f).lower() for f in (item.get("features") or [])}
            kind = item.get("pattern_kind") or self._kind_of(features)
            rules = _IMPLICATION_RULES.get(kind, [])
            for rule in rules:
                if rule["premise"] in features:
                    relations.append(AbstractRelation(
                        subject=label,
                        predicate=rule["predicate"],
                        object=rule["conclusion"],
                        principle="modus ponens",
                        confidence=round(min(0.8, 0.5 + 0.1 * len(features)), 3),
                        abstraction_level=AbstractionLevel.STRUCTURAL.value,
                        evidence=[f"premessa '{rule['premise']}' rilevata in '{label}'"],
                        source=source or "formal_logic",
                    ))
        return relations

    def apply_transitivity(self, relations: List[AbstractRelation]) -> List[AbstractRelation]:
        """Catene transitive: A p B, B p C → A p C (per predicati transitivi)."""
        out: List[AbstractRelation] = []
        by_predicate: Dict[str, List[AbstractRelation]] = {}
        for r in relations:
            by_predicate.setdefault(r.predicate, []).append(r)
        for predicate, rels in by_predicate.items():
            if predicate not in _TRANSITIVE_PREDICATES:
                continue
            # indice: soggetto → relazioni che partono da quel soggetto
            by_subject: Dict[str, List[AbstractRelation]] = {}
            for r in rels:
                by_subject.setdefault(r.subject, []).append(r)
            for r in rels:
                # catena: r (soggetto → r.object) e altri con soggetto = r.object
                for other in by_subject.get(r.object, []):
                    if other.object == r.object:
                        continue  # evita autocicli (a→b, b→b)
                    out.append(AbstractRelation(
                        subject=r.subject,
                        predicate=predicate,
                        object=other.object,
                        principle="transitività",
                        confidence=round(min(0.9, r.confidence * other.confidence), 3),
                        abstraction_level=AbstractionLevel.SYSTEMIC.value,
                        evidence=[f"catena: {r.subject} {predicate} {r.object} {predicate} {other.object}"],
                        source=r.source,
                    ))
        return out

    def apply_implication_rules(self, items: List[Dict[str, Any]],
                                source: str = "") -> List[AbstractRelation]:
        """Inferenze per pattern kind: le feature strutturali implicano relazioni."""
        relations: List[AbstractRelation] = []
        for item in items or []:
            label = str(item.get("label", "")).strip()
            if not label:
                continue
            kind = item.get("pattern_kind") or self._kind_of(
                {str(f).lower() for f in (item.get("features") or [])})
            if kind == "systemic":
                relations.append(AbstractRelation(
                    subject=label, predicate="depends_on", object="stato del sistema",
                    principle="teoria dei sistemi",
                    confidence=round(min(0.75, 0.45 + 0.08 * len(item.get("features") or [])), 3),
                    abstraction_level=AbstractionLevel.SYSTEMIC.value,
                    evidence=["pattern sistemico rilevato"],
                    source=source or "formal_logic",
                ))
            elif kind == "causal":
                relations.append(AbstractRelation(
                    subject=label, predicate="causes", object="cambiamento di stato",
                    principle="relazioni causali",
                    confidence=round(min(0.75, 0.45 + 0.08 * len(item.get("features") or [])), 3),
                    abstraction_level=AbstractionLevel.SYSTEMIC.value,
                    evidence=["pattern causale rilevato"],
                    source=source or "formal_logic",
                ))
            elif kind == "structural" and len(item.get("features") or []) >= 3:
                relations.append(AbstractRelation(
                    subject=label, predicate="has_property", object="struttura coerente",
                    principle="coerenza strutturale",
                    confidence=round(min(0.7, 0.4 + 0.08 * len(item.get("features") or [])), 3),
                    abstraction_level=AbstractionLevel.STRUCTURAL.value,
                    evidence=["pattern strutturale rilevato"],
                    source=source or "formal_logic",
                ))
        return relations

    def verify_consistency(self, relations: List[AbstractRelation],
                           knowledge: Optional[List[Dict[str, Any]]] = None) -> List[AbstractRelation]:
        """Scarta le relazioni candidate che contraddicono conoscenza nota."""
        if not knowledge:
            return relations
        out: List[AbstractRelation] = []
        for r in relations:
            contradicted = False
            for fact in knowledge:
                subj = str(fact.get("subject", "") or "").lower()
                obj = str(fact.get("object", "") or "").lower()
                pred = str(fact.get("predicate", "") or "").lower()
                if subj == r.subject.lower() and obj == r.object.lower() \
                        and pred in ("contradicts", "opposes", "evidence_against"):
                    contradicted = True
                    break
            if not contradicted:
                out.append(r)
        return out

    @staticmethod
    def _kind_of(features: set) -> str:
        if features & _CAUSAL_FEATURES:
            return "causal"
        if features & _SYSTEMIC_FEATURES:
            return "systemic"
        if len(features) >= 3:
            return "structural"
        return "categorical"


# ── Componente 2c: Mathematical Principles Engine ────────────────────────────

# Principi matematici applicabili agli elementi informativi. Ogni relazione
# prodotta resta un candidato da validare.
_MATH_FEATURE_HINTS = {
    "proporzionalità": {"proporzionale", "proporzione", "scala", "scalabile", "cresce con"},
    "invarianza": {"invarianza", "invariante", "simmetria", "simmetrico", "conservazione"},
    "ordinamento": {"maggiore", "minore", "ordine", "ranking", "priorità", "sequenza"},
    "additività": {"somma", "additivo", "composizione", "totale", "combinazione"},
    "probabilità": {"probabilità", "chance", "incertezza", "rischio", "stocastico"},
}


class MathematicalPrinciplesEngine:
    """Applica principi matematici (proporzionalità, invarianza, ordinamento,
    additività, probabilità) per costruire relazioni astratte candidate."""

    def apply(self, items: List[Dict[str, Any]],
              source: str = "") -> List[AbstractRelation]:
        relations: List[AbstractRelation] = []
        items = [it for it in (items or []) if str(it.get("label", "")).strip()]
        for item in items:
            label = str(item["label"]).strip()
            features = {str(f).lower() for f in (item.get("features") or [])}
            for principle, hints in _MATH_FEATURE_HINTS.items():
                matched = features & hints
                if not matched:
                    continue
                relations.append(AbstractRelation(
                    subject=label,
                    predicate="has_property",
                    object=f"proprietà di {principle}",
                    principle=principle,
                    confidence=round(min(0.8, 0.5 + 0.08 * len(matched)), 3),
                    abstraction_level=AbstractionLevel.SYSTEMIC.value,
                    evidence=[f"feature matematica '{m}' rilevata" for m in sorted(matched)[:3]],
                    source=source or "mathematical_principles",
                ))
        relations.extend(self._cross_domain_proportions(items, source))
        return relations

    def _cross_domain_proportions(self, items: List[Dict[str, Any]],
                                  source: str) -> List[AbstractRelation]:
        """Proporzionalità tra domini: elementi con feature matematiche in
        proporzione tra loro danno origine a relazioni associated_with."""
        relations: List[AbstractRelation] = []
        seen: set = set()
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                if a.get("domain") == b.get("domain"):
                    continue
                key = tuple(sorted((a.get("domain", ""), b.get("domain", ""))))
                if key in seen:
                    continue
                seen.add(key)
                fa = {str(f).lower() for f in (a.get("features") or [])}
                fb = {str(f).lower() for f in (b.get("features") or [])}
                shared = fa & fb
                math_shared = shared & set().union(*_MATH_FEATURE_HINTS.values())
                if not math_shared:
                    continue
                relations.append(AbstractRelation(
                    subject=a["label"],
                    predicate="associated_with",
                    object=b["label"],
                    principle="proporzionalità tra domini",
                    confidence=round(min(0.8, 0.45 + 0.1 * len(math_shared)), 3),
                    abstraction_level=AbstractionLevel.SYSTEMIC.value,
                    evidence=[f"principio matematico condiviso tra domini: "
                              f"{', '.join(sorted(math_shared)[:3])}"],
                    source=source or "mathematical_principles",
                ))
        return relations

    def apply_scaling_invariance(self, embeddings: List[Any],
                                 labels: List[str]) -> List[AbstractRelation]:
        """Invarianza di scala: embedding con direzioni simili ma norme diverse
        indicano la stessa struttura a scale differenti (candidato same_as)."""
        relations: List[AbstractRelation] = []
        if len(embeddings) < 2:
            return relations
        seen: set = set()
        for i in range(len(embeddings)):
            for j in range(i + 1, len(embeddings)):
                key = tuple(sorted((labels[i], labels[j])))
                if key in seen:
                    continue
                seen.add(key)
                cos = self._cosine_direction(embeddings[i], embeddings[j])
                if cos is not None and cos >= 0.9:
                    relations.append(AbstractRelation(
                        subject=labels[i],
                        predicate="same_as",
                        object=labels[j],
                        principle="invarianza di scala",
                        confidence=round(min(0.85, 0.5 + cos * 0.3), 3),
                        abstraction_level=AbstractionLevel.UNIVERSAL.value,
                        evidence=[f"similarità direzionale {cos:.2f} a scale diverse"],
                    ))
        return relations

    @staticmethod
    def _cosine_direction(a: Any, b: Any) -> Optional[float]:
        import numpy as np
        try:
            x = np.asarray(a, dtype=np.float64).ravel()
            y = np.asarray(b, dtype=np.float64).ravel()
            if x.size == 0 or y.size == 0 or x.size != y.size:
                return None
            nx, ny = np.linalg.norm(x), np.linalg.norm(y)
            if nx == 0 or ny == 0:
                return None
            return float(np.dot(x, y) / (nx * ny))
        except Exception:
            return None


# ── Componente 3: Concept Synthesizer ────────────────────────────────────────

class ConceptSynthesizer:
    """Trasforma pattern e analogie in candidati concettuali astratti."""

    def __init__(self, base_confidence: float = 0.5) -> None:
        self.base_confidence = max(0.1, min(0.9, float(base_confidence)))

    def synthesize(self, pattern: Pattern, analogies: List[Analogy],
                   item_domains: List[str], source: str = "") -> AbstractConcept:
        label = self._label_for(pattern)
        origin = list(dict.fromkeys([d for d in (pattern.domains + item_domains) if d]))
        analogy_descs = [a.describe() for a in analogies if a.strength >= 0.5]
        principles = self._principles(pattern, analogies)
        level = self._level(pattern, analogies)
        confidence = min(0.95, max(
            0.15,
            self.base_confidence
            + 0.15 * (pattern.strength - 0.5)
            + 0.08 * min(1.0, len(analogy_descs) / 2)
            + 0.05 * min(2, len(origin) - 1),
        ))
        evidence = [
            f"pattern {pattern.kind} ({len(pattern.members)} elementi)",
            *[f"analogia {a.describe()}" for a in analogies[:3]],
        ]
        return AbstractConcept(
            label=label,
            origin=origin,
            principles=principles,
            analogies=analogy_descs,
            confidence=round(confidence, 3),
            abstraction_level=level,
            validation_state="candidate",
            evidence=evidence,
            source=source or "abstract_reasoning",
        )

    def _label_for(self, pattern: Pattern) -> str:
        # A multi-element pattern is an emergent category, not a natural-
        # language concatenation: "feedback e retroazione (e N altri)" is
        # noise to the extraction gate, so the whole concept would be
        # rejected and nothing submitted. Name the emergent category by its
        # most specific shared feature (deterministic, no generative content);
        # the individual members remain available in pattern.members →
        # concept.origin/analogies for provenance.
        if len(pattern.members) == 1:
            return pattern.members[0]
        shared = [
            f for f in (pattern.features or [])
            if f and f not in _STOP and len(f) >= 3
        ]
        if shared:
            # longest shared feature = most specific name for the category
            return max(shared, key=lambda f: len(f))
        return pattern.members[0]

    @staticmethod
    def _principles(pattern: Pattern, analogies: List[Analogy]) -> List[str]:
        principles = ["pattern recognition"]
        if analogies:
            principles.append("analogia tra domini")
        if pattern.kind == "systemic":
            principles.append("teoria dei sistemi")
        if pattern.kind == "causal":
            principles.append("relazioni causali")
        if pattern.kind == "structural":
            principles.append("coerenza strutturale")
        if len(pattern.members) >= 3:
            principles.append("emergenza di pattern")
        return principles

    @staticmethod
    def _level(pattern: Pattern, analogies: List[Analogy]) -> int:
        if analogies:
            return AbstractionLevel.SYSTEMIC.value
        if pattern.kind in ("systemic", "causal"):
            return AbstractionLevel.SYSTEMIC.value
        if pattern.kind == "structural" or len(pattern.members) >= 3:
            return AbstractionLevel.STRUCTURAL.value
        if len(pattern.members) >= 2:
            return AbstractionLevel.CATEGORICAL.value
        return AbstractionLevel.CONCRETE.value


# ── Orchestratore ARL ────────────────────────────────────────────────────────

class AbstractReasoningLayer:
    """Livello di astrazione tra informazione e reasoning (read-only sul KG).

    abstract() genera ipotesi concettuali; submit() le sottopone al
    CandidateKnowledgeStore tramite l'API pubblica della KAE. Mai scritture
    dirette nel Knowledge Graph.
    """

    def __init__(self, embed_fn: Optional[Any] = None,
                 min_shared_features: int = 2,
                 similarity_threshold: float = 0.55) -> None:
        self.embed_fn = embed_fn
        self.neural = NeuralPatternNetwork(
            min_shared_features=min_shared_features,
            similarity_threshold=similarity_threshold,
        )
        self.symbolic = SymbolicReasoningEngine()
        self.synthesizer = ConceptSynthesizer()
        self.formal = FormalLogicEngine()
        self.math = MathematicalPrinciplesEngine()
        self.history: List[AbstractConcept] = []
        self.relations: List[AbstractRelation] = []
        self.max_history = 500
        self.total_generated = 0
        self.total_submitted = 0
        self.total_rejected = 0
        self.total_relations = 0
        self.total_relations_submitted = 0

    # ── astrazione ──

    def _embed(self, item: Dict[str, Any]) -> Dict[str, Any]:
        if self.embed_fn is not None and not item.get("embedding"):
            try:
                item["embedding"] = self.embed_fn(str(item["label"]))
            except Exception:
                item["embedding"] = None
        return item

    def abstract(self, information_items: List[Any],
                 source: str = "abstract_reasoning",
                 knowledge: Optional[List[Dict[str, Any]]] = None) -> List[AbstractConcept]:
        """Genera ipotesi concettuali (stato candidate) dagli elementi informativi.

        Non solleva mai eccezioni: ritorna concetti validi oppure lista vuota.
        """
        if not information_items:
            return []
        try:
            items = self.neural._items(information_items)
            items = [self._embed(it) for it in items]
            patterns = self.neural.detect_structures(items)
            analogies = self.neural.find_analogies(items)
            item_domains = [it["domain"] for it in items]

            concepts: List[AbstractConcept] = []
            for pattern in patterns:
                relevant = [a for a in analogies
                            if pattern.kind in ("systemic", "causal", "structural")
                            or any(d in pattern.domains for d in (a.source, a.target))]
                concept = self.synthesizer.synthesize(
                    pattern, relevant, item_domains, source=source)
                coherence = self.symbolic.check_coherence(concept)
                if not coherence["coherent"]:
                    continue
                inference = self.symbolic.verify_inference(concept, knowledge)
                concept.confidence = max(
                    0.1, round(concept.confidence * coherence["score"]
                               + inference["adjustment"], 3))
                if concept.confidence < 0.2:
                    continue
                concepts.append(concept)
            return concepts
        except Exception as exc:
            log.warning("AbstractReasoningLayer.abstract failed: %s", exc)
            return []

    # ── sottoposizione candidati (ARL → CandidateKnowledgeStore) ──

    def submit(self, acquisition: Any, concepts: List[AbstractConcept],
               source: str = "") -> Dict[str, Any]:
        """Sottopone i concetti astratti come candidati in attesa di validazione.

        Vincolo fondamentale: nessuna scrittura diretta nel Knowledge Graph.
        Ogni concetto viene inviato alla KAE (submit_candidate → pending) con
        origine, principi e analogie nel contesto e nella provenienza.
        """
        summary = {
            "submitted": 0,
            "duplicated": 0,
            "rejected": 0,
            "candidate_ids": [],
        }
        if acquisition is None or not concepts:
            return summary
        from core.knowledge_extraction import build_provenance
        for concept in concepts:
            try:
                provenance = build_provenance(
                    source=f"abstract_reasoning:{source or concept.source}",
                    excerpt=concept.evidence[0] if concept.evidence else concept.label,
                )
                # The context passed to the KAE must contain the concept's own
                # label and evidence: ConceptValidationLayer._document_independence
                # counts label occurrences in context, and a JSON metadata blob
                # without the label made every concept look document-dependent
                # → rejected → submit() returned submitted=0.
                context = " ".join([
                    concept.label,
                    *(concept.evidence[:3]),
                    "origini: " + ", ".join(concept.origin[:4]),
                ])[:600]
                candidate = acquisition.submit_candidate(
                    subject=concept.label,
                    predicate="is_a",
                    object="concetto astratto",
                    source=f"abstract_reasoning:{source or concept.source}",
                    extraction_confidence=concept.confidence,
                    evidence=[f"astrazione {concept.label}",
                              *(concept.analogies[:3])],
                    context=context,
                    independent_sources=max(1, len(concept.origin)),
                    provenance=[provenance],
                )
                if candidate is None:
                    summary["rejected"] += 1
                    continue
                summary["submitted"] += 1
                summary["candidate_ids"].append(
                    getattr(candidate, "id", None))
                self._record(concept)
            except Exception as exc:
                log.warning("ARL submit failed for '%s': %s",
                            concept.label, exc)
                summary["rejected"] += 1
        self.total_submitted += summary["submitted"]
        self.total_rejected += summary["rejected"]
        return summary

    def _record(self, concept: AbstractConcept) -> None:
        self.history.append(concept)
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]
        self.total_generated += 1

    def _record_relation(self, relation: AbstractRelation) -> None:
        self.relations.append(relation)
        if len(self.relations) > self.max_history:
            self.relations = self.relations[-self.max_history:]
        self.total_relations += 1

    # ── costruzione di relazioni astratte (candidate) ──

    def relate(self, information_items: List[Any],
               source: str = "abstract_reasoning",
               knowledge: Optional[List[Dict[str, Any]]] = None,
               patterns: Optional[List[Pattern]] = None,
               analogies: Optional[List[Analogy]] = None) -> List[AbstractRelation]:
        """Costruisce relazioni astratte candidate da elementi informativi.

        Applica: logica formale (modus ponens, transitività, implicazioni),
        principi matematici (proporzionalità, invarianza, ordinamento) e
        analogie cross-dominio. Ogni relazione resta nello stato candidate.

        Vincolo fondamentale: non scrive mai nel Knowledge Graph.
        Non solleva mai eccezioni: ritorna relazioni valide o lista vuota.
        """
        if not information_items:
            return []
        try:
            items = self.neural._items(information_items)
            items = [self._embed(it) for it in items]
            for it in items:
                feats = set(str(f).lower() for f in (it.get("features") or []))
                it["pattern_kind"] = self.neural._classify(list(feats))

            if patterns is None:
                patterns = self.neural.detect_structures(items)
            if analogies is None:
                analogies = self.neural.find_analogies(items)

            relations: List[AbstractRelation] = []
            relations.extend(self.formal.apply_modus_ponens(items, source=source))
            relations.extend(self.formal.apply_implication_rules(items, source=source))
            relations.extend(self.math.apply(items, source=source))

            # relazioni da analogie cross-dominio (strutture comuni)
            for an in analogies or []:
                relations.append(AbstractRelation(
                    subject=an.source,
                    predicate="associated_with",
                    object=an.target,
                    principle="analogia tra domini",
                    confidence=round(an.strength, 3),
                    abstraction_level=AbstractionLevel.SYSTEMIC.value,
                    evidence=[f"analogia: {an.describe()}"],
                    source=source or "abstract_reasoning",
                ))

            # relazioni da pattern (strutture comuni)
            for pattern in patterns or []:
                if len(pattern.members) >= 2:
                    relations.append(AbstractRelation(
                        subject=pattern.members[0],
                        predicate="same_as",
                        object=pattern.members[1],
                        principle=f"pattern {pattern.kind}",
                        confidence=round(min(0.85, pattern.strength), 3),
                        abstraction_level=AbstractionLevel.STRUCTURAL.value,
                        evidence=[f"pattern {pattern.kind} tra membri condivisi"],
                        source=source or "abstract_reasoning",
                    ))

            # transitività formale
            relations.extend(self.formal.apply_transitivity(relations))

            # scarta contraddizioni con conoscenza nota
            relations = self.formal.verify_consistency(relations, knowledge)

            # deduplicazione e record
            seen: set = set()
            kept: List[AbstractRelation] = []
            for r in relations:
                key = (r.subject.lower(), r.predicate, r.object.lower())
                if key in seen:
                    continue
                seen.add(key)
                kept.append(r)
                self._record_relation(r)
            return kept[:20]
        except Exception as exc:
            log.warning("AbstractReasoningLayer.relate failed: %s", exc)
            return []

    def submit_relations(self, acquisition: Any,
                         relations: List[AbstractRelation],
                         source: str = "") -> Dict[str, Any]:
        """Sottopone le relazioni astratte come candidati in attesa di validazione.

        Ogni relazione viene inviata alla KAE (submit_candidate → pending) con
        il predicato della tassonomia del KG. Mai scritture dirette nel KG.
        """
        summary = {
            "submitted": 0,
            "rejected": 0,
            "candidate_ids": [],
        }
        if acquisition is None or not relations:
            return summary
        from core.knowledge_extraction import build_provenance
        for relation in relations:
            if relation.validation_state != "candidate":
                summary["rejected"] += 1
                continue
            try:
                provenance = build_provenance(
                    source=f"abstract_reasoning:{source or relation.source}",
                    excerpt=f"{relation.subject} {relation.predicate} {relation.object}",
                )
                candidate = acquisition.submit_candidate(
                    subject=relation.subject,
                    predicate=relation.predicate,
                    object=relation.object,
                    source=f"abstract_reasoning:{source or relation.source}",
                    extraction_confidence=relation.confidence,
                    evidence=[f"relazione astratta: {relation.render()['relazione_candidata']}",
                              *(relation.evidence[:2])],
                    context=" ".join([
                        relation.subject, relation.predicate, relation.object,
                        *(relation.evidence[:2]),
                    ])[:600],
                    independent_sources=max(1, 1 + len(relation.evidence)),
                    provenance=[provenance],
                )
                if candidate is None:
                    summary["rejected"] += 1
                    continue
                summary["submitted"] += 1
                summary["candidate_ids"].append(
                    getattr(candidate, "id", None))
            except Exception as exc:
                log.warning("ARL submit_relations failed for '%s %s %s': %s",
                            relation.subject, relation.predicate,
                            relation.object, exc)
                summary["rejected"] += 1
        self.total_relations_submitted += summary["submitted"]
        return summary

    # ── stato / persistenza ──

    def recent(self, limit: int = 20) -> List[AbstractConcept]:
        return list(self.history[-limit:])

    def recent_relations(self, limit: int = 20) -> List[AbstractRelation]:
        return list(self.relations[-limit:])

    def stats(self) -> Dict[str, Any]:
        by_level: Dict[int, int] = {}
        for c in self.history:
            by_level[c.abstraction_level] = by_level.get(c.abstraction_level, 0) + 1
        by_predicate: Dict[str, int] = {}
        for r in self.relations:
            by_predicate[r.predicate] = by_predicate.get(r.predicate, 0) + 1
        return {
            "total_generated": self.total_generated,
            "total_submitted": self.total_submitted,
            "total_rejected": self.total_rejected,
            "total_relations": self.total_relations,
            "total_relations_submitted": self.total_relations_submitted,
            "history_size": len(self.history),
            "relations_size": len(self.relations),
            "by_abstraction_level": dict(sorted(by_level.items())),
            "by_predicate": dict(sorted(by_predicate.items())),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "history": [c.to_dict() for c in self.history],
            "relations": [r.to_dict() for r in self.relations],
            "max_history": self.max_history,
            "total_generated": self.total_generated,
            "total_submitted": self.total_submitted,
            "total_rejected": self.total_rejected,
            "total_relations": self.total_relations,
            "total_relations_submitted": self.total_relations_submitted,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> bool:
        if not isinstance(data, dict):
            return False
        try:
            self.history = []
            for c in data.get("history") or []:
                concept = AbstractConcept.from_dict(c)
                if concept is not None:
                    self.history.append(concept)
            self.relations = []
            for r in data.get("relations") or []:
                relation = AbstractRelation.from_dict(r)
                if relation is not None:
                    self.relations.append(relation)
            self.max_history = max(10, int(data.get("max_history", 500)))
            self.total_generated = int(data.get("total_generated", 0))
            self.total_submitted = int(data.get("total_submitted", 0))
            self.total_rejected = int(data.get("total_rejected", 0))
            self.total_relations = int(data.get("total_relations", 0))
            self.total_relations_submitted = int(
                data.get("total_relations_submitted", 0))
            return True
        except Exception:
            return False
