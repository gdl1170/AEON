"""Validation Pipeline (Architecture: separation of learning and response).

A dedicated, composable validation layer for knowledge candidates, placed
between the CandidateKnowledgeStore and the Knowledge Acquisition Engine
(KAE). The KAE remains the ONLY module authorized to write to the Knowledge
Graph and to the knowledge memories: this pipeline never mutates the
candidate nor any memory — it only produces a ``ValidationResult``.

Design:

    Concept Extraction → CandidateKnowledgeStore → Validation Pipeline → KAE

Each validator is an independent, enable/disable-able unit with a single
responsibility. Validators are *thin wrappers* over the existing quality
components (RelationValidator, QCL, noise functions, consistency and quality
scorers, ConfidenceModel) so no validation logic is duplicated.

Rules:

  * no validator modifies the candidate content;
  * every mandatory check must pass for the candidate to be ``validated``;
  * the final state is one of: validated | pending | rejected | conflicting
    (the same vocabulary used by ``CandidateKnowledge``).

The pipeline logs one line per candidate with timestamp, validators run,
validators failed, initial confidence, final confidence and rejection reason.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
)
from core.quality_contract import _is_html_fragment, _is_nav_separator

log = logging.getLogger("aeon")

STATUS_VALIDATED = STATE_VALIDATED
STATUS_PENDING = STATE_PENDING
STATUS_REJECTED = STATE_REJECTED
STATUS_CONFLICTING = STATE_CONFLICTING


@dataclass
class ValidatorResult:
    """Outcome of a single validator. Never mutates the candidate."""

    validator: str
    status: str  # "pass" | "fail" | "warn" | "pending"
    reason: str = ""
    confidence_delta: float = 0.0
    data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationContext:
    """Read-only dependencies injected by the caller (typically the KAE).

    Everything is optional so the pipeline stays fail-open and independently
    testable with mocks.
    """

    kg: Any = None
    store: Any = None
    confidence_model: Any = None
    noise_fn: Any = None
    quality_fn: Any = None
    consistency_fn: Any = None
    validation_threshold: float = 0.55
    max_conflicts: int = 1
    quality_gate_threshold: float = 0.35
    ontology: Any = None


@dataclass
class ValidationResult:
    """Unified result of the whole pipeline for one candidate."""

    status: str
    final_confidence: float
    initial_confidence: float = 0.0
    motivations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    validators_run: List[str] = field(default_factory=list)
    validators_failed: List[str] = field(default_factory=list)
    rejection_reason: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "final_confidence": round(self.final_confidence, 3),
            "initial_confidence": round(self.initial_confidence, 3),
            "motivations": self.motivations,
            "warnings": self.warnings,
            "validators_run": self.validators_run,
            "validators_failed": self.validators_failed,
            "rejection_reason": self.rejection_reason,
            "timestamp": self.timestamp,
        }


class Validator:
    """Base class for pipeline validators."""

    name: str = "validator"
    mandatory: bool = False

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        raise NotImplementedError


# ── Validators ───────────────────────────────────────────────────────────────

class SchemaValidator(Validator):
    """Structural integrity of the SPO triple (mandatory)."""

    name = "SchemaValidator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        subj = (candidate.subject or "").strip()
        pred = (candidate.predicate or "").strip()
        obj = (candidate.object or "").strip()
        if not subj or not pred or not obj:
            return ValidatorResult(self.name, "fail", "tripla incompleta (SPO)")
        for label, what in ((subj, "soggetto"), (pred, "predicato"), (obj, "oggetto")):
            if _is_html_fragment(label):
                return ValidatorResult(
                    self.name, "fail", f"{what}: frammento HTML/URL")
            if _is_nav_separator(label):
                return ValidatorResult(
                    self.name, "fail", f"{what}: frammento breadcrumb/navigazione")
            if len(label) < 2:
                return ValidatorResult(
                    self.name, "fail", f"{what}: etichetta troppo corta")
        return ValidatorResult(self.name, "pass", "schema SPO valido")


class SemanticValidator(Validator):
    """Noise / boilerplate screening plus the semantic quality floor (mandatory)."""

    name = "SemanticValidator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        noise = ctx.noise_fn
        for label, what in ((candidate.subject, "soggetto"),
                            (candidate.object, "oggetto")):
            if noise is not None and noise(label or ""):
                return ValidatorResult(
                    self.name, "fail", f"{what}: token UI/menu/boilerplate")
        if ctx.quality_fn is not None:
            try:
                q = float(ctx.quality_fn(candidate))
            except Exception:
                q = 1.0
            if q < ctx.quality_gate_threshold:
                return ValidatorResult(
                    self.name, "fail",
                    f"quality score {q:.2f} below gate {ctx.quality_gate_threshold}")
        return ValidatorResult(self.name, "pass", "semantica accettabile")


class RelationValidator(Validator):
    """Canonical predicate and valid RDF triple (mandatory). Reuses the
    existing ``core.relation_validator.RelationValidator``."""

    name = "RelationValidator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        try:
            from core.relation_validator import RelationValidator as _RelationValidator
            rv = _RelationValidator()
            ok, reason, _canonical = rv.validate_triple(
                candidate.subject, candidate.predicate,
                candidate.object, candidate.context)
        except Exception:
            ok, reason = False, "errore validazione relazioni"
        if not ok:
            return ValidatorResult(self.name, "fail", f"tripla non valida: {reason}")
        return ValidatorResult(self.name, "pass", "relazione valida")


class SourceValidator(Validator):
    """Source type must be recognized and carry a positive reliability (mandatory)."""

    name = "SourceValidator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        src = (candidate.source or "").strip()
        rel = float(getattr(candidate, "source_reliability", 0.0) or 0.0)
        if not src:
            return ValidatorResult(self.name, "fail", "fonte mancante")
        if rel <= 0.0:
            return ValidatorResult(self.name, "fail",
                                   f"fonte non riconosciuta ('{src}')")
        return ValidatorResult(
            self.name, "pass", f"fonte '{src}' affidabile ({rel:.2f})")


class DuplicateValidator(Validator):
    """Flags an already-active equivalent candidate (warning, not blocking:
    duplicates are merged at submission time by the KAE)."""

    name = "DuplicateValidator"
    mandatory = False

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        store = ctx.store
        if store is None or not hasattr(store, "find_equivalent"):
            return ValidatorResult(self.name, "pass", "store non disponibile (skip)")
        try:
            dup = store.find_equivalent(
                candidate.subject, candidate.predicate, candidate.object)
        except Exception:
            dup = None
        if dup is not None and dup.id != candidate.id:
            return ValidatorResult(
                self.name, "warn",
                f"esiste un candidato equivalente ({dup.id[:8]})")
        return ValidatorResult(self.name, "pass", "nessun duplicato attivo")


class ConsistencyValidator(Validator):
    """Compares the candidate against consolidated knowledge (mandatory).
    Reuses the KAE consistency scorer (injected as ``ctx.consistency_fn``)."""

    name = "ConsistencyValidator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        if ctx.consistency_fn is None:
            return ValidatorResult(
                self.name, "pass", "check non disponibile (fail-open)",
                data={"consistency": 1.0, "conflicts": []})
        try:
            consistency, conflicts = ctx.consistency_fn(candidate)
        except Exception:
            consistency, conflicts = 1.0, []
        if len(conflicts) > ctx.max_conflicts:
            return ValidatorResult(
                self.name, "fail",
                f"conflicts with consolidated knowledge: {conflicts[:3]}",
                data={"consistency": consistency, "conflicts": conflicts})
        if consistency < 0.2:
            if conflicts:
                return ValidatorResult(
                    self.name, "fail",
                    f"contradicts consolidated knowledge: {conflicts[:3]}",
                    data={"consistency": consistency, "conflicts": conflicts})
            return ValidatorResult(
                self.name, "fail", "contradicts verified knowledge",
                data={"consistency": consistency, "conflicts": conflicts})
        return ValidatorResult(
            self.name, "pass", "consistente con la conoscenza consolidata",
            data={"consistency": consistency, "conflicts": conflicts})


class CategoryValidator(Validator):
    """Category/entity acceptability via the ConceptValidationLayer
    (warning-level: CandidateKnowledge has no explicit category field)."""

    name = "CategoryValidator"
    mandatory = False

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        try:
            from core.concept_validation_layer import ConceptValidationLayer
            cv = ConceptValidationLayer()
            bad = [label for label in (candidate.subject, candidate.object)
                   if label and not cv.is_valid(label, candidate.context)]
        except Exception:
            bad = []
        if bad:
            return ValidatorResult(
                self.name, "warn", f"etichette non classificabili: {bad[:3]}")
        return ValidatorResult(self.name, "pass", "categorie/entità accettabili")


class ProcedureValidator(Validator):
    """Procedural candidates must carry evidence/context (warning-level)."""

    name = "ProcedureValidator"
    mandatory = False

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext) -> ValidatorResult:
        pred = (candidate.predicate or "").lower()
        is_proc = ("procedur" in pred or "process" in pred
                   or pred in ("has_procedure", "executes"))
        if not is_proc:
            return ValidatorResult(self.name, "pass", "non è una procedura (skip)")
        if not candidate.evidence and not (candidate.context or "").strip():
            return ValidatorResult(
                self.name, "warn", "procedura senza evidenze/contesto")
        return ValidatorResult(self.name, "pass", "procedura con evidenze")


class ConfidenceAggregator(Validator):
    """Computes the final confidence via the injected ConfidenceModel, using
    the consistency/conflict data produced by the ConsistencyValidator."""

    name = "ConfidenceAggregator"
    mandatory = True

    def validate(self, candidate: CandidateKnowledge,
                 ctx: ValidationContext,
                 consistency_result: Optional[ValidatorResult] = None) -> ValidatorResult:
        consistency = 1.0
        conflicts: List[str] = []
        if consistency_result is not None:
            consistency = consistency_result.data.get("consistency", 1.0)
            conflicts = consistency_result.data.get("conflicts", []) or []
        cm = ctx.confidence_model
        confidence = float(getattr(candidate, "confidence", 0.0) or 0.0)
        if cm is not None and hasattr(cm, "compute"):
            age = time.time() - float(getattr(candidate, "created_at", time.time()))
            try:
                confidence = cm.compute(
                    source=getattr(candidate, "source", "default"),
                    extraction_confidence=float(
                        getattr(candidate, "extraction_confidence", 0.5) or 0.5),
                    independent_sources=int(
                        getattr(candidate, "independent_sources", 1) or 1),
                    age_seconds=max(0.0, age),
                    consistency_score=consistency,
                    conflict_count=len(conflicts),
                    source_reliability_value=getattr(
                        candidate, "source_reliability", None),
                )
            except Exception:
                log.debug("ConfidenceAggregator: compute failed, keeping base",
                          exc_info=True)
        return ValidatorResult(
            self.name, "pass", f"confidenza finale {confidence:.3f}",
            data={"final_confidence": confidence})


DEFAULT_VALIDATORS: List[Validator] = [
    SchemaValidator(),
    SemanticValidator(),
    RelationValidator(),
    SourceValidator(),
    DuplicateValidator(),
    ConsistencyValidator(),
    CategoryValidator(),
    ProcedureValidator(),
    ConfidenceAggregator(),
]


class ValidationPipeline:
    """Runs the enabled validators in order and aggregates a ValidationResult."""

    def __init__(self, validators: Optional[List[Validator]] = None) -> None:
        self._validators: Dict[str, Validator] = {}
        for v in validators or list(DEFAULT_VALIDATORS):
            self.register(v)

    # ── Registry ──

    def register(self, validator: Validator) -> "ValidationPipeline":
        self._validators[validator.name] = validator
        return self

    def enable(self, name: str) -> "ValidationPipeline":
        if name in self._validators:
            self._validators[name].enabled = True
        return self

    def disable(self, name: str) -> "ValidationPipeline":
        if name in self._validators:
            self._validators[name].enabled = False
        return self

    def names(self) -> List[str]:
        return list(self._validators.keys())

    def enabled_names(self) -> List[str]:
        return [n for n, v in self._validators.items() if v.enabled]

    def _enabled(self) -> List[Validator]:
        return [v for v in self._validators.values() if v.enabled]

    # ── Execution ──

    def run(self, candidate: CandidateKnowledge,
            ctx: Optional[ValidationContext] = None) -> ValidationResult:
        ctx = ctx or ValidationContext()
        started = time.time()
        results: Dict[str, ValidatorResult] = {}
        failed: List[str] = []
        motivations: List[str] = []
        warnings: List[str] = []
        ran: List[str] = []

        initial_confidence = float(
            getattr(candidate, "confidence", 0.0) or 0.0) or float(
            getattr(candidate, "extraction_confidence", 0.0) or 0.0)

        for v in self._enabled():
            ran.append(v.name)
            try:
                if v.name == "ConfidenceAggregator":
                    res = v.validate(candidate, ctx,
                                     results.get("ConsistencyValidator"))
                else:
                    res = v.validate(candidate, ctx)
            except Exception:
                log.debug("ValidationPipeline: %s failed with exception",
                          v.name, exc_info=True)
                res = ValidatorResult(v.name, "warn", f"errore interno: {v.name}")
            results[v.name] = res
            if res.status == "fail":
                if v.mandatory:
                    failed.append(v.name)
            if res.status == "pass" and res.reason:
                motivations.append(res.reason)
            elif res.status == "warn":
                warnings.append(res.reason)

        # Final decision (mirrors the pre-existing KAE decision order).
        consistency_result = results.get("ConsistencyValidator")
        consistency = consistency_result.data.get("consistency", 1.0) \
            if consistency_result else 1.0
        conflicts = consistency_result.data.get("conflicts", []) \
            if consistency_result else []
        agg = results.get("ConfidenceAggregator")
        final_confidence = agg.data.get("final_confidence", initial_confidence) \
            if agg else initial_confidence

        status = STATUS_VALIDATED
        rejection = ""
        if len(conflicts) > ctx.max_conflicts:
            status = STATUS_CONFLICTING
            rejection = consistency_result.reason
        elif consistency < 0.2:
            status = STATUS_CONFLICTING if conflicts else STATUS_REJECTED
            rejection = consistency_result.reason
        elif final_confidence < ctx.validation_threshold:
            status = STATUS_REJECTED
            rejection = (f"confidence {final_confidence:.2f} below threshold "
                         f"{ctx.validation_threshold}")
        elif failed:
            status = STATUS_REJECTED
            rejection = results[failed[0]].reason
        else:
            for r in results.values():
                if r.status == "pending":
                    status = STATUS_PENDING
                    rejection = r.reason or "validazione incompleta"
                    break

        result = ValidationResult(
            status=status,
            final_confidence=max(0.0, min(1.0, final_confidence)),
            initial_confidence=initial_confidence,
            motivations=motivations,
            warnings=warnings,
            validators_run=ran,
            validators_failed=failed,
            rejection_reason=rejection,
            timestamp=started,
        )

        log.info(
            "ValidationPipeline[%s] status=%s conf=%.3f->%.3f "
            "validators=%d failed=%d reason=%s (%.1fms)",
            (candidate.id or "")[:8], status, initial_confidence,
            result.final_confidence, len(ran), len(failed),
            rejection or "-", (time.time() - started) * 1000.0,
        )
        return result
