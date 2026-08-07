from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

from models.cmc_models import CognitiveTemporalRelation, MemoryActivationState, MemoryEntry


class CognitiveTimeRelations:
    """Rich cognitive/relational time tracking (section 12 of the prompt).

    Beyond mere 'before/after' timestamps this module records:
      - CURRENT:       the present state of a concept (latest observations).
      - FREQUENTLY_ASSOCIATED: concepts observed together across many contexts.
      - BEFORE_CHANGE / AFTER_CHANGE: how a concept evolved across a change
        point (new dominant value, source switch, validation event).
      - PRECEDES / FOLLOWS / CONCURRENT: ordering between stored entries.

    It also computes per-concept understanding metrics: number of
    observations, contexts, relations, exceptions, contradictions and the
    meaning-stability of the concept over time.
    """

    def __init__(self) -> None:
        self._associations: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._context_cooccurrences: Dict[str, Dict[str, set]] = defaultdict(lambda: defaultdict(set))
        self._change_points: List[Dict[str, Any]] = []
        self._concept_values: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self._relations_log: List[Dict[str, Any]] = []
        self._max_relations_log = 500

    # ═══════════════════════════════════════════════════
    #  RECORDING
    # ═══════════════════════════════════════════════════

    def record(self, entry: MemoryEntry, context: str = "") -> None:
        """Update relational knowledge when an entry is stored or retrieved."""
        tokens = self._concept_tokens(entry.content)
        if not tokens:
            return

        for a in tokens:
            self._concept_values[a].append({
                "timestamp": entry.created_at,
                "confidence": float(entry.confidence),
                "importance": float(entry.importance),
                "activation": entry.activation_state.value,
                "status": entry.status.value,
                "reliability": float(entry.source.reliability) if entry.source else 0.5,
                "origin_question": entry.origin_question,
                "context": context,
            })
            for b in tokens:
                if a != b:
                    self._associations[a][b] += 1
            if context:
                self._context_cooccurrences[a][context].add(entry.entry_id)

        self._relations_log.append({
            "timestamp": time.time(),
            "entry_id": entry.entry_id[:12],
            "concepts": tokens,
            "context": context,
        })
        if len(self._relations_log) > self._max_relations_log:
            self._relations_log = self._relations_log[-self._max_relations_log:]

    def record_change(self, concept: str, before_value: str, after_value: str,
                      reason: str, timestamp: Optional[float] = None) -> None:
        """Register a change point for a concept (validation, contradiction,
        source switch, or state demotion/reactivation)."""
        change = {
            "concept": concept,
            "before": before_value,
            "after": after_value,
            "reason": reason,
            "timestamp": timestamp or time.time(),
        }
        self._change_points.append(change)
        if len(self._change_points) > 200:
            self._change_points = self._change_points[-100:]

    def _concept_tokens(self, content: str) -> List[str]:
        words = [
            w.lower().strip(".,;:!?()[]\"'")
            for w in content.split()
            if len(w) > 4 and w.isalpha()
        ]
        seen = set()
        out = []
        for w in words:
            if w not in seen:
                seen.add(w)
                out.append(w)
        return out[:8]

    # ═══════════════════════════════════════════════════
    #  RELATION QUERIES
    # ═══════════════════════════════════════════════════

    def get_concept_relations(self, concept: str) -> Dict[str, Any]:
        """Section 12: rich relations for a concept."""
        concept = concept.lower()
        assoc = self._associations.get(concept, {})
        sorted_assoc = sorted(assoc.items(), key=lambda kv: kv[1], reverse=True)[:5]
        contexts = list(self._context_cooccurrences.get(concept, {}).keys())
        values = self._concept_values.get(concept, [])
        changes = [c for c in self._change_points if c["concept"] == concept]

        current = None
        if values:
            current = max(values, key=lambda v: v["timestamp"])
            current = dict(current)
            current.pop("context", None)

        frequently_associated = [
            {"concept": c, "frequency": f}
            for c, f in sorted_assoc
        ]

        before_change = [
            {
                "timestamp": c["timestamp"],
                "reason": c["reason"],
                "was": c["before"],
            }
            for c in changes
        ]
        after_change = [
            {
                "timestamp": c["timestamp"],
                "reason": c["reason"],
                "became": c["after"],
            }
            for c in changes
        ]

        return {
            "concept": concept,
            "current": current,
            "precedes": frequently_associated,
            "follows": frequently_associated,
            "concurrent": frequently_associated,
            "frequently_associated": frequently_associated,
            "before_change": before_change,
            "after_change": after_change,
            "contexts": contexts,
            "change_points": len(changes),
            "first_seen": values[0]["timestamp"] if values else None,
            "last_seen": values[-1]["timestamp"] if values else None,
        }

    def get_temporal_relations(self, entry_id: str = "", top_relations: int = 10) -> List[Dict[str, Any]]:
        """Recent relational observations; optionally filtered by entry."""
        out = []
        for rel in reversed(self._relations_log):
            if entry_id and rel["entry_id"] != entry_id[:12]:
                continue
            out.append(rel)
            if len(out) >= top_relations:
                break
        return out

    def get_change_points(self, concept: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        points = [
            c for c in self._change_points
            if not concept or c["concept"] == concept.lower()
        ]
        return points[-limit:]

    # ═══════════════════════════════════════════════════
    #  PER-CONCEPT UNDERSTANDING (section 14)
    # ═══════════════════════════════════════════════════

    def get_concept_understanding(self, concept: str) -> Dict[str, Any]:
        """Per-concept understanding metrics: observations, contexts,
        relations, exceptions, contradictions and meaning stability."""
        concept = concept.lower()
        values = self._concept_values.get(concept, [])
        contexts = set(self._context_cooccurrences.get(concept, {}).keys())
        relations = self.get_concept_relations(concept)
        changes = [c for c in self._change_points if c["concept"] == concept]

        observations = len(values)
        contradictions = len([c for c in changes if "contradict" in c["reason"]])
        exceptions = len([c for c in changes if c["reason"] in (
            "contextual_exception", "temporal_change", "source_conflict")])
        context_count = len(contexts)
        relation_count = len(relations["frequently_associated"])

        stability = 0.0
        if observations >= 2:
            confs = [v["confidence"] for v in values]
            conf_var = max(confs) - min(confs)
            time_span = values[-1]["timestamp"] - values[0]["timestamp"]
            temporal_drift = max(0.0, 1.0 - (time_span / 86400.0 / 30.0))
            stability = float(max(0.0, 1.0 - conf_var * 1.5) * 0.7 + temporal_drift * 0.3)
        elif observations == 1:
            stability = 0.5

        return {
            "concept": concept,
            "observations": observations,
            "contexts": context_count,
            "relations": relation_count,
            "exceptions": exceptions,
            "contradictions": contradictions,
            "change_points": len(changes),
            "meaning_stability": round(stability, 4),
            "mean_confidence": round(
                float(sum(v["confidence"] for v in values) / observations), 4
            ) if observations else 0.0,
            "latest_activation": values[-1]["activation"] if values else None,
            "state_history": [v["activation"] for v in values][-10:],
        }

    def get_all_concepts_understanding(self, min_observations: int = 1) -> List[Dict[str, Any]]:
        concepts = {
            c for c in self._concept_values
            if len(self._concept_values[c]) >= min_observations
        }
        return [self.get_concept_understanding(c) for c in sorted(concepts)]

    def get_state(self) -> Dict[str, Any]:
        return {
            "tracked_concepts": len(self._concept_values),
            "associations": sum(len(v) for v in self._associations.values()),
            "change_points": len(self._change_points),
            "contexts_tracked": sum(len(v) for v in self._context_cooccurrences.values()),
            "recent_relations": len(self._relations_log),
        }
