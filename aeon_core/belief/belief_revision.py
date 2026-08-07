from __future__ import annotations
import time
from typing import Optional
from .belief_object import BeliefObject, BeliefStatus, RevisionEntry, EvidenceSource
from .belief_state import BeliefState


class BeliefRevision:

    def __init__(self, state: Optional[BeliefState] = None):
        self.state = state or BeliefState()

    def revise(
        self,
        belief: BeliefObject,
        evidence: dict,
    ) -> BeliefObject:
        evidence_type = evidence.get("type", "neutral")
        source_reliability = evidence.get("source_reliability", 0.5)
        evidence_strength = evidence.get("strength", 0.5)
        source_id = evidence.get("source_id", "")
        source_content = evidence.get("content", "")

        old_confidence = belief.confidence
        old_status = belief.status.value

        delta = 0.0
        if evidence_type == "positive":
            delta = evidence_strength * source_reliability * 0.3
        elif evidence_type == "negative":
            delta = -evidence_strength * source_reliability * 0.3
        elif evidence_type == "strong_positive":
            delta = evidence_strength * source_reliability * 0.5
        elif evidence_type == "strong_negative":
            delta = -evidence_strength * source_reliability * 0.5

        belief.confidence = max(0.0, min(1.0, belief.confidence + delta))

        belief.updated_time = time.time()
        belief.revision_history.append(RevisionEntry(
            old_confidence=old_confidence,
            new_confidence=belief.confidence,
            old_status=old_status,
            new_status=belief.status.value,
            reason=f"evidence:{evidence_type} strength:{evidence_strength} source_rel:{source_reliability}",
        ))

        if source_id and source_content:
            belief.evidence_sources.append(EvidenceSource(
                source_id=source_id,
                source_type="revision",
                reliability=source_reliability,
                content=source_content,
            ))

        self._update_status(belief)

        return belief

    def _update_status(self, belief: BeliefObject):
        if belief.status in (BeliefStatus.REJECTED, BeliefStatus.OBSOLETE):
            return

        if belief.confidence >= 0.8:
            belief.status = BeliefStatus.SUPPORTED
        elif belief.confidence >= 0.6:
            belief.status = BeliefStatus.CANDIDATE
        elif belief.confidence >= 0.4:
            if belief.status == BeliefStatus.HYPOTHESIS:
                pass
            else:
                belief.status = BeliefStatus.UNCERTAIN
        elif belief.confidence >= 0.2:
            belief.status = BeliefStatus.UNCERTAIN
        else:
            belief.status = BeliefStatus.REJECTED

    def promote_to_supported(self, belief: BeliefObject) -> BeliefObject:
        belief.status = BeliefStatus.SUPPORTED
        belief.confidence = max(belief.confidence, 0.8)
        belief.updated_time = time.time()
        belief.revision_history.append(RevisionEntry(
            old_confidence=belief.confidence,
            new_confidence=belief.confidence,
            old_status=belief.status.value if belief.revision_history else "",
            new_status=BeliefStatus.SUPPORTED.value,
            reason="promoted to supported",
        ))
        return belief

    def reject(self, belief: BeliefObject) -> BeliefObject:
        belief.status = BeliefStatus.REJECTED
        belief.confidence = min(belief.confidence, 0.19)
        belief.updated_time = time.time()
        belief.revision_history.append(RevisionEntry(
            old_confidence=belief.confidence,
            new_confidence=belief.confidence,
            old_status=belief.status.value if belief.revision_history else "",
            new_status=BeliefStatus.REJECTED.value,
            reason="rejected",
        ))
        return belief

    def batch_revise(self, evidence_list: list[dict]):
        results = []
        for ev in evidence_list:
            belief_id = ev.get("belief_id")
            belief = self.state.get(belief_id)
            if belief:
                results.append(self.revise(belief, ev))
        return results
