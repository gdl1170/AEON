"""Evidence Graph: structured representation of all available evidence.

Constructs a graph of evidence nodes and semantic edges from
the CognitiveRouter's accumulated pipeline state.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


class CertaintyLevel(Enum):
    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    POSSIBLE = "possible"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


class EdgeRelation(Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    EXTENDS = "extends"
    REFINES = "refines"
    CONTEXTUALIZES = "contextualizes"


@dataclass
class EvidenceNode:
    id: str
    content: str
    source_type: str
    source_origin: str
    confidence: float
    relevance: float
    weight: float
    timestamp: float
    certainty_label: CertaintyLevel = CertaintyLevel.UNKNOWN
    neuron_ids: List[str] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    embedding: Optional[np.ndarray] = field(default=None, repr=False)
    metadata: Dict[str, Any] = field(default_factory=dict)
    _activation: float = 0.0


@dataclass
class EvidenceEdge:
    source_id: str
    target_id: str
    relation: str
    strength: float
    reason: str


@dataclass
class EvidenceGraph:
    nodes: List[EvidenceNode] = field(default_factory=list)
    edges: List[EvidenceEdge] = field(default_factory=list)
    query_concepts: List[str] = field(default_factory=list)
    query_embedding: Optional[np.ndarray] = field(default=None, repr=False)

    def get_node(self, node_id: str) -> Optional[EvidenceNode]:
        for n in self.nodes:
            if n.id == node_id:
                return n
        return None

    def incoming_edges(self, node_id: str) -> List[EvidenceEdge]:
        return [e for e in self.edges if e.target_id == node_id]

    def outgoing_edges(self, node_id: str) -> List[EvidenceEdge]:
        return [e for e in self.edges if e.source_id == node_id]


def _text_similarity(a: str, b: str) -> float:
    words_a = set(a.lower().split())
    words_b = set(b.lower().split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union) if union else 0.0


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a < 1e-8 or norm_b < 1e-8:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _extract_concepts(text: str) -> List[str]:
    words = text.lower().split()
    stopwords = {
        "di", "del", "della", "dei", "degli", "il", "lo", "la", "le", "i", "gli",
        "un", "uno", "una", "e", "o", "ma", "che", "non", "si", "su", "per",
        "con", "da", "in", "a", "al", "alla", "anche", "sono", "come", "ha",
        "have", "has", "is", "are", "the", "a", "an", "and", "or", "but", "in",
        "on", "at", "to", "for", "of", "with", "by", "from", "it", "this",
        "that", "as", "be", "was", "were", "been", "being", "do", "does",
    }
    return list({w for w in words if len(w) > 2 and w not in stopwords})[:10]


def _content_fingerprint(content: str) -> str:
    return hashlib.md5(content[:80].encode()).hexdigest()[:12]


def _find_contributing_neurons(
    node: EvidenceNode,
    activated_ids: List[str],
    engine: Any,
) -> List[str]:
    if not activated_ids or not hasattr(engine, "neurons"):
        return []
    if node.embedding is None:
        return []
    scores = []
    for nid in activated_ids:
        neuron = engine.neurons.get(nid)
        if neuron and hasattr(neuron, "embedding"):
            sim = _cosine_similarity(node.embedding, neuron.embedding)
            scores.append((nid, sim))
    scores.sort(key=lambda x: x[1], reverse=True)
    return [nid for nid, sim in scores[:3] if sim > 0.3]


class EvidenceGraphBuilder:
    """Constructs an EvidenceGraph from CognitiveRouter state."""

    FALLBACK_PATTERNS = [
        "i'm unable to process",
        "non possiedo ancora conoscenza",
        "unable to process this question",
        "non ho informazioni",
        "non sono disponibili informazioni sufficienti",
        "no knowledge available",
        "ecco cosa conosco:",
        "domini:",
        "fonti:",
    ]

    def _is_fallback_content(self, content: str) -> bool:
        lower = content.lower()
        return any(p in lower for p in self.FALLBACK_PATTERNS)

    def build(
        self,
        query: str,
        embedding: np.ndarray,
        memory_items: list,
        fused_knowledge: Any = None,
        reasoning_output: Any = None,
        kg_result: Any = None,
        entities: Optional[List[str]] = None,
        concepts: Optional[List[str]] = None,
        consensus: Any = None,
        activated_neuron_ids: Optional[List[str]] = None,
        engine: Any = None,
    ) -> EvidenceGraph:
        graph = EvidenceGraph(
            query_concepts=concepts or _extract_concepts(query),
            query_embedding=embedding,
        )

        node_ids = set()

        # 1. Memory evidence nodes
        for item in memory_items:
            content = getattr(item, "content", str(item))
            if self._is_fallback_content(content):
                continue
            nid = f"mem_{item.id}"
            if nid in node_ids:
                continue
            relevance = 0.5
            if hasattr(item, "embedding") and item.embedding is not None:
                relevance = _cosine_similarity(embedding, item.embedding)
            node = EvidenceNode(
                id=nid,
                content=getattr(item, "content", str(item)),
                source_type="memory",
                source_origin=getattr(item, "source", "unknown"),
                confidence=getattr(item, "confidence", 0.5),
                relevance=max(0.0, relevance),
                weight=getattr(item, "confidence", 0.5) * max(0.0, relevance),
                timestamp=getattr(item, "creation_time", time.time()),
                concepts=_extract_concepts(getattr(item, "content", "")),
                embedding=getattr(item, "embedding", None),
            )
            graph.nodes.append(node)
            node_ids.add(nid)

        # 2. Fused evidence nodes
        if fused_knowledge and hasattr(fused_knowledge, "evidence"):
            for fe in fused_knowledge.evidence:
                if self._is_fallback_content(fe.content):
                    continue
                fp = _content_fingerprint(fe.content)
                nid = f"fused_{fp}"
                if nid in node_ids:
                    continue
                concepts_list = _extract_concepts(fe.content)
                node = EvidenceNode(
                    id=nid,
                    content=fe.content,
                    source_type=getattr(fe, "source_type", "fused"),
                    source_origin=getattr(fe, "origin", "fusion"),
                    confidence=getattr(fe, "confidence", 0.5),
                    relevance=getattr(fe, "relevance", 0.5),
                    weight=getattr(fe, "confidence", 0.5) * getattr(fe, "relevance", 0.5),
                    timestamp=getattr(fe, "timestamp", time.time()),
                    concepts=concepts_list,
                    metadata=getattr(fe, "metadata", {}),
                )
                graph.nodes.append(node)
                node_ids.add(nid)

        # 3. Reasoning conclusions
        if reasoning_output and hasattr(reasoning_output, "conclusion"):
            conclusion = getattr(reasoning_output, "conclusion", "")
            if conclusion and len(conclusion) > 10:
                conf = getattr(reasoning_output, "confidence", 0.5)
                node = EvidenceNode(
                    id="reasoning_main",
                    content=conclusion[:500],
                    source_type="reasoning",
                    source_origin="deductive_engine",
                    confidence=conf,
                    relevance=min(1.0, conf + 0.2),
                    weight=conf * 0.9,
                    timestamp=time.time(),
                    concepts=graph.query_concepts,
                )
                graph.nodes.append(node)
                node_ids.add("reasoning_main")

        # 4. KG context edges (not new nodes, just add relations as metadata)
        if kg_result and hasattr(kg_result, "edges"):
            for edge_str in kg_result.edges[:20]:
                for node in graph.nodes:
                    if hasattr(edge_str, "lower") and edge_str.lower()[:20] in node.content.lower():
                        node.metadata.setdefault("kg_relations", []).append(str(edge_str))

        # 5. Build edges (supports/contradicts)
        embeddings_map = {}
        for node in graph.nodes:
            if node.embedding is not None:
                embeddings_map[node.id] = node.embedding

        for i, n1 in enumerate(graph.nodes):
            for n2 in graph.nodes[i + 1:]:
                sim = 0.0
                if n1.id in embeddings_map and n2.id in embeddings_map:
                    sim = _cosine_similarity(embeddings_map[n1.id], embeddings_map[n2.id])
                else:
                    sim = _text_similarity(n1.content, n2.content)

                if sim > 0.65:
                    graph.edges.append(EvidenceEdge(
                        source_id=n1.id,
                        target_id=n2.id,
                        relation=EdgeRelation.SUPPORTS.value,
                        strength=sim,
                        reason="high semantic similarity",
                    ))
                elif sim < -0.2:
                    graph.edges.append(EvidenceEdge(
                        source_id=n1.id,
                        target_id=n2.id,
                        relation=EdgeRelation.CONTRADICTS.value,
                        strength=abs(sim),
                        reason="conflicting claims",
                    ))
                elif 0.4 < sim <= 0.65:
                    graph.edges.append(EvidenceEdge(
                        source_id=n1.id,
                        target_id=n2.id,
                        relation=EdgeRelation.EXTENDS.value,
                        strength=sim,
                        reason="related information",
                    ))

        # 6. Map neurons to nodes
        if activated_neuron_ids and engine:
            for node in graph.nodes:
                node.neuron_ids = _find_contributing_neurons(node, activated_neuron_ids, engine)

        return graph
