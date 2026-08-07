from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional


# ── Cognitive levels L0-L6 (spec v6.0 section 1) ──
COGNITIVE_LEVEL_DOCUMENT = "documento"          # L0 raw document
COGNITIVE_LEVEL_VOCABULARY = "vocabolario"      # L1 terms/tokens
COGNITIVE_LEVEL_CONCEPT = "concetto"            # L2 concepts
COGNITIVE_LEVEL_RELATION = "relazione"          # L3 relations
COGNITIVE_LEVEL_KNOWLEDGE = "conoscenza"        # L4 coherent knowledge
COGNITIVE_LEVEL_COMPETENCE = "competenza"       # L5 usable capability
COGNITIVE_LEVEL_META = "meta-conoscenza"        # L6 knowledge about knowledge

_LEVEL_ORDER: Dict[str, int] = {
    COGNITIVE_LEVEL_DOCUMENT: 0,
    COGNITIVE_LEVEL_VOCABULARY: 1,
    COGNITIVE_LEVEL_CONCEPT: 2,
    COGNITIVE_LEVEL_RELATION: 3,
    COGNITIVE_LEVEL_KNOWLEDGE: 4,
    COGNITIVE_LEVEL_COMPETENCE: 5,
    COGNITIVE_LEVEL_META: 6,
}

_LEVEL_LABELS: Dict[str, str] = {
    COGNITIVE_LEVEL_DOCUMENT: "Livello 0 · Documento",
    COGNITIVE_LEVEL_VOCABULARY: "Livello 1 · Vocabolario",
    COGNITIVE_LEVEL_CONCEPT: "Livello 2 · Concetto",
    COGNITIVE_LEVEL_RELATION: "Livello 3 · Relazione",
    COGNITIVE_LEVEL_KNOWLEDGE: "Livello 4 · Conoscenza",
    COGNITIVE_LEVEL_COMPETENCE: "Livello 5 · Competenza",
    COGNITIVE_LEVEL_META: "Livello 6 · Meta-conoscenza",
}

# Mapping from existing abstraction scale (concept_abstraction.py):
# token/term → vocabolario, concept → concetto, knowledge → conoscenza
_ABSTRACTION_TO_LEVEL: Dict[str, str] = {
    "token": COGNITIVE_LEVEL_VOCABULARY,
    "term": COGNITIVE_LEVEL_VOCABULARY,
    "concept": COGNITIVE_LEVEL_CONCEPT,
    "knowledge": COGNITIVE_LEVEL_KNOWLEDGE,
}

# Mapping from existing domain level scale (domain_knowledge.py):
# memoria → concetto, conoscenza → conoscenza, capacita → competenza
_DOMAIN_LEVEL_TO_LEVEL: Dict[str, str] = {
    "memoria": COGNITIVE_LEVEL_CONCEPT,
    "conoscenza": COGNITIVE_LEVEL_KNOWLEDGE,
    "capacita": COGNITIVE_LEVEL_COMPETENCE,
}


class CognitiveLevel(Enum):
    DOCUMENT = COGNITIVE_LEVEL_DOCUMENT
    VOCABULARY = COGNITIVE_LEVEL_VOCABULARY
    CONCEPT = COGNITIVE_LEVEL_CONCEPT
    RELATION = COGNITIVE_LEVEL_RELATION
    KNOWLEDGE = COGNITIVE_LEVEL_KNOWLEDGE
    COMPETENCE = COGNITIVE_LEVEL_COMPETENCE
    META_KNOWLEDGE = COGNITIVE_LEVEL_META


# ── Consolidation states (spec v6.0 section 5) ──
STATE_EMERGENT = "emergente"
STATE_LEARNING = "in-apprendimento"
STATE_CONSOLIDATED = "consolidata"
STATE_EXPERT = "esperta"
STATE_OBSOLETE = "obsoleta"
STATE_FORGOTTEN = "dimenticata"

_VERIFIED_STATES = {STATE_CONSOLIDATED, STATE_EXPERT}


def level_rank(level: str) -> int:
    """0..6 rank of a cognitive level (unknown levels rank -1)."""
    return _LEVEL_ORDER.get(level, -1)


def level_label(level: str) -> str:
    return _LEVEL_LABELS.get(level, level)


def level_from_abstraction(abstraction_level: str) -> str:
    """Map concept_abstraction levels (token/term/concept/knowledge) to L0-L6."""
    return _ABSTRACTION_TO_LEVEL.get(abstraction_level, COGNITIVE_LEVEL_CONCEPT)


def level_from_domain_level(domain_level: str) -> str:
    """Map domain_knowledge levels (memoria/conoscenza/capacita) to L0-L6."""
    return _DOMAIN_LEVEL_TO_LEVEL.get(domain_level, COGNITIVE_LEVEL_CONCEPT)


def consolidation_state(confidence: float,
                        access_count: int = 0,
                        verified: bool = False,
                        obsolete: bool = False,
                        forgotten: bool = False) -> str:
    """Deterministic consolidation state for a knowledge element."""
    if forgotten:
        return STATE_FORGOTTEN
    if obsolete:
        return STATE_OBSOLETE
    if confidence <= 0.0:
        return STATE_EMERGENT
    if confidence < 0.3:
        return STATE_EMERGENT
    if confidence < 0.6:
        return STATE_LEARNING
    if confidence >= 0.8 and verified:
        return STATE_EXPERT
    return STATE_CONSOLIDATED


def consolidation_pct(confidence: float, access_count: int = 0,
                      verified: bool = False, max_access_bonus: int = 20) -> float:
    """0-100 consolidation percentage: confidence + access bonus + verified bonus."""
    base = float(confidence) * 100.0
    access_bonus = min(float(access_count) * 0.5, float(max_access_bonus))
    verified_bonus = 5.0 if verified else 0.0
    return round(min(100.0, max(0.0, base + access_bonus + verified_bonus)), 1)


def state_from_consolidation(pct: float) -> str:
    """Map a consolidation percentage back to a state label."""
    if pct <= 0.0:
        return STATE_EMERGENT
    if pct < 30.0:
        return STATE_EMERGENT
    if pct < 60.0:
        return STATE_LEARNING
    if pct < 80.0:
        return STATE_CONSOLIDATED
    return STATE_EXPERT
