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
import re
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from core.candidate_knowledge import (
    STATE_CONFLICTING,
    STATE_PENDING,
    STATE_REJECTED,
    STATE_VALIDATED,
    CandidateKnowledge,
    CandidateKnowledgeStore,
)
from core.confidence_model import ConfidenceModel
from core.episodic_memory import EpisodicEvent, EpisodicMemory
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


def _mark_dirty(module_key: str) -> None:
    try:
        from core.persistence import mark_dirty
        mark_dirty(module_key)
    except Exception:
        pass


# ── Write authorization (cognitive invariant) ──────────────────────────────
# The Knowledge Graph write guard permits a mutation only while this
# context is active: i.e. only the Knowledge Acquisition Engine (and the
# state-restore path) may modify the shared semantic memory.

_write_auth = threading.local()


def is_write_authorized() -> bool:
    """Guard callback for EnhancedKnowledgeGraph.set_write_guard."""
    return bool(getattr(_write_auth, "active", False))


@contextlib.contextmanager
def authorized_write() -> Iterator[None]:
    """Context under which KG mutations are permitted."""
    previous = getattr(_write_auth, "active", False)
    _write_auth.active = True
    try:
        yield
    finally:
        _write_auth.active = previous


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
        except Exception:
            pass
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
                subject[:30], predicate[:30], object[:30],
            )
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

        now = time.time()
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
        parts = self._split_triple(statement)
        if parts is not None:
            return self.submit_candidate(
                parts[0], parts[1], parts[2],
                source=source, extraction_confidence=extraction_confidence,
                context=context,
            )
        candidate = CandidateKnowledge(
            subject=statement[:120],
            predicate="has_statement",
            object=statement[:400],
            source=source,
            extraction_confidence=max(0.0, min(1.0, extraction_confidence)),
            context=context,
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
            self._consolidate(candidate, result.final_confidence)
            self.candidates.update_state(
                candidate_id, STATE_VALIDATED,
                reason="validated by Knowledge Acquisition Engine",
                confidence=result.final_confidence,
            )
            return STATE_VALIDATED
        if result.status == STATUS_CONFLICTING:
            self.candidates.update_state(
                candidate_id, STATE_CONFLICTING,
                reason=result.rejection_reason or "conflicts with consolidated knowledge",
                confidence=result.final_confidence,
            )
            return STATE_CONFLICTING
        if result.status == STATUS_PENDING:
            return STATE_PENDING
        if result.status == STATUS_REJECTED:
            self.candidates.update_state(
                candidate_id, STATE_REJECTED,
                reason=result.rejection_reason or "rejected by validation pipeline",
                confidence=result.final_confidence,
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

    def _consistency_check(
        self, candidate: CandidateKnowledge
    ) -> Tuple[float, List[str]]:
        """Compare candidate against consolidated knowledge.

        Returns (consistency_score, conflicting_relations).
        """
        if self._kg is None:
            return 1.0, []
        conflicts: List[str] = []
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
                target_label = self._node_label(edge)
                if not target_label:
                    continue
                same = target_label.strip().lower() == candidate.object.strip().lower()
                if not same:
                    conflicts.append(
                        f"{candidate.subject} -{candidate.predicate}- {target_label}"
                    )
            if conflicts:
                consistency = 0.15
            else:
                consistency = 1.0
        else:
            consistency = 1.0
        return consistency, conflicts

    def _node_label(self, edge: Any) -> str:
        try:
            node = self._kg.nodes.get(getattr(edge, "target_id", ""))
            return str(getattr(node, "label", "") or "")
        except Exception:
            return ""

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
                    rules=[f"validated:{candidate.id}"] if candidate.id else None,
                    provenance=candidate.provenance[0] if candidate.provenance else None,
                )
            if edge_id is None:
                log.debug("KAE: consolidation rejected '%s %s %s'",
                          candidate.subject, candidate.predicate, candidate.object)
                return False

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
            return True
        except Exception:
            log.exception("KAE: consolidation failed")
            return False

    def _reasoning_count(self, concept: str) -> int:
        try:
            if self._reasoning_memory is not None:
                return self._reasoning_memory.count_for(concept)
        except Exception:
            pass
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
        }
