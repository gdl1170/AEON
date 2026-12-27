"""Orchestrator deterministico — zero-LLM (spec R12, §20/§26).

Pipeline completa:
    question (+context) -> understand -> plan -> retrieve (KG read-only) ->
    assemble -> infer (derive/conflict/multihop) -> build_claims -> verify ->
    confidence -> abstention -> compose -> provenance.

Coordinate la catena ma NON produce contenuto proprio: ogni stadio riceve
l'output dello stadio precedente e l'evidence arriva SOLO dal KG. Byte-
deterministico a parita di stato KG (stessi id di query/plan da hash, sorted
stabile ovunque). `answer()` e async per interfaccia, esegue il core sync.

Il KG e INIETTATO (read-only): l'orchestratore non importa mai lo state
singleton — dipende dal contratto "enhanced_knowledge_graph (SOLO read)".
"""

import asyncio
import time
from hashlib import sha256
from typing import Any, Dict, List, Optional

from . import abstention as _abstention
from . import claims as _claims
from . import composer as _composer
from . import confidence as _confidence
from . import evidence_assembly as _evidence
from . import inference as _inference
from . import planner as _planner
from . import query_understanding as _qu
from . import retrieval as _retrieval
from . import verifier as _verifier
from .models import (
    AnswerStatus,
    ConversationContext,
    Evidence,
    MAX_BRANCHING,
    MAX_EVIDENCE,
    MAX_HOPS,
    MAX_INFERENCE_STEPS,
    MIN_CONFIDENCE_TO_ANSWER,
    MIN_EVIDENCE_CONFIDENCE,
    PipelineResult,
)

FRAGMENT_HINTS = {
    "perché", "perche", "e come", "e come?", "come", "quanto", "quando",
    "cosa", "cosa significa", "poi", "cioè", "cioe", "e cosa", "e quando",
}


def _is_fragment(question: str) -> bool:
    q = (question or "").strip().lower()
    tokens = [t for t in q.split()]
    if len(tokens) <= 2:
        return True
    for hint in FRAGMENT_HINTS:
        if q.startswith(hint):
            return True
    return False


def _resolve_context(
    question: str,
    context: Optional[ConversationContext],
) -> tuple:
    """Ricomposizione frammento -> topic precedente (mai inventa contenuto).

    Rende il frammento una domanda piena SOLO preponendo il topic; se non
    c'e un topic registrato, la risposta sara UNKNOWN (abstention) perche
    l'evidence e incompleta.
    """
    if not context or not context.previous_question:
        return question, ""
    if not _is_fragment(question):
        return question, ""
    resolved = "%s %s" % (context.previous_question.strip(), question.strip())
    return resolved, "fragment resolved against previous topic"


def _kg_labels(kg) -> List[str]:
    """Registry entita: label + alias di ogni nodo (lettura pura del KG)."""
    if kg is None:
        return []
    labels: List[str] = []
    for node in kg.nodes.values():
        labels.append(node.label)
        for alias in getattr(node, "aliases", None) or []:
            labels.append(alias)
    return labels


def _decide_status(
    result: PipelineResult,
    abst: Dict[str, Any],
) -> AnswerStatus:
    if result.intent in ("contradiction", "comparative") and result.conflicts:
        return AnswerStatus.CONFLICTING
    if result.claims and abst.get("abstain"):
        # I claim esistono ma l'abstention per regola vince (confid/gap). Lo
        # status resta UNKNOWN: mai spacciare per fatta una sovrapposizione.
        return AnswerStatus.UNKNOWN
    if result.claims and result.verification.get("verified", 0) > 0:
        return AnswerStatus.VERIFIED
    return AnswerStatus.UNKNOWN


def _build_provenance(result: PipelineResult) -> Dict[str, Any]:
    return {
        "query_id": result.query_id,
        "plan_id": result.plan_id,
        "intent": result.intent,
        "answer_mode": result.answer_mode,
        "evidence_ids": [e.claim_id for e in result.assembled],
        "derivations": [d.claim_id for d in result.derived],
        "conflicts": [c.claim_id for c in result.conflicts],
        "claim_ids": [c.id for c in result.claims],
        "sources": sorted({
            e.canonical_source for e in result.assembled if e.canonical_source
        }),
        "coverage": "claim -> evidence -> KG",
    }


def answer_sync(
    question: str,
    context: Optional[ConversationContext] = None,
    kg=None,
    limit_overrides: Optional[Dict[str, int]] = None,
    trust: Optional[Dict[str, float]] = None,
) -> PipelineResult:
    """Core sincrono della pipeline di risposta (usato da answer() e test).

    `trust` (spec R12 §30): mappa opzionale source_type->trust in [0,1]
    (es. da core.knowledge_quality.TrustRegistry) che influenza la
    confidence delle evidenze; le fonti non coperte restano neutre e MAI
    eliminate.
    """
    t_start = time.perf_counter()
    times: Dict[str, float] = {}

    resolved_q, conv_note = _resolve_context(question, context)
    q = (resolved_q or "").strip()
    if not q:
        q = (question or "").strip()

    # ── Understand ──
    t0 = time.perf_counter()
    planq = _qu.understand(q, _kg_labels(kg))
    times["understand"] = round(time.perf_counter() - t0, 5)

    # ── Plan ──
    t0 = time.perf_counter()
    plan = _planner.plan(planq, limit_overrides)
    times["plan"] = round(time.perf_counter() - t0, 5)

    result = PipelineResult(
        question=question,
        normalized=planq.normalized,
        intent=planq.intent,
        answer_mode=planq.answer_mode or plan.answer_mode,
        query_id=plan.query_id,
        plan_id=plan.plan_id,
        entities=list(planq.entities),
        resolved_entities=list(planq.entities),
        unresolved_entities=list(planq.unresolved_entities),
        relations=list(planq.relations),
        constraints=list(planq.constraints),
        temporal=planq.temporal,
        negation=planq.negation,
        conversation_note=conv_note,
    )

    # ── Retrieve (KG read-only) ──
    t0 = time.perf_counter()
    include_node_facts = plan.answer_mode in ("direct",) or planq.intent == "factual"
    retrieved = _retrieval.retrieve_from_kg(
        kg=kg,
        entities=planq.entities,
        relations=planq.relations or None,
        min_confidence=MIN_EVIDENCE_CONFIDENCE,
        include_node_facts=include_node_facts,
        include_obsolete=(planq.temporal in ("storico", "storicamente", "prima", "obsoleto")),
    )
    result.retrieved = retrieved
    times["retrieve"] = round(time.perf_counter() - t0, 5)

    # ── Assemble ──
    t0 = time.perf_counter()
    max_ev = plan.limits.get("max_evidence", MAX_EVIDENCE)
    assembled = _evidence.assemble_evidence(
        retrieved, max_evidence=max_ev, trust=trust,
    )
    result.assembled = assembled
    times["assemble"] = round(time.perf_counter() - t0, 5)

    # ── Infer ──
    t0 = time.perf_counter()
    infer_out = _inference.infer(
        edges=assembled,
        start_entities=planq.entities,
        max_hops=plan.limits.get("max_hops", MAX_HOPS),
        max_branching=plan.limits.get("max_branching", MAX_BRANCHING),
        max_steps=plan.limits.get("max_inference_steps", MAX_INFERENCE_STEPS),
    )
    paths = infer_out.get("paths", [])
    result.derived = infer_out.get("derived", []) + paths
    result.conflicts = infer_out.get("conflicts", [])
    times["infer"] = round(time.perf_counter() - t0, 5)

    # ── Claims ──
    t0 = time.perf_counter()
    claims = _claims.build_claims(
        evidence=assembled,
        derived=infer_out.get("derived", []),
        conflicts=infer_out.get("conflicts", []),
        paths=paths,
        negation=planq.negation,
    )
    result.claims = claims
    times["claims"] = round(time.perf_counter() - t0, 5)

    # ── Verify ──
    t0 = time.perf_counter()
    all_evidence: List[Evidence] = list(assembled) + result.derived + result.conflicts
    verification = _verifier.verify_claims(claims, all_evidence)
    result.verification = verification
    times["verify"] = round(time.perf_counter() - t0, 5)

    # ── Confidence ──
    t0 = time.perf_counter()
    grounding = verification.get("grounding", 0.0)
    breakdown = _confidence.breakdown_claims(claims, assembled, result.derived)
    result.confidence_breakdown = breakdown
    composite = _confidence.composite(breakdown)
    geo = _confidence.composite_geo(breakdown)
    nine = _confidence.nine_signal_breakdown(
        claims=claims,
        evidence=assembled,
        derived=result.derived,
        resolved_entities=result.resolved_entities,
        grounding=grounding,
    )
    result.confidence_9_signal = nine
    # spec R12 §31: la confidence risposta riusa la media geometrica pesata
    # canonica (vedi confidence.composite_nine); il composite lineare resta
    # come view del vocabolario /ask.
    nine_conf = _confidence.composite_nine(nine)
    result.confidence = round(float(nine_conf), 4)
    times["confidence"] = round(time.perf_counter() - t0, 5)

    # ── Abstention ──
    t0 = time.perf_counter()
    abst = _abstention.evaluate(
        intent=planq.intent,
        assembled_count=len(assembled),
        unresolved_entities=result.unresolved_entities,
        conflicts=result.conflicts,
        claims=claims,
        paths_count=len(paths),
        grounding=grounding,
        confidence=result.confidence,
    )
    # spec R12 §18: ceiling canonico del KnowledgeAvailabilityGate applicato
    # alla confidence finale (mai sopra il cap).
    ceiling = abst.get("confidence_ceiling", 1.0)
    result.abstention_ceiling = round(float(ceiling), 4)
    result.confidence = round(float(min(result.confidence, ceiling)), 4)
    result.abstention = abst
    result.confidence_class = abst.get("confidence_class", "LOW_CONFIDENCE")
    times["abstention"] = round(time.perf_counter() - t0, 5)

    # ── Status ──
    result.status = _decide_status(result, abst).value

    # ── Counts (spec R12 §48: osservabilita) ──
    result.counts = {
        "retrieved": len(result.retrieved),
        "assembled": len(result.assembled),
        "derived": len(result.derived),
        "conflicts": len(result.conflicts),
        "claims": len(result.claims),
        "verified": int(verification.get("verified", 0)),
        "unsupported": int(verification.get("unsupported", 0)),
        "unresolved_entities": len(result.unresolved_entities),
    }

    # ── Compose + provenance ──
    t0 = time.perf_counter()
    result.answer = _composer.compose(result)
    result.provenance = _build_provenance(result)
    # spec R12 §48: confidence composta + 9 segnali + ceiling, con counts.
    result.provenance["confidence_components"] = {
        **breakdown,
        "composite": composite,
        "composite_geo": geo,
        "composite_nine": round(float(nine_conf), 4),
        "confidence_ceiling": round(float(ceiling), 4),
        "confidence_9_signal": {k: (round(v, 4) if v is not None else None)
                                for k, v in nine.items()},
    }
    result.provenance["counts"] = dict(result.counts)
    times["compose"] = round(time.perf_counter() - t0, 5)
    result.timings = times
    result.timings["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
    return result


async def answer(
    question: str,
    context: Optional[ConversationContext] = None,
    kg=None,
    limit_overrides: Optional[Dict[str, int]] = None,
    trust: Optional[Dict[str, float]] = None,
) -> PipelineResult:
    """Interfaccia async (identica a quella che il router /ask consumera)."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        answer_sync,
        question, context, kg, limit_overrides, trust,
    )