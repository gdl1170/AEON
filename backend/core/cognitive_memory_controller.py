from __future__ import annotations

import logging
import re
import time
import uuid
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from core.cognitive.abstention import prefer_nominal_topic
from core.cognitive_memory_router import CognitiveMemoryRouter
from core.cognitive_time_relations import CognitiveTimeRelations
from core.error_handling import log_silent_error
from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.memory_maturation import MemoryMaturation, MemoryMaturationLedger
from core.experience_engine import ExperienceEngine
from core.knowledge_validation import KnowledgeValidationEngine
from core.memory_consolidation_router import MemoryConsolidationRouter
from core.ontology_engine import OntologyEngine
from core.procedural_memory import ProceduralMemory
from models.cmc_models import (
    CMCMetrics,
    ConflictRecord,
    ConflictResolutionType,
    EpistemicStatus,
    KnowledgeGapResult,
    KnowledgeOperation,
    KnowledgeStatus,
    MemoryActivationState,
    MemoryEntry,
    MemoryType,
    SourceProvenance,
    ValidationResult,
    WorkingMemorySlot,
)

log = logging.getLogger("aeon.cmc")


class CognitiveMemoryController:
    def __init__(
        self,
        memory: EvolutionaryMemory,
        ontology: OntologyEngine,
        procedural_memory: ProceduralMemory,
        experience_engine: ExperienceEngine,
        knowledge_validation: KnowledgeValidationEngine,
        embed_fn: Optional[Callable] = None,
        memory_router: Optional[CognitiveMemoryRouter] = None,
        memory_promotion_router: Optional[MemoryConsolidationRouter] = None,
    ):
        self._memory = memory
        self._ontology = ontology
        self._procedural = procedural_memory
        self._experience = experience_engine
        self._validation = knowledge_validation
        self._embed_fn = embed_fn or (lambda x: np.zeros(384))

        self.metrics = CMCMetrics()

        self._working_memory: Dict[str, WorkingMemorySlot] = {}
        self._episodic_store: Dict[str, MemoryEntry] = {}
        self._semantic_store: Dict[str, MemoryEntry] = {}
        self._concept_store: Dict[str, MemoryEntry] = {}
        self._provenance: Dict[str, SourceProvenance] = {}
        self._conflicts: List[ConflictRecord] = []
        self._operation_log: List[Dict] = []

        self._event_callbacks: Dict[str, List[Callable]] = defaultdict(list)

        self._max_working_slots = 20
        self._memory_first_threshold = 0.6
        self._decay_check_interval = 0
        self._decay_counter = 0

        # ── Temporal memory configuration (section 4/13/15) ──
        self._latent_access_penalty = 0.35
        self._decay_to_latent_threshold = 0.3
        self._forget_demotes_to_latent = True
        self._reactivation_events: List[Dict] = []

        # ── Rich temporal relations + per-concept understanding (12/14) ──
        self.time_relations = CognitiveTimeRelations()

        # ── FASE 5.12: flag-protected consolidation router. OFF → legacy
        # byte-identico; ON → consolidazione solo con catena validata. ──
        self._memory_router = memory_router or CognitiveMemoryRouter()
        self._consolidation_evidence: Dict[str, Any] = {}

        # ── FASE 5.15: flag-protected memory promotion authority router. OFF →
        # legacy byte-identico; ON → promozione a consolidated/verified solo
        # con catena verificata completa (candidate → VALIDATED → KAE → KG →
        # KnowledgeState). Mai lanci, mai perdita, mai cancellazione. ──
        self._memory_promotion_router = memory_promotion_router or MemoryConsolidationRouter()
        self._promotion_evidence: Dict[str, Any] = {}

        # ── F5: observable memory maturation (read-only on KG / candidates /
        # KnowledgeState / evolution). Memory maturation ≠ knowledge creation. ──
        self._maturation = MemoryMaturation(
            ledger=MemoryMaturationLedger(),
        )

    def set_promotion_evidence(self, **evidence: Any) -> None:
        """Additive hook: fornisce la catena verificata (candidate_id,
        validation_result, provenance, kg_verified, knowledge_state_updated,
        kae_consolidation) usata dal router FASE 5.15 per decidere la
        promozione a memoria consolidata / verificata."""
        self._promotion_evidence = dict(evidence)

    def clear_promotion_evidence(self) -> None:
        self._promotion_evidence = {}

    def set_consolidation_evidence(self, **evidence: Any) -> None:
        """Additive hook: fornisce la catena verificata (candidate_id,
        validation_result, provenance, kg_verified, knowledge_state_updated)
        usata dal router per decidere la consolidazione."""
        self._consolidation_evidence = dict(evidence)

    def clear_consolidation_evidence(self) -> None:
        self._consolidation_evidence = {}

    def on(self, event: str, callback: Callable) -> None:
        self._event_callbacks[event].append(callback)

    def _emit(self, event: str, data: Optional[Dict] = None) -> None:
        for cb in self._event_callbacks.get(event, []):
            try:
                cb(data or {})
            except Exception:
                log.exception(f"CMC event callback failed for {event}")

    # ═══════════════════════════════════════════════════
    #  MEMORY FIRST PRINCIPLE — Core query pipeline
    # ═══════════════════════════════════════════════════

    def query(self, query_text: str, query_embedding: np.ndarray,
              context: Optional[Dict] = None, top_k: int = 5) -> Dict:
        self.metrics.query_count += 1
        context = context or {}
        query_id = uuid.uuid4().hex[:12]

        activated = self.activate(query_text, query_embedding, top_k)

        score = self._evaluate_knowledge_sufficiency(query_text, query_embedding, activated, context)

        result = {
            "query_id": query_id,
            "query": query_text[:200],
            "knowledge_score": round(float(score), 4),
            "memory_first": score >= self._memory_first_threshold,
            "activated_memories": activated[:5],
            "gap_analysis": None,
            "needs_external_retrieval": score < self._memory_first_threshold,
        }

        if score < self._memory_first_threshold:
            gap = self.detect_gaps(query_text, query_embedding, activated)
            result["gap_analysis"] = gap.to_dict() if gap else None
            self.metrics.external_retrievals += 1
            result["recommended_action"] = gap.recommended_action if gap else "external_search"
        else:
            self.metrics.memory_first_hits += 1

        self._record_operation("query", query_id, {
            "knowledge_score": score,
            "memory_first": result["memory_first"],
            "activated_count": len(activated),
        })

        self._emit("MemoryActivated", {"query_id": query_id, "hits": len(activated)})
        return result

    def _evaluate_knowledge_sufficiency(self, query_text: str,
                                         query_embedding: np.ndarray,
                                         activated: List[Dict],
                                         context: Dict) -> float:
        if not activated:
            return 0.0

        coverage = len(activated) / 5.0
        avg_confidence = float(np.mean([a.get("confidence", 0.5) for a in activated])) if activated else 0.0
        avg_relevance = float(np.mean([a.get("relevance", 0.5) for a in activated])) if activated else 0.0
        coverage = min(1.0, coverage)
        score = coverage * avg_confidence * avg_relevance
        return min(1.0, score)

    # ═══════════════════════════════════════════════════
    #  MEMORY ACTIVATION
    # ═══════════════════════════════════════════════════

    def activate(self, query_text: str, query_embedding: np.ndarray,
                 top_k: int = 5, include_latent: bool = True) -> List[Dict]:
        results = []

        for store, mtype in [
            (self._semantic_store, MemoryType.SEMANTIC),
            (self._episodic_store, MemoryType.EPISODIC),
            (self._concept_store, MemoryType.CONCEPT),
        ]:
            for entry in store.values():
                if not include_latent and entry.activation_state in (
                    MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
                ):
                    continue
                sim = self._compute_relevance(query_text, entry)
                if sim > 0.3:
                    if entry.activation_state in (
                        MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
                    ):
                        sim *= (1.0 - self._latent_access_penalty)
                        self.reactivate(entry.entry_id, reason="query_activation")
                    else:
                        entry.last_accessed = time.time()
                        entry.access_count += 1
                    results.append({
                        "entry_id": entry.entry_id,
                        "content": entry.content[:200],
                        "memory_type": mtype.value,
                        "confidence": entry.confidence,
                        "importance": entry.importance,
                        "relevance": sim,
                        "status": entry.status.value,
                        "activation_state": entry.activation_state.value,
                    })

        try:
            mem_items = self._memory.retrieve(query_embedding, top_k=top_k)
            for item in mem_items:
                if hasattr(item, "content") and item.content:
                    sim = self._embedding_similarity(query_embedding, getattr(item, "embedding", query_embedding))
                    results.append({
                        "entry_id": getattr(item, "id", "")[:12],
                        "content": item.content[:200],
                        "memory_type": MemoryType.EPISODIC.value,
                        "confidence": getattr(item, "confidence", 0.5),
                        "importance": 0.5,
                        "relevance": float(sim),
                        "status": (
                            KnowledgeStatus.VALIDATED.value
                            if getattr(item, "verified", False)
                            else KnowledgeStatus.UNCERTAIN.value
                        ),
                    })
        except Exception as e:
            log_silent_error("cognitive_memory_controller.retrieval", "memory", exc=e)

        results.sort(key=lambda r: r["relevance"] * r["confidence"], reverse=True)
        top = results[:top_k]
        self._emit("KnowledgeRetrieved", {"results": len(top)})
        return top

    def _compute_relevance(self, query_text: str, entry: MemoryEntry) -> float:
        q_words = set(query_text.lower().split())
        e_words = set(entry.content.lower().split())
        if not q_words or not e_words:
            return 0.0
        overlap = q_words & e_words
        score = len(overlap) / max(len(q_words), len(e_words))
        score = score * (1.0 + entry.importance) / 2.0
        return min(1.0, score * 1.5)

    def _embedding_similarity(self, a: np.ndarray, b: np.ndarray) -> float:
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a < 1e-8 or norm_b < 1e-8:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    # ═══════════════════════════════════════════════════
    #  WORKING MEMORY
    # ═══════════════════════════════════════════════════

    def working_set(self, content: str, context: str = "",
                    confidence: float = 0.5, ttl: float = 300.0) -> str:
        self._expire_working_slots()
        if len(self._working_memory) >= self._max_working_slots:
            oldest = min(self._working_memory.values(), key=lambda s: s.created_at)
            del self._working_memory[oldest.slot_id]

        sid = uuid.uuid4().hex[:12]
        slot = WorkingMemorySlot(
            slot_id=sid, content=content, context=context,
            confidence=confidence, ttl=ttl,
        )
        self._working_memory[sid] = slot
        self.metrics.working_slots = len(self._working_memory)
        return sid

    def working_get(self, slot_id: str) -> Optional[Dict]:
        slot = self._working_memory.get(slot_id)
        if slot and slot.is_expired():
            del self._working_memory[slot_id]
            return None
        return slot.to_dict() if slot else None

    def working_clear(self) -> int:
        count = len(self._working_memory)
        self._working_memory.clear()
        self.metrics.working_slots = 0
        return count

    def working_list(self) -> List[Dict]:
        self._expire_working_slots()
        return [s.to_dict() for s in self._working_memory.values()]

    def _expire_working_slots(self) -> None:
        expired = [sid for sid, s in self._working_memory.items() if s.is_expired()]
        for sid in expired:
            del self._working_memory[sid]

    # ═══════════════════════════════════════════════════
    #  STORE — With provenance
    # ═══════════════════════════════════════════════════

    def store(self, content: str, memory_type: MemoryType = MemoryType.SEMANTIC,
              confidence: float = 0.5, importance: float = 0.5,
              source_type: str = "", source_location: str = "",
              relations: Optional[List[str]] = None,
              origin_question: str = "", context: str = "") -> MemoryEntry:
        eid = uuid.uuid4().hex[:16]

        provenance = SourceProvenance(
            source_id=f"src_{uuid.uuid4().hex[:8]}",
            source_type=source_type or memory_type.value,
            original_location=source_location,
            timestamp=time.time(),
            reliability=confidence * 0.8 + 0.1,
        )
        self._provenance[provenance.source_id] = provenance

        entry = MemoryEntry(
            entry_id=eid,
            content=content,
            memory_type=memory_type,
            confidence=confidence,
            importance=importance,
            status=KnowledgeStatus.UNCERTAIN,
            source=provenance,
            relations=relations or [],
            origin_question=origin_question,
            contexts=[context] if context else [],
        )

        target = {
            MemoryType.SEMANTIC: self._semantic_store,
            MemoryType.EPISODIC: self._episodic_store,
            MemoryType.CONCEPT: self._concept_store,
        }.get(memory_type)

        if target is not None:
            target[eid] = entry
            self.time_relations.record(entry, context=context)
            self._update_counts()
        else:
            try:
                item = KnowledgeItem(
                    id=eid, content=content,
                    embedding=self._embed_fn(content),
                    confidence=confidence,
                    creation_time=time.time(), last_access=time.time(),
                    access_count=1, source=source_type or memory_type.value,
                    verified=confidence > 0.7,
                )
                decision = self._memory_router.store_item(
                    memory=self._memory,
                    item=item,
                    confidence=confidence,
                    **self._consolidation_evidence,
                )
                if self._memory_router.is_enabled() and not decision["allowed"]:
                    entry.metadata["consolidation_blocked"] = decision["block_reason"]
                promo = self._memory_promotion_router.promotion_allowed(
                    **self._promotion_evidence,
                    confidence=confidence,
                )
                if self._memory_promotion_router.is_enabled() and not promo.allowed:
                    entry.metadata["promotion_blocked"] = promo.block_reason
            except Exception as e:
                log_silent_error("cognitive_memory_controller.consolidation", "memory", exc=e)

        self._emit("MemoryUpdated", {"entry_id": eid, "type": memory_type.value})
        self._record_operation("store", eid, {"type": memory_type.value, "confidence": confidence})
        # F5: observable maturation — a stored item becomes ACTIVE.
        self._maturation.note(
            entry, trigger="creation",
            provenance=getattr(provenance, "source_id", "") or "",
            metadata={"store": memory_type.value},
        )
        self._mark_dirty()
        return entry

    def _update_counts(self) -> None:
        self.metrics.semantic_count = len(self._semantic_store)
        self.metrics.episodic_count = len(self._episodic_store)
        self.metrics.concept_count = len(self._concept_store)
        self.metrics.total_entries = (
            self.metrics.semantic_count + self.metrics.episodic_count +
            self.metrics.concept_count + self.metrics.working_slots
        )
        latent = 0
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            latent += sum(
                1 for e in store.values()
                if e.activation_state in (MemoryActivationState.LATENT, MemoryActivationState.INACTIVE)
            )
        self.metrics.latent_entries = latent

    # ═══════════════════════════════════════════════════
    #  EPISTEMIC CLASSIFICATION (section 10)
    # ═══════════════════════════════════════════════════

    def store_epistemic(self, content: str, memory_type: MemoryType = MemoryType.SEMANTIC,
                        confidence: float = 0.5, importance: float = 0.5,
                        source_type: str = "user", source_location: str = "",
                        origin_question: str = "", context: str = "",
                        epistemic_status: Optional[EpistemicStatus] = None) -> Dict:
        """Stores a user statement together with its epistemic classification.
        Returns whether a confirmation should be requested from the user."""
        status = epistemic_status or EpistemicStatus.UNVERIFIED
        if EpistemicStatus.requires_confirmation(status):
            self.metrics.confirmations_requested += 1
        self.metrics.epistemic_classifications += 1

        entry = self.store(
            content, memory_type, confidence, importance,
            source_type=source_type, source_location=source_location,
            origin_question=origin_question, context=context,
        )
        entry.metadata["epistemic_status"] = status.value
        entry.metadata["epistemic_kind"] = status.to_epistemic_kind().value
        if status == EpistemicStatus.VERIFIED and confidence > 0.6:
            entry.status = KnowledgeStatus.VALIDATED

        return {
            "entry_id": entry.entry_id,
            "epistemic_status": status.value,
            "epistemic_kind": status.to_epistemic_kind().value,
            "requires_confirmation": EpistemicStatus.requires_confirmation(status),
            "stored": True,
        }

    def add_context(self, entry_id: str, context: str) -> bool:
        """Tracks an additional context in which a memory was observed."""
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry:
                if context and context not in entry.contexts:
                    entry.contexts.append(context)
                    entry.last_accessed = time.time()
                return True
        return False

    # ═══════════════════════════════════════════════════
    #  RETRIEVE
    # ═══════════════════════════════════════════════════

    def retrieve(self, query_text: str, memory_type: Optional[MemoryType] = None,
                 top_k: int = 10, min_confidence: float = 0.0,
                 include_latent: bool = True) -> List[Dict]:
        results = []
        stores = {
            MemoryType.SEMANTIC: self._semantic_store,
            MemoryType.EPISODIC: self._episodic_store,
            MemoryType.CONCEPT: self._concept_store,
        }

        if memory_type:
            stores = {memory_type: stores.get(memory_type, {})}

        for mtype, store in stores.items():
            for entry in store.values():
                if entry.confidence < min_confidence:
                    continue
                if not include_latent and entry.activation_state in (
                    MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
                ):
                    continue
                relevance = self._compute_relevance(query_text, entry)
                if relevance > 0.2:
                    latent = entry.activation_state in (
                        MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
                    )
                    if latent:
                        relevance *= (1.0 - self._latent_access_penalty)
                        self.reactivate(entry.entry_id, reason="retrieval_activation")
                    else:
                        entry.last_accessed = time.time()
                        entry.access_count += 1
                    d = entry.to_dict()
                    d["relevance"] = round(float(relevance), 4)
                    results.append(d)

        results.sort(key=lambda r: r.get("relevance", 0) * r.get("confidence", 0), reverse=True)
        return results[:top_k]

    # ═══════════════════════════════════════════════════
    #  GAP DETECTION ENGINE
    # ═══════════════════════════════════════════════════

    def detect_gaps(self, query_text: str, query_embedding: np.ndarray,
                    activated: Optional[List[Dict]] = None) -> Optional[KnowledgeGapResult]:
        if activated is None:
            activated = self.activate(query_text, query_embedding)

        gap_id = uuid.uuid4().hex[:12]
        result = KnowledgeGapResult(gap_id=gap_id)

        coverage = len(activated) / 5.0
        avg_conf = float(np.mean([a.get("confidence", 0.5) for a in activated])) if activated else 0.0
        avg_rel = float(np.mean([a.get("relevance", 0.5) for a in activated])) if activated else 0.0
        result.knowledge_score = min(1.0, coverage * avg_conf * avg_rel * 1.5)

        if activated:
            for a in activated:
                if a.get("confidence", 1.0) < 0.4:
                    result.low_confidence_areas.append(a.get("content", "")[:80])
        else:
            result.missing_information = [query_text[:100]]

        if result.knowledge_score < 0.6:
            missing = self._identify_missing_concepts(query_text)
            result.missing_information.extend(missing[:5])

        for c in self._conflicts:
            if c.resolution is None:
                result.contradictions.append(c.to_dict())

        if self._has_obsolete_knowledge(query_text):
            result.obsolete_knowledge.append(query_text[:80])

        if result.knowledge_score >= 0.6:
            result.recommended_action = "internal_reasoning"
        elif result.missing_information:
            result.recommended_action = "external_search"
        elif result.low_confidence_areas:
            result.recommended_action = "deepen_knowledge"
        elif result.contradictions:
            result.recommended_action = "resolve_contradictions"
        else:
            result.recommended_action = "external_search"

        if result.knowledge_score < 0.6:
            self._emit("KnowledgeGapDetected", {
                "gap_id": gap_id,
                "score": result.knowledge_score,
                "action": result.recommended_action,
            })

        return result

    def _identify_missing_concepts(self, query_text: str) -> List[str]:
        try:
            topics = prefer_nominal_topic([], re.findall(r"\w+", query_text), query_text)
            return [t for t in topics if not self._ontology.find_node(t)]
        except Exception as e:
            log_silent_error("cognitive_memory_controller.entity_extraction", "memory", exc=e)
        return []

    def _has_obsolete_knowledge(self, query_text: str) -> bool:
        for entry in list(self._semantic_store.values()) + list(self._episodic_store.values()):
            if entry.status == KnowledgeStatus.DEPRECATED:
                q_words = set(query_text.lower().split())
                e_words = set(entry.content.lower().split())
                if q_words & e_words:
                    return True
        return False

    # ═══════════════════════════════════════════════════
    #  VALIDATION ENGINE
    # ═══════════════════════════════════════════════════

    def validate(self, content: str, source_type: str = "",
                 confidence: float = 0.5, source_location: str = "") -> ValidationResult:
        self.metrics.validations_performed += 1
        conflicts = []
        updated = []

        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            for eid, entry in store.items():
                conflict = self._detect_conflict(content, entry)
                if conflict:
                    conflicts.append(conflict)
                    self._conflicts.append(conflict)
                    self.metrics.conflicts_detected += 1

        if not conflicts and confidence > 0.6:
            entry = self.store(content, MemoryType.SEMANTIC, confidence,
                               source_type=source_type, source_location=source_location)
            updated.append(entry.entry_id)
            entry.status = KnowledgeStatus.VALIDATED
            self._emit("KnowledgeValidated", {"entry_id": entry.entry_id})
            return ValidationResult(
                operation=KnowledgeOperation.CONFIRM,
                confidence=confidence,
                updated_entries=[entry.entry_id],
            )

        if conflicts:
            for conflict in conflicts:
                conflict.resolution = ConflictResolutionType.CREATE_HYPOTHESIS
                conflict.resolved_at = time.time()

            hyp = self.store(
                content, MemoryType.SEMANTIC, confidence * 0.5,
                source_type=source_type, source_location=source_location,
            )
            hyp.status = KnowledgeStatus.HYPOTHESIS
            return ValidationResult(
                operation=KnowledgeOperation.CREATE_HYPOTHESIS,
                confidence=confidence * 0.5,
                conflicts=conflicts,
                new_hypotheses=[hyp.entry_id],
            )

        return ValidationResult(
            operation=KnowledgeOperation.CREATE_HYPOTHESIS,
            confidence=confidence * 0.3,
            status="low_confidence",
        )

    def _detect_conflict(self, content: str, entry: MemoryEntry) -> Optional[ConflictRecord]:
        if entry.status == KnowledgeStatus.DEPRECATED:
            return None

        q_words = set(content.lower().split())
        e_words = set(entry.content.lower().split())
        overlap = q_words & e_words

        if len(overlap) < 3:
            return None

        opposites = ["not", "non", "never", "impossible", "contradicts",
                      "opposite", "instead", "however", "but", "contrary"]
        has_opposite = any(op in content.lower() for op in opposites)
        entry_has_opposite = any(op in entry.content.lower() for op in opposites)

        if has_opposite != entry_has_opposite and len(overlap) >= 3:
            cid = uuid.uuid4().hex[:12]
            return ConflictRecord(
                conflict_id=cid,
                entry_a_id=entry.entry_id,
                entry_a_content=entry.content[:100],
                entry_b_id="new",
                entry_b_content=content[:100],
                conflict_reason=f"Contradictory statements with overlap: {', '.join(list(overlap)[:5])}",
                entry_a_source=getattr(entry.source, "source_type", "") or "",
                entry_b_source="new_input",
                entry_a_reliability=getattr(entry.source, "reliability", 0.5) or 0.5,
                entry_b_reliability=0.5,
                entry_a_timestamp=entry.created_at,
                entry_b_timestamp=time.time(),
                contradiction_type=self._classify_contradiction(content, entry),
            )

        return None

    def _classify_contradiction(self, content: str, entry: MemoryEntry) -> str:
        """Section 8: determine if the contradiction is apparent, temporal,
        contextual, due to different sources, or effectively unresolved."""
        now = time.time()
        age_days = (now - entry.created_at) / 86400.0

        if age_days > 30:
            return "temporal"

        q_words = set(content.lower().split())
        e_words = set(entry.content.lower().split())
        exclusive_a = q_words - e_words
        exclusive_b = e_words - q_words

        if len(exclusive_a) >= 2 and len(exclusive_b) >= 2:
            return "contextual"

        source_a = getattr(entry.source, "source_type", "")
        if source_a and source_a != "user":
            return "source"

        if "maybe" in content.lower() or "perhaps" in content.lower() or "probably" in content.lower():
            return "apparent"

        return "unresolved"

    # ═══════════════════════════════════════════════════
    #  CONFLICT RESOLUTION
    # ═══════════════════════════════════════════════════

    def resolve_conflict(self, conflict_id: str,
                         resolution: ConflictResolutionType,
                         preferred_entry_id: Optional[str] = None) -> bool:
        for conflict in self._conflicts:
            if conflict.conflict_id == conflict_id:
                conflict.resolution = resolution
                conflict.resolved_at = time.time()
                conflict.preferred_entry = preferred_entry_id
                self.metrics.conflicts_resolved += 1
                return True
        return False

    def get_conflicts(self, unresolved_only: bool = False) -> List[Dict]:
        if unresolved_only:
            return [c.to_dict() for c in self._conflicts if c.resolution is None]
        return [c.to_dict() for c in self._conflicts]

    # ═══════════════════════════════════════════════════
    #  CONSOLIDATION ENGINE
    # ═══════════════════════════════════════════════════

    def consolidate(self, min_importance: float = 0.3) -> Dict:
        self.metrics.consolidations_performed += 1
        promoted = 0
        depromoted = 0
        blocked_promotions = 0

        for store_name, store in [
            ("semantic", self._semantic_store),
            ("episodic", self._episodic_store),
            ("concept", self._concept_store),
        ]:
            for eid, entry in list(store.items()):
                entry.importance = self._compute_importance(entry)

                if entry.importance >= min_importance and entry.confidence >= 0.6:
                    if entry.status == KnowledgeStatus.UNCERTAIN:
                        # FASE 5.15: status promotion to VALIDATED is routed
                        # through the memory promotion authority. OFF → legacy
                        # byte-identico (always allowed); ON → requires the
                        # full verified chain.
                        promo = self._memory_promotion_router.promotion_allowed(
                            **self._promotion_evidence,
                            confidence=entry.confidence,
                        )
                        if promo.allowed:
                            entry.status = KnowledgeStatus.VALIDATED
                            promoted += 1
                        else:
                            blocked_promotions += 1
                elif entry.importance < min_importance * 0.3:
                    if entry.status == KnowledgeStatus.VALIDATED:
                        entry.status = KnowledgeStatus.DEPRECATED
                        depromoted += 1

        self._update_counts()
        self._emit("MemoryUpdated", {"action": "consolidate", "promoted": promoted})
        self._record_operation("consolidate", "", {"promoted": promoted, "depromoted": depromoted})
        return {
            "promoted": promoted,
            "depromoted": depromoted,
            "blocked_promotions": blocked_promotions,
            "total": self.metrics.total_entries,
        }

    def _compute_importance(self, entry: MemoryEntry) -> float:
        freq = min(1.0, entry.access_count / 20.0)
        conf = entry.confidence
        age_days = (time.time() - entry.created_at) / 86400.0
        recency = max(0.1, 1.0 - age_days / 30.0)
        importance = freq * 0.3 + conf * 0.4 + recency * 0.3
        return min(1.0, importance)

    # ═══════════════════════════════════════════════════
    #  FORGETTING / DECAY
    # ═══════════════════════════════════════════════════

    def forget(self, threshold: float = 0.15) -> Dict:
        """Section 15: a weakened memory is never deleted outright — it is
        demoted to LATENT so it can be reactivated by future information.
        Only INACTIVE non-validated entries may eventually be evicted."""
        self.metrics.forget_operations += 1
        demoted = {"semantic": 0, "episodic": 0, "concept": 0}
        evicted = {"semantic": 0, "episodic": 0, "concept": 0}

        for store_name, store in [
            ("semantic", self._semantic_store),
            ("episodic", self._episodic_store),
            ("concept", self._concept_store),
        ]:
            to_evict = []
            for eid, entry in store.items():
                entry.importance = self._compute_importance(entry)
                if entry.importance < threshold and entry.status != KnowledgeStatus.VALIDATED:
                    if entry.activation_state in (
                        MemoryActivationState.STRONG, MemoryActivationState.WEAK,
                    ):
                        self._demote(entry, MemoryActivationState.LATENT)
                        demoted[store_name] += 1
                    elif entry.activation_state == MemoryActivationState.INACTIVE:
                        to_evict.append(eid)
                        evicted[store_name] += 1

            for eid in to_evict:
                entry = store[eid]
                entry.status = KnowledgeStatus.OBSOLETE
                self._provenance.pop(getattr(entry.source, "source_id", ""), None)
                del store[eid]

        self._update_counts()
        self._emit("MemoryUpdated", {"action": "forget", "demoted": sum(demoted.values()),
                                     "evicted": sum(evicted.values())})
        self._record_operation("forget", "", {"demoted": demoted, "evicted": evicted})
        return {"demoted_to_latent": demoted, "evicted": evicted}

    def decay_step(self) -> int:
        """Four-state forgetting gradient (section 4): STRONG→WEAK→LATENT→INACTIVE.
        State transitions are driven by time since access, decay, importance and
        confidence; entries are never destroyed here, only demoted."""
        self._decay_counter += 1
        affected = 0
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            for entry in store.values():
                strength = self._activation_strength(entry)
                target = MemoryActivationState.from_strength(strength)
                if target.value != entry.activation_state.value:
                    self._demote(entry, target)
                    affected += 1
        return affected

    def _activation_strength(self, entry: MemoryEntry) -> float:
        days_since_access = (time.time() - entry.last_accessed) / 86400.0
        recency = max(0.05, 1.0 - days_since_access / 30.0)
        freq = min(1.0, entry.access_count / 20.0)
        validated_bonus = 0.25 if entry.status == KnowledgeStatus.VALIDATED else 0.0
        latent_penalty = 0.25 if entry.activation_state in (
            MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
        ) else 0.0
        strength = recency * 0.4 + entry.confidence * 0.3 + freq * 0.3 + validated_bonus - latent_penalty
        return float(np.clip(strength, 0.0, 1.0))

    def _demote(self, entry: MemoryEntry, target: MemoryActivationState) -> None:
        """Transition helper — records the state change but never deletes."""
        previous = entry.activation_state
        if previous == target:
            return
        now = time.time()
        entry.activation_state = target
        entry.last_state_change = now
        entry.decayed_to_latent = True
        if target in (MemoryActivationState.LATENT, MemoryActivationState.INACTIVE):
            entry.latent_since = now
        else:
            entry.latent_since = None
        self.time_relations.record_change(
            self._concept_of(entry), previous.value, target.value,
            reason="forgetting_gradient", timestamp=now,
        )
        self._reactivation_events.append({
            "entry_id": entry.entry_id[:12],
            "from": previous.value,
            "to": target.value,
            "reason": "decay",
            "timestamp": now,
        })
        if len(self._reactivation_events) > 200:
            self._reactivation_events = self._reactivation_events[-100:]
        # F5: observable maturation — the state gradient is recorded.
        self._maturation.note(
            entry, trigger="decay",
            provenance=getattr(getattr(entry, "source", None), "source_id", "") or "",
            metadata={"from_activation": previous.value, "to_activation": target.value},
        )
        self._mark_dirty()

    def reactivate(self, entry_id: str, reason: str = "new_information") -> bool:
        """Section 13: a latent/inactive memory can be reactivated when a
        related concept, a new context, or a similar event surfaces. On
        reactivation the memory's weight is re-evaluated upward."""
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry is None and len(entry_id) <= 12:
                for eid, e in store.items():
                    if eid.startswith(entry_id):
                        entry = e
                        break
            if entry is None:
                continue
            was_latent = entry.activation_state in (
                MemoryActivationState.LATENT, MemoryActivationState.INACTIVE,
            )
            if entry.activation_state == MemoryActivationState.INACTIVE:
                entry.activation_state = MemoryActivationState.WEAK
            elif entry.activation_state == MemoryActivationState.LATENT:
                entry.activation_state = MemoryActivationState.WEAK
            elif entry.activation_state == MemoryActivationState.WEAK:
                entry.activation_state = MemoryActivationState.STRONG
            if was_latent:
                entry.confidence = min(1.0, entry.confidence * 1.15 + 0.05)
                entry.importance = min(1.0, entry.importance * 1.1 + 0.05)
            entry.reactivation_count += 1
            self.metrics.reactivation_count += 1
            entry.last_state_change = time.time()
            entry.last_accessed = time.time()
            entry.latent_since = None
            self.time_relations.record_change(
                self._concept_of(entry),
                "latent" if was_latent else entry.activation_state.value,
                entry.activation_state.value,
                reason="reactivation",
            )
            self._reactivation_events.append({
                "entry_id": entry.entry_id[:12],
                "from": entry.activation_state.value if was_latent else "strong",
                "to": entry.activation_state.value,
                "reason": reason,
                "timestamp": time.time(),
            })
            if len(self._reactivation_events) > 200:
                self._reactivation_events = self._reactivation_events[-100:]
            self._emit("MemoryActivated", {"entry_id": entry.entry_id[:12], "reactivated": was_latent})
            # F5: observable maturation — reactivation reinforces the item.
            self._maturation.note(
                entry, trigger="reactivation",
                provenance=getattr(getattr(entry, "source", None), "source_id", "") or "",
                metadata={"reason": reason},
            )
            self._mark_dirty()
            return True
        return False

    def get_forgotten(self, activation: Optional[MemoryActivationState] = None) -> List[Dict]:
        """Section 16: queryable 'forgotten' memories — entries that became
        latent or inactive but were never destroyed."""
        states = (MemoryActivationState.LATENT, MemoryActivationState.INACTIVE)
        if activation is not None:
            states = (activation,)
        results = []
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            for entry in store.values():
                if entry.activation_state in states:
                    d = entry.to_dict()
                    d["full_entry_id"] = entry.entry_id
                    d["forgotten_since"] = entry.latent_since
                    results.append(d)
        results.sort(key=lambda d: d.get("forgotten_since") or 0, reverse=True)
        return results

    def get_memory_states(self) -> Dict:
        """Distribution of entries across the four activation states."""
        counts = {s.value: 0 for s in MemoryActivationState}
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            for entry in store.values():
                counts[entry.activation_state.value] = counts.get(entry.activation_state.value, 0) + 1
        counts["total"] = sum(counts.values())
        counts["forgotten"] = counts.get("latent", 0) + counts.get("inactive", 0)
        counts["reactivations"] = self.metrics.reactivation_count
        return counts

    # ── F5: observable memory maturation ──────────────────────────────────
    def maturation_ledger(self) -> List[Dict]:
        """Append-only ledger of memory maturation transitions."""
        return self._maturation.ledger.history()

    def maturation_state(self, entry_id: str) -> Dict:
        """Observable maturation state of a single memory entry (read-only)."""
        entry = None
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry is None and len(entry_id) <= 12:
                for eid, e in store.items():
                    if eid.startswith(entry_id):
                        entry = e
                        break
            if entry is not None:
                break
        if entry is None:
            return {"found": False, "entry_id": entry_id}
        from core.memory_maturation import maturation_state_of
        return {
            "found": True,
            "entry_id": entry.entry_id,
            "maturation_state": maturation_state_of(entry).value,
            "activation_state": entry.activation_state.value,
            "access_count": entry.access_count,
            "reactivation_count": entry.reactivation_count,
            "archived": entry.archived,
            "history": [r for r in self._maturation.ledger.history(entry.entry_id)],
        }

    def maturation_summary(self) -> Dict:
        """Riepilogo osservabile dello stato di maturazione di tutti gli item."""
        from core.memory_maturation import maturation_state_of
        entries = []
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entries.extend(store.values())
        counts = {}
        for e in entries:
            s = maturation_state_of(e).value
            counts[s] = counts.get(s, 0) + 1
        return {
            "by_maturation_state": counts,
            "total": len(entries),
            "ledger_records": self._maturation.ledger.count(),
            "continuity": self._maturation.ledger.continuity(),
        }

    def archive_entry(self, entry_id: str, reason: str = "manual") -> bool:
        """F5: non-destructive archival. The item keeps its provenance,
        lineage and history; it is marked ARCHIVED, never deleted, and never
        promoted. This touches memory only (INV-F5-01)."""
        if not entry_id:
            return False
        entry = None
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry is None and len(entry_id) <= 12:
                for eid, e in store.items():
                    if eid.startswith(entry_id):
                        entry = e
                        break
            if entry is not None:
                break
        if entry is None:
            return False
        if not entry.archived:
            entry.archived = True
            entry.archived_at = time.time()
            self._maturation.note(
                entry, trigger="archival",
                provenance=getattr(getattr(entry, "source", None), "source_id", "") or "",
                metadata={"reason": reason},
            )
        self._mark_dirty()
        return True

    def _concept_of(self, entry: MemoryEntry) -> str:
        words = [
            w.lower().strip(".,;:!?()[]\"'")
            for w in entry.content.split()
            if len(w) > 4 and w.isalpha()
        ]
        return words[0] if words else entry.content[:8].lower()

    def get_concept_understanding(self, concept: str) -> Dict:
        """Per-concept understanding metrics (section 14)."""
        return self.time_relations.get_concept_understanding(concept)

    def get_concept_relations(self, concept: str) -> Dict:
        """Rich temporal relations for a concept (section 12)."""
        return self.time_relations.get_concept_relations(concept)

    def get_temporal_relations(self, entry_id: str = "", top_relations: int = 10) -> List[Dict]:
        return self.time_relations.get_temporal_relations(entry_id, top_relations)

    def get_change_points(self, concept: str = "", limit: int = 20) -> List[Dict]:
        return self.time_relations.get_change_points(concept, limit)

    def get_all_concepts_understanding(self, min_observations: int = 1) -> List[Dict]:
        return self.time_relations.get_all_concepts_understanding(min_observations)

    # ═══════════════════════════════════════════════════
    #  PROVENANCE
    # ═══════════════════════════════════════════════════

    def trace_source(self, entry_id: str) -> Optional[Dict]:
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry and entry.source:
                chain = [entry.source.to_dict()]
                parent_id = entry.source.parent_source
                while parent_id and parent_id in self._provenance:
                    parent = self._provenance[parent_id]
                    chain.append(parent.to_dict())
                    parent_id = parent.parent_source
                return {"entry": entry.to_dict(), "provenance_chain": chain}
        return None

    def get_provenance(self, source_id: str) -> Optional[Dict]:
        prov = self._provenance.get(source_id)
        return prov.to_dict() if prov else None

    # ═══════════════════════════════════════════════════
    #  HISTORY
    # ═══════════════════════════════════════════════════

    def get_history(self, limit: int = 50) -> List[Dict]:
        return self._operation_log[-limit:]

    def _record_operation(self, op_type: str, target_id: str, details: Dict) -> None:
        self._operation_log.append({
            "operation": op_type,
            "target_id": target_id[:12],
            "details": details,
            "timestamp": time.time(),
        })
        if len(self._operation_log) > 1000:
            self._operation_log = self._operation_log[-500:]

    @staticmethod
    def _mark_dirty() -> None:
        """F5: ensure the CMC module (with its maturation ledger) is persisted
        after a memory mutation. Uses the same pattern as the KAE."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("cmc")
        except Exception as exc:
            log_silent_error("cognitive_memory_controller._mark_dirty", "memory", exc=exc)
        try:
            from core.state_manager import get_state
            get_state().mark_module_dirty("cmc")
        except Exception as exc:
            log_silent_error("cognitive_memory_controller._mark_dirty.sm", "memory", exc=exc)

    # ═══════════════════════════════════════════════════
    #  UPDATE
    # ═══════════════════════════════════════════════════

    def update(self, entry_id: str, content: Optional[str] = None,
               confidence: Optional[float] = None, importance: Optional[float] = None,
               status: Optional[KnowledgeStatus] = None) -> bool:
        for store in [self._semantic_store, self._episodic_store, self._concept_store]:
            entry = store.get(entry_id)
            if entry:
                if content is not None:
                    entry.content = content
                    entry.version += 1
                if confidence is not None:
                    entry.confidence = confidence
                if importance is not None:
                    entry.importance = importance
                if status is not None:
                    entry.status = status
                entry.last_accessed = time.time()
                self._emit("MemoryUpdated", {"entry_id": entry_id, "action": "update"})
                return True
        return False

    # ═══════════════════════════════════════════════════
    #  STATE
    # ═══════════════════════════════════════════════════

    def get_memory_summary(self) -> Dict:
        self._update_counts()
        return {
            "working_memory": len(self._working_memory),
            "working_memory_items": self.working_list(),
            "semantic_memory": self.metrics.semantic_count,
            "episodic_memory": self.metrics.episodic_count,
            "concept_memory": self.metrics.concept_count,
            "total_entries": self.metrics.total_entries,
            "operation_log_entries": len(self._operation_log),
            "provenance_entries": len(self._provenance),
            "unresolved_conflicts": len([c for c in self._conflicts if c.resolution is None]),
            "memory_states": self.get_memory_states(),
            "forgotten_entries": len(self.get_forgotten()),
            "recent_reactivations": self._reactivation_events[-5:],
            "time_relations": self.time_relations.get_state(),
            "concepts_tracked": len(self.get_all_concepts_understanding()),
            "metrics": self.metrics.to_dict(),
        }

    def get_state(self) -> Dict:
        self._update_counts()
        return {
            "metrics": self.metrics.to_dict(),
            "working_slots": len(self._working_memory),
            "semantic_entries": len(self._semantic_store),
            "episodic_entries": len(self._episodic_store),
            "concept_entries": len(self._concept_store),
            "conflicts": len(self._conflicts),
            "unresolved_conflicts": sum(1 for c in self._conflicts if c.resolution is None),
            "provenance_traces": len(self._provenance),
            "operations_logged": len(self._operation_log),
            "memory_states": self.get_memory_states(),
        }

    def persist(self) -> Dict:
        def _entry_to_dict(e: MemoryEntry) -> Dict:
            return {
                "entry_id": e.entry_id,
                "content": e.content,
                "memory_type": e.memory_type.value,
                "confidence": float(e.confidence),
                "importance": float(e.importance),
                "status": e.status.value,
                "source": e.source.to_dict() if e.source else None,
                "created_at": e.created_at,
                "last_accessed": e.last_accessed,
                "access_count": e.access_count,
                "version": e.version,
                "relations": e.relations,
                "embedding_id": e.embedding_id,
                "metadata": e.metadata,
                "decay_rate": float(e.decay_rate),
                "activation_state": e.activation_state.value,
                "last_state_change": e.last_state_change,
                "reactivation_count": e.reactivation_count,
                "latent_since": e.latent_since,
                "decayed_to_latent": e.decayed_to_latent,
                "origin_question": e.origin_question,
                "contexts": list(e.contexts),
                "archived": e.archived,
                "archived_at": e.archived_at,
            }

        def _prov_to_dict(p: SourceProvenance) -> Dict:
            return p.to_dict()

        return {
            "semantic": {eid: _entry_to_dict(e) for eid, e in self._semantic_store.items()},
            "episodic": {eid: _entry_to_dict(e) for eid, e in self._episodic_store.items()},
            "concept": {eid: _entry_to_dict(e) for eid, e in self._concept_store.items()},
            "provenance": {sid: _prov_to_dict(p) for sid, p in self._provenance.items()},
            "conflicts": [
                {
                    "conflict_id": c.conflict_id,
                    "entry_ids": c.entry_ids,
                    "conflict_type": c.conflict_type,
                    "description": c.description,
                    "detected_at": c.detected_at,
                    "resolution": c.resolution.value if c.resolution else None,
                    "resolved_at": c.resolved_at,
                    "preferred_entry": c.preferred_entry,
                }
                for c in self._conflicts
            ],
            "metrics": self.metrics.to_dict(),
            "maturation": self._maturation.ledger.to_dict(),
        }

    def restore(self, data: Dict) -> None:
        if not data:
            return

        def _entry_from_dict(d: Dict) -> MemoryEntry:
            source = None
            if d.get("source"):
                sd = d["source"]
                source = SourceProvenance(
                    source_id=sd.get("source_id", ""),
                    source_type=sd.get("source_type", ""),
                    original_location=sd.get("original_location", ""),
                    author=sd.get("author", ""),
                    timestamp=sd.get("timestamp", 0.0),
                    reliability=sd.get("reliability", 0.5),
                    evidence_chain=sd.get("evidence_chain", []),
                    parent_source=sd.get("parent_source"),
                )
            return MemoryEntry(
                entry_id=d["entry_id"],
                content=d["content"],
                memory_type=MemoryType(d["memory_type"]),
                confidence=d.get("confidence", 0.5),
                importance=d.get("importance", 0.5),
                status=KnowledgeStatus(d.get("status", "uncertain")),
                source=source,
                created_at=d.get("created_at", 0.0),
                last_accessed=d.get("last_accessed", 0.0),
                access_count=d.get("access_count", 0),
                version=d.get("version", 1),
                relations=d.get("relations", []),
                embedding_id=d.get("embedding_id", ""),
                metadata=d.get("metadata", {}),
                decay_rate=d.get("decay_rate", 0.01),
                activation_state=MemoryActivationState(d.get("activation_state", "strong")),
                last_state_change=d.get("last_state_change", 0.0),
                reactivation_count=d.get("reactivation_count", 0),
                latent_since=d.get("latent_since"),
                decayed_to_latent=d.get("decayed_to_latent", False),
                origin_question=d.get("origin_question", ""),
                contexts=list(d.get("contexts", [])),
                archived=bool(d.get("archived", False)),
                archived_at=d.get("archived_at"),
            )

        for store_name, store_dict in [
            ("semantic", self._semantic_store),
            ("episodic", self._episodic_store),
            ("concept", self._concept_store),
        ]:
            store_dict.clear()
            for eid, ed in data.get(store_name, {}).items():
                store_dict[eid] = _entry_from_dict(ed)

        self._provenance.clear()
        for sid, pd in data.get("provenance", {}).items():
            self._provenance[sid] = SourceProvenance(
                source_id=pd.get("source_id", ""),
                source_type=pd.get("source_type", ""),
                original_location=pd.get("original_location", ""),
                author=pd.get("author", ""),
                timestamp=pd.get("timestamp", 0.0),
                reliability=pd.get("reliability", 0.5),
                evidence_chain=pd.get("evidence_chain", []),
                parent_source=pd.get("parent_source"),
            )

        self._conflicts.clear()
        for cd in data.get("conflicts", []):
            from models.cmc_models import ConflictRecord
            cr = ConflictRecord(
                conflict_id=cd["conflict_id"],
                entry_ids=cd["entry_ids"],
                conflict_type=cd["conflict_type"],
                description=cd.get("description", ""),
                detected_at=cd.get("detected_at", 0.0),
            )
            cr.entry_a_source = cd.get("entry_a_source")
            cr.entry_b_source = cd.get("entry_b_source")
            cr.entry_a_reliability = cd.get("entry_a_reliability")
            cr.entry_b_reliability = cd.get("entry_b_reliability")
            cr.entry_a_timestamp = cd.get("entry_a_timestamp")
            cr.entry_b_timestamp = cd.get("entry_b_timestamp")
            cr.contradiction_type = cd.get("contradiction_type", "unresolved")
            if cd.get("resolution"):
                cr.resolution = ConflictResolutionType(cd["resolution"])
            cr.resolved_at = cd.get("resolved_at")
            cr.preferred_entry = cd.get("preferred_entry")
            self._conflicts.append(cr)

        self._maturation.ledger.restore(data.get("maturation"))

        self._update_counts()
