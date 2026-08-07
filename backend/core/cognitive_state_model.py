"""Cognitive State Model — gerarchia obbligatoria dello stato di conoscenza.

Modello unico che ogni richiesta attraversa prima di qualsiasi accesso alla
conoscenza. Un concetto DEVE passare attraverso questi stati, in ordine:

    LEVEL 0  UNKNOWN           → nessun dato disponibile
    LEVEL 1  SEMANTIC_SIGNAL   → concetto riconosciuto (embedding, keyword,
                                 relazione semantica). Non è conoscenza.
    LEVEL 2  INFORMATION       → esistono informazioni recuperate (file, web,
                                 conversazioni, memoria). Non ancora conoscenza.
    LEVEL 3  CANDIDATE         → esistono ipotesi, candidati, relazioni
                                 candidate. In attesa di validazione.
    LEVEL 4  VALIDATED         → informazioni validate.
    LEVEL 5  CONSOLIDATED      → conoscenza stabile nel Knowledge Graph.

Regola fondamentale: uno stato superiore richiede realmente il completamento
dello stato precedente. Il livello restituito è il più alto tra quelli per cui
esistono dati reali del livello corrispondente; nessun conteggio viene mai
gonfiato per classificazione (un concetto attivato NON è conoscenza, un
documento recuperato NON è conoscenza).

Il modulo è INDIPENDENTE da Knowledge Acquisition Engine, Knowledge Graph,
Candidate Validation, Reasoning Engine e Neural Plasticity: legge solo segnali
numerici già disponibili e li traduce in una rappresentazione strutturata.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Dict, Tuple


class KnowledgeLevel(IntEnum):
    """Livelli dello stato di conoscenza (gerarchia obbligatoria)."""

    UNKNOWN = 0
    SEMANTIC_SIGNAL = 1
    INFORMATION = 2
    CANDIDATE = 3
    VALIDATED = 4
    CONSOLIDATED = 5


# Etichette per ogni livello: label breve e descrizione ("non ancora conoscenza").
LEVEL_LABELS: Dict[int, str] = {
    KnowledgeLevel.UNKNOWN.value: "Nessun dato disponibile",
    KnowledgeLevel.SEMANTIC_SIGNAL.value: "Segnale semantico",
    KnowledgeLevel.INFORMATION.value: "Informazioni recuperate",
    KnowledgeLevel.CANDIDATE.value: "Conoscenza candidata",
    KnowledgeLevel.VALIDATED.value: "Conoscenza validata",
    KnowledgeLevel.CONSOLIDATED.value: "Conoscenza consolidata",
}

LEVEL_DESCRIPTIONS: Dict[int, str] = {
    KnowledgeLevel.UNKNOWN.value: "Nessun dato disponibile.",
    KnowledgeLevel.SEMANTIC_SIGNAL.value: (
        "Il concetto è riconosciuto, ma non esistono informazioni né "
        "conoscenza acquisita."
    ),
    KnowledgeLevel.INFORMATION.value: (
        "Esistono informazioni recuperate (file, web, conversazioni, memoria), "
        "ma nessun candidato o fatto validato: non è conoscenza acquisita."
    ),
    KnowledgeLevel.CANDIDATE.value: (
        "Esistono candidati o ipotesi in attesa di validazione."
    ),
    KnowledgeLevel.VALIDATED.value: (
        "Esistono fatti validati, con fonti e provenienza."
    ),
    KnowledgeLevel.CONSOLIDATED.value: (
        "Esistono fatti consolidati nel Knowledge Graph, con fonti e "
        "provenienza."
    ),
}

# Stato "non ancora conoscenza" dichiarato per ogni livello: usato come messaggio
# esplicito quando AEON non può rispondere.
LEVEL_ACQUIRED_STATEMENTS: Dict[int, str] = {
    KnowledgeLevel.UNKNOWN.value: "Non possiedo alcun dato su questo concetto.",
    KnowledgeLevel.SEMANTIC_SIGNAL.value: (
        "Non possiedo ancora conoscenza acquisita: riconosco solo un segnale "
        "semantico."
    ),
    KnowledgeLevel.INFORMATION.value: (
        "Ho documenti potenzialmente pertinenti, ma non sono ancora stati "
        "trasformati in conoscenza acquisita."
    ),
    KnowledgeLevel.CANDIDATE.value: (
        "Esistono candidati in attesa di validazione: la conoscenza non è "
        "ancora acquisita."
    ),
    KnowledgeLevel.VALIDATED.value: "La conoscenza è validata e acquisita.",
    KnowledgeLevel.CONSOLIDATED.value: (
        "La conoscenza è consolidata nel Knowledge Graph."
    ),
}


def level_has_knowledge(level: int) -> bool:
    """Livelli 4-5 rappresentano conoscenza effettiva; i livelli 0-3 no."""
    return int(level) >= KnowledgeLevel.VALIDATED.value


def determine_knowledge_level(
    *,
    activated_concepts: int = 0,
    retrieved_items: int = 0,
    candidates: int = 0,
    validated_facts: int = 0,
    consolidated_facts: int = 0,
) -> Tuple[KnowledgeLevel, bool]:
    """Determina il livello più alto con dati reali.

    Ogni livello è raggiunto SOLO se esiste realmente il dato corrispondente;
    un segnale di un livello superiore senza i livelli inferiori non può
    apparire, perché i conteggi provengono da fonti di dati distinte (un
    candidato implica informazioni a monte, un fatto validato implica candidati
    a monte). Restituisce (livello, flag_di_conflitto).
    """
    if consolidated_facts > 0:
        return KnowledgeLevel.CONSOLIDATED, False
    if validated_facts > 0:
        return KnowledgeLevel.VALIDATED, False
    if candidates > 0:
        return KnowledgeLevel.CANDIDATE, False
    if retrieved_items > 0:
        return KnowledgeLevel.INFORMATION, False
    if activated_concepts > 0:
        return KnowledgeLevel.SEMANTIC_SIGNAL, False
    return KnowledgeLevel.UNKNOWN, False


def state_value(level: KnowledgeLevel, in_conflict: bool = False) -> str:
    """Nome stringa dello stato (per la rappresentazione e la persistenza)."""
    if in_conflict:
        return "conflict"
    return {
        KnowledgeLevel.UNKNOWN: "unknown",
        KnowledgeLevel.SEMANTIC_SIGNAL: "semantic_signal",
        KnowledgeLevel.INFORMATION: "information",
        KnowledgeLevel.CANDIDATE: "candidate",
        KnowledgeLevel.VALIDATED: "validated",
        KnowledgeLevel.CONSOLIDATED: "consolidated",
    }[level]


def state_label(level: KnowledgeLevel, in_conflict: bool = False) -> str:
    if in_conflict:
        return "Conoscenza in conflitto"
    return LEVEL_LABELS[level.value]


# ── Confidence Vector ───────────────────────────────────────────────────────

_CONFIDENCE_VECTOR_KEYS = (
    "semantic_confidence",
    "retrieval_confidence",
    "candidate_confidence",
    "validated_knowledge_confidence",
    "reasoning_confidence",
    "source_reliability",
)


@dataclass
class ConfidenceVector:
    """Vettore di confidenza: separa la capacità di comprendere la domanda
    dalla capacità di rispondere.

    - semantic_confidence:    capacità di interpretare la richiesta;
    - retrieval_confidence:   qualità delle informazioni recuperate;
    - candidate_confidence:   presenza/qualità dei candidati;
    - validated_knowledge_confidence: presenza di fatti validati;
    - reasoning_confidence:   capacità di ragionare sul dato disponibile;
    - source_reliability:     affidabilità media delle fonti.
    """

    semantic_confidence: float = 0.0
    retrieval_confidence: float = 0.0
    candidate_confidence: float = 0.0
    validated_knowledge_confidence: float = 0.0
    reasoning_confidence: float = 0.0
    source_reliability: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {key: round(float(getattr(self, key)), 3) for key in _CONFIDENCE_VECTOR_KEYS}


def _clamp01(value: Any, default: float = 0.0) -> float:
    try:
        f = float(value)
        if f != f or f in (float("inf"), float("-inf")):
            return default
        return max(0.0, min(1.0, f))
    except (TypeError, ValueError):
        return default


def build_confidence_vector(
    *,
    semantic_confidence: float = 0.0,
    retrieved_items: int = 0,
    retrieved_quality: float = 0.0,
    candidates: int = 0,
    pending_candidates: int = 0,
    validated_facts: int = 0,
    consolidated_facts: int = 0,
    reasoning_confidence: float = 0.0,
    source_reliability: float = 0.0,
) -> ConfidenceVector:
    """Costruisce il vettore di confidenza in modo deterministico.

    Nessun asse viene gonfiato: la retrieval_confidence dipende solo dagli
    elementi realmente recuperati, la candidate_confidence solo dai candidati,
    la validated_knowledge_confidence solo dai fatti validati.
    """
    retrieval_confidence = _clamp01(retrieved_quality)
    if retrieved_items > 0:
        # quantità: 1 elemento → 0.4, 3+ elementi → ~1.0
        retrieval_confidence = max(
            retrieval_confidence, min(1.0, 0.35 + 0.2 * retrieved_items)
        )

    candidate_confidence = 0.0
    if candidates > 0:
        pending_ratio = (pending_candidates / candidates) if candidates else 1.0
        # più candidati e meno pending → confidenza candidata più alta
        candidate_confidence = max(
            0.3, min(1.0, 0.3 + 0.15 * candidates - 0.25 * pending_ratio)
        )

    validated = 0.0
    if validated_facts > 0 or consolidated_facts > 0:
        total = validated_facts + consolidated_facts
        validated = min(1.0, 0.4 + 0.2 * total)

    return ConfidenceVector(
        semantic_confidence=_clamp01(semantic_confidence),
        retrieval_confidence=retrieval_confidence,
        candidate_confidence=candidate_confidence,
        validated_knowledge_confidence=validated,
        reasoning_confidence=_clamp01(reasoning_confidence),
        source_reliability=_clamp01(source_reliability),
    )
