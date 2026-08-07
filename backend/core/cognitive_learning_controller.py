from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.concept_validation_layer import ConceptValidationLayer
from core.evolutionary_memory import KnowledgeItem, KnowledgeStatus
from core.kg_authority_router import KGWriteRouter
from models.state import CognitiveKnowledgeState

log = logging.getLogger("aeon")


@dataclass
class ConfidenceFactors:
    """Per-item confidence scoring factors, used by the learning pipeline."""

    source_quality: float = 0.5
    evidence_count: float = 1.0
    semantic_consistency: float = 0.5
    historical_usage: float = 0.0
    feedback_score: float = 0.5
    contradiction_penalty: float = 0.0

    def compute(self) -> float:
        score = (
            self.source_quality * 0.3
            + self.semantic_consistency * 0.3
            + (1.0 - self.contradiction_penalty) * 0.2
            + self.feedback_score * 0.1
            + min(1.0, self.historical_usage) * 0.1
        )
        return max(0.0, min(1.0, score))


class CognitiveLearningController:
    """Central controller for the learning pipeline:

    Experience → Validation → Learning → Consolidation → Reasoning
    """

    def __init__(
        self,
        concept_formation=None,
        ontology_engine=None,
        knowledge_graph=None,
        knowledge_validation=None,
        truth_engine=None,
        memory=None,
        event_bus=None,
        acquisition=None,
        kg_router=None,
    ):
        self._concept_formation = concept_formation
        self._ontology = ontology_engine
        self._knowledge_graph = knowledge_graph
        self._knowledge_validation = knowledge_validation
        self._truth_engine = truth_engine
        self._memory = memory
        self._event_bus = event_bus
        self._acquisition = acquisition
        # FASE 5.14: KG authority router for the unwired write path. When the
        # flag is OFF it reproduces the legacy direct-write behaviour
        # byte-for-byte; when ON every write requires the verified chain.
        self._kg_router = kg_router if kg_router is not None else KGWriteRouter()
        self._learning_events: List[Dict[str, Any]] = []
        self._validator = ConceptValidationLayer()

    def set_kg_authority_evidence(self, **evidence: Any) -> None:
        """FASE 5.14: inject the verified-chain evidence for KG writes."""
        self._kg_router.set_evidence(**evidence)

    def clear_kg_authority_evidence(self) -> None:
        self._kg_router.clear_evidence()

    def process_experience(
        self,
        content: str,
        embedding: np.ndarray,
        source: str,
        source_quality: float = 0.5,
        observed_state: CognitiveKnowledgeState = CognitiveKnowledgeState.OBSERVATION,
    ) -> Optional[KnowledgeItem]:
        """Process a new experience through the full learning pipeline."""
        item = self._validate_knowledge(content, embedding, source, source_quality)
        if item is None:
            log.debug("experience rejected by validation")
            return None

        self._evaluate_confidence(item, source_quality)
        conflict = self._detect_conflict(item)
        if conflict:
            self._handle_conflict(item, conflict)

        self._update_memory(item, observed_state)
        self._update_concepts(item, observed_state)
        self._update_ontology(item, observed_state)

        event = self._generate_learning_event(
            event_type="experience_processed",
            item_id=item.id,
            content=content[:100],
            source=source,
            state=observed_state.value,
            confidence=item.confidence,
        )
        self._publish_event(event)
        return item

    def validate_knowledge(
        self,
        content: str,
        embedding: np.ndarray,
        source: str,
        source_quality: float = 0.5,
    ) -> Tuple[bool, float, List[str]]:
        """Validate knowledge and return (is_valid, confidence, warnings)."""
        item = self._validate_knowledge(content, embedding, source, source_quality)
        if item is None:
            return False, 0.0, ["invalid content"]
        warnings: List[str] = []
        self._evaluate_confidence(item, source_quality)

        if item.confidence < 0.3:
            warnings.append("low confidence")
        if source_quality < 0.3:
            warnings.append("unreliable source")
        if self._memory:
            stored = self._memory.retrieve(embedding, top_k=1)
            if stored and stored[0].confidence > item.confidence:
                warnings.append("existing knowledge has higher confidence")

        return True, item.confidence, warnings

    def evaluate_confidence(
        self,
        item: KnowledgeItem,
        source_quality: float = 0.5,
    ) -> float:
        """Compute dynamic confidence using multi-factor model."""
        self._evaluate_confidence(item, source_quality)
        return item.confidence

    def detect_conflict(self, item: KnowledgeItem) -> Optional[Dict[str, Any]]:
        """Detect if the item conflicts with existing knowledge."""
        return self._detect_conflict(item)

    def update_memory(self, item: KnowledgeItem, state: CognitiveKnowledgeState = CognitiveKnowledgeState.OBSERVATION) -> None:
        """Store or update the item in memory with the given knowledge state."""
        self._update_memory(item, state)
        event = self._generate_learning_event(
            event_type="memory_updated",
            item_id=item.id,
            content=item.content[:100],
            state=state.value,
            confidence=item.confidence,
        )
        self._publish_event(event)

    def update_concepts(self, item: KnowledgeItem, state: CognitiveKnowledgeState = CognitiveKnowledgeState.OBSERVATION) -> None:
        """Incorporate the item into the concept system."""
        self._update_concepts(item, state)

    def update_ontology(self, item: KnowledgeItem, state: CognitiveKnowledgeState = CognitiveKnowledgeState.OBSERVATION) -> None:
        """Incorporate the item into the ontology."""
        self._update_ontology(item, state)

    def promote_knowledge(self, item_id: str, target_state: CognitiveKnowledgeState) -> bool:
        """Promote a knowledge item to a higher state: OBSERVATION → HYPOTHESIS → VALIDATED."""
        if not self._memory:
            return False
        stored = [item for item in self._memory.get_all() if item.id == item_id]
        if not stored:
            return False
        item = stored[0]
        current_value = self._state_rank(item.knowledge_state)
        target_value = self._state_rank(target_state.value)
        if target_value <= current_value:
            return False

        # Record evolution
        evolution_entry = {
            "from": item.knowledge_state,
            "to": target_state.value,
            "timestamp": time.time(),
            "confidence_before": item.confidence,
        }

        if target_state == CognitiveKnowledgeState.HYPOTHESIS:
            item.knowledge_state = CognitiveKnowledgeState.HYPOTHESIS.value
            item.confidence = min(0.6, item.confidence + 0.2)
        elif target_state == CognitiveKnowledgeState.VALIDATED:
            item.knowledge_state = CognitiveKnowledgeState.VALIDATED.value
            item.confidence = max(0.7, item.confidence + 0.3)
            item.verified = True

        evolution_entry["confidence_after"] = item.confidence
        evolution_entry["version"] = item.version
        item.version += 1
        if len(item.evolution_history) < 50:
            item.evolution_history.append(evolution_entry)

        self._update_memory(item, target_state)
        return True

    def get_learning_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self._learning_events[-limit:]

    # ── internal methods ──

    def _validate_knowledge(
        self,
        content: str,
        embedding: np.ndarray,
        source: str,
        source_quality: float,
    ) -> Optional[KnowledgeItem]:
        if not content or not isinstance(content, str) or len(content.strip()) < 3:
            return None
        if not isinstance(embedding, np.ndarray) or embedding.size == 0:
            return None

        item = KnowledgeItem(
            id=str(uuid.uuid4())[:8],
            content=content,
            embedding=embedding,
            confidence=source_quality,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=0,
            source=source,
            verified=False,
            related_ids=[],
            status=KnowledgeStatus.UNCERTAIN,
            verification_count=0,
            error_history=[],
            confidence_factors=ConfidenceFactors(
                source_quality=source_quality,
                evidence_count=1.0,
                semantic_consistency=0.5,
                historical_usage=0.0,
                feedback_score=0.5,
                contradiction_penalty=0.0,
            ),
            evolution_history=[],
            version=1,
            knowledge_state=CognitiveKnowledgeState.OBSERVATION.value,
        )

        if self._knowledge_validation:
            try:
                is_valid, msg = self._knowledge_validation.validate(item)
                if not is_valid:
                    log.debug(f"knowledge validation failed: {msg}")
                    item.confidence *= 0.5
            except Exception as e:
                log.debug(f"validation error: {e}")

        return item

    def _evaluate_confidence(self, item: KnowledgeItem, source_quality: float) -> None:
        factors = getattr(item, 'confidence_factors', ConfidenceFactors(
            source_quality=source_quality,
            evidence_count=1.0,
            semantic_consistency=0.5,
            historical_usage=0.0,
            feedback_score=0.5,
            contradiction_penalty=0.0,
        ))

        if self._memory:
            similar = self._memory.retrieve(item.embedding, top_k=5)
            confirmations = sum(1 for s in similar if s.confidence > 0.6 and s.id != item.id)
            factors.evidence_count = max(1.0, factors.evidence_count + confirmations * 0.5)
            if similar:
                avg_conf = np.mean([s.confidence for s in similar if s.id != item.id] or [0.5])
                factors.semantic_consistency = (factors.semantic_consistency + avg_conf) / 2

        if self._truth_engine:
            try:
                truth = self._truth_engine.get_truth(item.content[:100])
                if truth:
                    factors.contradiction_penalty = min(
                        1.0,
                        (truth.refutations / max(1, truth.confirmations + truth.refutations)),
                    )
            except Exception:
                pass

        factors.historical_usage = min(1.0, item.access_count / 20.0)
        item.confidence_factors = factors
        item.confidence = factors.compute()

    def _detect_conflict(self, item: KnowledgeItem) -> Optional[Dict[str, Any]]:
        if not self._memory:
            return None
        similar = self._memory.retrieve(item.embedding, top_k=3)
        for existing in similar:
            if existing.id == item.id:
                continue
            if existing.confidence > 0.7 and item.confidence > 0.7:
                sim = np.dot(item.embedding, existing.embedding) / (
                    np.linalg.norm(item.embedding) * np.linalg.norm(existing.embedding) + 1e-8
                )
                if sim > 0.85:
                    # Both high confidence and similar — potential conflict
                    return {
                        "type": "high_confidence_overlap",
                        "existing": existing,
                        "similarity": float(sim),
                    }
        return None

    def _handle_conflict(self, item: KnowledgeItem, conflict: Dict[str, Any]) -> None:
        existing = conflict["existing"]
        if existing.confidence >= item.confidence:
            item.confidence *= 0.8
            factors = getattr(item, 'confidence_factors', None)
            if factors:
                factors.contradiction_penalty = min(1.0, factors.contradiction_penalty + 0.2)
        else:
            existing.confidence *= 0.8
            factors = getattr(existing, 'confidence_factors', None)
            if factors:
                factors.contradiction_penalty = min(1.0, factors.contradiction_penalty + 0.2)

        if self._knowledge_graph:
            try:
                from core.knowledge_facts import make_provenance
                src_label = self._resolve_kg_label(item)
                tgt_label = self._resolve_kg_label(existing)
                if src_label and tgt_label:
                    if self._acquisition is not None:
                        self._acquisition.ingest_edge(
                            src_label, "contradicts", tgt_label,
                            confidence=0.3,
                            source="cognitive_learning_controller",
                            provenance=make_provenance(
                                source="cognitive_learning_controller",
                                excerpt=f"Contraddizione tra '{src_label}' e '{tgt_label}'",
                            ),
                        )
                    else:
                        self._kg_router.write_edge(
                            kg=self._knowledge_graph,
                            source_label=src_label, target_label=tgt_label,
                            predicate="contradicts",
                            confidence=0.3,
                            source="cognitive_learning_controller",
                            provenance=make_provenance(
                                source="cognitive_learning_controller",
                                excerpt=f"Contraddizione tra '{src_label}' e '{tgt_label}'",
                            ),
                        )
            except Exception:
                pass

    def _resolve_kg_label(self, item: Any) -> Optional[str]:
        """Find a KG node label that best matches this knowledge item."""
        if self._knowledge_graph is None:
            return None
        content = getattr(item, 'content', '') or ''
        for token in content.split()[:40]:
            if len(token) < 3:
                continue
            node = self._knowledge_graph.find_node(token.strip(".,;:!?"))
            if node is not None:
                return node.label
        label = (content or '').strip()[:50]
        return label if self._knowledge_graph.find_node(label) is not None else None

    def _update_memory(self, item: KnowledgeItem, state: CognitiveKnowledgeState) -> None:
        if not self._memory:
            return
        item.knowledge_state = state.value
        state_rank = self._state_rank(state.value)
        if state_rank >= 2:
            self._memory.consolidated.consolidate(
                item,
                frequency_bonus=0.5,
                importance=0.6 + state_rank * 0.1,
                historical_value=0.3,
            )
        else:
            try:
                self._memory.store_experience_raw(item)
            except Exception:
                self._memory.ephemeral.add(item)

    def _update_concepts(self, item: KnowledgeItem, state: CognitiveKnowledgeState) -> None:
        if not self._concept_formation:
            return
        state_rank = self._state_rank(state.value)
        if state_rank >= 1:
            try:
                self._concept_formation.observe_experience(
                    content=item.content,
                    embedding=item.embedding,
                    confidence=item.confidence,
                )
            except Exception as e:
                log.debug(f"concept formation error: {e}")

    def _update_ontology(self, item: KnowledgeItem, state: CognitiveKnowledgeState) -> None:
        if not self._ontology:
            return
        state_rank = self._state_rank(state.value)
        if state_rank >= 1:
            try:
                label = item.content[:50].strip()
                if not self._validator.is_valid(label):
                    log.debug(f"ontology candidate rejected: {label!r}")
                    return
                node = self._ontology.add_concept(
                    name=label,
                    concept_type="CUSTOM",
                    embedding=item.embedding,
                    confidence=item.confidence,
                )
                if node and self._knowledge_graph:
                    if self._acquisition is not None:
                        self._acquisition.ingest_node(
                            label=label,
                            node_type="knowledge",
                            confidence=item.confidence,
                            source="cognitive_learning_controller",
                        )
                    else:
                        self._kg_router.write_node(
                            kg=self._knowledge_graph,
                            label=label,
                            node_type="knowledge",
                            embed_fn=lambda _: item.embedding,
                            confidence=item.confidence,
                            source="cognitive_learning_controller",
                        )
            except Exception as e:
                log.debug(f"ontology update error: {e}")

    def _generate_learning_event(self, **kwargs) -> Dict[str, Any]:
        event = {
            "event_id": str(uuid.uuid4())[:8],
            "timestamp": time.time(),
            **kwargs,
        }
        self._learning_events.append(event)
        return event

    def _publish_event(self, event: Dict[str, Any]) -> None:
        if self._event_bus:
            try:
                self._event_bus.publish(
                    f"learning.{event['event_type']}",
                    event,
                    source="cognitive_learning_controller",
                )
            except Exception as e:
                log.debug(f"event publish error: {e}")

    @staticmethod
    def _state_rank(state_str: str) -> int:
        return {"observation": 0, "hypothesis": 1, "validated": 2, "consolidated": 2}.get(state_str, 0)

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_events": len(self._learning_events),
            "recent_events": self._learning_events[-10:],
        }
