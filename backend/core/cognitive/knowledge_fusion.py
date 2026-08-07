from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.utils import safe_confidence

log = logging.getLogger("aeon")


@dataclass
class FusedEvidence:
    content: str
    source_type: str
    confidence: float
    relevance: float
    origin: str
    timestamp: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "source_type": self.source_type,
            "confidence": round(self.confidence, 4),
            "relevance": round(self.relevance, 4),
            "origin": self.origin,
            "timestamp": self.timestamp,
        }


@dataclass
class FusedKnowledge:
    evidence: List[FusedEvidence] = field(default_factory=list)
    fused_answer_fragments: List[str] = field(default_factory=list)
    overall_relevance: float = 0.0
    source_diversity: int = 0
    fusion_quality: float = 0.0
    merged_embedding: Optional[np.ndarray] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evidence_count": len(self.evidence),
            "evidence": [e.to_dict() for e in self.evidence[:10]],
            "fused_answer_fragments": self.fused_answer_fragments[:5],
            "overall_relevance": round(self.overall_relevance, 4),
            "source_diversity": self.source_diversity,
            "fusion_quality": round(self.fusion_quality, 4),
        }


class KnowledgeFusion:
    """Merges knowledge from multiple sources into a unified representation.

    Sources:
    - EvolutionaryMemory (consolidated + ephemeral)
    - Embedding retrieval results
    - Knowledge Graph nodes
    - Neuron reasoning output
    - Grounded/validated documents

    Each source is scored for relevance and confidence, deduplicated by
    content similarity, and merged into a single FusedKnowledge object.
    """

    def __init__(self, dedup_threshold: float = 0.85):
        self._dedup_threshold = dedup_threshold

    def fuse(
        self,
        query_embedding: np.ndarray,
        memory_items: Optional[List[Any]] = None,
        kg_nodes: Optional[List[Any]] = None,
        kg_edges: Optional[List[Any]] = None,
        reasoning_output: Optional[Any] = None,
        grounded_items: Optional[List[Any]] = None,
        concepts: Optional[List[str]] = None,
    ) -> FusedKnowledge:
        all_evidence: List[FusedEvidence] = []

        for item in (memory_items or []):
            content = self._get_content(item)
            if not content:
                continue
            conf = safe_confidence(getattr(item, 'confidence', 0.5))
            rel = self._compute_relevance(content, query_embedding, concepts)
            all_evidence.append(FusedEvidence(
                content=content,
                source_type="memory",
                confidence=conf,
                relevance=rel,
                origin=getattr(item, 'source', 'unknown'),
                timestamp=getattr(item, 'creation_time', time.time()),
                metadata={"verified": getattr(item, 'verified', False)},
            ))

        for node in (kg_nodes or []):
            label = str(getattr(node, 'label', ''))
            if not label:
                continue
            conf = safe_confidence(getattr(node, 'confidence', 0.5))
            rel = self._compute_relevance(label, query_embedding, concepts)
            props = str(getattr(node, 'properties', ''))
            content = f"{label}: {props}" if props else label
            all_evidence.append(FusedEvidence(
                content=content,
                source_type="knowledge_graph",
                confidence=conf,
                relevance=rel,
                origin="knowledge_graph",
                timestamp=getattr(node, 'created_at', time.time()),
            ))

        if reasoning_output is not None:
            conclusion = str(getattr(reasoning_output, 'conclusion', ''))
            if conclusion and len(conclusion) > 5:
                conf = safe_confidence(getattr(reasoning_output, 'confidence', 0.6))
                rel = self._compute_relevance(conclusion, query_embedding, concepts)
                all_evidence.append(FusedEvidence(
                    content=conclusion,
                    source_type="reasoning",
                    confidence=conf,
                    relevance=rel,
                    origin="reasoning_engine",
                    timestamp=time.time(),
                ))

        for item in (grounded_items or []):
            content = self._get_content(item)
            if not content:
                continue
            conf = safe_confidence(getattr(item, 'confidence', 0.5))
            rel = self._compute_relevance(content, query_embedding, concepts)
            all_evidence.append(FusedEvidence(
                content=content,
                source_type="grounded",
                confidence=conf,
                relevance=rel,
                origin=getattr(item, 'source', 'grounded'),
                metadata={"grounded": True},
            ))

        all_evidence = self._deduplicate(all_evidence)
        all_evidence.sort(key=lambda e: e.relevance * e.confidence, reverse=True)

        fused = FusedKnowledge(
            evidence=all_evidence[:20],
            overall_relevance=self._avg_relevance(all_evidence),
            source_diversity=self._count_source_types(all_evidence),
            fusion_quality=self._compute_fusion_quality(all_evidence),
            merged_embedding=self._merge_embeddings(all_evidence, query_embedding),
        )

        fused.fused_answer_fragments = [
            e.content[:200] for e in fused.evidence
            if e.relevance > 0.3 and e.confidence > 0.3
        ][:5]

        return fused

    def _get_content(self, item: Any) -> str:
        for attr in ('content', 'text', 'answer', 'label'):
            val = getattr(item, attr, None)
            if val and isinstance(val, str) and len(val.strip()) > 2:
                return val.strip()
        return str(item)[:500] if item else ""

    def _compute_relevance(
        self, text: str, query_embedding: np.ndarray, concepts: Optional[List[str]]
    ) -> float:
        if not text:
            return 0.0

        concept_bonus = 0.0
        if concepts:
            text_lower = text.lower()
            matched = sum(1 for c in concepts if c.lower() in text_lower)
            concept_bonus = matched / max(len(concepts), 1) * 0.4

        length_factor = min(len(text) / 200.0, 1.0) * 0.3

        base = 0.3 + concept_bonus + length_factor
        return float(np.clip(base, 0.0, 1.0))

    def _deduplicate(self, evidence: List[FusedEvidence]) -> List[FusedEvidence]:
        if not evidence:
            return []

        kept: List[FusedEvidence] = []
        seen_fingerprints: List[str] = []

        for e in evidence:
            fp = e.content[:80].lower().strip()
            if fp in seen_fingerprints:
                continue
            is_dup = False
            for existing_fp in seen_fingerprints:
                if self._fingerprint_similarity(fp, existing_fp) > self._dedup_threshold:
                    is_dup = True
                    break
            if not is_dup:
                kept.append(e)
                seen_fingerprints.append(fp)

        return kept

    def _fingerprint_similarity(self, a: str, b: str) -> float:
        words_a = set(a.split())
        words_b = set(b.split())
        if not words_a or not words_b:
            return 0.0
        intersection = len(words_a & words_b)
        union = len(words_a | words_b)
        return intersection / max(union, 1)

    def _avg_relevance(self, evidence: List[FusedEvidence]) -> float:
        if not evidence:
            return 0.0
        return float(np.mean([e.relevance for e in evidence]))

    def _count_source_types(self, evidence: List[FusedEvidence]) -> int:
        return len(set(e.source_type for e in evidence))

    def _compute_fusion_quality(self, evidence: List[FusedEvidence]) -> float:
        if not evidence:
            return 0.0

        diversity = self._count_source_types(evidence) / 4.0
        avg_conf = float(np.mean([e.confidence for e in evidence]))
        avg_rel = float(np.mean([e.relevance for e in evidence]))
        count_score = min(len(evidence) / 10.0, 1.0)

        return float(np.clip(
            diversity * 0.25 + avg_conf * 0.30 + avg_rel * 0.25 + count_score * 0.20,
            0.0, 1.0,
        ))

    def _merge_embeddings(
        self, evidence: List[FusedEvidence], query_embedding: np.ndarray
    ) -> Optional[np.ndarray]:
        embeddings = []
        weights = []

        for e in evidence[:10]:
            if hasattr(e, 'metadata') and 'embedding' in e.metadata:
                emb = e.metadata['embedding']
                if emb is not None and isinstance(emb, np.ndarray):
                    embeddings.append(emb)
                    weights.append(e.confidence * e.relevance)

        if not embeddings:
            return query_embedding

        weights = np.array(weights)
        total = weights.sum()
        if total < 1e-8:
            return query_embedding

        weights = weights / total
        merged = np.zeros_like(embeddings[0])
        for w, emb in zip(weights, embeddings):
            if emb.shape == merged.shape:
                merged += w * emb

        norm = np.linalg.norm(merged)
        if norm > 1e-8:
            merged = merged / norm

        return merged
