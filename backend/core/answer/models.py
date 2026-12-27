"""Modelli canonici dell'Answer Intelligence Engine (deterministico, zero-LLM).

Questo modulo raccoglie SOLO tipi condivisi: enums, soglie canoniche e
strutture di output. Non contiene logica: la logica vive nei singoli moduli
query_understanding / planner / retrieval / evidence_assembly / inference /
claims / verifier / abstention / composer / orchestrator.

Soglie canoniche — NON duplicate qui altro che i riferimenti master gia
presenti nel codebase (knowledge_sufficiency_engine.MIN_CONFIDENCE_TO_ANSWER
= 0.3; response_modes 0.70/0.40/0.15). Riusate da abstention/composer.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class AnswerStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"
    CONFLICTING = "CONFLICTING"


class AnswerMode(str, Enum):
    DIRECT = "direct"
    EXPLANATORY = "explanatory"
    CAUSAL = "causal"
    PROCEDURAL = "procedural"
    DIAGNOSTIC = "diagnostic"
    COMPARATIVE = "comparative"


class AbstentionReason(str, Enum):
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    AMBIGUOUS_ENTITY = "ambiguous_entity"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    INVALID_DERIVATION = "invalid_derivation"
    UNKNOWN = "unknown"
    INFERENCE_LIMIT = "inference_limit"
    LOW_GROUNDING = "low_grounding"
    LOW_CONFIDENCE = "low_confidence"


# Soglie di derivazione (limiti di risorse del reasoning, non soglie di
# confidence): servono a tenere la pipeline deterministica e bounded.
MAX_HOPS = 3
MAX_BRANCHING = 4
MAX_EVIDENCE = 8
MAX_INFERENCE_STEPS = 4

# Soglia minima di confidenza per rispondere (stessa master usata dal
# knowledge sufficiency engine, spec R12: abstention onesta).
MIN_CONFIDENCE_TO_ANSWER = 0.30

# Confidenza minima di un evidence per essere considerato (retrieval).
MIN_EVIDENCE_CONFIDENCE = 0.50


@dataclass
class ConversationContext:
    """Contesto conversazionale minimale, zero-LLM.

    Usato solo per risolvere domande frammentarie ("perche?", "e come?")
    ricomponendole col topic precedente. Non memorizza stato interno del
    modello: e una struttura di input pura.
    """

    previous_question: str = ""
    messages: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class Evidence:
    claim_id: str
    source: str
    relation: str
    target: str
    confidence: float
    provenance: List[str] = field(default_factory=list)
    origin: str = "kg_edge"  # kg_edge / kg_claim / kg_node / derived_transitive / multihop / conflict
    weight: float = 0.0
    category: str = ""
    source_type: str = "knowledge_graph"
    canonical_source: str = ""
    timestamp: Optional[float] = None
    obsolete: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "source": self.source,
            "relation": self.relation,
            "target": self.target,
            "confidence": round(float(self.confidence), 4),
            "provenance": list(self.provenance),
            "origin": self.origin,
            "source_type": self.source_type,
            "category": self.category,
        }


@dataclass
class Claim:
    id: str
    statement: str
    type: str  # FACT / DERIVED_FACT / CAUSE / CONTRADICTION / UNKNOWN
    confidence: float
    evidence: List[str] = field(default_factory=list)  # claim_id paternit / fonti
    provenance: List[str] = field(default_factory=list)
    verification: str = "UNVERIFIED"  # VERIFIED / UNSUPPORTED / INVALID / CONFLICTING

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "statement": self.statement,
            "type": self.type,
            "confidence": round(float(self.confidence), 4),
            "evidence": list(self.evidence),
            "provenance": list(self.provenance),
            "verification": self.verification,
        }


@dataclass
class PipelineResult:
    question: str
    normalized: str
    intent: str
    answer_mode: str
    query_id: str
    plan_id: str
    status: str = AnswerStatus.UNKNOWN.value
    entities: List[str] = field(default_factory=list)
    resolved_entities: List[str] = field(default_factory=list)
    unresolved_entities: List[str] = field(default_factory=list)
    relations: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    temporal: Optional[str] = None
    negation: bool = False
    retrieved: List[Evidence] = field(default_factory=list)
    assembled: List[Evidence] = field(default_factory=list)
    derived: List[Evidence] = field(default_factory=list)
    conflicts: List[Evidence] = field(default_factory=list)
    claims: List[Claim] = field(default_factory=list)
    verification: Dict[str, Any] = field(default_factory=dict)
    abstention: Dict[str, Any] = field(default_factory=dict)
    abstention_ceiling: float = 1.0
    confidence_breakdown: Dict[str, float] = field(default_factory=dict)
    confidence_9_signal: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    confidence_class: str = "LOW_CONFIDENCE"
    answer: str = ""
    provenance: Dict[str, Any] = field(default_factory=dict)
    timings: Dict[str, float] = field(default_factory=dict)
    conversation_note: str = ""
    counts: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "normalized": self.normalized,
            "intent": self.intent,
            "answer_mode": self.answer_mode,
            "query_id": self.query_id,
            "plan_id": self.plan_id,
            "status": self.status,
            "entities": list(self.entities),
            "resolved_entities": list(self.resolved_entities),
            "unresolved_entities": list(self.unresolved_entities),
            "relations": list(self.relations),
            "constraints": list(self.constraints),
            "temporal": self.temporal,
            "negation": self.negation,
            "retrieved": [e.to_dict() for e in self.retrieved],
            "assembled": [e.to_dict() for e in self.assembled],
            "derived": [e.to_dict() for e in self.derived],
            "conflicts": [e.to_dict() for e in self.conflicts],
            "claims": [c.to_dict() for c in self.claims],
            "verification": dict(self.verification),
            "abstention": dict(self.abstention),
            "abstention_ceiling": round(float(self.abstention_ceiling), 4),
            "confidence_breakdown": dict(self.confidence_breakdown),
            "confidence_9_signal": dict(self.confidence_9_signal),
            "confidence": round(float(self.confidence), 4),
            "confidence_class": self.confidence_class,
            "answer": self.answer,
            "provenance": dict(self.provenance),
            # NB: `timings` (osservabilita wall-clock) NON fa parte
            # dell'output strutturato deterministico (R12-I04).
            "conversation_note": self.conversation_note,
            "counts": dict(self.counts),
        }