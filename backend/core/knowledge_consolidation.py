from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Dict, Optional

log = logging.getLogger("aeon.knowledge_consolidation")


class MemoryTier(str, Enum):
    CANDIDATE = "candidate"
    SHORT_TERM = "short_term"
    LONG_TERM = "long_term"


TIER_ORDER = {
    MemoryTier.CANDIDATE: 0,
    MemoryTier.SHORT_TERM: 1,
    MemoryTier.LONG_TERM: 2,
}

CANDIDATE_MAX = 0.5
SHORT_TERM_MAX = 0.8


class KnowledgeConsolidationSystem:
    """Consolidation tiers for Knowledge Graph nodes (spec section 5).

    Candidate  (score < 0.5): new information, not yet confirmed.
    Short Term (0.5 - 0.8):   confirmed information, still stabilizing.
    Long Term  (score > 0.8): consolidated concept.

    The score grows when the concept appears in more sources, is used in
    conversations, gets connected to other concepts, or is verified.
    """

    def __init__(self, verify_bonus: float = 0.10):
        self.verify_bonus = verify_bonus

    # ── Public API ──

    def tier_for(self, score: float) -> MemoryTier:
        if score < CANDIDATE_MAX:
            return MemoryTier.CANDIDATE
        if score <= SHORT_TERM_MAX:
            return MemoryTier.SHORT_TERM
        return MemoryTier.LONG_TERM

    def score(
        self,
        confidence: float = 0.0,
        sources: int = 0,
        uses: int = 0,
        connections: int = 0,
        verified: bool = False,
        base: float = 0.0,
        reasonings: int = 0,
        contradiction_count: int = 0,
        duplicate_count: int = 0,
        semantic_consistency: Optional[float] = None,
        temporal_consistency: Optional[float] = None,
    ) -> float:
        """Composite consolidation score for a concept.

        R8 — the occurrence count never inflates the score on its own:
        ``sources``/``uses`` are saturated factors (source/3, use/10), so
        re-encountering the same fact does not keep growing an unbounded
        score. The R8 dimensions are quality penalties/rewards computed on a
        bounded scale:

        - contradiction_count      : duplicative/conflicting assertions reduce.
        - duplicate_count          : duplicated evidence reduces.
        - semantic_consistency     : 0..1 coherence of connected meanings.
        - temporal_consistency     : 0..1 stability of the evidence over time.

        The base 0.75*confidence + factors sum is unchanged when the R8
        arguments are omitted, keeping every legacy caller bit-identical.
        """
        source_factor = min(1.0, sources / 3.0)
        use_factor = min(1.0, uses / 10.0)
        connection_factor = min(1.0, connections / 5.0)
        reasoning_factor = min(1.0, reasonings / 3.0)
        quality_adj = 0.0
        # R8 — bounded penalties: each extra contradiction/duplicate degrades
        # a capped band, so the score never becomes a raw occurrence counter.
        if contradiction_count > 0:
            quality_adj -= min(0.10, 0.03 * contradiction_count)
        if duplicate_count > 0:
            quality_adj -= min(0.10, 0.02 * duplicate_count)
        if semantic_consistency is not None:
            quality_adj += 0.05 * min(1.0, max(0.0, semantic_consistency))
            if temporal_consistency is not None:
                quality_adj += 0.05 * min(1.0, max(0.0, temporal_consistency))
        score = (
            0.75 * confidence
            + 0.05 * source_factor
            + 0.05 * use_factor
            + 0.10 * connection_factor
            + (self.verify_bonus if verified else 0.0)
            + 0.05 * min(1.0, base)
            + 0.05 * reasoning_factor
            + quality_adj
        )
        return round(min(1.0, max(0.0, score)), 4)

    def update_node(self, node: Any, kg: Any = None,
                    reasoning_count: int = 0) -> MemoryTier:
        """Recompute a GraphNode consolidation and persist it on the node."""
        connections = 0
        if kg is not None and getattr(node, "id", None):
            connections = len(kg.get_edges(node.id))
        score = self.score(
            confidence=getattr(node, "confidence", 0.0),
            sources=len(getattr(node, "sources", []) or []),
            uses=getattr(node, "conversation_uses", 0),
            connections=connections,
            verified=getattr(node, "verified", False),
            base=getattr(node, "consolidation_score", 0.0),
            reasonings=reasoning_count,
        )
        if kg is not None and getattr(node, "id", None):
            from core.knowledge_acquisition_engine import authorized_write

            with authorized_write():
                kg.set_consolidation(node.id, score)
        node.consolidation_score = score
        return self.tier_for(score)

    def boost(self, node: Any, kg: Any = None,
              source: Optional[str] = None,
              example: Optional[str] = None) -> MemoryTier:
        """Apply one consolidation factor and recompute the node tier."""
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            if source is not None and getattr(node, "id", None) and kg is not None:
                kg.register_source(node.id, source)
            if example is not None and getattr(node, "id", None) and kg is not None:
                kg.add_example(node.id, example)
        return self.update_node(node, kg)

    def tier_stats(self, kg: Any) -> Dict[str, int]:
        stats = {t.value: 0 for t in MemoryTier}
        for node in getattr(kg, "nodes", {}).values():
            tier = self.tier_for(getattr(node, "consolidation_score", 0.0))
            stats[tier.value] += 1
        return stats

    def summary(self, kg: Any) -> Dict[str, Any]:
        stats = self.tier_stats(kg)
        total = sum(stats.values())
        return {
            "total_concepts": total,
            "tiers": stats,
            "long_term_pct": round(100.0 * stats["long_term"] / total, 1) if total else 0.0,
        }
