from __future__ import annotations
from typing import Optional
from .belief_object import BeliefObject, BeliefStatus


class BeliefState:

    def __init__(self):
        self.beliefs: dict[str, BeliefObject] = {}

    def add(self, belief: BeliefObject):
        self.beliefs[belief.belief_id] = belief

    def get(self, belief_id: str) -> Optional[BeliefObject]:
        return self.beliefs.get(belief_id)

    def remove(self, belief_id: str):
        self.beliefs.pop(belief_id, None)

    def get_by_status(self, status: BeliefStatus) -> list[BeliefObject]:
        return [b for b in self.beliefs.values() if b.status == status]

    def get_by_confidence_range(self, low: float, high: float) -> list[BeliefObject]:
        return [b for b in self.beliefs.values() if low <= b.confidence <= high]

    def get_hypotheses(self) -> list[BeliefObject]:
        return self.get_by_status(BeliefStatus.HYPOTHESIS)

    def get_candidates(self) -> list[BeliefObject]:
        return self.get_by_status(BeliefStatus.CANDIDATE)

    def get_supported(self) -> list[BeliefObject]:
        return self.get_by_status(BeliefStatus.SUPPORTED)

    def count_by_status(self) -> dict:
        counts = {}
        for s in BeliefStatus:
            counts[s.value] = len(self.get_by_status(s))
        return counts

    def stats(self) -> dict:
        confs = [b.confidence for b in self.beliefs.values()]
        return {
            "total": len(self.beliefs),
            "by_status": self.count_by_status(),
            "avg_confidence": sum(confs) / max(len(confs), 1),
            "min_confidence": min(confs) if confs else 0.0,
            "max_confidence": max(confs) if confs else 0.0,
            "hypotheses": len(self.get_hypotheses()),
            "rejected": len(self.get_by_status(BeliefStatus.REJECTED)),
        }

    def to_dict(self) -> dict:
        return {
            belief_id: b.to_dict()
            for belief_id, b in self.beliefs.items()
        }

    @classmethod
    def from_dict(cls, data: dict) -> BeliefState:
        state = cls()
        for belief_id, bdata in data.items():
            state.beliefs[belief_id] = BeliefObject.from_dict(bdata)
        return state
