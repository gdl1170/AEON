"""Knowledge Acquisition Engine (Architecture: separation of learning and response).

The Knowledge Acquisition Engine (KAE) is the ONLY module authorized to
write to the three knowledge memories:

    * Knowledge Graph        (consolidated, validated knowledge)
    * Episodic Memory        (raw conversation events)
    * Reasoning Memory       (inference chains)

The Response Engine is strictly read-only: it calls `record_episodic` and
`submit_candidate` on this engine and nothing else. Candidates must be
validated before consolidation; LLM answers never become knowledge
directly (no self-reinforcement).
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
import sys
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_OBSOLETE,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.confidence_model import ConfidenceModel
from core.conflict_semantics import (
    ConflictAssessment,
    assess_pair,
    assess_role_pair,
    holder_proposition_from_candidate,
    holder_proposition_from_edge,
    is_unique_holder_predicate,
    proposition_from_candidate,
    proposition_from_edge,
)
from core.confidence_model import _clamp, independent_sources_factor
from core.episodic_memory import EpisodicEvent, EpisodicMemory
from core.error_handling import log_silent_error
from core.knowledge_facts import Provenance
from core.utils import safe_confidence
from core.validation_pipeline import (
    STATUS_CONFLICTING,
    STATUS_PENDING,
    STATUS_REJECTED,
    STATUS_VALIDATED,
    ValidationContext,
    ValidationPipeline,
)

log = logging.getLogger("aeon")

# Minimal stopword set used only to weigh whether a candidate object carries
# real (non-function-word) content for the semantic quality score.
_STOPWORDS_LITE = frozenset({
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "un",
    "di", "del", "della", "dei", "delle", "e", "o", "a", "ad", "in",
    "con", "per", "su", "che", "come", "cosa", "se", "ma", "anche",
    "più", "non", "tra", "fra", "e", "è", "sono", "era", "stato",
    "the", "and", "for", "with", "this", "that", "from", "into",
})

# Rule marker written on a KG edge when the KAE consolidates a validated
# candidate (`_consolidate`). It is the persisted, canonical proof that an edge
# is consolidated knowledge: it survives persist/restore (unlike the ad-hoc
# `edge.verified` attribute) and is the same marker read by
# `core/cognitive_graph_builder.py`.
VALIDATED_RULE_PREFIX = "validated:"


def _mark_dirty(module_key: str) -> None:
    try:
        from core.persistence import mark_dirty
        mark_dirty(module_key)
    except Exception as exc:
        log_silent_error("knowledge_acquisition_engine", "internal", exc=exc)


def _provenance_ref(p: Any) -> Dict[str, Any]:
    """Serialize a Provenance into a resolvable JSON reference for the F4
    ledger (M3/G6). Prefers the structured dataclass, falls back to a
    stable string form when p is a plain dict."""
    if hasattr(p, "to_dict"):
        return p.to_dict()
    if isinstance(p, dict):
        return dict(p)
    return {"source": str(p)}


# ── Write authorization (cognitive invariant) ──────────────────────────────
# The Knowledge Graph write guard permits a mutation only while this
# context is active AND the context was opened by a module that is formally
# sanctioned to write the shared semantic memory (INV-11). Sanctioning is
# mechanical, not conventional: a context opened by any other module marks
# the mutation as unauthorized and the KG raises PermissionError.

# The sanctioned writers actually present in the codebase (verified by
# source scan of `with authorized_write():` call sites). KAE and the
# state-restore path are first-class; the remainder are sanctioned
# pipeline producers. Every writer must be listed here or it is denied at
# the enforcement point (`enhanced_knowledge_graph._check_write`).
_WRITE_ALLOWED_MODULES = frozenset({
    "knowledge_acquisition_engine",   # KAE consolidation/ingest chain
    "persistence",                     # state-restore reconstruction at boot
    "kacf_engine",
    "kg_authority_router",
    "concept_learning_engine",
    "knowledge_consolidation",
    "file_import_integration",
    "semantic_learning_layer",
})

_write_auth = threading.local()

# Structural identity is resolved from the *real* call stack, never from a
# string a caller may declare. A module is sanctioned only when BOTH facts
# hold: it lives in ``backend/core`` and its module basename is on the
# whitelist. A pytest test file (under ``backend/tests`` or the repo-root
# ``tests/``) running under pytest may exercise a sanction explicitly; any
# other caller cannot obtain authority by naming a sanctioned module.
_CORE_DIR = os.path.dirname(os.path.abspath(__file__))            # backend/core
_BACKEND_DIR = os.path.dirname(_CORE_DIR)                         # backend
_TEST_DIRS = frozenset({
    os.path.join(_BACKEND_DIR, "tests"),
    os.path.join(os.path.dirname(_BACKEND_DIR), "tests"),
})
_GUARD_STACK_LIMIT = 128


def _module_basename(frame: Any) -> str:
    try:
        name = frame.f_globals.get("__name__", "") or ""
    except Exception:
        name = ""
    return name.rsplit(".", 1)[-1] or "<unknown>"


def _frame_dir(frame: Any) -> str:
    try:
        return os.path.dirname(os.path.abspath(frame.f_code.co_filename))
    except Exception:
        return ""


def _is_core_frame(frame: Any) -> bool:
    return _frame_dir(frame) == _CORE_DIR


def _is_pytest_test_file(frame: Any) -> bool:
    path = getattr(frame.f_code, "co_filename", "") or ""
    if not path:
        return False
    path = os.path.abspath(path)
    if os.path.dirname(path) not in _TEST_DIRS:
        return False
    base = os.path.basename(path)
    return base == "conftest.py" or (base.startswith("test_") and base.endswith(".py"))


def _structural_owner(frame: Any) -> Optional[str]:
    """Sanctioned module name IF the frame is a whitelisted core module."""
    name = _module_basename(frame)
    if name in _WRITE_ALLOWED_MODULES and _is_core_frame(frame):
        return name
    return None


def _pytest_active() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST"))


def _validated_claim(claim: Any) -> Optional[str]:
    """Return the claimed sanctioned module name, or None if malformed.

    A claim is honest only when it is the bare basename of a sanctioned
    module: padded, dotted, path-like or unknown strings are refused.
    """
    if not isinstance(claim, str):
        return None
    if claim != claim.strip():
        return None
    if not claim or "." in claim or "/" in claim or "\\" in claim:
        return None
    return claim if claim in _WRITE_ALLOWED_MODULES else None


def is_write_authorized(op: Optional[str] = None) -> bool:
    """Guard callback for EnhancedKnowledgeGraph.set_write_guard.

    Authorization is decided from the real call stack at write time:
    a sanctioned core module frame (structural identity) or a pytest
    test-file frame must be present. A thread-local marker alone never
    authorizes a write, so forging the context state is not sufficient.
    """
    if not bool(getattr(_write_auth, "active", False)):
        return False
    owner = getattr(_write_auth, "owner", None)
    if owner not in _WRITE_ALLOWED_MODULES:
        return False
    try:
        frame = sys._getframe(1)
        depth = 0
        while frame is not None and depth < _GUARD_STACK_LIMIT:
            depth += 1
            if _structural_owner(frame) is not None:
                return True
            if _pytest_active() and _is_pytest_test_file(frame):
                return True
            frame = frame.f_back
        return False
    except Exception:
        logging.getLogger(__name__).warning(
            "write authorization stack check failed; denying by default"
        )
        return False


class authorized_write:
    """Context under which KG mutations are permitted.

    ``responsible_module`` no longer grants authority. Identity is structural:
    a whitelisted ``core`` module is sanctioned by its own frame; a pytest
    test file may claim a sanctioned module in order to exercise the write
    path. Any other caller that names a sanctioned module gets an inert
    context (fail-closed) — the declared string is never a capability.
    """

    def __init__(self, responsible_module: Optional[str] = None):
        self._claim = responsible_module

    def _resolve_owner(self, frame: Any) -> Optional[str]:
        structural = _structural_owner(frame)
        if self._claim is None:
            return structural
        claim = _validated_claim(self._claim)
        if claim is None:
            return None  # malformed or non-sanctioned claim -> inert
        if structural is not None:
            # sanctioned module must name itself; a mismatched claim is forgery
            return structural if claim == structural else None
        if _pytest_active() and _is_pytest_test_file(frame):
            return claim  # test harness may exercise an existing sanction
        return None  # production caller cannot declare authority

    def __enter__(self) -> "authorized_write":
        frame = sys._getframe(1)
        try:
            owner = self._resolve_owner(frame)
        finally:
            del frame
        # prev state is kept on THIS instance: nested contexts must not
        # clobber the shared thread-local prev markers of an outer context.
        self._prev_active = bool(getattr(_write_auth, "active", False))
        self._prev_owner = getattr(_write_auth, "owner", None)
        _write_auth.active = True
        _write_auth.owner = owner
        return self

    def __exit__(self, *exc: Any) -> None:
        _write_auth.active = self._prev_active
        _write_auth.owner = self._prev_owner


class KnowledgeAcquisitionEngine:
    """Single write gateway for knowledge memories."""

    VALIDATION_THRESHOLD = 0.55
    MAX_CONFLICTS = 1
    # Semantic quality floor: candidates that are too vague/empty (bare
    # fragments, noise, or missing semantic content) never reach the final
    # consolidation step, regardless of their dynamic confidence.
    QUALITY_GATE_THRESHOLD = 0.35

    def __init__(
        self,
        knowledge_graph: Any = None,
        memory: Any = None,
        ontology: Any = None,
        knowledge_validation: Any = None,
        truth_engine: Any = None,
        reasoning_memory: Any = None,
        semantic_learning: Any = None,
        event_bus: Any = None,
        embed_fn: Optional[Callable] = None,
        episodic_memory: Optional[EpisodicMemory] = None,
        candidate_store: Optional[CandidateKnowledgeStore] = None,
        confidence_model: Optional[ConfidenceModel] = None,
        gap_store: Any = None,
        validation_pipeline: Optional[ValidationPipeline] = None,
        evolution_history: Any = None,
        conflict_lifecycle: Any = None,
    ) -> None:
        self._kg = knowledge_graph
        if knowledge_graph is not None and hasattr(knowledge_graph, "set_write_guard"):
            try:
                knowledge_graph.set_write_guard(is_write_authorized)
            except Exception:
                log.debug("KAE: KG write guard not attached", exc_info=True)
        self._memory = memory
        self._ontology = ontology
        self._knowledge_validation = knowledge_validation
        self._truth_engine = truth_engine
        self._reasoning_memory = reasoning_memory
        self._semantic_learning = semantic_learning
        self._event_bus = event_bus
        self._embed_fn = embed_fn
        self.episodic = episodic_memory or EpisodicMemory()
        self.candidates = candidate_store or CandidateKnowledgeStore()
        self.confidence_model = confidence_model or ConfidenceModel()
        self.validation_pipeline = validation_pipeline or ValidationPipeline()
        self.region_registry = None
        self.gap_store = gap_store
        # F4: optional state-transition ledger (observational, read-only on KG).
        # When None, no transition recording happens (backward compatible).
        self._evolution_history = evolution_history
        # Conflict lifecycle ledger: optional first-class contradiction
        # tracker (open/blocked/superseded/resolved with transition history).
        # When None, no conflict tracking happens (backward compatible).
        self._conflict_lifecycle = conflict_lifecycle
        # Additive hooks: optional callbacks invoked when a validated
        # candidate is written into the Knowledge Graph (knowledge-driven
        # neural plasticity). Empty by default — no behavior change.
        self._knowledge_hooks: List[Callable] = []

    def _activate_region(self, key: str, duration_ms: float = 0.0) -> None:
        """Telemetry: mark the functional cognitive region that executed
        this acquisition step (distributed model)."""
        registry = getattr(self, "region_registry", None)
        if registry is not None:
            try:
                registry.activate(key, duration_ms)
            except Exception:
                log.debug("KAE: region activation failed: %s", key, exc_info=True)

    # ── Knowledge-driven hooks (additive) ──

    def register_knowledge_hook(self, hook: Callable[[Dict[str, Any]], None]) -> None:
        """Register an optional callback invoked after a validated candidate
        is consolidated into the Knowledge Graph.

        Additive: empty by default; the callback receives a dict with
        subject/predicate/object/confidence/source/edge_id. It must never
        modify the Knowledge Graph or memory.
        """
        if callable(hook) and hook not in self._knowledge_hooks:
            self._knowledge_hooks.append(hook)

    def _notify_knowledge_validated(self, candidate: CandidateKnowledge,
                                    confidence: float,
                                    edge_id: Optional[str] = None) -> None:
        """Notify registered hooks and the event bus that consolidated
        knowledge entered the Knowledge Graph. Fully guarded: any failure
        is swallowed and never affects the acquisition pipeline."""
        payload = {
            "subject": getattr(candidate, "subject", ""),
            "predicate": getattr(candidate, "predicate", ""),
            "object": getattr(candidate, "object", ""),
            "confidence": safe_confidence(confidence, 0.0),
            "source": getattr(candidate, "source", ""),
            "edge_id": edge_id,
            "candidate_id": getattr(candidate, "id", ""),
        }
        for hook in list(self._knowledge_hooks):
            try:
                hook(dict(payload))
            except Exception:
                log.debug("KAE: knowledge hook failed", exc_info=True)
        if self._event_bus is not None:
            try:
                self._event_bus.publish(
                    event_type="knowledge_added",
                    data=payload,
                    source="knowledge_acquisition_engine",
                )
            except Exception:
                log.debug("KAE: knowledge_added publish failed", exc_info=True)

    def _notify_lineage(self, event: str, candidate: CandidateKnowledge,
                        edge_id: Optional[str] = None) -> None:
        """Register a knowledge-scoped learning event in the cognitive
        lineage (M3/G5). Read-only w.r.t. the KG; fully guarded so a
        failure never affects the acquisition pipeline."""
        try:
            from core.state_manager import get_state
            state = get_state()
            if state is None or state.lineage is None:
                return
            kg_counts = (0, 0)
            if self._kg is not None:
                try:
                    kg_counts = (len(self._kg.nodes), len(self._kg.edges))
                except Exception:
                    kg_counts = (0, 0)
            subject = getattr(candidate, "subject", "")
            obj = getattr(candidate, "object", "")
            suffix = f" kg_nodes={kg_counts[0]} kg_edges={kg_counts[1]}"
            if edge_id:
                suffix += f" edge={edge_id}"
            state.lineage.record_learning_event(
                f"knowledge:{event} {subject}->{obj}{suffix}"
            )
        except Exception:
            log.debug("KAE: lineage learning event failed", exc_info=True)

    # ── F4: state-transition recording (observational, read-only on KG) ──

    def _evolution_version(self) -> Optional[str]:
        """Current cognitive version AEON(t) via the optional F4 ledger."""
        ledger = getattr(self, "_evolution_history", None)
        if ledger is None:
            return None
        try:
            return ledger.cognitive_version(self._kg, self.candidates)
        except Exception:
            log.debug("KAE: cognitive_version failed", exc_info=True)
            return None

    def _record_evolution(
        self,
        *,
        event_type: str,
        candidate: CandidateKnowledge,
        previous_version: Optional[str],
        confidence: float = 0.0,
        affected_edge_ids: Optional[Sequence[str]] = None,
        obsoleted_edge_ids: Optional[Sequence[str]] = None,
        action: Optional[str] = None,
        trigger: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Record one state transition AFTER a successful authorized mutation.

        Fail-safe: a ledger error is logged and skipped, never breaking the
        mutation pipeline. Reads the resulting version from the current state.
        """
        ledger = getattr(self, "_evolution_history", None)
        if ledger is None or previous_version is None:
            return None
        try:
            resulting = ledger.cognitive_version(self._kg, self.candidates)
            cid = getattr(candidate, "id", None) or trigger or ""
            provenance = [
                _provenance_ref(p) for p in list(getattr(candidate, "provenance", None) or [])[:8]
            ] + [
                {"evidence": str(e)} for e in list(getattr(candidate, "evidence", None) or [])[:4]
            ]
            lineage_refs: List[Dict[str, Any]] = []
            for eid in list(affected_edge_ids or []):
                try:
                    edge = next(
                        (e for e in (self._kg.edges or []) if e.id == eid), None
                    )
                    if edge is not None:
                        lg = (edge.metadata or {}).get("lineage", [])
                        lineage_refs.extend(
                            {"event": x, "edge_id": eid} for x in lg[:8]
                        )
                except Exception:
                    continue
            return ledger.record(
                event_type=event_type,
                trigger=trigger or cid or "kae",
                previous_version=previous_version,
                resulting_version=resulting,
                affected_edge_ids=affected_edge_ids or [],
                obsoleted_edge_ids=obsoleted_edge_ids or [],
                candidate_id=cid or None,
                provenance_refs=provenance[:8],
                lineage_refs=lineage_refs[:8],
                action=action,
            )
        except Exception:
            log.debug("KAE: evolution record failed", exc_info=True)
            return None

    # ── Episodic recording (allowed from the response path) ──

    def record_episodic(
        self,
        event_type: str,
        content: str,
        actor: str = "user",
        confidence: float = 0.5,
        context: Optional[Dict[str, Any]] = None,
    ) -> EpisodicEvent:
        event = self.episodic.record(
            event_type=event_type,
            content=content,
            actor=actor,
            confidence=confidence,
            context=context,
        )
        _mark_dirty("episodic_memory")
        return event

    # ── Candidate submission ──

    @staticmethod
    def _reject_noise(text: str) -> bool:
        """True when a candidate label is pure UI/menu/boilerplate noise."""
        try:
            from core.knowledge_extraction import is_noise_label
            return is_noise_label(text)
        except Exception:
            return False

    @staticmethod
    def _url_of(provenance: Optional[List[Any]]) -> str:
        try:
            if provenance:
                return str(getattr(provenance[0], "url", "") or "")
        except Exception as exc:
            log_silent_error("knowledge_acquisition_engine", "internal", exc=exc)
        return ""

    def submit_candidate(
        self,
        subject: str,
        predicate: str,
        object: str,
        source: str = "default",
        extraction_confidence: float = 0.5,
        evidence: Optional[List[str]] = None,
        context: str = "",
        independent_sources: int = 1,
        provenance: Optional[List[Any]] = None,
    ) -> Optional[CandidateKnowledge]:
        """Submit a candidate fact. It stays `pending` until validated;
        nothing is written to the Knowledge Graph here."""
        subject = (subject or "").strip()
        predicate = (predicate or "").strip()
        object = (object or "").strip()
        if not subject or not predicate or not object:
            log.debug("KAE: candidate rejected (incomplete triple)")
            return None

        from core.relation_validator import RelationValidator
        rv = RelationValidator()
        ok, _, canonical = rv.validate_triple(subject, predicate, object, context)
        if not ok:
            log.debug(
                "KAE: candidate '%s %s %s' rejected by relation validator",
                subject[:30], predicate[:30], object[:30])
            return None

        # Extraction-layer noise gate: reject pure UI/menu/boilerplate strings
        # ("Live", "Class", "Home News Leggi Altro") that would otherwise be
        # promoted to concepts/entities. Kept out of ConceptValidationLayer.
        if self._reject_noise(subject) or self._reject_noise(object):
            log.debug(
                "KAE: candidate '%s %s %s' rejected (noise label)",
                subject[:30], predicate[:30], object[:30],
            )
            return None

        # Quality Contract Layer: the triple must respect its contract
        # (no HTML/breadcrumb fragments, canonical predicate, no noise).
        # Fail-open: only a REJECT blocks the candidate; PENDING/ACCEPT pass.
        from core.quality_contract import (
            RelationCandidate,
            get_quality_contract_layer,
        )
        qcl = get_quality_contract_layer()
        qcl_decision = qcl.validate_relation(RelationCandidate(
            subject=subject,
            predicate=predicate,
            object=object,
            confidence=max(0.0, min(1.0, extraction_confidence)),
            context=context or None,
            source=source,
            source_document=self._url_of(provenance),
        ))
        if qcl_decision.outcome.value == "REJECT":
            log.debug(
                "KAE: candidate '%s %s %s' rejected (quality contract: %s)",
                subject[:30], predicate[:30], object[:30],
                qcl_decision.code.value if qcl_decision.code is not None else "-",
            )
            return None

        # Duplicate resolution: an equivalent active candidate (same SPO or
        # same fact from the same canonical URL) is merged instead of creating
        # a new pending entry, accumulating evidence and independent sources.
        dup = self.candidates.find_equivalent(
            subject, canonical, object, url=self._url_of(provenance)
        )
        if dup is not None:
            self.candidates.merge(dup, list(evidence or []), context)
            dup.extraction_confidence = max(
                dup.extraction_confidence, float(extraction_confidence))
            dup.confidence = self.confidence_model.compute(
                source=dup.source,
                extraction_confidence=dup.extraction_confidence,
                independent_sources=dup.independent_sources,
                age_seconds=time.time() - dup.created_at,
                consistency_score=1.0,
                conflict_count=0,
                source_reliability_value=dup.source_reliability,
            )
            _mark_dirty("candidate_knowledge")
            self._activate_region("knowledge_acquisition")
            return dup

        candidate = CandidateKnowledge(
            subject=subject,
            predicate=canonical,
            object=object,
            source=source,
            extraction_confidence=max(0.0, min(1.0, extraction_confidence)),
            evidence=list(evidence or []),
            context=context,
            independent_sources=max(1, int(independent_sources)),
            provenance=list(provenance or []),
        )
        candidate.confidence = self.confidence_model.compute(
            source=source,
            extraction_confidence=candidate.extraction_confidence,
            independent_sources=candidate.independent_sources,
            age_seconds=0.0,
            consistency_score=1.0,
            conflict_count=0,
            source_reliability_value=candidate.source_reliability,
        )
        self.candidates.add(candidate)
        _mark_dirty("candidate_knowledge")
        self._activate_region("knowledge_acquisition")
        return candidate

    def submit_statement(
        self,
        statement: str,
        source: str = "default",
        extraction_confidence: float = 0.5,
        context: str = "",
        evidence: Optional[List[str]] = None,
        author: str = "",
    ) -> Optional[CandidateKnowledge]:
        """Submit an unstructured statement; a subject/predicate/object
        triple is derived heuristically. Falls back to a free-form
        candidate when no predicate can be detected."""
        statement = (statement or "").strip()
        if not statement:
            return None
        if self._reject_noise(statement):
            log.debug("KAE: statement rejected (noise label)")
            return None
        # Quality Contract Layer: reject HTML/breadcrumb/menu statements.
        # Fail-open: only a REJECT blocks; PENDING/ACCEPT pass.
        from core.quality_contract import (
            StatementCandidate,
            get_quality_contract_layer,
        )
        qcl_decision = get_quality_contract_layer().validate_statement(
            StatementCandidate(
                text=statement,
                confidence=max(0.0, min(1.0, extraction_confidence)),
                context=context or None,
                source=source,
            )
        )
        if qcl_decision.outcome.value == "REJECT":
            log.debug(
                "KAE: statement rejected (quality contract: %s)",
                qcl_decision.code.value if qcl_decision.code is not None else "-",
            )
            return None
        provenance = [
            Provenance(
                source=source or "user_statement",
                author=author or "unknown",
                date=time.time(),
                excerpt=(evidence[0] if evidence else statement)[:300],
                learned_at=time.time(),
            )
        ]
        parts = self._split_triple(statement)
        if parts is not None:
            return self.submit_candidate(
                parts[0], parts[1], parts[2],
                source=source, extraction_confidence=extraction_confidence,
                context=context, evidence=evidence,
                provenance=provenance,
            )
        candidate = CandidateKnowledge(
            subject=statement[:120],
            predicate="has_statement",
            object=statement[:400],
            source=source,
            extraction_confidence=max(0.0, min(1.0, extraction_confidence)),
            context=context,
            evidence=list(evidence or []) or None,
            provenance=provenance,
        )
        candidate.confidence = self.confidence_model.compute(
            source=source,
            extraction_confidence=candidate.extraction_confidence,
            independent_sources=candidate.independent_sources,
        )
        self.candidates.add(candidate)
        _mark_dirty("candidate_knowledge")
        self._activate_region("knowledge_acquisition")
        return candidate

    def _split_triple(self, statement: str) -> Optional[Tuple[str, str, str]]:
        from core.relation_validator import RelationValidator
        rv = RelationValidator()
        predicates = list(getattr(rv, "known_predicates", lambda: [])())
        for predicate in predicates:
            for marker in (f" {predicate} ", f" è {predicate} di ", f" {predicate} di "):
                if marker in statement:
                    subject, _, obj = statement.partition(marker)
                    if subject.strip() and obj.strip():
                        return subject.strip(), predicate, obj.strip()
        return None

    # ── Validation & consolidation ──

    def quality_score(self, candidate: CandidateKnowledge) -> float:
        """Semantic quality of a candidate, independent of the dynamic
        confidence model: values reliability of the source, completeness of
        the SPO, accumulated independent sources, entity-like (capitalized)
        subject and non-trivial object length.

        A lower value signals a vague, empty or noise-like fact that should
        not be consolidated even when dynamic confidence is high.
        """
        if candidate is None:
            return 0.0
        if self._reject_noise(candidate.subject) or self._reject_noise(candidate.object):
            return 0.0

        score = 0.0
        # source reliability → 0.25
        score += 0.25 * max(0.0, min(1.0, getattr(candidate, "source_reliability", 0.0)))
        # completeness of the triple (subject + predicate + object present) → 0.2
        tri = [
            t for t in (candidate.subject, candidate.predicate, candidate.object)
            if t and t.strip()
        ]
        score += 0.2 * (len(tri) / 3.0)
        # independent sources → 0.2 (diminishing returns)
        ind = max(1, int(getattr(candidate, "independent_sources", 1)))
        score += 0.2 * min(1.0, ind / 3.0)
        # capitalized subject ⇒ named/typed entity (not a bare fragment) → 0.15
        subj = (candidate.subject or "").strip()
        if subj and subj[0].isupper():
            score += 0.15
        elif subj:
            score += 0.05
        # non-trivial object length → 0.12
        obj = re.sub(r"[^a-z0-9à-ü]+", "", (candidate.object or "").lower())
        if len(obj) >= 5:
            score += 0.12
        elif len(obj) >= 3:
            score += 0.06
        # at least one content (non-stopword) token in the object → 0.08
        obj_tokens = re.findall(r"[a-zà-ü]+", (candidate.object or "").lower())
        meaningful = [t for t in obj_tokens
                      if t not in _STOPWORDS_LITE and not self._reject_noise(t)]
        if meaningful:
            score += 0.08
        return max(0.0, min(1.0, score))

    def validate_candidate(self, candidate_id: str) -> str:
        """Validate one pending candidate via the Validation Pipeline.

        Returns its new state. The pipeline is the only validation
        authority; the KAE only maps the aggregated result to the
        candidate state and (on validated) consolidates into the KG.
        """
        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            return "missing"
        if candidate.state != STATE_PENDING:
            return candidate.state

        self._activate_region("validation")
        ctx = ValidationContext(
            kg=self._kg,
            store=self.candidates,
            confidence_model=self.confidence_model,
            noise_fn=self._reject_noise,
            quality_fn=self.quality_score,
            consistency_fn=self._consistency_check,
            validation_threshold=self.VALIDATION_THRESHOLD,
            max_conflicts=self.MAX_CONFLICTS,
            quality_gate_threshold=self.QUALITY_GATE_THRESHOLD,
            ontology=self._ontology,
        )
        result = self.validation_pipeline.run(candidate, ctx)

        if result.status == STATUS_VALIDATED:
            prev_version = self._evolution_version()
            # RC-3 / F3-att: materialisation into the KG is a SEPARATE step
            # from the epistemic validation verdict. Capture its real outcome
            # instead of assuming success. The returned state stays VALIDATED
            # either way -- the certified orthogonal-metrics contract
            # (FASE 5.3.E) allows a candidate to be validated while the KG
            # write is refused or absent -- but no datum may claim a
            # consolidation that did not actually happen.
            consolidated = self._consolidate(candidate, result.final_confidence)
            dims = self.confidence_dimensions(
                candidate, result.final_confidence, consolidated=consolidated,
            )
            if not consolidated:
                # Observable, never silent. This is a WRITE-side failure, not
                # an epistemic rejection: the candidate remains VALIDATED.
                log.warning(
                    "KAE: validated candidate %s was not consolidated into the "
                    "KG (materialisation failed; state kept VALIDATED)",
                    candidate_id,
                )
            self.candidates.update_state(
                candidate_id, STATE_VALIDATED,
                reason="validated by Knowledge Acquisition Engine",
                confidence=result.final_confidence,
                dimensions=dims,
            )
            if consolidated:
                # _record_evolution documents "AFTER a successful authorized
                # mutation": only a real consolidation is a state transition.
                from core.consolidation_controller import GuidedConsolidation
                edge_id = GuidedConsolidation.find_edge_for_candidate(
                    self._kg, candidate
                )
                self._record_evolution(
                    event_type="consolidate",
                    candidate=candidate,
                    previous_version=prev_version,
                    confidence=result.final_confidence,
                    affected_edge_ids=([edge_id] if edge_id else []),
                    trigger=candidate_id,
                )
            return STATE_VALIDATED
        if result.status == STATUS_CONFLICTING:
            self.candidates.update_state(
                candidate_id, STATE_CONFLICTING,
                reason=result.rejection_reason or "conflicts with consolidated knowledge",
                confidence=result.final_confidence,
                dimensions=self.confidence_dimensions(candidate, result.final_confidence),
            )
            self._record_candidate_contradictions(candidate)
            return STATE_CONFLICTING
        if result.status == STATUS_PENDING:
            return STATE_PENDING
        if result.status == STATUS_REJECTED:
            self.candidates.update_state(
                candidate_id, STATE_REJECTED,
                reason=result.rejection_reason or "rejected by validation pipeline",
                confidence=result.final_confidence,
                dimensions=self.confidence_dimensions(candidate, result.final_confidence),
            )
            return STATE_REJECTED
        return candidate.state
    def validate_pending(self, limit: int = 50) -> Dict[str, int]:
        """Validate all pending candidates (batch). Returns state counts."""
        counts: Dict[str, int] = {}
        for candidate in self.candidates.pending(limit=limit):
            state = self.validate_candidate(candidate.id)
            counts[state] = counts.get(state, 0) + 1
        return counts

    @staticmethod
    def _is_consolidated_edge(edge: Any) -> bool:
        """True when a KG edge is consolidated knowledge, i.e. may veto.

        An edge counts as consolidated if it carries EITHER marker:

        - the ad-hoc ``verified`` attribute (node/concept provenance);
        - the KAE consolidation marker ``validated:<candidate_id>`` in
          ``edge.rules``, written by ``_consolidate`` and preserved by
          persistence.

        The second marker is what makes the check work on a real KG: nothing
        ever set ``verified`` on a ``GraphEdge``, so filtering on it alone
        skipped every edge and left conflict detection permanently blind.

        Edges written by legacy/parallel paths carry neither marker and so
        never veto: uploads must not deadlock at `conflicting` (their own
        unverified parallel-write edge would block the legit triple).
        """
        if bool(getattr(edge, "verified", False)):
            return True
        rules = getattr(edge, "rules", None) or []
        return any(str(rule).startswith(VALIDATED_RULE_PREFIX) for rule in rules)

    def _assess_candidate_edges(
        self, candidate: CandidateKnowledge, *, consolidated_only: bool = True,
    ) -> List["ConflictAssessment"]:
        """Semantic conflict assessment of a candidate against KG edges.

        Delegates the decision to :mod:`core.conflict_semantics` — the KG is
        only read here, never mutated. ``consolidated_only`` keeps the
        anti-deadlock invariant: an edge written by a legacy memory/acquired
        path is not consolidated knowledge yet, so it must never veto a
        pending candidate.
        """
        if self._kg is None:
            return []
        # A unique-holder role ("capital_of") is keyed by its OBJECT: the
        # other holders of the same role are edges that point to the same
        # object from a different subject. They must be compared even when
        # the candidate's subject is not in the graph yet ("Barcellona").
        assessments: List[ConflictAssessment] = []
        if is_unique_holder_predicate(candidate.predicate):
            assessments.extend(self._assess_role_holders(
                candidate, consolidated_only=consolidated_only))
        try:
            node = self._kg.find_node(candidate.subject)
        except Exception:
            node = None
        if node is None:
            return assessments

        for edge in getattr(self._kg, "edges", []) or []:
            if consolidated_only and not self._is_consolidated_edge(edge):
                continue
            if str(getattr(edge, "source_id", "")) != node.id:
                continue
            if str(getattr(edge, "relation_type", "")) != candidate.predicate:
                continue
            target_label = self._node_label(edge)
            if not target_label:
                continue
            existing = proposition_from_edge(
                edge, candidate.subject, candidate.predicate, target_label
            )
            assessments.append(
                assess_pair(
                    candidate.subject,
                    candidate.predicate,
                    existing,
                    proposition_from_candidate(candidate),
                    ontology=self._ontology,
                )
            )
        return assessments

    def _assess_role_holders(
        self, candidate: CandidateKnowledge, *, consolidated_only: bool = True,
    ) -> List["ConflictAssessment"]:
        """Compare *candidate* with the other holders of its unique role.

        Read-only. An edge takes part when it has the candidate's predicate,
        points to the candidate's object node and starts from a node whose
        label is the holder. The verdict is :func:`assess_role_pair`'s.
        """
        try:
            role_node = self._kg.find_node(candidate.object)
        except Exception:
            role_node = None
        if role_node is None:
            return []
        out: List[ConflictAssessment] = []
        for edge in getattr(self._kg, "edges", []) or []:
            if consolidated_only and not self._is_consolidated_edge(edge):
                continue
            if str(getattr(edge, "target_id", "")) != role_node.id:
                continue
            if str(getattr(edge, "relation_type", "")) != candidate.predicate:
                continue
            holder = self._source_label(edge)
            if not holder:
                continue
            existing = holder_proposition_from_edge(
                edge, holder, candidate.predicate, candidate.object)
            out.append(assess_role_pair(
                candidate.object,
                candidate.predicate,
                existing,
                holder_proposition_from_candidate(candidate),
                ontology=self._ontology,
            ))
        return out

    def _source_label(self, edge: Any) -> str:
        node = self._kg.nodes.get(getattr(edge, "source_id", ""))
        return str(getattr(node, "label", "") or "") if node is not None else ""

    def _consistency_check(
        self, candidate: CandidateKnowledge
    ) -> Tuple[float, List[str]]:
        """Compare candidate against consolidated knowledge (R6/R7 semantics).

        Only CONSOLIDATED KG edges participate (see `_is_consolidated_edge`),
        and only a *semantically demonstrated* contradiction counts: a
        candidate that merely shares subject+predicate with a different object
        is multi-valued knowledge, not a conflict. See
        :func:`core.conflict_semantics.assess_pair`.

        Returns (consistency_score, conflicting_relations).
        """
        conflicts = [
            a.reason
            for a in self._assess_candidate_edges(candidate, consolidated_only=True)
            if a.conflicting
        ]
        consistency = 0.15 if conflicts else 1.0
        return consistency, conflicts

    def conflict_assessments(
        self, candidate: CandidateKnowledge
    ) -> List["ConflictAssessment"]:
        """Public, read-only semantic conflict assessments (R6/R7)."""
        return self._assess_candidate_edges(candidate, consolidated_only=True)

    def _node_label(self, edge: Any) -> str:
        try:
            node = self._kg.nodes.get(getattr(edge, "target_id", ""))
            return str(getattr(node, "label", "") or "")
        except Exception:
            return ""

    def _structured_conflicts(self, candidate: CandidateKnowledge) -> List[Dict[str, Any]]:
        """Structured conflicts between a candidate and consolidated KG edges.

        Read-only: only inspects the KG; never mutates it. Returns a list of
        dicts with the consolidated label/relation/confidence/source so the
        classifier (F1) can produce a §16 classification, enriched with the
        semantic verdict (R6/R7). Only demonstrated contradictions are
        reported: compatible multi-valued knowledge must not be recorded as a
        contradiction.
        """
        conflicts: List[Dict[str, Any]] = []
        for assessment in self._assess_candidate_edges(candidate, consolidated_only=True):
            if not assessment.conflicting:
                continue
            claim_a, claim_b = assessment.claim_a, assessment.claim_b
            edge_id = claim_a.ref_id if claim_a else ""
            conflicts.append({
                "consolidated_label": (claim_a.label if claim_a else ""),
                "consolidated_relation": assessment.predicate,
                "consolidated_confidence": (claim_a.confidence if claim_a else 0.0),
                "consolidated_source": (claim_a.source if claim_a else ""),
                "consolidated_edge_id": edge_id,
                "verdict": assessment.verdict.value,
                "reason": assessment.reason,
                "exclusivity": assessment.exclusivity.value,
                "object_relation": assessment.object_relation.value,
                "temporal": assessment.temporal.value,
                "candidate_label": (claim_b.label if claim_b else ""),
                "evidence_a": assessment.evidence_a,
                "evidence_b": assessment.evidence_b,
                "provenance_a": assessment.provenance_a,
                "provenance_b": assessment.provenance_b,
            })
        return conflicts

    def _record_candidate_contradictions(
        self, candidate: CandidateKnowledge,
    ) -> int:
        """F1 — classify and record contradictions for a conflicting candidate.

        Uses ContradictionClassifier (§16) against structured KG conflicts.
        Read-only with respect to the KG: only updates the candidate's
        contradiction list in the store. No KG/memory mutation here.
        """
        conflicts = self._structured_conflicts(candidate)
        if not conflicts:
            return 0
        try:
            from core.contradiction_classifier import ContradictionClassifier
            classifier = ContradictionClassifier()
        except Exception:
            log.debug("F1: classifier unavailable", exc_info=True)
            return 0
        recorded = 0
        for cf in conflicts:
            decision = classifier.classify(
                candidate_id=candidate.id,
                subject=candidate.subject,
                predicate=candidate.predicate,
                object=candidate.object,
                source=candidate.source,
                candidate_confidence=candidate.confidence,
                consolidated_label=cf["consolidated_label"],
                consolidated_relation=cf["consolidated_relation"],
                consolidated_confidence=cf["consolidated_confidence"],
                consolidated_source=cf["consolidated_source"],
                context=candidate.context,
            )
            if decision.classification == "irrelevant":
                continue
            if self.candidates.record_contradiction(candidate.id, decision.to_dict()):
                recorded += 1
            self._track_conflict_detected(candidate, cf, decision)
        return recorded

    def _track_conflict_detected(
        self,
        candidate: CandidateKnowledge,
        conflict: Dict[str, Any],
        decision: Any,
    ) -> None:
        """Optional first-class conflict tracking in the lifecycle ledger.

        Fail-safe and backward compatible (no-op when no store is wired).
        Never mutates the KG: it only records the contradiction as an OPEN
        (or reopened) first-class cognitive state with transition history.
        """
        store = getattr(self, "_conflict_lifecycle", None)
        if store is None:
            return
        try:
            store.detect(
                subject=candidate.subject,
                predicate=candidate.predicate,
                object_a=str(conflict.get("consolidated_label", "") or ""),
                object_b=candidate.object,
                classification=str(getattr(decision, "classification", "") or ""),
                confidence_a=float(conflict.get("consolidated_confidence", 0.0) or 0.0),
                confidence_b=float(getattr(candidate, "confidence", 0.0) or 0.0),
                source_a=str(conflict.get("consolidated_source", "") or ""),
                source_b=str(getattr(candidate, "source", "") or ""),
                evidence_a_count=max(1, len(getattr(conflict, "sources", None) or []) + 1),
                evidence_b_count=max(
                    1,
                    len(getattr(candidate, "evidence", None) or [])
                    + int(getattr(candidate, "independent_sources", 1) or 1),
                ),
                consolidated_edge_id=str(conflict.get("consolidated_edge_id", "") or "") or None,
            )
        except Exception:
            log.debug("KAE: conflict lifecycle detect failed", exc_info=True)

    def _consolidate(self, candidate: CandidateKnowledge, confidence: float) -> bool:
        """Write a validated candidate into the Knowledge Graph.

        This is the only code path allowed to mutate the KG from a
        candidate; it goes through the safe ingestion layer.
        """
        if self._kg is None:
            return False
        self._activate_region("memory_consolidation")
        try:
            from core.graph_ingestion import safe_add_edge

            with authorized_write():
                edge_id = safe_add_edge(
                    self._kg,
                    candidate.subject,
                    candidate.object,
                    candidate.predicate,
                    embed_fn=self._embed_fn,
                    context=candidate.context or None,
                    confidence=confidence,
                    source=candidate.source,
                    evidence=candidate.evidence or None,
                    kind="fact",
                    premises=candidate.evidence[:5] or None,
                    rules=([f"{VALIDATED_RULE_PREFIX}{candidate.id}"]
                           if candidate.id else None),
                    provenance=list(candidate.provenance) if candidate.provenance else None,
                )
            if edge_id is None:
                log.debug("KAE: consolidation rejected '%s %s %s'",
                          candidate.subject, candidate.predicate, candidate.object)
                return False

            # Node-level provenance & verification (RC1/RC2): a validated
            # candidate consolidated into the KG IS verified knowledge, and
            # both concept nodes must carry the document provenance, not only
            # the edge. Without this, aggregate() classifies every consolidated
            # concept as an unprovenanced "signal" node and the report never
            # shows any consolidation.
            try:
                with authorized_write():
                    for label in (candidate.subject, candidate.object):
                        node = self._kg.find_node(label)
                        if node is None:
                            continue
                        self._kg.register_source(node.id, candidate.source)
                        self._kg.mark_verified(node.id)
            except Exception:
                log.debug("KAE: node provenance/verification update failed",
                          exc_info=True)

            if self._semantic_learning is not None:
                try:
                    node = self._kg.find_node(candidate.subject)
                    if node is not None:
                        self.consolidate_node(
                            node,
                            reasoning_count=self._reasoning_count(candidate.subject),
                        )
                except Exception:
                    log.debug("KAE: semantic consolidation update failed", exc_info=True)

            self._record_inference(candidate, confidence)
            self._address_knowledge_gaps(candidate)
            _mark_dirty("knowledge_graph")
            self._notify_knowledge_validated(candidate, confidence, edge_id)
            self._notify_lineage("consolidated", candidate, edge_id)
            return True
        except Exception:
            log.exception("KAE: consolidation failed")
            return False

    def _reasoning_count(self, concept: str) -> int:
        try:
            if self._reasoning_memory is not None:
                return self._reasoning_memory.count_for(concept)
        except Exception as exc:
            log_silent_error("knowledge_acquisition_engine", "internal", exc=exc)
        return 0

    def _record_inference(self, candidate: CandidateKnowledge, confidence: float) -> None:
        """Record the consolidation as an inference chain in ReasoningMemory."""
        if self._reasoning_memory is None:
            return
        try:
            self._reasoning_memory.record(
                concept=candidate.subject,
                content=(
                    f"{candidate.subject} {candidate.predicate} {candidate.object} "
                    f"(candidate {candidate.id})"
                ),
                kind="inference",
                confidence=confidence,
                source=candidate.source,
                verified=True,
                premises=list(candidate.evidence),
                rules=["validated_candidate"],
                conclusion=f"{candidate.subject} {candidate.predicate} {candidate.object}",
                sources=[
                    s for s in [candidate.source, candidate.context] if s
                ],
            )
            _mark_dirty("reasoning_memory")
        except Exception:
            log.debug("KAE: inference record failed", exc_info=True)

    def _address_knowledge_gaps(self, candidate: CandidateKnowledge) -> None:
        """Mark waiting Knowledge Gaps as addressed when a validated
        candidate provides documentary evidence about their topic."""
        store = getattr(self, "gap_store", None)
        if store is None:
            return
        try:
            for topic in (candidate.subject, candidate.object):
                if not topic:
                    continue
                if store.mark_addressed(topic, candidate.source):
                    log.debug("KAE: knowledge gap addressed: %s", topic)
        except Exception:
            log.debug("KAE: gap addressing failed", exc_info=True)

    def record_reasoning(
        self,
        concept: str,
        content: str,
        kind: str = "deduction",
        confidence: float = 0.5,
        source: str = "knowledge_acquisition",
        verified: bool = False,
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
        conclusion: str = "",
        sources: Optional[List[str]] = None,
    ) -> Any:
        """Write an inference chain into ReasoningMemory (acquisition only)."""
        if self._reasoning_memory is None:
            return None
        entry = self._reasoning_memory.record(
            concept=concept,
            content=content,
            kind=kind,
            confidence=confidence,
            source=source,
            verified=verified,
            premises=premises,
            rules=rules,
            conclusion=conclusion,
            sources=sources,
        )
        _mark_dirty("reasoning_memory")
        return entry

    def recompute_confidence(
        self,
        subject: str,
        predicate: str,
        object: str = "",
        source: str = "default",
        extraction_confidence: float = 0.5,
        independent_sources: int = 1,
        consistency_score: float = 1.0,
        conflict_count: int = 0,
    ) -> float:
        """Recompute the dynamic confidence of a fact (e.g. after a
        correction) and update the KG node/edge when present."""
        confidence = self.confidence_model.compute(
            source=source,
            extraction_confidence=extraction_confidence,
            independent_sources=independent_sources,
            age_seconds=0.0,
            consistency_score=consistency_score,
            conflict_count=conflict_count,
        )
        self._update_kg_confidence(subject, predicate, object, confidence)
        return confidence

    # ── Validated ingestion (acquisition pipelines) ──
    # Document ingestion, KACF, concept learning and the learning
    # controller all write through these methods: the knowledge passes the
    # quality gates (graph_ingestion) and is recorded with provenance, but
    # never bypasses the KAE.

    def ingest_node(
        self,
        label: str,
        node_type: str = "concept",
        description: str = "",
        confidence: float = 0.5,
        source: str = "derived",
        properties: Optional[Dict[str, Any]] = None,
        context: Optional[str] = None,
    ) -> Optional[str]:
        self._activate_region("knowledge_acquisition")
        if self._kg is None:
            return None
        from core.graph_ingestion import safe_add_node

        with authorized_write():
            node_id = safe_add_node(
                self._kg,
                label,
                embed_fn=self._embed_fn,
                context=context,
                node_type=node_type,
                confidence=confidence,
                source=source,
                description=description,
                properties=properties,
            )
        if node_id is not None:
            _mark_dirty("knowledge_graph")
        return node_id

    def ingest_edge(
        self,
        subject: str,
        predicate: str,
        object: str,
        confidence: float = 0.5,
        source: str = "derived",
        evidence: Optional[List[str]] = None,
        context: Optional[str] = None,
        kind: str = "fact",
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
        provenance: Optional[Any] = None,
    ) -> Optional[str]:
        self._activate_region("knowledge_acquisition")
        if self._kg is None:
            return None
        from core.graph_ingestion import safe_add_edge

        with authorized_write():
            edge_id = safe_add_edge(
                self._kg,
                subject,
                object,
                predicate,
                embed_fn=self._embed_fn,
                context=context,
                confidence=confidence,
                source=source,
                evidence=evidence,
                kind=kind,
                premises=premises,
                rules=rules,
                provenance=provenance,
            )
        if edge_id is not None:
            _mark_dirty("knowledge_graph")
        return edge_id

    def ingest_fact(
        self,
        node_id: str,
        content: str,
        kind: str = "fact",
        confidence: float = 0.5,
        sources: Optional[List[Any]] = None,
        premises: Optional[List[str]] = None,
        rules: Optional[List[str]] = None,
    ) -> bool:
        if self._kg is None:
            return False
        from core.graph_ingestion import safe_add_fact

        with authorized_write():
            ok = safe_add_fact(
                self._kg,
                node_id,
                content,
                kind=kind,
                confidence=confidence,
                sources=sources,
                premises=premises,
                rules=rules,
            )
        if ok:
            _mark_dirty("knowledge_graph")
        return ok

    def consolidate_node(
        self,
        node: Any,
        reasoning_count: Optional[int] = None,
    ) -> None:
        """Recompute the consolidation score of a KG node (derived metric
        update, authorized write)."""
        if self._kg is None:
            return
        if self._semantic_learning is None:
            return
        if reasoning_count is None:
            try:
                reasoning_count = self._reasoning_memory.count_for(node.label)
            except Exception:
                reasoning_count = 0
        with authorized_write():
            try:
                self._semantic_learning.consolidation.update_node(
                    node, self._kg, reasoning_count=reasoning_count
                )
                _mark_dirty("knowledge_graph")
            except Exception:
                log.debug("KAE: consolidate_node failed", exc_info=True)

    def record_usage(self, node_id: str) -> None:
        """Register a usage tick on a KG node (telemetry, authorized)."""
        if self._kg is None:
            return
        with authorized_write():
            try:
                self._kg.record_usage(node_id)
            except Exception:
                log.debug("KAE: record_usage failed", exc_info=True)

    def register_source(self, node_id: str, source: str) -> bool:
        """Attach a provenance source to a KG node (authorized write)."""
        if self._kg is None:
            return False
        with authorized_write():
            try:
                return bool(self._kg.register_source(node_id, source))
            except Exception:
                log.debug("KAE: register_source failed", exc_info=True)
                return False

    def add_example(self, node_id: str, example: str) -> bool:
        """Attach an example to a KG node (authorized write)."""
        if self._kg is None:
            return False
        with authorized_write():
            try:
                return bool(self._kg.add_example(node_id, example))
            except Exception:
                log.debug("KAE: add_example failed", exc_info=True)
                return False

    def mark_verified(self, node_id: str) -> bool:
        """Mark a KG node as verified (authorized write)."""
        if self._kg is None:
            return False
        with authorized_write():
            try:
                return bool(self._kg.mark_verified(node_id))
            except Exception:
                log.debug("KAE: mark_verified failed", exc_info=True)
                return False

    def remove_node(self, node_id: str) -> bool:
        """Remove a KG node and its incident edges (authorized write)."""
        if self._kg is None:
            return False
        with authorized_write():
            ok = self._kg.remove_node(node_id)
        if ok:
            _mark_dirty("knowledge_graph")
        return ok

    def remove_edge(self, edge_id: str) -> bool:
        """Remove a KG edge (authorized write)."""
        if self._kg is None:
            return False
        with authorized_write():
            ok = self._kg.remove_edge(edge_id)
        if ok:
            _mark_dirty("knowledge_graph")
        return ok

    def _update_kg_confidence(
        self, subject: str, predicate: str, object: str, confidence: float
    ) -> None:
        if self._kg is None:
            return
        try:
            node = self._kg.find_node(subject)
            if node is None:
                return
            updated = False
            with authorized_write():
                for edge in getattr(self._kg, "edges", []) or []:
                    if str(getattr(edge, "source_id", "")) != node.id:
                        continue
                    if str(getattr(edge, "relation_type", "")) != predicate:
                        continue
                    target_label = self._node_label(edge)
                    if object and target_label.strip().lower() != object.strip().lower():
                        continue
                    edge.confidence = max(0.0, min(1.0, confidence))
                    updated = True
            if updated:
                _mark_dirty("knowledge_graph")
        except Exception:
            log.debug("KAE: kg confidence update failed", exc_info=True)

    # ── Read-only introspection ──

    def stats(self) -> Dict[str, Any]:
        return {
            "episodic": self.episodic.stats(),
            "candidates": self.candidates.stats(),
            "contradictions": self.candidates.contradiction_count(),
        }

    # ── F2 — Confidence semantics + observability ──

    def confidence_dimensions(self, candidate: CandidateKnowledge,
                              validation_confidence: float,
                              consolidated: bool = False) -> Dict[str, float]:
        """R4 — the five persisted confidence dimensions of a candidate.

        Each dimension measures a *distinct* source of strength so that the
        aggregate scalar is never the whole story (R10):
          * semantic          — extraction/relation-typing quality (linguistic
                                signal of the producer);
          * validation        — the validation-pipeline verdict score;
          * evidence          — independent corroboration (count × sources);
          * acquisition       — trust in the source channel (reliability);
          * consolidation     — strength of the KG write (set only when the
                                fact is consolidated, 0 otherwise).
        """
        semantic = _clamp(candidate.extraction_confidence, 0.0, 1.0)
        validation = _clamp(validation_confidence, 0.0, 1.0)
        evidence = _clamp(
            0.35 * min(1.0, len(candidate.evidence) / 3.0)
            + 0.65 * independent_sources_factor(candidate.independent_sources),
            0.0, 1.0,
        )
        acquisition = _clamp(candidate.source_reliability, 0.0, 1.0)
        consolidation = validation if consolidated else 0.0
        return {
            "semantic_confidence": round(semantic, 3),
            "validation_confidence": round(validation, 3),
            "evidence_confidence": round(evidence, 3),
            "acquisition_confidence": round(acquisition, 3),
            "consolidation_confidence": round(consolidation, 3),
        }

    def confidence_contract(self) -> Dict[str, Any]:
        """F2 — the documented confidence contract (read-only).

        Exposes the single, canonical semantics of confidence as enforced by
        the confidence model and the KAE pipeline. It documents the hard
        separations (confidence ≠ validation, ≠ verified, ≠ knowledge,
        ≠ provenance) and the prohibitions (a high confidence alone can
        never create consolidated knowledge, set verified=True, write the KG,
        or bypass Candidate → Validation → KAE).
        """
        from core.confidence_model import (
            CONFIDENCE_BANDS,
            CONFIDENCE_CONTRACT,
        )

        return {
            "contract": {k: dict(v) for k, v in CONFIDENCE_CONTRACT.items()},
            "bands": dict(CONFIDENCE_BANDS),
            "validation_threshold": self.VALIDATION_THRESHOLD,
            "quality_gate_threshold": self.QUALITY_GATE_THRESHOLD,
            "max_conflicts": self.MAX_CONFLICTS,
            "verified_producer": "KAE consolidation chain (authorized_write)",
            "write_gateway": "authorized_write -> safe_add_edge (KAE only)",
        }

    def _candidate_knowledge_state_hint(self, candidate: CandidateKnowledge) -> str:
        """F2 — read-only knowledge-state hint for a candidate.

        Reports the highest proven tier for the candidate's fact:
          * "consolidated"  — fact already present as a KG edge for this SPO
          * "validated"     — candidate validated by the KAE chain
          * "conflicting"   — candidate conflicts with consolidated knowledge
          * "rejected"      — candidate rejected by the validation pipeline
          * "obsolete"      — candidate superseded by a correction
          * "pending"       — not yet validated
        Only inspects the candidate and the KG; never mutates anything.
        """
        if candidate.state == STATE_VALIDATED:
            if self._kg is not None:
                node = None
                try:
                    node = self._kg.find_node(candidate.subject)
                except Exception:
                    node = None
                if node is not None:
                    for edge in getattr(self._kg, "edges", []) or []:
                        if str(getattr(edge, "source_id", "")) != node.id:
                            continue
                        if str(getattr(edge, "relation_type", "")) != candidate.predicate:
                            continue
                        if self._node_label(edge).strip().lower() == candidate.object.strip().lower():
                            return "consolidated"
            return "validated"
        if candidate.state == STATE_CONFLICTING:
            return "conflicting"
        if candidate.state == STATE_REJECTED:
            return "rejected"
        if candidate.state == STATE_OBSOLETE:
            return "obsolete"
        return "pending"

    def candidate_semantics(self, candidate_id: str) -> Optional[Dict[str, Any]]:
        """F2 — full observable semantics view of a candidate (read-only).

        Composes, for one candidate/knowledge entry, the dimensions that must
        stay distinguishable:

          confidence / source_reliability / evidence / validation outcome /
          contradiction state / provenance / knowledge state.

        Nothing is written here: the candidate, the KG and the memories are
        only read. The confidence is recomputed from the current evidence
        (source, extraction confidence, independent sources, age, consistency
        and open conflicts) exactly as the validation pipeline would, but the
        view NEVER acts as a write gate — it cannot set ``verified``, cannot
        consolidate and cannot bypass Candidate → Validation → KAE.
        """
        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            return None

        consistency, conflicts = self._consistency_check(candidate)
        contradiction_state = self._contradiction_state(candidate)
        return self.confidence_model.semantics(
            source=candidate.source,
            extraction_confidence=candidate.extraction_confidence,
            independent_sources=candidate.independent_sources,
            age_seconds=time.time() - float(candidate.created_at or time.time()),
            consistency_score=consistency,
            conflict_count=len(conflicts),
            source_reliability_value=candidate.source_reliability,
            evidence_count=len(candidate.evidence or []),
            provenance_count=len(candidate.provenance or []),
            validation_status=candidate.state,
            contradiction_state=contradiction_state,
            knowledge_state=self._candidate_knowledge_state_hint(candidate),
        ).to_dict()

    def _contradiction_state(self, candidate: CandidateKnowledge) -> Dict[str, Any]:
        """F2 — classified contradiction state of a candidate (read-only)."""
        records = list(candidate.contradictions or [])
        classifications: Dict[str, int] = {}
        for rec in records:
            cls = str(rec.get("classification", "unknown"))
            classifications[cls] = classifications.get(cls, 0) + 1
        return {
            "count": len(records),
            "classifications": classifications,
            "latest": dict(records[-1]) if records else None,
        }

    # ── F3 — Guided consolidation / obsolescence ──

    def _latest_contradiction_classification(
        self, candidate: CandidateKnowledge,
    ) -> Optional[str]:
        records = list(candidate.contradictions or [])
        if not records:
            return None
        return str(records[-1].get("classification") or "").lower() or None

    def _candidate_kg_verified(self, candidate: CandidateKnowledge) -> bool:
        """Whether the candidate's fact is already consolidated (edge present)."""
        if self._kg is None:
            return False
        node = None
        try:
            node = self._kg.find_node(candidate.subject)
        except Exception:
            node = None
        if node is None:
            return False
        for edge in getattr(self._kg, "edges", []) or []:
            if str(getattr(edge, "source_id", "")) != node.id:
                continue
            if str(getattr(edge, "relation_type", "")) != candidate.predicate:
                continue
            if self._node_label(edge).strip().lower() == candidate.object.strip().lower():
                return True
        return False

    def consolidation_contract(self) -> Dict[str, Any]:
        """F3 — the documented consolidation contract (read-only)."""
        from core.consolidation_controller import CONSOLIDATION_CONTRACT
        return {
            "contract": {k: dict(v) for k, v in CONSOLIDATION_CONTRACT.items()},
            "write_gateway": (
                "KAE guided_consolidation / guided_obsolete -> authorized_write "
                "-> safe_add_edge / safe_mark_edge_obsolete"
            ),
            "chain": [
                "validated",
                "provenance",
                "contradiction_classified",
                "confidence_interpreted",
                "kg_authorized",
                "knowledge_state_gate",
            ],
        }

    def consolidation_decision(self, candidate_id: str) -> Optional[Dict[str, Any]]:
        """F3 — guided decision for a candidate (READ-ONLY).

        Composes the full proven chain (validation, provenance, contradiction
        classification, confidence interpretation, KG authorization, knowledge
        state gate) into a `ConsolidationDecision`. Never mutates anything.
        """
        from core.consolidation_controller import GuidedConsolidation

        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            return GuidedConsolidation.decide(
                candidate_id, state="missing",
                kg_authorized=is_write_authorized(),
            ).to_dict()

        kg_verified = self._candidate_kg_verified(candidate)
        classification = self._latest_contradiction_classification(candidate)
        has_provenance = bool(candidate.provenance or candidate.evidence)
        decision = GuidedConsolidation.decide(
            candidate_id=candidate_id,
            state=candidate.state,
            has_provenance=has_provenance,
            contradiction_classification=classification,
            confidence_interpreted=(
                candidate.state == STATE_VALIDATED
                or classification is not None
                or candidate.confidence > 0.0
            ),
            kg_authorized=is_write_authorized(),
            knowledge_state_gate=(
                kg_verified or candidate.state == STATE_VALIDATED
            ),
            edge_exists=kg_verified,
            obsolete_edge_id=GuidedConsolidation.find_conflicting_edge(
                self._kg, candidate
            ),
            superseded_edge_id=GuidedConsolidation.find_edge_for_candidate(
                self._kg, candidate
            ),
        )
        return decision.to_dict()

    def guided_consolidation(self, candidate_id: str) -> Dict[str, Any]:
        """F3 — apply a guided consolidation for a validated candidate.

        MUTATING, idempotent and recoverable. Steps (all inside KAE):
          1. recompute the read-only decision;
          2. if action requires it, mark the superseded edge obsolete
             (safe_mark_edge_obsolete inside authorized_write);
          3. consolidate the new edge (existing _consolidate path);
          4. mark the old candidate obsolete (store-level lifecycle).

        A blocked action is reported WITHOUT any mutation. A failed step
        raises, leaving no silent partial state.
        """
        from core.consolidation_controller import GuidedConsolidation

        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            return {
                "status": "blocked", "candidate_id": candidate_id,
                "reason": "candidate not found", "action": "blocked",
            }

        kg_verified = self._candidate_kg_verified(candidate)
        classification = self._latest_contradiction_classification(candidate)
        has_provenance = bool(candidate.provenance or candidate.evidence)
        decision = GuidedConsolidation.decide(
            candidate_id=candidate_id,
            state=candidate.state,
            has_provenance=has_provenance,
            contradiction_classification=classification,
            confidence_interpreted=True,
            kg_authorized=True,
            knowledge_state_gate=True,
            edge_exists=kg_verified,
            obsolete_edge_id=GuidedConsolidation.find_conflicting_edge(
                self._kg, candidate
            ),
            superseded_edge_id=GuidedConsolidation.find_edge_for_candidate(
                self._kg, candidate
            ),
        )

        if decision.action in ("blocked", "irrelevant"):
            if (
                decision.action == "blocked"
                and self._conflict_lifecycle is not None
                and candidate.subject and candidate.predicate
            ):
                try:
                    self._conflict_lifecycle.block(
                        subject=candidate.subject,
                        predicate=candidate.predicate,
                        reason=(
                            "no safe consolidation action for this contradiction "
                            "(CONTRADICT / tie is never silently arbitrated)"
                        ),
                    )
                except Exception:
                    log.debug("KAE: conflict lifecycle block failed", exc_info=True)
            return {
                "status": "blocked", "candidate_id": candidate_id,
                "action": decision.action,
                "reason": decision.reason,
                "chain_proof": decision.chain_proof,
            }
        if decision.action == "confirm":
            return {
                "status": "already_consolidated",
                "candidate_id": candidate_id,
                "action": "confirm",
                "reason": decision.reason,
                "edge_id": decision.superseded_edge_id,
            }

        # F4: capture the cognitive version BEFORE any mutation.
        prev_version = self._evolution_version()

        # Obsolescence of the superseded edge first (recoverable order:
        # consolidate new, then obsolete old). Only corrective actions mark
        # the old edge obsolete; EXTEND preserves it.
        superseded_edge_id = decision.obsolete_edge_id
        if (
            superseded_edge_id
            and decision.action in ("correct", "update", "obsolete")
            and not self._kg.is_edge_obsolete(superseded_edge_id)
        ):
            from core.graph_ingestion import safe_mark_edge_obsolete
            with authorized_write():
                marked = safe_mark_edge_obsolete(
                    self._kg,
                    superseded_edge_id,
                    reason=f"{decision.action}: candidate {candidate_id} supersedes",
                    superseded_by=None,
                )
            if not marked:
                raise RuntimeError(
                    f"F3: obsolescence of {superseded_edge_id} failed"
                )
            self._notify_lineage("obsoleted", candidate, superseded_edge_id)

        # Consolidate the new edge via the canonical path.
        final_conf = (
            float(candidate.confidence)
            if candidate.confidence and candidate.confidence > 0.0
            else 0.0
        )
        consolidated = False
        if not kg_verified:
            with authorized_write():
                consolidated = self._consolidate(candidate, final_conf)
        else:
            consolidated = True

        if not consolidated:
            raise RuntimeError(
                f"F3: consolidation of candidate {candidate_id} failed"
            )

        new_edge_id = GuidedConsolidation.find_edge_for_candidate(
            self._kg, candidate
        )

        # Link lineage: the new edge records the obsolescence of the old.
        if superseded_edge_id and new_edge_id:
            edge = next(
                (e for e in self._kg.edges if e.id == new_edge_id), None
            )
            if edge is not None and not edge.obsolete:
                lineage = edge.metadata.setdefault("lineage", [])
                lineage.append({
                    "type": "supersedes",
                    "obsoleted_edge_id": superseded_edge_id,
                    "timestamp": time.time(),
                    "candidate_id": candidate_id,
                })
                _mark_dirty("knowledge_graph")

        # Candidate lifecycle: superseded -> obsolete (store-level, not KG).
        if superseded_edge_id and candidate.state in (
            STATE_VALIDATED, STATE_CONFLICTING,
        ):
            try:
                self.candidates.mark_obsolete(candidate.predicate, candidate.subject)
                _mark_dirty("candidates")
            except Exception:
                log.debug("F3: candidate mark_obsolete failed", exc_info=True)

        # F4: record the state transition AFTER the successful mutation.
        self._record_evolution(
            event_type=decision.action,
            candidate=candidate,
            previous_version=prev_version,
            affected_edge_ids=([new_edge_id] if new_edge_id else []),
            obsoleted_edge_ids=([superseded_edge_id] if superseded_edge_id else []),
            action=decision.action,
            trigger=candidate_id,
        )

        # Conflict lifecycle: a realized supersession closes the open
        # contradiction as SUPERSEDED with the concrete KG edge ids so the
        # whole transition stays auditable (old edge obsolete + new edge).
        if (
            self._conflict_lifecycle is not None
            and decision.action in ("correct", "update", "obsolete")
            and candidate.subject and candidate.predicate
        ):
            try:
                self._conflict_lifecycle.supersede(
                    subject=candidate.subject,
                    predicate=candidate.predicate,
                    superseded_edge_id=superseded_edge_id,
                    new_edge_id=new_edge_id,
                    reason=(f"{decision.action}: candidate {candidate_id} supersedes"),
                )
            except Exception:
                log.debug("KAE: conflict lifecycle supersede failed", exc_info=True)

        return {
            "status": "consolidated",
            "candidate_id": candidate_id,
            "action": decision.action,
            "reason": decision.reason,
            "chain_proof": decision.chain_proof,
            "superseded_edge_id": superseded_edge_id,
            "edge_id": new_edge_id,
        }

    def guided_obsolete(self, candidate_id: str) -> Dict[str, Any]:
        """F3 — mark obsolete the consolidated edge of a validated candidate.

        MUTATING, idempotent. Requires the candidate to be validated and its
        edge present; otherwise reports blocked without mutation.
        """
        from core.consolidation_controller import GuidedConsolidation

        candidate = self.candidates.get(candidate_id)
        if candidate is None:
            return {
                "status": "blocked", "candidate_id": candidate_id,
                "reason": "candidate not found", "action": "obsolete",
            }
        edge_id = GuidedConsolidation.find_edge_for_candidate(self._kg, candidate)
        if edge_id is None:
            return {
                "status": "blocked", "candidate_id": candidate_id,
                "reason": "no consolidated edge for candidate", "action": "obsolete",
            }
        if self._kg.is_edge_obsolete(edge_id):
            return {
                "status": "already_obsolete", "candidate_id": candidate_id,
                "action": "obsolete", "edge_id": edge_id,
            }
        from core.graph_ingestion import safe_mark_edge_obsolete
        prev_version = self._evolution_version()
        with authorized_write():
            marked = safe_mark_edge_obsolete(
                self._kg,
                edge_id,
                reason=f"guided_obsolete: candidate {candidate_id}",
            )
        if not marked:
            raise RuntimeError(f"F3: obsolescence of {edge_id} failed")
        _mark_dirty("knowledge_graph")
        # F4: record the state transition AFTER the successful mutation.
        self._record_evolution(
            event_type="obsolete",
            candidate=candidate,
            previous_version=prev_version,
            obsoleted_edge_ids=[edge_id],
            action="obsolete",
            trigger=candidate_id,
        )
        if (
            self._conflict_lifecycle is not None
            and candidate.subject and candidate.predicate
        ):
            try:
                self._conflict_lifecycle.resolve(
                    subject=candidate.subject,
                    predicate=candidate.predicate,
                    superseded_edge_id=edge_id,
                    reason=f"guided_obsolete: candidate {candidate_id}",
                )
            except Exception:
                log.debug("KAE: conflict lifecycle resolve failed", exc_info=True)
        return {
            "status": "obsoleted",
            "candidate_id": candidate_id,
            "action": "obsolete",
            "edge_id": edge_id,
        }
