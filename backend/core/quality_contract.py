"""Quality Contract Layer (QCL) — semantic validation at every knowledge entry point.

Every concept, relation, procedure and statement that wants to enter the
Knowledge Graph or the CandidateKnowledgeStore must first pass its quality
contract. A violation yields a REJECT (never written) or PENDING (the
contract cannot be evaluated because required context is missing) together
with a machine-readable ``ReasonCode``, so noisy concepts ("La", "Live",
"Programma", "Class", "app") and menu/breadcrumb/HTML fragments never
consolidate.

Design constraints honoured here:

  * No new cognitive layer or orchestrator: the QCL is a pure validation
    function applied *inside* the existing ingestion points.
  * Knowledge Graph and CandidateKnowledgeStore data formats are untouched:
    REJECT maps to the ``None``/``False`` semantics already used by the
    ingestion pipeline.
  * Reuses the existing gates (nothing duplicated): ``is_noise_label``
    (UI/menu noise), ``ConceptValidationLayer`` (semantic stability) and
    ``RelationValidator`` (canonical predicates) are injected by default.
  * Fails open: if the QCL (or one of its gates) cannot run, it logs and
    accepts, preserving the pre-existing behaviour of every pipeline.
"""
from __future__ import annotations

import enum
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

log = logging.getLogger("aeon.quality_contract")


class Outcome(str, enum.Enum):
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    PENDING = "PENDING"


class ReasonCode(str, enum.Enum):
    STOPWORD = "STOPWORD"
    SHORT_TOKEN = "SHORT_TOKEN"
    HTML_FRAGMENT = "HTML_FRAGMENT"
    MENU_TEXT = "MENU_TEXT"
    BREADCRUMB = "BREADCRUMB"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    INVALID_CATEGORY = "INVALID_CATEGORY"
    INVALID_DESCRIPTION = "INVALID_DESCRIPTION"
    CROSS_DOCUMENT = "CROSS_DOCUMENT"
    DUPLICATE = "DUPLICATE"
    INVALID_RELATION = "INVALID_RELATION"
    INVALID_PROCEDURE = "INVALID_PROCEDURE"
    EMBEDDING_INCOHERENT = "EMBEDDING_INCOHERENT"
    MAIN_BODY_MISSING = "MAIN_BODY_MISSING"
    TITLE_COPY = "TITLE_COPY"


@dataclass(frozen=True)
class QualityDecision:
    """Outcome of a quality-contract evaluation, recorded for telemetry."""

    outcome: Outcome
    code: Optional[ReasonCode] = None
    layer: str = "quality_contract"
    object_type: str = "concept"
    confidence: float = 0.0
    source_document: str = ""
    message: str = ""
    timestamp: float = field(default_factory=time.time)

    @property
    def accepted(self) -> bool:
        return self.outcome == Outcome.ACCEPT


@dataclass
class ConceptCandidate:
    label: str
    category: str = "concept"
    description: str = ""
    confidence: float = 0.5
    context: Optional[str] = None
    source: str = "derived"
    source_document: str = ""
    embedding: Optional[Any] = None


@dataclass
class RelationCandidate:
    subject: str
    predicate: str
    object: str
    confidence: float = 0.5
    context: Optional[str] = None
    source: str = "derived"
    source_document: str = ""
    evidence: Optional[List[str]] = None


@dataclass
class ProcedureCandidate:
    name: str
    steps: Optional[Sequence[str]] = None
    description: str = ""
    confidence: float = 0.5
    context: Optional[str] = None
    source: str = "derived"
    source_document: str = ""


@dataclass
class StatementCandidate:
    text: str
    confidence: float = 0.5
    context: Optional[str] = None
    source: str = "derived"
    source_document: str = ""


# BREADCRUMB / navigation separators that reveal menu, breadcrumb or SEO
# structure rather than prose (a real concept never contains them).
_NAV_SEPARATORS = ("|", "\u2022", "›", "»", " > ", " / ")


def _is_nav_separator(label: str) -> bool:
    return any(sep in label for sep in _NAV_SEPARATORS)


def _is_html_fragment(label: str) -> bool:
    low = label.lower()
    return "<" in label or ">" in label or low.startswith("http") \
        or "www." in low or "href=" in low


class QualityContractLayer:
    """Validates candidates against their quality contract.

    Gates are injected (or resolved lazily) so the QCL adds no duplicated
    validation logic:

      * ``noise_fn``            → ``is_noise_label`` (UI/menu/boilerplate)
      * ``concept_validator``   → ``ConceptValidationLayer`` (stability)
      * ``relation_validator``  → ``RelationValidator`` (canonical predicates)

    Decision semantics:

      * ACCEPT  → the caller proceeds with normal ingestion.
      * REJECT  → the caller must NOT write (maps to ``None`` upstream).
      * PENDING → the contract cannot be evaluated because required context
                  is missing (cross-document provenance, embedding
                  coherence, KG under construction). Callers record the
                  decision but may proceed: blocking on missing context
                  would reject previously-accepted knowledge.

    If a required gate cannot be loaded, the corresponding check is skipped
    (fail open) so this layer never changes pre-existing behaviour by itself.
    """

    def __init__(
        self,
        noise_fn: Optional[Callable[[str], bool]] = None,
        concept_validator: Optional[Any] = None,
        relation_validator: Optional[Any] = None,
        min_confidence: float = 0.0,
        decision_log_size: int = 256,
    ) -> None:
        self._noise_fn = noise_fn
        self._concept_validator = concept_validator
        self._relation_validator = relation_validator
        self.min_confidence = float(min_confidence)
        self._decisions: List[QualityDecision] = []
        self._lock = threading.Lock()
        self._log_size = max(1, int(decision_log_size))

    # ── Injected gates (lazy, fail-open) ────────────────────────────────────

    def noise_fn(self) -> Callable[[str], bool]:
        if self._noise_fn is None:
            try:
                from core.knowledge_extraction import is_noise_label
                self._noise_fn = is_noise_label
            except Exception:
                log.debug("QCL: is_noise_label unavailable, failing open", exc_info=True)
                self._noise_fn = lambda _: False
        return self._noise_fn

    def concept_validator(self) -> Optional[Any]:
        if self._concept_validator is None:
            try:
                from core.concept_validation_layer import ConceptValidationLayer
                self._concept_validator = ConceptValidationLayer()
            except Exception:
                log.debug("QCL: ConceptValidationLayer unavailable, failing open", exc_info=True)
                self._concept_validator = None
        return self._concept_validator

    def relation_validator(self) -> Optional[Any]:
        if self._relation_validator is None:
            try:
                from core.relation_validator import RelationValidator
                self._relation_validator = RelationValidator()
            except Exception:
                log.debug("QCL: RelationValidator unavailable, failing open", exc_info=True)
                self._relation_validator = None
        return self._relation_validator

    # ── Decision recording ──────────────────────────────────────────────────

    def record_decision(self, decision: QualityDecision) -> QualityDecision:
        """Append to a bounded in-process ring buffer and emit a debug log."""
        with self._lock:
            self._decisions.append(decision)
            if len(self._decisions) > self._log_size:
                del self._decisions[: len(self._decisions) - self._log_size]
        code = decision.code.value if decision.code is not None else "-"
        log.debug(
            "QCL[%s] %s (%s) conf=%.2f src=%s: %s",
            decision.object_type, decision.outcome.value, code,
            decision.confidence, decision.source_document or "-", decision.message,
        )
        return decision

    def recent_decisions(self, limit: Optional[int] = None) -> List[QualityDecision]:
        with self._lock:
            decisions = list(self._decisions)
        if limit is not None and limit > 0:
            decisions = decisions[-int(limit):]
        return decisions

    def reset_decisions(self) -> None:
        with self._lock:
            self._decisions.clear()

    # ── Decision factories ──────────────────────────────────────────────────

    @staticmethod
    def _accept(object_type: str, confidence: float, source_document: str,
                message: str = "ok") -> QualityDecision:
        return QualityDecision(
            outcome=Outcome.ACCEPT,
            object_type=object_type,
            confidence=confidence,
            source_document=source_document,
            message=message,
        )

    @staticmethod
    def _reject(code: ReasonCode, object_type: str, confidence: float,
                source_document: str, message: str) -> QualityDecision:
        return QualityDecision(
            outcome=Outcome.REJECT,
            code=code,
            object_type=object_type,
            confidence=confidence,
            source_document=source_document,
            message=message,
        )

    @staticmethod
    def _pending(code: ReasonCode, object_type: str, confidence: float,
                 source_document: str, message: str) -> QualityDecision:
        return QualityDecision(
            outcome=Outcome.PENDING,
            code=code,
            object_type=object_type,
            confidence=confidence,
            source_document=source_document,
            message=message,
        )

    # ── Shared label screening ──────────────────────────────────────────────

    def _screened_label(self, label: str, object_type: str, confidence: float,
                        source_document: str, context: Optional[str] = None,
                        use_cvl: bool = True) -> Optional[QualityDecision]:
        """Apply the label-level contract shared by concepts/procedures.

        Returns a REJECT decision, or None when the label is acceptable.
        ``use_cvl=False`` skips the semantic-stability gate (used for
        procedure names, which are domain nouns that the verb-pattern
        heuristics of ConceptValidationLayer cannot judge reliably).
        """
        label = (label or "").strip()
        if not label:
            return self._reject(
                ReasonCode.SHORT_TOKEN, object_type, confidence, source_document,
                "etichetta vuota",
            )
        if len(label) < 2:
            return self._reject(
                ReasonCode.SHORT_TOKEN, object_type, confidence, source_document,
                f"etichetta troppo corta ('{label}')",
            )
        if _is_html_fragment(label):
            return self._reject(
                ReasonCode.HTML_FRAGMENT, object_type, confidence, source_document,
                f"frammento HTML/URL ('{label[:40]}')",
            )
        if _is_nav_separator(label):
            return self._reject(
                ReasonCode.BREADCRUMB, object_type, confidence, source_document,
                f"frammento da breadcrumb/navigazione ('{label[:40]}')",
            )
        if self.noise_fn()(label):
            return self._reject(
                ReasonCode.MENU_TEXT, object_type, confidence, source_document,
                f"token UI/menu/boilerplate ('{label[:40]}')",
            )
        cv = self.concept_validator()
        if use_cvl and cv is not None and not cv.is_valid(label, context):
            return self._reject(
                ReasonCode.STOPWORD, object_type, confidence, source_document,
                f"etichetta instabile o noise ('{label[:40]}')",
            )
        return None

    # ── Contract entry points ───────────────────────────────────────────────

    def validate_concept(self, candidate: ConceptCandidate) -> QualityDecision:
        """Validate a concept/node candidate before KG insertion."""
        obj = "concept"
        label = (candidate.label or "").strip()
        src = candidate.source_document or ""
        bad = self._screened_label(
            label, obj, candidate.confidence, src, context=candidate.context,
        )
        if bad is not None:
            return self.record_decision(bad)

        if not (candidate.category or "").strip():
            return self.record_decision(self._reject(
                ReasonCode.INVALID_CATEGORY, obj, candidate.confidence, src,
                "categoria mancante",
            ))

        if candidate.confidence < self.min_confidence:
            return self.record_decision(self._reject(
                ReasonCode.LOW_CONFIDENCE, obj, candidate.confidence, src,
                f"confidenza {candidate.confidence:.2f} < soglia {self.min_confidence:.2f}",
            ))

        if candidate.embedding is not None and not _embedding_coherent(candidate.embedding):
            return self.record_decision(self._pending(
                ReasonCode.EMBEDDING_INCOHERENT, obj, candidate.confidence, src,
                "embedding mancante/non coerente, contesto insufficiente",
            ))

        return self.record_decision(self._accept(
            obj, candidate.confidence, src,
            f"contratto rispettato ('{label[:40]}')",
        ))

    def validate_relation(self, candidate: RelationCandidate) -> QualityDecision:
        """Validate a relation (RDF triple) candidate before KG insertion."""
        obj = "relation"
        subj = (candidate.subject or "").strip()
        pred = (candidate.predicate or "").strip()
        tgt = (candidate.object or "").strip()
        src = candidate.source_document or ""

        for label in (subj, tgt):
            bad = self._screened_label(
                label, obj, candidate.confidence, src, context=candidate.context,
            )
            if bad is not None:
                return self.record_decision(bad)

        rv = self.relation_validator()
        if rv is not None:
            try:
                ok, reason, canonical = rv.validate_triple(subj, pred, tgt, candidate.context)
            except Exception:
                ok, reason, canonical = False, "errore validazione relazioni", None
            if not ok:
                return self.record_decision(self._reject(
                    ReasonCode.INVALID_RELATION, obj, candidate.confidence, src,
                    f"tripla non valida ('{subj[:30]}' {pred[:30]} '{tgt[:30]}'): {reason}",
                ))

        if candidate.confidence < self.min_confidence:
            return self.record_decision(self._reject(
                ReasonCode.LOW_CONFIDENCE, obj, candidate.confidence, src,
                f"confidenza {candidate.confidence:.2f} < soglia {self.min_confidence:.2f}",
            ))

        if not candidate.source_document and candidate.source in ("document", "web"):
            return self.record_decision(self._pending(
                ReasonCode.CROSS_DOCUMENT, obj, candidate.confidence, src,
                "provenienza documento mancante, indipendenza cross-doc non verificabile",
            ))

        return self.record_decision(self._accept(
            obj, candidate.confidence, src,
            f"contratto rispettato ('{subj[:30]}' {pred[:30]} '{tgt[:30]}')",
        ))

    def validate_procedure(self, candidate: ProcedureCandidate) -> QualityDecision:
        """Validate a procedure candidate before it becomes a procedural node."""
        obj = "procedure"
        name = (candidate.name or "").strip()
        src = candidate.source_document or ""
        bad = self._screened_label(
            name, obj, candidate.confidence, src,
            context=candidate.context, use_cvl=False,
        )
        if bad is not None:
            return self.record_decision(bad)

        steps = [s for s in (candidate.steps or []) if (s or "").strip()]
        if not steps:
            return self.record_decision(self._reject(
                ReasonCode.INVALID_PROCEDURE, obj, candidate.confidence, src,
                "procedura senza passi: non è una procedura",
            ))

        desc = (candidate.description or "").strip()
        if desc and _norm_eq(desc, name):
            return self.record_decision(self._reject(
                ReasonCode.TITLE_COPY, obj, candidate.confidence, src,
                "descrizione copia il titolo: nessun contenuto procedurale",
            ))

        if candidate.confidence < self.min_confidence:
            return self.record_decision(self._reject(
                ReasonCode.LOW_CONFIDENCE, obj, candidate.confidence, src,
                f"confidenza {candidate.confidence:.2f} < soglia {self.min_confidence:.2f}",
            ))

        return self.record_decision(self._accept(
            obj, candidate.confidence, src,
            f"contratto rispettato ('{name[:40]}', {len(steps)} passi)",
        ))

    def validate_statement(self, candidate: StatementCandidate) -> QualityDecision:
        """Validate an unstructured statement candidate before candidate-store entry."""
        obj = "statement"
        text = (candidate.text or "").strip()
        src = candidate.source_document or ""

        if not text:
            return self.record_decision(self._reject(
                ReasonCode.SHORT_TOKEN, obj, candidate.confidence, src,
                "dichiarazione vuota",
            ))
        if _is_html_fragment(text):
            return self.record_decision(self._reject(
                ReasonCode.HTML_FRAGMENT, obj, candidate.confidence, src,
                "dichiarazione con contenuto HTML/URL",
            ))
        if _is_nav_separator(text):
            return self.record_decision(self._reject(
                ReasonCode.BREADCRUMB, obj, candidate.confidence, src,
                "dichiarazione da breadcrumb/navigazione",
            ))
        if self.noise_fn()(text):
            return self.record_decision(self._reject(
                ReasonCode.MENU_TEXT, obj, candidate.confidence, src,
                f"dichiarazione UI/menu/boilerplate ('{text[:40]}')",
            ))
        if candidate.confidence < self.min_confidence:
            return self.record_decision(self._reject(
                ReasonCode.LOW_CONFIDENCE, obj, candidate.confidence, src,
                f"confidenza {candidate.confidence:.2f} < soglia {self.min_confidence:.2f}",
            ))
        if not candidate.source_document and candidate.source in ("document", "web"):
            return self.record_decision(self._pending(
                ReasonCode.CROSS_DOCUMENT, obj, candidate.confidence, src,
                "provenienza documento mancante, indipendenza cross-doc non verificabile",
            ))
        return self.record_decision(self._accept(
            obj, candidate.confidence, src, "contratto rispettato",
        ))

    # ── Convenience predicates used by the ingestion hooks ──────────────────

    def concept_allowed(self, label: str, confidence: float = 0.5,
                        source_document: str = "",
                        category: str = "concept") -> bool:
        """REJECT = False (block); PENDING/ACCEPT = True (fail open)."""
        decision = self.validate_concept(ConceptCandidate(
            label=label, confidence=confidence,
            source_document=source_document, category=category,
        ))
        return decision.outcome != Outcome.REJECT

    def relation_allowed(self, subject: str, predicate: str, object: str,
                         confidence: float = 0.5, source_document: str = "") -> bool:
        decision = self.validate_relation(RelationCandidate(
            subject=subject, predicate=predicate, object=object,
            confidence=confidence, source_document=source_document,
        ))
        return decision.outcome != Outcome.REJECT


def _norm_eq(a: str, b: str) -> bool:
    return (a or "").strip().lower().replace("  ", " ") == \
        (b or "").strip().lower().replace("  ", " ")


def _embedding_coherent(embedding: Any) -> bool:
    try:
        import numpy as np  # local import keeps the module dependency-light
        arr = np.asarray(embedding, dtype=float)
        if arr.size == 0:
            return False
        if not np.all(np.isfinite(arr)):
            return False
        return bool(np.linalg.norm(arr) > 1e-9)
    except Exception:
        return False


# ── Shared instance (lazy, fail-open) ─────────────────────────────────────────
# Ingestion hooks use this singleton so the QCL is constructed exactly once
# and only when a hook actually runs. If construction fails, a fail-open
# proxy is returned so no pipeline changes behaviour.

class _FailOpenQualityContractLayer:
    """Accept-everything proxy used when the real QCL cannot be built."""

    def concept_allowed(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def relation_allowed(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def validate_concept(self, *args: Any, **kwargs: Any) -> QualityDecision:
        return QualityDecision(outcome=Outcome.ACCEPT, message="fail-open proxy")

    def validate_relation(self, *args: Any, **kwargs: Any) -> QualityDecision:
        return QualityDecision(outcome=Outcome.ACCEPT, object_type="relation",
                               message="fail-open proxy")

    def validate_procedure(self, *args: Any, **kwargs: Any) -> QualityDecision:
        return QualityDecision(outcome=Outcome.ACCEPT, object_type="procedure",
                               message="fail-open proxy")

    def validate_statement(self, *args: Any, **kwargs: Any) -> QualityDecision:
        return QualityDecision(outcome=Outcome.ACCEPT, object_type="statement",
                               message="fail-open proxy")

    def record_decision(self, *args: Any, **kwargs: Any) -> QualityDecision:
        return QualityDecision(outcome=Outcome.ACCEPT, message="fail-open proxy")

    def reset_decisions(self) -> None:
        pass


_shared_qcl: Optional[QualityContractLayer] = None
_shared_lock = threading.Lock()


def get_quality_contract_layer(
    **kwargs: Any,
) -> Any:
    """Return the shared QCL instance (constructed once, lazily).

    Any construction failure yields an accept-everything proxy: the QCL is
    a hardening layer and must never break existing pipelines by itself.
    """
    global _shared_qcl
    if _shared_qcl is None:
        with _shared_lock:
            if _shared_qcl is None:
                try:
                    _shared_qcl = QualityContractLayer(**kwargs)
                except Exception:
                    log.debug("QCL: init failed, using fail-open proxy", exc_info=True)
                    _shared_qcl = _FailOpenQualityContractLayer()  # type: ignore[assignment]
    return _shared_qcl
