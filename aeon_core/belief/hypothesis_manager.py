from __future__ import annotations
import time
import uuid
from typing import Optional
from .belief_object import BeliefObject, BeliefStatus, EvidenceSource
from .belief_state import BeliefState
from .belief_revision import BeliefRevision


class HypothesisManager:

    def __init__(self, state: Optional[BeliefState] = None):
        self.state = state or BeliefState()
        self.revision = BeliefRevision(self.state)

    def generate_hypothesis(
        self,
        content: str,
        confidence: float = 0.45,
        importance: float = 0.5,
        related_objects: Optional[list[str]] = None,
        source_id: str = "",
    ) -> BeliefObject:
        belief = BeliefObject(
            belief_id=uuid.uuid4().hex[:12],
            content=content,
            confidence=confidence,
            importance=importance,
            status=BeliefStatus.HYPOTHESIS,
            related_objects=related_objects or [],
            creation_time=time.time(),
            updated_time=time.time(),
        )
        if source_id:
            belief.evidence_sources.append(EvidenceSource(
                source_id=source_id,
                source_type="generation",
                reliability=0.5,
                content=content,
            ))
        self.state.add(belief)
        return belief

    def test_hypothesis(self, belief: BeliefObject, evidence: dict) -> BeliefObject:
        return self.revision.revise(belief, evidence)

    def promote_to_knowledge(self, belief: BeliefObject) -> Optional[str]:
        if belief.confidence < 0.7:
            return None
        belief.status = BeliefStatus.SUPPORTED
        belief.updated_time = time.time()
        return belief.belief_id

    def reject_hypothesis(self, belief: BeliefObject) -> BeliefObject:
        return self.revision.reject(belief)

    def mark_obsolete(self, belief: BeliefObject) -> BeliefObject:
        belief.status = BeliefStatus.OBSOLETE
        belief.updated_time = time.time()
        return belief

    def get_active_hypotheses(self) -> list[BeliefObject]:
        return [
            b for b in self.state.beliefs.values()
            if b.status in (BeliefStatus.HYPOTHESIS, BeliefStatus.CANDIDATE, BeliefStatus.UNCERTAIN)
        ]

    def find_hypothesis_by_content(self, content_fragment: str) -> list[BeliefObject]:
        frag = content_fragment.lower()
        return [
            b for b in self.state.beliefs.values()
            if frag in b.content.lower()
        ]

    def generate_from_surprise(
        self,
        observation: str,
        unexpected_object_id: str,
        confidence: float = 0.3,
    ) -> BeliefObject:
        content = f"{observation} potrebbe essere spiegato da un meccanismo sconosciuto"
        return self.generate_hypothesis(
            content=content,
            confidence=confidence,
            importance=0.6,
            related_objects=[unexpected_object_id],
            source_id=unexpected_object_id,
        )

    def generate_from_contradiction(
        self,
        object_a: str,
        object_b: str,
        confidence: float = 0.4,
    ) -> BeliefObject:
        content = f"{object_a} e {object_b} potrebbero essere correlati"
        return self.generate_hypothesis(
            content=content,
            confidence=confidence,
            importance=0.7,
            related_objects=[object_a, object_b],
        )
