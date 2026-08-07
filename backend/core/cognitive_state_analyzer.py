from __future__ import annotations

import copy
import logging
import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory

log = logging.getLogger("aeon")


class CognitiveStateAnalyzer:
    """Compares cognitive state before and after learning: S(t) vs S(t+1)."""

    def __init__(self, memory: Optional[EvolutionaryMemory] = None):
        self._memory = memory
        self._snapshots: Dict[str, Dict[str, Any]] = {}

    def snapshot(self, label: str = "current") -> Dict[str, Any]:
        """Capture current cognitive state."""
        state: Dict[str, Any] = {
            "timestamp": time.time(),
            "knowledge_items": 0,
            "ephemeral_items": 0,
            "consolidated_items": 0,
            "stable_items": 0,
            "concepts": 0,
            "relations": 0,
            "avg_confidence": 0.0,
            "knowledge_states": {"observation": 0, "hypothesis": 0, "validated": 0},
            "verified_count": 0,
            "total_versions": 0,
            "memory_items": [],
        }
        if not self._memory:
            return state

        try:
            all_items = self._memory.get_all()
            state["knowledge_items"] = len(all_items)
            state["ephemeral_items"] = len(self._memory.ephemeral.items) + len(self._memory.ephemeral.hypotheses)
            state["consolidated_items"] = len(self._memory.consolidated.items)
            state["stable_items"] = len(self._memory.consolidated.stable_knowledge)

            confidences = [i.confidence for i in all_items if hasattr(i, 'confidence')]
            state["avg_confidence"] = float(np.mean(confidences)) if confidences else 0.0

            for item in all_items:
                ks = getattr(item, 'knowledge_state', 'observation') or 'observation'
                ks_str = ks.value if hasattr(ks, 'value') else str(ks)
                if ks_str in state["knowledge_states"]:
                    state["knowledge_states"][ks_str] += 1
                if getattr(item, 'verified', False):
                    state["verified_count"] += 1
                state["total_versions"] += getattr(item, 'version', 1)

            state["memory_items"] = [{
                "id": i.id,
                "confidence": float(i.confidence),
                "state": getattr(i, 'knowledge_state', 'observation'),
                "version": getattr(i, 'version', 1),
                "source": getattr(i, 'source', ''),
            } for i in all_items[:50]]
        except Exception as e:
            log.debug(f"snapshot error: {e}")

        self._snapshots[label] = state
        return state

    def diff(self, before_label: str = "before", after_label: str = "after") -> Dict[str, Any]:
        """Compare two snapshots and return evolution."""
        before = self._snapshots.get(before_label, {})
        after = self._snapshots.get(after_label, {})

        def _delta(key: str) -> Any:
            if key in before and key in after:
                b_val = before[key]
                a_val = after[key]
                if isinstance(b_val, (int, float)) and isinstance(a_val, (int, float)):
                    return a_val - b_val
            return None

        evolution = {
            "knowledge_growth": _delta("knowledge_items"),
            "consolidated_growth": _delta("consolidated_items"),
            "stable_growth": _delta("stable_items"),
            "confidence_delta": _delta("avg_confidence"),
            "verified_growth": _delta("verified_count"),
            "concept_growth": _delta("concepts"),
            "relation_growth": _delta("relations"),
            "version_growth": _delta("total_versions"),
        }

        state_shifts: Dict[str, int] = {}
        for ks in ["observation", "hypothesis", "validated"]:
            b_count = before.get("knowledge_states", {}).get(ks, 0)
            a_count = after.get("knowledge_states", {}).get(ks, 0)
            diff_count = a_count - b_count
            if diff_count != 0:
                state_shifts[ks] = diff_count

        new_items = []
        before_ids = {i["id"] for i in before.get("memory_items", [])}
        for i in after.get("memory_items", []):
            if i["id"] not in before_ids:
                new_items.append(i)

        return {
            "before": {k: v for k, v in before.items() if k != "memory_items"},
            "after": {k: v for k, v in after.items() if k != "memory_items"},
            "evolution": evolution,
            "state_shifts": state_shifts,
            "new_items": new_items[:20],
            "cognitive_change_detected": any(
                v is not None and v != 0 for v in evolution.values()
            ) or bool(state_shifts),
        }

    def clear(self) -> None:
        self._snapshots.clear()

    def get_state(self) -> Dict[str, Any]:
        return {
            "snapshots": list(self._snapshots.keys()),
            "last_snapshot": self._snapshots.get("current", {}),
        }
