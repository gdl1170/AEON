"""HypothesisEngine: generates internal hypotheses from evidence chains.

Given evidence A→B and B→C, infers A↔C as a POSSIBLE hypothesis
with appropriate confidence based on chain strength.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .evidence_graph import EvidenceGraph, EvidenceNode, _cosine_similarity, _text_similarity


@dataclass
class Hypothesis:
    id: str
    statement: str
    confidence: float
    certainty_level: str
    chain_length: int
    basis_nodes: List[str]
    chain_description: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class HypothesisEngine:
    """Generates hypotheses from transitive relations in the evidence graph."""

    MIN_CHAIN_CONFIDENCE = 0.2
    MAX_HYPOTHESES = 5
    DECAY_PER_STEP = 0.7

    def generate(
        self,
        graph: EvidenceGraph,
        activated_neuron_ids: Optional[List[str]] = None,
    ) -> List[Hypothesis]:
        if len(graph.nodes) < 2:
            return []

        chains = self._find_chains(graph)
        transitive = self._find_transitive_relations(graph)
        similarity_hypotheses = self._similarity_bridge(graph)
        all_candidates = chains + transitive + similarity_hypotheses

        scored = sorted(all_candidates, key=lambda h: h.confidence, reverse=True)
        return scored[:self.MAX_HYPOTHESES]

    def _find_chains(self, graph: EvidenceGraph) -> List[Hypothesis]:
        hypotheses = []
        supports = {}
        for edge in graph.edges:
            if edge.relation == "supports":
                supports.setdefault(edge.source_id, []).append(edge)

        for mid_id, out_edges in supports.items():
            for in_edge in graph.incoming_edges(mid_id):
                if in_edge.relation != "supports":
                    continue
                if in_edge.source_id == mid_id:
                    continue
                source_node = graph.get_node(in_edge.source_id)
                mid_node = graph.get_node(mid_id)
                if source_node is None or mid_node is None:
                    # A dangling edge references a node that is no longer in
                    # the graph: no chain can be stated from it.
                    continue
                target_nodes = [graph.get_node(e.target_id) for e in out_edges]
                target_nodes = [t for t in target_nodes if t and t.id != in_edge.source_id]

                for target in target_nodes:
                    chain_conf = (
                        in_edge.strength
                        * min(e.strength for e in out_edges)
                        * self.DECAY_PER_STEP
                    )
                    if chain_conf < self.MIN_CHAIN_CONFIDENCE:
                        continue

                    statement = self._compose_chain_statement(source_node, mid_node, target)
                    hypotheses.append(Hypothesis(
                        id=f"hyp_chain_{source_node.id}_{target.id}",
                        statement=statement,
                        confidence=chain_conf,
                        certainty_level="possible" if chain_conf >= 0.35 else "uncertain",
                        chain_length=2,
                        basis_nodes=[source_node.id, mid_id, target.id],
                        chain_description=f"{source_node.content[:50]} → {mid_node.content[:50]} → {target.content[:50]}",
                        metadata={"chain_type": "transitive_support"},
                    ))
        return hypotheses

    def _find_transitive_relations(self, graph: EvidenceGraph) -> List[Hypothesis]:
        hypotheses = []
        supports = {}
        for edge in graph.edges:
            if edge.relation in ("supports", "extends"):
                supports.setdefault(edge.source_id, []).append(edge)

        visited = set()
        for node in graph.nodes:
            if node.id not in supports:
                continue
            for edge1 in supports[node.id]:
                n2 = graph.get_node(edge1.target_id)
                if not n2 or n2.id not in supports:
                    continue
                for edge2 in supports[n2.id]:
                    n3 = graph.get_node(edge2.target_id)
                    if not n3 or n3.id == node.id:
                        continue
                    pair = tuple(sorted([node.id, n3.id]))
                    if pair in visited:
                        continue
                    visited.add(pair)

                    chain_conf = edge1.strength * edge2.strength * self.DECAY_PER_STEP
                    if chain_conf < self.MIN_CHAIN_CONFIDENCE:
                        continue

                    sim = 0.0
                    if node.embedding is not None and n3.embedding is not None:
                        sim = _cosine_similarity(node.embedding, n3.embedding)
                    else:
                        sim = _text_similarity(node.content, n3.content)

                    if sim > 0.3:
                        chain_conf = chain_conf * 0.5 + sim * 0.5

                    statement = self._compose_bridge_statement(node, n2, n3)
                    hypotheses.append(Hypothesis(
                        id=f"hyp_trans_{node.id}_{n3.id}",
                        statement=statement,
                        confidence=chain_conf,
                        certainty_level="possible" if chain_conf >= 0.35 else "uncertain",
                        chain_length=2,
                        basis_nodes=[node.id, n2.id, n3.id],
                        chain_description=f"Chain: {node.id} → {n2.id} → {n3.id}",
                        metadata={"chain_type": "transitive_relation"},
                    ))
        return hypotheses

    def _similarity_bridge(self, graph: EvidenceGraph) -> List[Hypothesis]:
        hypotheses = []
        embeddings = [(n, n.embedding) for n in graph.nodes if n.embedding is not None]
        if len(embeddings) < 2:
            return []

        for i, (n1, e1) in enumerate(embeddings):
            for n2, e2 in embeddings[i + 1:]:
                sim = _cosine_similarity(e1, e2)
                if 0.45 < sim < 0.75:
                    shared_concepts = set(n1.concepts) & set(n2.concepts)
                    if not shared_concepts:
                        continue
                    chain_conf = sim * 0.6 + (len(shared_concepts) * 0.1)
                    chain_conf = min(0.8, chain_conf)
                    if chain_conf < self.MIN_CHAIN_CONFIDENCE:
                        continue
                    statement = (
                        f"Esiste una possibile correlazione tra concetti simili: "
                        f"'{n1.content[:60]}' e '{n2.content[:60]}'"
                    )
                    hypotheses.append(Hypothesis(
                        id=f"hyp_sim_{n1.id}_{n2.id}",
                        statement=statement,
                        confidence=chain_conf,
                        certainty_level="possible",
                        chain_length=1,
                        basis_nodes=[n1.id, n2.id],
                        chain_description=f"Similarity bridge ({sim:.2f})",
                        metadata={"chain_type": "similarity_bridge", "similarity": sim},
                    ))
        return hypotheses

    @staticmethod
    def _compose_chain_statement(source: EvidenceNode, mid: EvidenceNode, target: EvidenceNode) -> str:
        s = source.content[:80]
        m = mid.content[:80]
        t = target.content[:80]
        return (
            f"Dalla catena di evidenze: '{s}' supporta '{m}', "
            f"che a sua volta supporta '{t}'. "
            f"E possibile che esista una relazione indiretta tra '{s[:30]}' e '{t[:30]}'."
        )

    @staticmethod
    def _compose_bridge_statement(source: EvidenceNode, bridge: EvidenceNode, target: EvidenceNode) -> str:
        return (
            f"'{source.content[:60]}' e collegato a '{bridge.content[:60]}', "
            f"che e collegato a '{target.content[:60]}'. "
            f"E possibile che esista una relazione indiretta."
        )
