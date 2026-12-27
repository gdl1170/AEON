from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, Field

from api.routes._shared import (
    _sm,
    autonomy,
    budget,
    cognitive_cycle,
    cognitive_router,
    cre,
    curiosity_engine,
    engine,
    evaluator,
    exploration,
    goal_manager,
    identity,
    identity_evolution,
    interaction_controller,
    interaction_orchestrator,
    knowledge_graph,
    language_cognition,
    learning,
    memory,
    meta,
    meta_cognition,
    motivation,
    observatory,
    ontology,
    orchestrator,
    progression,
    reasoning,
    self_model,
    simulation,
    state,
    value_system,
    world_model,
)
from core.application.ask_service import AskApplicationService
from core.cognitive_router import _lossless_output_blob
from core.pipeline.request_context import current_request_context, with_request_scope
from core.argumentation import ArgumentationPlanner, ArgumentationValidator
from core.cognitive.response_composer import compose as compose_response
from core.cognitive.question_type import detect_question_type as _detect_question_type
from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory
from models.state import (
    EvaluatorOutput,
    EvidenceItem,
    ProgressionVectorAdvanced,
    StructuredResponse,
)

# Argumentation planner/validator — organises existing reasoning output into a
# verifiable argumentation trace.  Reuses data already produced by the
# ReasoningEngine / CognitiveRouter.  No new reasoning is performed.
_argumentation_planner = ArgumentationPlanner()
_argumentation_validator = ArgumentationValidator()

log = logging.getLogger("aeon")


_VALUE_EVALUATION_FLAG = "AEON_VALUE_EVALUATION"


def _value_evaluation_enabled() -> bool:
    """AEON_VALUE_EVALUATION (default OFF), read at call time."""
    return os.environ.get(_VALUE_EVALUATION_FLAG, "").strip().lower() in ("1", "true", "yes", "on")

router = APIRouter()


def _publish_event(event_type: str, data: dict, source: str = "api") -> None:
    eb = getattr(_sm, "event_bus", None)
    if eb is not None:
        try:
            eb.publish(event_type, data, source=source)
        except Exception:
            pass


# Answers about AEON's own live state (neurons, connections, what it learned,
# source evolution) change without the knowledge fingerprint moving, so a
# cached copy would replay stale counts. They are never cached.
_UNCACHEABLE_RESPONSE_MODES = frozenset({
    "self_reflection",
    "self_evolution",
    "source_evolution",
})


class ResponseCache:
    def __init__(self, max_size: int = 50, sim_threshold: float = 0.92):
        self.max_size = max_size
        self.sim_threshold = sim_threshold
        self._entries: List[Dict] = []
        self._access_order: List[int] = []

    def get(self, embedding: np.ndarray, fingerprint: Optional[str] = None) -> Optional[Dict]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return None

        emb_hash = self._approximate_hash(embedding)

        for i, entry in enumerate(self._entries):
            if entry.get("hash") != emb_hash:
                continue
            # Knowledge fingerprint: a cached answer is only valid while the
            # underlying knowledge state it was computed against is unchanged.
            # Entries without a fingerprint (legacy) never match -> recompute.
            if entry.get("fp") != fingerprint:
                continue
            sim = float(
                np.dot(embedding, entry["embedding"]) / (emb_norm * np.linalg.norm(entry["embedding"]) + 1e-8)
            )
            if sim > self.sim_threshold:
                if i in self._access_order:
                    self._access_order.remove(i)
                self._access_order.append(i)
                return entry["result"]
        return None

    def put(self, embedding: np.ndarray, result: dict,
            fingerprint: Optional[str] = None) -> None:
        if (result or {}).get("response_mode") in _UNCACHEABLE_RESPONSE_MODES:
            return
        entry = {
            "embedding": embedding.copy(),
            "result": result,
            "hash": self._approximate_hash(embedding),
            "fp": fingerprint,
        }
        self._entries.append(entry)
        self._access_order.append(len(self._entries) - 1)

        while len(self._entries) > self.max_size:
            if self._access_order:
                oldest_idx = self._access_order.pop(0)
                if oldest_idx < len(self._entries):
                    self._entries.pop(oldest_idx)
                    self._access_order = [i - 1 for i in self._access_order if i > oldest_idx]
            else:
                self._entries.pop(0)

    def _approximate_hash(self, embedding: np.ndarray) -> int:
        signs = np.sign(embedding)
        return hash(signs.tobytes())


_response_cache = ResponseCache()

_query_router = CognitiveQueryRouter()


def _build_computational_result(route) -> dict:
    """Risposta deterministica per Computational Query: nessuna ricerca in
    conoscenza, nessuna confidence epistemica, nessun Knowledge Explanation."""
    verdict = evaluator.get_verdict(1.0, 0.0) if evaluator else "certain"
    evaluator_output = EvaluatorOutput(
        confidence=1.0,
        doubt=0.0,
        consistency=1.0,
        verdict=verdict,
        confidence_label="alta",
        doubt_explanation="",
        improvement_suggestion="",
    )
    structured = StructuredResponse(
        answer=route.answer,
        evidence=[
            EvidenceItem(
                source_type="computational",
                content=route.answer,
                confidence=1.0,
                reason="Calcolo deterministico eseguito dal Cognitive Query Router (Calculator).",
                source_name="cognitive_query_router",
            )
        ],
        confidence_score=1.0,
        doubt_reasons=[],
        knowledge_gaps=[],
        processing_path="query_router.computational",
    )
    prog_vector = progression.current if progression else None
    if prog_vector is None:
        prog_vector = ProgressionVectorAdvanced(
            knowledge_growth=0.0,
            problem_solving=0.0,
            adaptation_rate=0.0,
            efficiency=0.0,
            strategy_creation=0.0,
        )

    state.total_answers += 1
    state.total_errors += 0.0
    state.average_confidence = (state.average_confidence * (state.total_answers - 1) + 1.0) / state.total_answers
    state.average_doubt = (state.average_doubt * (state.total_answers - 1) + 0.0) / state.total_answers

    route_dict = route.to_dict()
    return {
        "answer": route.answer,
        "confidence": 1.0,
        "doubt": 0.0,
        "learning_event": False,
        "verdict": verdict,
        "num_activated": 0,
        "structured": structured,
        "evaluator": evaluator_output,
        "autonomy": autonomy,
        "progression": prog_vector,
        "exploration_level": 0.0,
        "question_type": "computational",
        "reasoning_conclusion": None,
        "simulation_outcome": None,
        "curiosity_questions": [],
        "interaction_controller": None,
        "language_analysis": None,
        "cre_response_id": "",
        "intent": "COMPUTATIONAL",
        "knowledge_status": "computational",
        "entities": [],
        "related_concepts": [],
        "reasoning_status": "NOT_REQUIRED",
        "response_mode": "computational",
        "response_mode_explanation": route.reason,
        "self_model_confidence": 0.0,
        "knowledge_confidence": 1.0,
        "external_sources": 0,
        "reasoning_required": False,
        "self_reflection": None,
        "consensus": None,
        "fused_knowledge": None,
        "explanation": None,
        "confidence_breakdown": {
            "overall": 1.0,
            "source": 1.0,
            "evidence": 1.0,
            "coherence": 1.0,
            "reasoning": 1.0,
            "reason": "calcolo deterministico",
        },
        "cognitive_synthesis": None,
        "transparency": None,
        "domain_knowledge": None,
        "knowledge_artifact": None,
        "domain_validation": None,
        "domain_evolution": None,
        "knowledge_level": "computational",
        "resolved_concepts": [],
        "unresolved_terms": [],
        "registered_knowledge_gaps": [],
        "cognitive_reasoning": None,
        "composition": None,
        "query_router": route_dict,
        "query_router_diagnostic": _query_router.diagnostic(route),
    }


def _build_source_command_result(answer: str, confidence: float, doubt: float, processing_path: str) -> dict:
    """Deterministic response for /sources and /reprocess commands."""
    verdict = evaluator.get_verdict(confidence, doubt) if evaluator else "certain"
    evaluator_output = EvaluatorOutput(
        confidence=round(confidence, 4),
        doubt=round(doubt, 4),
        consistency=round(confidence, 4),
        verdict=verdict,
        confidence_label=("alta" if confidence > 0.45 else "media"),
        doubt_explanation="",
        improvement_suggestion="",
    )
    structured = StructuredResponse(
        answer=answer,
        evidence=[
            EvidenceItem(
                source_type="source_evolution",
                content=answer,
                confidence=round(confidence, 4),
                reason="Comando source evolution eseguito sul Source Continuum.",
                source_name="source_evolution",
            )
        ],
        confidence_score=round(confidence, 4),
        doubt_reasons=[],
        knowledge_gaps=[],
        processing_path=processing_path,
    )
    prog_vector = progression.current if progression else None
    if prog_vector is None:
        prog_vector = ProgressionVectorAdvanced(
            knowledge_growth=0.0,
            problem_solving=0.0,
            adaptation_rate=0.0,
            efficiency=0.0,
            strategy_creation=0.0,
        )
    return {
        "answer": answer,
        "confidence": round(confidence, 4),
        "doubt": round(doubt, 4),
        "learning_event": False,
        "verdict": verdict,
        "num_activated": 0,
        "structured": structured,
        "evaluator": evaluator_output,
        "autonomy": autonomy,
        "progression": prog_vector,
        "exploration_level": 0.0,
        "question_type": "source_evolution",
        "reasoning_conclusion": None,
        "simulation_outcome": None,
        "curiosity_questions": [],
        "interaction_controller": None,
        "language_analysis": None,
        "cre_response_id": "",
        "intent": "SOURCE_EVOLUTION",
        "knowledge_status": "source_command",
        "entities": [],
        "related_concepts": [],
        "reasoning_status": "NOT_REQUIRED",
        "response_mode": "source_evolution",
        "response_mode_explanation": processing_path,
        "self_model_confidence": 0.0,
        "knowledge_confidence": round(confidence, 4),
        "external_sources": 0,
        "reasoning_required": False,
        "self_reflection": None,
        "consensus": None,
        "fused_knowledge": None,
        "explanation": None,
        "confidence_breakdown": {
            "overall": round(confidence, 4),
            "source": round(confidence, 4),
            "reason": "source evolution command",
        },
        "cognitive_synthesis": None,
        "transparency": None,
        "domain_knowledge": None,
        "knowledge_artifact": None,
        "domain_validation": None,
        "domain_evolution": None,
        "knowledge_level": "source_evolution",
        "resolved_concepts": [],
        "unresolved_terms": [],
        "registered_knowledge_gaps": [],
        "cognitive_reasoning": None,
        "composition": None,
        "query_router": None,
        "query_router_diagnostic": None,
    }


def _emit_knowledge_reuse(
    q: str,
    query_id: str,
    confidence: float,
    error: float,
    doubt: float,
    consistency: float,
    router_result: dict,
    kg_nodes: list,
) -> None:
    """Record real knowledge-reuse observations for every consolidated
    Knowledge Graph concept resolved by the query, and the query outcome
    baseline for concepts that were resolved but NOT yet available.

    ``uses`` is derived from events whose stage is engaged; a plain retrieval
    never counts. Before/after effectiveness values come from real answer
    outcomes previously recorded on the same concept.

    GAP #1 fix: labels are canonicalized to the Knowledge Graph node label so
    the baseline, the usage event and the after-outcome share the SAME key
    (previously the FASE-A baseline was stored under the lowercase resolved
    label while usage looked up the canonical KG label → the baseline was
    never found and confidence_before was always None). For already-known
    knowledge the before-baseline is the previous REAL answer outcome for the
    concept (longitudinal), and for its FIRST natural reuse the persisted
    pre-use baseline snapshot derived from the concept's own stored KG state.
    """
    from core.behavioral_adaptation import (
        _derive_reasoning_strategy,
        declared_strategy_for_outcome,
    )

    store = getattr(_sm, "knowledge_reuse", None)
    if store is None:
        return
    resolved = list(router_result.get("resolved_concepts") or [])
    knowledge_status = str(router_result.get("knowledge_status", "unknown"))
    reasoning_path = list(router_result.get("reasoning_path") or [])
    path_text = " ".join(str(p) for p in reasoning_path).lower()
    # The PRODUCER declares the strategy when the outcome signal is
    # authoritative. reasoning_path is a trail of every module that touched the
    # request, not the one that produced the answer: a domain answer composed
    # from the Knowledge Graph can still carry a "reasoning_engine:" entry when
    # the engine appended a low-value inference to the trace. Empty when not
    # authoritative, so the conservative attribution is unchanged.
    attributed_strategy = declared_strategy_for_outcome(knowledge_status)
    answer = str(router_result.get("answer", ""))
    fallback = any(
        f in answer.lower()
        for f in (
            "don't have information",
            "non ho informazioni",
            "upload files or scan web",
            "carica file o esegui una scansione web",
        )
    )

    # canonical label map: resolved_concepts arrive lowercase (intent.domain);
    # the Knowledge Graph node label is the canonical key every store uses.
    canonical_by_lower: Dict[str, str] = {}
    for node in kg_nodes or []:
        lbl = str(node.get("label", "") or "").strip()
        if lbl:
            canonical_by_lower.setdefault(lbl.lower(), lbl)

    # FASE-A baseline: ONLY for concepts resolved but genuinely NOT available
    # (fallback answer). Already-known knowledge has no "without-knowledge"
    # state, so no fabricated baseline is recorded for it.
    if fallback:
        for label in resolved[:6]:
            store.record_outcome(
                canonical_by_lower.get(label.lower(), label),
                error=error,
                doubt=doubt,
                confidence=confidence,
                reasoning_quality=consistency,
                knowledge_available=False,
                query=q,
                query_id=query_id,
            )

    engaged = False
    primary_label = None
    if resolved:
        primary_label = canonical_by_lower.get(resolved[0].lower(), resolved[0])
    for node in (kg_nodes or [])[:8]:
        label = str(node.get("label", "") or "").strip()
        if not label:
            continue
        concept_id = str(node.get("concept_id", "") or "")
        source_id = str((node.get("sources") or [""])[0] or "")
        # adapted retrieval signal (real evidence) when available; otherwise
        # the raw KG confidence — never a fabricated value
        retrieval_score = float(node.get("effective_retrieval_score") or node.get("confidence") or 0.0)
        confidence_after = confidence
        # M1: when a reasoning strategy genuinely produced semantic output for
        # this ask, its own real produced confidence (breakdown["reasoning"]) is
        # the honest after-value for the PRIMARY concept it reasoned about. The
        # router aggregate would otherwise flatten every outcome to the same
        # decayed confidence and no real engaged success could ever be measured.
        reasoning_conf = float((router_result.get("confidence_breakdown") or {}).get("reasoning") or 0.0)
        if reasoning_conf > 0.0 and label == primary_label:
            strategy = attributed_strategy or _derive_reasoning_strategy(router_result)
            if strategy in ("REASONING_ENGINE", "MEMORY_DEDUCTION"):
                confidence_after = reasoning_conf

        # before-baseline: the FASE-A "without knowledge" outcome when one
        # exists, otherwise the previous REAL outcome for this concept
        # (longitudinal loop for already-known knowledge). When neither exists
        # (FIRST natural reuse of an already-known concept) the persisted
        # pre-use baseline snapshot is used — a REAL before-state derived from
        # the concept's own stored KG data, never fabricated.
        before = store.last_outcome_without_knowledge(label) or store.last_outcome(label)
        if before is None:
            before = store.baseline(label)
        if before is None and retrieval_score > 0:
            before = store.record_baseline(
                label,
                confidence=retrieval_score,
                retrieval_score=retrieval_score,
                  strategy=attributed_strategy or _derive_reasoning_strategy(router_result),
                  context={
                      "knowledge_status": knowledge_status,
                      "reasoning_path": reasoning_path[:6],
                      "attributed_strategy": attributed_strategy,
                  },
                knowledge_ids=[concept_id] if concept_id else None,
                source_id=source_id,
                query=q,
                query_id=query_id,
            )
        confidence_before = before.get("confidence") if before else None
        error_before = before.get("error") if before else None
        doubt_before = before.get("doubt") if before else None
        rq_before = before.get("reasoning_quality") if before else None

        stage = "retrieved"
        # PRIMARY-ONLY CREDITING: the ask-level produced outcome (the reasoning
        # strategy that actually built the answer) is a property of the concept
        # the strategy reasoned ABOUT — the primary matched concept. A
        # non-primary matched node (e.g. a predicate/object value such as
        # "basato su Linux" pulled in as a deduction premise) is a plain
        # retrieval observation and must NOT be credited with the produced
        # strategy. Without this guard the produced strategy is applied to every
        # matched node (attribution waterfall) and leaks into the 'general'
        # aggregate, where a single real deduction can cross the reorder gate
        # under contexts that never actually reasoned about them.
        is_primary = primary_label is not None and label == primary_label
        if is_primary:
            if (
                knowledge_status in ("known", "confirmed", "knowledge", "partial", "sufficient", "validated", "hypothesis")
                and confidence > 0.4
            ):
                stage = "activated"
            if path_text and label.lower() in path_text:
                stage = "used_in_reasoning"
            if (
                knowledge_status
                in (
                    "known",
                    "confirmed",
                    "knowledge",
                    "domain_knowledge",
                    "knowledge_composition",
                    "validated",
                    "hypothesis",
                )
                and not fallback
            ):
                stage = "used_in_response"
        if stage in ("activated", "used_in_reasoning", "used_in_response"):
            engaged = True

        store.record_usage(
            concept_label=label,
            concept_id=concept_id,
            source_id=source_id,
            query=q,
            query_id=query_id,
            reason="answer",
            retrieval_score=retrieval_score,
            stage=stage,
            confidence_before=confidence_before,
            confidence_after=confidence_after,
            error_before=error_before,
            error_after=error,
            doubt_before=doubt_before,
            doubt_after=doubt,
            reasoning_quality_before=rq_before,
            reasoning_quality_after=consistency,
              context={
                  "knowledge_status": knowledge_status,
                  "reasoning_path": reasoning_path[:6],
                  "attributed_strategy": attributed_strategy,
                  "confidence_breakdown": router_result.get("confidence_breakdown"),
                  "entities": list(router_result.get("entities") or [])[:6],
              },
        )

    if engaged and resolved:
        # after-outcome recorded under the CANONICAL label so the next reuse
        # of the same concept finds it as its before-baseline.
        store.record_outcome(
            canonical_by_lower.get(resolved[0].lower(), resolved[0]),
            error=error,
            doubt=doubt,
            confidence=confidence,
            reasoning_quality=consistency,
            knowledge_available=True,
            query=q,
            query_id=query_id,
        )


def _maybe_question_driven_reprocess(q: str, confidence: float, knowledge_status: str) -> Optional[dict]:
    """Question-driven reprocessing (spec: question → knowledge gap → source revisit).

    When the router produced a weak answer (low confidence or knowledge gap),
    scan the Source Continuum for sources whose units may answer the question,
    mark them REPROCESS_REQUIRED and run a bounded reprocessing pass over the
    highest-EIG segments. Never raises; no-op when the continuum is not wired
    or the answer is already confident.
    """
    try:
        if confidence is None or float(confidence) >= 0.45:
            return None
        if knowledge_status not in ("unknown", "knowledge_gap", "insufficient"):
            return None
        sc = getattr(_sm, "source_continuum", None)
        if sc is None:
            return None
        sources = sc.list_sources()
        if not sources:
            return None
        topics = [t.strip() for t in re.split(r"[\s\?,\.;:!]+", q) if len(t.strip()) >= 4][:6]
        if not topics:
            topics = [q.strip()[:60]]
        plan = sc.evaluate_triggers(
            demand_topics=topics,
            demand=float(np.clip(1.0 - float(confidence), 0.3, 1.0)),
            budget_units=4,
        )
        executed = []
        for target in plan.get("plan", [])[:2]:
            out = sc.reprocess(
                target["source_id"],
                unit_index=target.get("unit_index"),
                max_units=2,
                reason="question_driven",
                trigger="demand",
            )
            executed.append(
                {
                    "source_id": target["source_id"],
                    "segment_id": target.get("segment_id"),
                    "eig": round(float(target.get("eig", 0.0)), 4),
                    "reprocessed": out.get("units_processed", 0),
                    "validated": out.get("validated", 0),
                    "knowledge_delta": out.get("knowledge_delta", 0),
                }
            )
        if executed:
            try:
                _sm.persist()
            except Exception:
                log.debug("question-driven reprocess: persist skipped", exc_info=True)
        return {"topics": topics, "triggers_fired": len(plan.get("plan", [])), "executed": executed}
    except Exception:
        log.debug("question-driven reprocess failed: %s", exc_info=True)
        return None


def _handle_source_command(q: str) -> Optional[dict]:
    """Handle the /sources and /reprocess slash commands (spec §23).

    Everything is read/executed on the real Source Continuum — no fake data.
    """
    q = (q or "").strip()
    sc = getattr(_sm, "source_continuum", None)
    if sc is None:
        return None
    lower = q.lower()
    if lower.startswith("/reprocess"):
        tokens = q.split()
        if len(tokens) < 2:
            return _build_source_command_result(
                "Uso: /reprocess <source_id> [seg_N]\nEsempio: /reprocess src_abc seg_3",
                0.5,
                0.5,
                "source_evolution.reprocess",
            )
        source_id = tokens[1][:200]
        rec = sc.get_source(source_id)
        if rec is None:
            return _build_source_command_result(
                "Fonte non trovata: %s. Usa /sources per elencare le fonti." % source_id,
                0.2,
                0.8,
                "source_evolution.reprocess",
            )
        unit_index = None
        if len(tokens) >= 3:
            m = re.fullmatch(r"seg_(\d{1,5})", tokens[2])
            if m is None:
                return _build_source_command_result(
                    "Segmento non valido: %s. Uso: /reprocess <source_id> seg_N (N tra 0 e %d)."
                    % (tokens[2][:64], max(0, len(rec.units) - 1)),
                    0.3,
                    0.7,
                    "source_evolution.reprocess",
                )
            unit_index = int(m.group(1))
            if unit_index >= len(rec.units):
                return _build_source_command_result(
                    "Segmento %d fuori range per %s (0..%d)."
                    % (unit_index, source_id, max(0, len(rec.units) - 1)),
                    0.3,
                    0.7,
                    "source_evolution.reprocess",
                )
        out = sc.reprocess(source_id, unit_index=unit_index, reason="manual_command", trigger="manual")
        _sm.persist()
        lines = [
            "Riprocessamento di %s (%s):" % (source_id, rec.origin),
            " - esito: %s" % out.get("reason", "ok"),
            " - segmenti: %s" % out.get("result", {}).get("units_processed", 0),
            " - knowledge delta: %s" % out.get("result", {}).get("knowledge_delta", 0),
            " - lifecycle: %s" % out.get("lifecycle", rec.lifecycle),
        ]
        return _build_source_command_result("\n".join(lines), 0.9, 0.1, "source_evolution.reprocess")
    if lower.startswith("/sources"):
        report = sc.coverage_report()
        m = sc.metrics()
        sources = sc.list_sources()
        if not sources:
            return _build_source_command_result(
                "Nessuna fonte acquisita. Registra una fonte con l'endpoint source-continuum/register.",
                0.7,
                0.3,
                "source_evolution.sources",
            )
        lines = [
            "STATE DELLE FONTI (%d fonti, %d segmenti totali):" % (m["sources_count"], report.total_segments),
            " - copertura media: %.0f%% | knowledge coverage: %.0f%%"
            % (report.coverage_ratio * 100, report.knowledge_coverage * 100),
            " - knowledge yield: %.0f /100 | recovery rate: %.0f%%"
            % (report.knowledge_yield, report.recovery_rate * 100),
            " - backlog non elaborato: %d | reprocessing: %.0f%%"
            % (report.unprocessed_backlog, report.reprocessing_rate * 100),
        ]
        for s in sources[:10]:
            lines.append(
                "  • %s [%s] %d/%d segmenti — %s"
                % (s["source_id"], s["origin"], s["processed_units"], s["total_units"], s["lifecycle"])
            )
        return _build_source_command_result("\n".join(lines), 0.9, 0.1, "source_evolution.sources")
    return None


def _is_binary(content: str) -> bool:
    return bool(content and sum(1 for c in content if ord(c) > 127 or c == "\x00") > len(content) * 0.3)


class ConversationTurn(BaseModel):
    role: str
    content: str = Field(..., max_length=8192)


class AskRequest(BaseModel):
    question: str = Field(..., max_length=8192)
    neural_lm: bool = True
    conversation_context: Optional[List[ConversationTurn]] = None


class EvidenceItemOut(BaseModel):
    source_type: str
    content: str
    confidence: float
    reason: str
    source_name: str


class StructuredAnswerOut(BaseModel):
    answer: str
    evidence: List[EvidenceItemOut]
    confidence_score: float
    doubt_reasons: List[str]
    # Same reasons as ``doubt_reasons``, each with a machine-usable ``kind``
    # (``core.synthesis_orchestrator.DOUBT_REASON_KINDS``). Additive: existing
    # consumers keep reading the string list unchanged.
    doubt_reasons_detailed: List[Dict[str, str]] = []
    knowledge_gaps: List[str]
    processing_path: str


class EvaluatorOut(BaseModel):
    confidence: float
    doubt: float
    consistency: float
    verdict: str
    confidence_label: str
    doubt_explanation: str
    improvement_suggestion: str


class ConceptRefOut(BaseModel):
    name: str
    source: str = "query"


class InfoRefOut(BaseModel):
    fact: str
    source: str
    confidence: float


class CognitiveLinkOut(BaseModel):
    concept_a: str
    relation: str
    concept_b: str
    source: str
    confidence: float


class SourceRefOut(BaseModel):
    name: str
    source_type: str
    confidence: float
    excerpt: str


class ValidationReportOut(BaseModel):
    valid: bool
    checks: Dict[str, bool] = {}
    failure_reasons: List[str] = []


class CognitiveCompositionOut(BaseModel):
    response_type: str
    summary: str
    concepts_used: List[ConceptRefOut] = []
    known_information: List[InfoRefOut] = []
    cognitive_links: List[CognitiveLinkOut] = []
    reasoning_explanation: List[str] = []
    confidence_explanation: str = ""
    limitations: List[str] = []
    sources: List[SourceRefOut] = []
    related_questions: List[str] = []
    validation: ValidationReportOut
    raw_answer: str = ""


class AutonomyOut(BaseModel):
    phase: str
    autonomy_level: float
    maturity: float
    reliability: float
    allowed_modules: List[str]


class ProgressionOut(BaseModel):
    knowledge_growth: float
    problem_solving: float
    adaptation_rate: float
    efficiency: float
    strategy_creation: float
    identity_development: float = 0.0
    creativity: float = 0.0
    composite: float


class AskResponse(BaseModel):
    answer: str
    question: str = ""
    confidence: float
    doubt: float
    learning_event: bool
    verdict: str
    neural_lm: bool = True
    num_neurons_activated: int = 0
    timestamp: float = 0.0
    structured_answer: Optional[StructuredAnswerOut] = None
    evaluator_output: Optional[EvaluatorOut] = None
    autonomy: Optional[AutonomyOut] = None
    progression: Optional[ProgressionOut] = None
    exploration_level: float = 0.0
    question_type: str = "knowledge"
    reasoning_conclusion: Optional[str] = None
    simulation_outcome: Optional[str] = None
    curiosity_questions: List[str] = []
    language_analysis: Optional[Dict] = None
    cre_response_id: str = ""
    intent: str = "GENERAL"
    complexity: float = 0.0
    knowledge_status: str = "unknown"
    # Machine-usable abstention taxonomy (see StructuredAnswerOut): the same
    # reasons as ``structured_answer.doubt_reasons`` with a ``kind``.
    doubt_reasons_detailed: List[Dict[str, str]] = []
    entities: List[str] = []
    related_concepts: List[str] = []
    resolved_concepts: List[str] = []
    unresolved_terms: List[str] = []
    registered_knowledge_gaps: Optional[List[str]] = None
    cognitive_reasoning: Optional[Dict[str, Any]] = None
    reasoning_status: str = "NOT_REQUIRED"
    response_mode: str = ""
    response_mode_explanation: str = ""
    self_model_confidence: float = 0.0
    knowledge_confidence: float = 0.0
    external_sources: int = 0
    reasoning_required: bool = False
    self_reflection: Optional[Dict[str, Any]] = None
    consensus: Optional[Dict[str, Any]] = None
    fused_knowledge: Optional[Dict[str, Any]] = None
    explanation: Optional[Dict[str, Any]] = None
    confidence_breakdown: Optional[Dict[str, Any]] = None
    cognitive_synthesis: Optional[Dict[str, Any]] = None
    transparency: Optional[Dict[str, Any]] = None
    composition: Optional[CognitiveCompositionOut] = None
    domain_knowledge: Optional[Dict[str, Any]] = None
    knowledge_artifact: Optional[Dict[str, Any]] = None
    domain_validation: Optional[Dict[str, Any]] = None
    domain_evolution: Optional[Dict[str, Any]] = None
    knowledge_level: str = ""
    query_router: Optional[Dict[str, Any]] = None
    provenance: Optional[Dict[str, Any]] = None
    cache_hit: bool = False
    cache_created_at: Optional[float] = None
    argumentation: Optional[Dict[str, Any]] = None
    argumentation_validation: Optional[Dict[str, Any]] = None
    # R12 — Answer Intelligence Engine (deterministico, zero-LLM). Popolato
    # SOLO se AEON_ANSWER_INTELLIGENCE=1: blocco di osservabilita, non
    # sostituisce il percorso certificato (backward-compatible, default None).
    answer_intelligence: Optional[Dict[str, Any]] = None
    # Per-richiesta: quali operazioni sono state eseguite davvero, quante sono
    # state riusate dalla cache di richiesta, quanto è durato ognuna e quali
    # componenti sono fallite. Solo contatori, nessun contenuto utente.
    # Additivo e opzionale: i consumatori esistenti non cambiano.
    request_metrics: Optional[Dict[str, Any]] = None
    # Degrado esplicito: quali fasi probatorie non hanno dato il loro output e
    # il tetto di confidenza che ne deriva (1.0 = nessun degrado).
    degraded: bool = False
    degraded_phases: Optional[List[str]] = None
    degradation_cap: Optional[float] = None
    degradation_reason: Optional[str] = None


# Serialized ask execution would make every /ask wait behind the slowest
# concurrent ask (the only inference path). 2 workers give meaningful
# throughput headroom while keeping engine-state contention low (the runtime
# tick already mutates the engine concurrently with asks).
_ask_executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)


def _store_web_knowledge(content: str, embedding: np.ndarray, confidence: float, source: str):
    if _is_binary(content):
        return
    from core.web_ingestion import store_web_knowledge

    store_web_knowledge(content, embedding, confidence, source)


def _reasoning_conclusion_text(reasoning_output: Any) -> str:
    if reasoning_output is None:
        return ""
    conclusion = getattr(reasoning_output, "conclusion", None)
    if isinstance(conclusion, str) and len(conclusion.strip()) > 10:
        return conclusion.strip()
    if isinstance(reasoning_output, str) and len(reasoning_output.strip()) > 10:
        return reasoning_output.strip()
    return ""


def _publish_request_metrics(result: dict) -> dict:
    """Attach this request's counters to whatever path produced the answer.

    Every return path reports, including the cheap ones (cache hit, slash
    command, computation): a request that did nothing must say "nothing",
    not stay silent.
    """
    ctx = current_request_context()
    if ctx is None:
        return result
    result["request_metrics"] = ctx.metrics()
    if isinstance(result.get("pipeline_trace"), dict):
        result["pipeline_trace"] = dict(result["pipeline_trace"])
        result["pipeline_trace"]["request_metrics"] = result["request_metrics"]
    return result


def bg_persist():
    _sm.persist()


def _note_optional_failure(component: str, exc: BaseException,
                           *, phase: str = "composizione",
                           degraded: bool = False) -> None:
    """Report an enrichment that failed without costing the user the answer.

    These steps decorate the response (curiosity gaps, observatory metrics,
    language analysis). The answer does not depend on them, so the claim is
    not reduced — but the failure is no longer invisible: it lands in the
    request ledger with its component name and exception type.
    """
    ctx = current_request_context()
    if ctx is not None:
        ctx.record_degradation(
            phase=phase,
            component=component,
            exception_type=type(exc).__name__,
            failure_policy="warn_only" if not degraded else "fail_open_advisory",
            fallback_used=True,
            recovered=True,
            degraded=degraded,
        )
    log.debug("optional step failed: %s", component, exc_info=exc)


@router.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest, background_tasks: BackgroundTasks):
    q = request.question
    ctx_raw = request.conversation_context
    use_neural_lm = request.neural_lm
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(_ask_executor, _ask_sync, q, ctx_raw, use_neural_lm)

    background_tasks.add_task(bg_persist)
    struct = result["structured"]
    evaluator_output = result["evaluator"]
    autonomy_out = result["autonomy"]
    prog = result["progression"]
    return AskResponse(
        answer=result["answer"],
        question=q,
        confidence=round(float(result["confidence"]), 4),
        doubt=round(float(result["doubt"]), 4),
        learning_event=bool(result["learning_event"]),
        verdict=result["verdict"],
        neural_lm=use_neural_lm,
        num_neurons_activated=result["num_activated"],
        structured_answer=StructuredAnswerOut(
            answer=struct.answer,
            evidence=[
                EvidenceItemOut(
                    source_type=e.source_type,
                    content=e.content,
                    confidence=round(float(e.confidence), 3),
                    reason=e.reason,
                    source_name=e.source_name,
                )
                for e in struct.evidence
            ],
            confidence_score=round(float(struct.confidence_score), 4),
            doubt_reasons=struct.doubt_reasons,
            doubt_reasons_detailed=list(
                getattr(struct, "doubt_reasons_detailed", []) or []
            ),
            knowledge_gaps=struct.knowledge_gaps,
            processing_path=struct.processing_path,
        ),
        evaluator_output=EvaluatorOut(
            confidence=round(float(evaluator_output.confidence), 4),
            doubt=round(float(evaluator_output.doubt), 4),
            consistency=round(float(evaluator_output.consistency), 4),
            verdict=evaluator_output.verdict,
            confidence_label=evaluator_output.confidence_label,
            doubt_explanation=evaluator_output.doubt_explanation,
            improvement_suggestion=evaluator_output.improvement_suggestion,
        ),
        autonomy=AutonomyOut(
            phase=autonomy_out.phase.value,
            autonomy_level=round(float(autonomy_out.autonomy_level), 4),
            maturity=round(float(autonomy_out.maturity), 4),
            reliability=round(float(autonomy_out.reliability), 4),
            allowed_modules=autonomy_out.allowed_modules,
        ),
        progression=ProgressionOut(
            knowledge_growth=round(float(prog.knowledge_growth), 4),
            problem_solving=round(float(prog.problem_solving), 4),
            adaptation_rate=round(float(prog.adaptation_rate), 4),
            efficiency=round(float(prog.efficiency), 4),
            strategy_creation=round(float(prog.strategy_creation), 4),
            identity_development=round(float(prog.identity_development), 4),
            creativity=round(float(prog.creativity), 4),
            composite=round(float(prog.composite()), 4),
        ),
        exploration_level=round(float(result["exploration_level"]), 4),
        question_type=result["question_type"],
        reasoning_conclusion=result.get("reasoning_conclusion"),
        simulation_outcome=result.get("simulation_outcome"),
        curiosity_questions=result.get("curiosity_questions", []),
        language_analysis=result.get("language_analysis"),
        cre_response_id=result.get("cre_response_id", ""),
        intent=result.get("intent", "GENERAL"),
        complexity=result.get("complexity", 0.0),
        knowledge_status=result.get("knowledge_status", "unknown"),
        doubt_reasons_detailed=result.get("doubt_reasons_detailed", []),
        entities=result.get("entities", []),
        related_concepts=result.get("related_concepts", []),
        resolved_concepts=result.get("resolved_concepts", []),
        unresolved_terms=result.get("unresolved_terms", []),
        registered_knowledge_gaps=result.get("registered_knowledge_gaps"),
        cognitive_reasoning=result.get("cognitive_reasoning"),
        reasoning_status=result.get("reasoning_status", "NOT_REQUIRED"),
        response_mode=result.get("response_mode", ""),
        response_mode_explanation=result.get("response_mode_explanation", ""),
        self_model_confidence=round(float(result.get("self_model_confidence", 0.0) or 0.0), 4),
        knowledge_confidence=round(float(result.get("knowledge_confidence", 0.0) or 0.0), 4),
        external_sources=int(result.get("external_sources", 0) or 0),
        reasoning_required=bool(result.get("reasoning_required", False)),
        self_reflection=result.get("self_reflection"),
        consensus=result.get("consensus"),
        fused_knowledge=result.get("fused_knowledge"),
        explanation=result.get("explanation"),
        confidence_breakdown=result.get("confidence_breakdown"),
        cognitive_synthesis=result.get("cognitive_synthesis"),
        transparency=result.get("transparency"),
        domain_knowledge=result.get("domain_knowledge"),
        knowledge_artifact=result.get("knowledge_artifact"),
        domain_validation=result.get("domain_validation"),
        domain_evolution=result.get("domain_evolution"),
        knowledge_level=result.get("knowledge_level", ""),
        composition=result.get("composition"),
        query_router=result.get("query_router"),
        provenance=result.get("provenance"),
        cache_hit=bool(result.get("cache_hit", False)),
        cache_created_at=result.get("cache_created_at"),
        argumentation=result.get("argumentation"),
        argumentation_validation=result.get("argumentation_validation"),
        answer_intelligence=result.get("answer_intelligence"),
        request_metrics=result.get("request_metrics"),
        degraded=bool(result.get("degraded", False)),
        degraded_phases=result.get("degraded_phases"),
        degradation_cap=result.get("degradation_cap"),
        degradation_reason=result.get("degradation_reason"),
        timestamp=time.time(),
    )


def _knowledge_fingerprint() -> str:
    """Live snapshot of the knowledge state a response is computed against.

    The response cache must never replay an answer computed on an OLDER
    knowledge state (e.g. a pre-acquisition "Segnale semantico" diagnostic
    served again after the KG gained the domain). KG nodes/edges + real
    candidates + knowledge gaps evolution invalidate the entry.
    """
    try:
        kg = _sm.knowledge_graph
        candidates = _sm.candidate_store
        n_candidates = 0
        if candidates is not None:
            n_candidates = len(getattr(candidates, "_candidates", {}) or {})
        n_gaps = 0
        gaps = _sm.gap_store
        if gaps is not None:
            n_gaps = len(getattr(gaps, "_gaps", {}) or {})
        return f"{len(kg.nodes)}:{len(kg.edges)}:{n_candidates}:{n_gaps}"
    except Exception:
        return "?"


_ask_service = AskApplicationService()


def _ask_deps() -> Dict[str, Any]:
    """Explicit dependency injection for the pipeline service.

    The service never imports the API layer: the adapter hands over the shared
    singletons and the handlers' helper callables by name.
    """
    return {
        "autonomy": autonomy,
        "budget": budget,
        "cognitive_cycle": cognitive_cycle,
        "cognitive_router": cognitive_router,
        "cre": cre,
        "curiosity_engine": curiosity_engine,
        "engine": engine,
        "evaluator": evaluator,
        "exploration": exploration,
        "goal_manager": goal_manager,
        "identity": identity,
        "identity_evolution": identity_evolution,
        "interaction_controller": interaction_controller,
        "interaction_orchestrator": interaction_orchestrator,
        "knowledge_graph": knowledge_graph,
        "language_cognition": language_cognition,
        "learning": learning,
        "memory": memory,
        "meta": meta,
        "meta_cognition": meta_cognition,
        "motivation": motivation,
        "observatory": observatory,
        "ontology": ontology,
        "orchestrator": orchestrator,
        "progression": progression,
        "reasoning": reasoning,
        "self_model": self_model,
        "simulation": simulation,
        "state": state,
        "value_system": value_system,
        "world_model": world_model,
        # Helper callables owned by this module.
        "emit_knowledge_reuse": _emit_knowledge_reuse,
        "maybe_reprocess": _maybe_question_driven_reprocess,
        "note_failure": _note_optional_failure,
        "publish_event": _publish_event,
        "publish_request_metrics": _publish_request_metrics,
        "value_evaluation_enabled": _value_evaluation_enabled,
        "argumentation_planner": _argumentation_planner,
        "argumentation_validator": _argumentation_validator,
        "compose": compose_response,
        "detect_question_type": _detect_question_type,
        "lossless_blob": _lossless_output_blob,
        "query_router": _query_router,
        "reasoning_conclusion_text": _reasoning_conclusion_text,
        "response_cache": _response_cache,
        "sm": _sm,
    }


@with_request_scope
def _ask_sync(q: str, ctx_raw, use_neural_lm: bool) -> dict:
    start_time = time.time()
    state.total_questions += 1
    if hasattr(state, "last_user_input"):
        state.last_user_input = q

    embedding = engine.embed_text(q)

    fp = _knowledge_fingerprint()
    cached = _response_cache.get(embedding, fp)
    if cached is not None:
        # This request performs no cognitive work: it serves a stored answer.
        # The payload must say so with *this* request's identity, not the
        # identity of the request that paid for the computation (which used to
        # be copied verbatim, request_id included).
        result = dict(cached)
        result["cache_hit"] = True
        result["cache_created_at"] = result.get("_cache_created_at")
        _hit_ctx = current_request_context()
        if _hit_ctx is not None:
            _hit_ctx.count("response_cache_hit")
            result["cached_request_metrics"] = result.get("request_metrics")
        return _publish_request_metrics(result)

    # ── Source evolution slash commands (/sources, /reprocess) ──
    # Deterministic, reads/executes on the real Source Continuum. Runs
    # before the query router so the full cognitive pipeline is untouched.
    source_cmd = _handle_source_command(q)
    if source_cmd is not None:
        state.total_answers += 1
        _response_cache.put(embedding, source_cmd, fp)
        return _publish_request_metrics(source_cmd)

    # ── Cognitive Query Router: classificazione preliminare ──
    # Le Computational Query (calcoli, conversioni) vengono eseguite
    # direttamente dal Calculator: non passano da Knowledge Graph, Knowledge
    # Explanation Layer, confidence epistemica o MCRL.
    route = _query_router.route(q)
    if route.category == QueryCategory.COMPUTATIONAL:
        result = _build_computational_result(route)
        _response_cache.put(embedding, result, fp)
        return _publish_request_metrics(result)
    log.info(
        "Cognitive Query Router: %s (%s)",
        route.category.value,
        route.matched_pattern,
    )

    # ── Pipeline: single owner is core.application.AskApplicationService ──
    # Everything below the entry checks — interaction, retrieval, cognitive
    # router, observability, support modules, response assembly, finalization —
    # is sequenced by the service. This handler stays an adapter: cache,
    # slash commands, computational short-circuit, HTTP mapping.
    return _ask_service.run(
        q=q,
        ctx_raw=ctx_raw,
        embedding=embedding,
        route=route,
        fingerprint=fp,
        start_time=start_time,
        deps=_ask_deps(),
    )
