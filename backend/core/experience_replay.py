from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

log = logging.getLogger("aeon")


class ExperienceReplay:
    """Records and replays significant experiences for progressive learning.

    Each experience is saved and can be replayed later to:
    - reinforce confidence
    - strengthen concepts
    - discover new relations
    - improve reasoning strategies
    """

    def __init__(self, memory=None, concept_formation=None, event_bus=None):
        self._memory = memory
        self._concept_formation = concept_formation
        self._event_bus = event_bus
        self._experiences: List[Dict[str, Any]] = []
        self._max_experiences = 1000

    def record_experience(
        self,
        event_type: str,
        question: str,
        answer: str,
        embedding: np.ndarray,
        knowledge_used: Optional[List[str]] = None,
        reasoning_type: str = "deductive",
        success: bool = True,
        learning_value: float = 0.5,
        confidence: float = 0.5,
        feedback_score: Optional[float] = None,
    ) -> str:
        """Record a significant experience for future replay."""
        exp_id = str(uuid.uuid4())[:8]
        experience = {
            "id": exp_id,
            "event_type": event_type,
            "question": question,
            "answer": answer,
            "embedding": embedding,
            "knowledge_used": knowledge_used or [],
            "reasoning_type": reasoning_type,
            "success": success,
            "learning_value": learning_value,
            "confidence": confidence,
            "feedback_score": feedback_score,
            "timestamp": time.time(),
            "replay_count": 0,
        }
        self._experiences.append(experience)
        if len(self._experiences) > self._max_experiences:
            self._experiences.sort(key=lambda x: (x["learning_value"] * (x["replay_count"] + 1)))
            self._experiences = self._experiences[-self._max_experiences:]

        self._publish_event("experience.recorded", {
            "experience_id": exp_id,
            "event_type": event_type,
            "learning_value": learning_value,
        })
        return exp_id

    def replay(self, top_k: int = 5, min_learning_value: float = 0.6) -> List[Dict[str, Any]]:
        """Replay the most valuable experiences to reinforce learning."""
        candidates = [e for e in self._experiences if e["learning_value"] >= min_learning_value]
        candidates.sort(key=lambda x: x["learning_value"] * (1.0 / (x["replay_count"] + 1)), reverse=True)
        selected = candidates[:top_k]

        results = []
        for exp in selected:
            result = self._replay_single(exp)
            exp["replay_count"] = exp.get("replay_count", 0) + 1
            results.append(result)

        if results:
            self._publish_event("experience.replayed", {
                "count": len(results),
                "total_experiences": len(self._experiences),
            })
        return results

    def get_experiences(
        self,
        event_type: Optional[str] = None,
        reasoning_type: Optional[str] = None,
        min_learning_value: float = 0.0,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        filtered = self._experiences
        if event_type:
            filtered = [e for e in filtered if e["event_type"] == event_type]
        if reasoning_type:
            filtered = [e for e in filtered if e["reasoning_type"] == reasoning_type]
        filtered = [e for e in filtered if e["learning_value"] >= min_learning_value]
        return filtered[-limit:]

    def update_feedback(self, experience_id: str, feedback_score: float) -> bool:
        """Update the feedback score for a recorded experience."""
        for exp in self._experiences:
            if exp["id"] == experience_id:
                exp["feedback_score"] = feedback_score
                exp["learning_value"] = (exp["learning_value"] + feedback_score) / 2
                return True
        return False

    def _replay_single(self, experience: Dict[str, Any]) -> Dict[str, Any]:
        """Replay a single experience to reinforce learning."""
        reinforcement = 0.0
        details = {"experience_id": experience["id"], "reinforcements": []}

        if self._memory and experience["learning_value"] > 0.6:
            try:
                items = self._memory.retrieve(experience["embedding"], top_k=1)
                if items:
                    item = items[0]
                    old_conf = item.confidence
                    item.confidence = min(0.99, item.confidence + 0.02 * experience["learning_value"])
                    item.access_count += 1
                    item.last_access = time.time()
                    reinforcement = item.confidence - old_conf
                    details["reinforcements"].append({
                        "type": "memory_confidence",
                        "item_id": item.id,
                        "delta": round(reinforcement, 4),
                    })
            except Exception as e:
                log.debug(f"memory replay error: {e}", exc_info=True)

        if self._concept_formation and experience["learning_value"] > 0.7:
            try:
                self._concept_formation.observe_experience(
                    content=experience["answer"],
                    embedding=experience["embedding"],
                    confidence=experience["confidence"],
                )
                details["reinforcements"].append({
                    "type": "concept_formation",
                    "delta": 0.02,
                })
            except Exception as e:
                log.debug(f"concept formation replay error: {e}", exc_info=True)

        return details

    def _publish_event(self, event_type: str, data: Dict[str, Any]) -> None:
        if self._event_bus:
            try:
                self._event_bus.publish(event_type, data, source="experience_replay")
            except Exception as e:
                log.debug(f"event publish error: {e}", exc_info=True)

    def get_statistics(self) -> Dict[str, Any]:
        if not self._experiences:
            return {"total": 0, "avg_learning_value": 0.0, "by_type": {}}
        by_type: Dict[str, int] = {}
        for e in self._experiences:
            by_type[e["event_type"]] = by_type.get(e["event_type"], 0) + 1
        return {
            "total": len(self._experiences),
            "avg_learning_value": float(np.mean([e["learning_value"] for e in self._experiences])),
            "avg_confidence": float(np.mean([e["confidence"] for e in self._experiences])),
            "by_type": by_type,
            "success_rate": float(np.mean([1.0 if e["success"] else 0.0 for e in self._experiences])),
        }

    def get_state(self) -> Dict[str, Any]:
        return self.get_statistics()
