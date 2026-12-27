"""Abstention deterministica — zero-LLM, onesta (spec R12-I03).

L'abstention NON e un fallback: e un esito valido quando la confidence non
supera la soglia o manca l'evidenza. Mai fabbricare conoscenza, mai "forse"
senza prova. Questo modulo decide QUANDO astenersi e PERCHE (8 ragioni
esplicite e spiegabili), con le soglie canoniche DI GIA presenti:
- knowledge_sufficiency_engine.MIN_CONFIDENCE_TO_ANSWER = 0.3
- response_modes thresholds: HIGH 0.70 / MEDIUM 0.40 / LOW 0.15
- ceiling canoniche di KnowledgeAvailabilityGate (spec R12 §18):
  NO_EVIDENCE 0.15 / WEAK 0.45 / SELF 0.95 (importate dal codebase, NON
  duplicate). Il ceiling risposta segue la stessa semantica del router:
  nessuna evidenza KG-spoderata -> 0.15; grounding debole (<0.5) -> 0.45;
  analisi pura mai oltre 0.95.

Deterministico: stessa pipeline -> stessa lista di ragioni in ordine fisso.
"""

from typing import Dict, List, Optional

from core.cognitive.knowledge_gate import (
    KnowledgeAvailabilityGate as _KnowledgeGate,
)

from .models import AbstentionReason, Claim, MIN_CONFIDENCE_TO_ANSWER

NO_EVIDENCE_CEILING = _KnowledgeGate.NO_EVIDENCE_CEILING  # 0.15
WEAK_EVIDENCE_CEILING = _KnowledgeGate.WEAK_EVIDENCE_CEILING  # 0.45
SELF_CONFIDENCE_CEILING = _KnowledgeGate.SELF_CONFIDENCE_CEILING  # 0.95


def _cf(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    return 0.0


def confidence_ceiling(
    assembled_count: int,
    grounding: float,
) -> float:
    """Ceiling canonico (spec R12 §18), semantica identica al gate router.

    - nessuna evidenza (0 item o ground 0)   -> NO_EVIDENCE 0.15
    - grounding debole (<0.5)                -> WEAK 0.45
    - analisi pura consolidata               -> SELF 0.95 (cap assoluto)
    Le evidenze KG canoniche NON sono memoria episodica: un singolo edge
    consolidato non scatta il ceiling "weak memory"; il cap 0.95 riflette
    che l'analisi deterministica non dichiara mai certezza assoluta.
    """
    if int(assembled_count or 0) == 0 or _cf(grounding) <= 0.0:
        return NO_EVIDENCE_CEILING
    if _cf(grounding) < 0.5:
        return WEAK_EVIDENCE_CEILING
    return SELF_CONFIDENCE_CEILING


def confidence_class(confidence: float) -> str:
    """Classe di confidenza secondo le soglie canoniche di response_modes."""
    c = _cf(confidence)
    if c >= 0.70:
        return "HIGH_CONFIDENCE"
    if c >= 0.40:
        return "MEDIUM_CONFIDENCE"
    if c >= 0.15:
        return "LOW_CONFIDENCE"
    return "EXPLORATORY"


def _reasons_from(
    intent: str,
    assembled_count: int,
    unresolved_entities: List[str],
    conflicts: List,
    claims: List[Claim],
    paths_count: int,
    grounding: float,
    confidence: float,
    min_confidence: float = MIN_CONFIDENCE_TO_ANSWER,
) -> List[AbstentionReason]:
    """Colleziona le ragioni di abstention in ORDINE FISSO (documentato).

    8 ragioni (spec R12 §18); ordine: insufficient_evidence, ambiguous_entity,
    conflicting_evidence, invalid_derivation, unknown, inference_limit,
    low_grounding, low_confidence. Testa una condizione per ragione.
    """
    reasons: List[AbstentionReason] = []
    if assembled_count == 0:
        reasons.append(AbstentionReason.INSUFFICIENT_EVIDENCE)
    if unresolved_entities and intent in ("factual", "relational", "multi_hop"):
        reasons.append(AbstentionReason.AMBIGUOUS_ENTITY)
    if conflicts and intent not in ("contradiction", "comparative"):
        # Conflitti presenti su un intent NON di confronto: non posso emettere
        # un singolo fatto -> astensione, MAI scelte arbitrarie.
        reasons.append(AbstentionReason.CONFLICTING_EVIDENCE)
    if any(c.type == "DERIVED_FACT" and c.verification != "VERIFIED" for c in claims):
        reasons.append(AbstentionReason.INVALID_DERIVATION)
    if intent == "unknown" or not claims:
        reasons.append(AbstentionReason.UNKNOWN)
    if intent == "multi_hop" and paths_count == 0 and not any(
        c.type == "DERIVED_FACT" for c in claims
    ):
        reasons.append(AbstentionReason.INFERENCE_LIMIT)
    if 0.0 < _cf(grounding) < 0.5:
        reasons.append(AbstentionReason.LOW_GROUNDING)
    if _cf(confidence) < _cf(min_confidence):
        reasons.append(AbstentionReason.LOW_CONFIDENCE)
    # unico caso di dedup a semantics (UNKNOWN copre l'assenza di claim)
    return reasons


def evaluate(
    intent: str,
    assembled_count: int,
    unresolved_entities: Optional[List[str]] = None,
    conflicts: Optional[List] = None,
    claims: Optional[List[Claim]] = None,
    paths_count: int = 0,
    grounding: float = 0.0,
    confidence: float = 0.0,
    min_confidence: float = MIN_CONFIDENCE_TO_ANSWER,
) -> Dict:
    """Giudice di astensione: ragioni + verdetto + spiegazione deterministici.

    Return:
        {abstain: bool, reasons: [str], explanation: str,
         min_confidence: float, confidence_class: str}
    """
    unresolved = list(unresolved_entities or [])
    claims_list = list(claims or [])
    conflicts_list = list(conflicts or [])
    ceiling = confidence_ceiling(int(assembled_count or 0), _cf(grounding))
    effective_confidence = min(_cf(confidence), ceiling)
    reasons = _reasons_from(
        intent=intent,
        assembled_count=int(assembled_count or 0),
        unresolved_entities=unresolved,
        conflicts=conflicts_list,
        claims=claims_list,
        paths_count=int(paths_count or 0),
        grounding=_cf(grounding),
        confidence=effective_confidence,
        min_confidence=_cf(min_confidence),
    )
    # Un conflitto NON e astensione quando l'intent e proprio il confronto:
    # la risposta "CONFLICTING" e l'esito valido previsto dalla spec R12,
    # quindi non classifichiamo mai quei casi come abstention.
    abstain = bool(reasons)
    reason_strings = [r.value for r in reasons]
    explanation = (
        "Abstention (onesta): " + ", ".join(reason_strings)
        if abstain else ""
    )
    return {
        "abstain": abstain,
        "reasons": reason_strings,
        "explanation": explanation,
        "min_confidence": round(float(min_confidence), 4),
        "confidence_class": confidence_class(effective_confidence),
        "confidence_ceiling": round(float(ceiling), 4),
        "reason_ceiling": {
            "no_evidence": int(NO_EVIDENCE_CEILING * 100),
            "weak_evidence": int(WEAK_EVIDENCE_CEILING * 100),
            "self_cap": int(SELF_CONFIDENCE_CEILING * 100),
        },
    }