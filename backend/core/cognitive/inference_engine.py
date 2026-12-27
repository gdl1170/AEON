"""Inference Engine: propagation, inference, conflict detection/resolution.

Purely deterministic, no LLM. Works on EvidenceGraph to produce
Inferences, Conflicts, and classify certainty levels.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .evidence_graph import (
    CertaintyLevel,
    EdgeRelation,
    EvidenceGraph,
    EvidenceNode,
    _cosine_similarity,
    _text_similarity,
)


@dataclass
class Inference:
    type: str
    conclusion: str
    confidence: float
    basis: List[str]
    strength: int
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Conflict:
    claim_a: str
    claim_b: str
    source_a: str
    source_b: str
    confidence_a: float
    confidence_b: float
    resolution: str
    winner: Optional[str] = None
    loser: Optional[str] = None
    explanation: str = ""


_SOURCE_AUTHORITY = {
    "experience": 0.9,
    "consolidated": 0.85,
    "memory": 0.7,
    "web": 0.6,
    "file": 0.75,
    "inference": 0.5,
    "neural": 0.4,
    "ephemeral": 0.5,
    "unknown": 0.3,
}


class InferenceEngine:
    """Runs activation propagation, generates inferences, detects conflicts."""

    def __init__(self, max_propagation_rounds: int = 3, convergence_threshold: float = 0.01):
        self.max_rounds = max_propagation_rounds
        self.threshold = convergence_threshold

    @staticmethod
    def infer_transitive_relations(
        relations: List[Dict[str, Any]],
        subject: str,
        predicate: str,
        object_: str,
        max_depth: int = 5,
    ) -> Optional[Inference]:
        """Return a proof-backed transitive conclusion, never a neural guess.

        ``relations`` are evidence records with subject/predicate/object and
        optional provenance/evidence fields. Only the requested predicate is
        traversed, so unrelated graph edges cannot manufacture a conclusion.
        The returned basis contains every premise in the proof path.
        """
        if not subject or not predicate or not object_ or max_depth < 1:
            return None
        adjacency: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for relation in relations or []:
            if not isinstance(relation, dict):
                continue
            if relation.get("predicate") != predicate:
                continue
            source = str(relation.get("subject") or "").strip()
            target = str(relation.get("object") or "").strip()
            if source and target:
                adjacency[source].append(relation)

        queue: List[Tuple[str, List[Dict[str, Any]]]] = [(subject, [])]
        visited = {subject}
        while queue:
            current, path = queue.pop(0)
            if len(path) >= max_depth:
                continue
            for relation in adjacency.get(current, []):
                next_node = str(relation.get("object") or "").strip()
                next_path = path + [relation]
                if next_node == object_:
                    basis = [str(r.get("id") or r.get("evidence_id") or r) for r in next_path]
                    provenance = [r.get("provenance") for r in next_path if r.get("provenance")]
                    return Inference(
                        type="transitive_relation",
                        conclusion=f"{subject} {predicate} {object_}",
                        confidence=min(float(r.get("confidence", 1.0)) for r in next_path),
                        basis=basis,
                        strength=len(next_path),
                        metadata={
                            "evidence_type": "INFERRED_EVIDENCE",
                            "path": [f"{r.get('subject')} {predicate} {r.get('object')}" for r in next_path],
                            "depth": len(next_path),
                            "provenance": provenance,
                        },
                    )
                if next_node not in visited:
                    visited.add(next_node)
                    queue.append((next_node, next_path))
        return None

    def run(
        self,
        graph: EvidenceGraph,
        query_concepts: Optional[List[str]] = None,
    ) -> Tuple[List[Inference], List[Conflict]]:
        self._propagate(graph)
        inferences = self._infer(graph, query_concepts or graph.query_concepts)
        conflicts = self._detect_conflicts(graph)
        return inferences, conflicts

    def _propagate(self, graph: EvidenceGraph) -> None:
        for node in graph.nodes:
            node._activation = node.confidence * 0.5 + node.relevance * 0.5

        for _ in range(self.max_rounds):
            deltas = []
            for node in graph.nodes:
                incoming = []
                for edge in graph.incoming_edges(node.id):
                    source = graph.get_node(edge.source_id)
                    if source:
                        incoming.append(edge.strength * source._activation)
                if incoming:
                    neighbor_avg = sum(incoming) / len(incoming)
                    new_act = 0.6 * node._activation + 0.4 * neighbor_avg
                    deltas.append(abs(new_act - node._activation))
                    node._activation = max(0.01, min(0.99, new_act))
            if deltas and max(deltas) < self.threshold:
                break

    def _infer(self, graph: EvidenceGraph, query_concepts: List[str]) -> List[Inference]:
        inferences = []
        inferences.extend(self._convergent_evidence(graph))
        inferences.extend(self._reasoning_backed(graph))
        inferences.extend(self._knowledge_gaps(graph, query_concepts))
        inferences.sort(key=lambda i: i.confidence * max(i.strength, 1), reverse=True)
        return inferences

    def _convergent_evidence(self, graph: EvidenceGraph) -> List[Inference]:
        concept_nodes: Dict[str, List[EvidenceNode]] = defaultdict(list)
        for node in graph.nodes:
            for concept in node.concepts:
                concept_nodes[concept].append(node)

        inferences = []
        for concept, nodes in concept_nodes.items():
            active_nodes = [n for n in nodes if n._activation > 0.3]
            if len(active_nodes) < 2:
                continue
            combined_conf = self._geometric_mean([n._activation for n in active_nodes])
            sources = list(dict.fromkeys(n.source_origin for n in active_nodes))
            if combined_conf > 0.2:
                inferences.append(Inference(
                    type="convergent_evidence",
                    conclusion=self._compose_conclusion(active_nodes, concept),
                    confidence=combined_conf,
                    basis=[n.id for n in active_nodes],
                    strength=len(active_nodes),
                    metadata={"sources": sources, "concept": concept},
                ))
        return inferences

    def _reasoning_backed(self, graph: EvidenceGraph) -> List[Inference]:
        reasoning_nodes = [n for n in graph.nodes if n.source_type == "reasoning"]
        evidence_nodes = [n for n in graph.nodes if n.source_type in ("memory", "fused")]
        if not reasoning_nodes:
            return []

        inferences = []
        for rnode in reasoning_nodes:
            supporting = []
            for enode in evidence_nodes:
                if enode.embedding is not None and rnode.embedding is not None:
                    sim = _cosine_similarity(rnode.embedding, enode.embedding)
                else:
                    sim = _text_similarity(rnode.content, enode.content)
                if sim > 0.4:
                    supporting.append(enode)

            if supporting:
                avg_support = sum(e._activation for e in supporting) / len(supporting)
                enhanced_conf = rnode._activation * 0.6 + avg_support * 0.4
                inferences.append(Inference(
                    type="reasoning_backed",
                    conclusion=rnode.content[:300],
                    confidence=enhanced_conf,
                    basis=[rnode.id] + [e.id for e in supporting],
                    strength=len(supporting) + 1,
                    metadata={"supporting_sources": [e.source_origin for e in supporting]},
                ))
            else:
                inferences.append(Inference(
                    type="reasoning_standalone",
                    conclusion=rnode.content[:300],
                    confidence=rnode._activation * 0.7,
                    basis=[rnode.id],
                    strength=1,
                ))
        return inferences

    def _knowledge_gaps(self, graph: EvidenceGraph, query_concepts: List[str]) -> List[Inference]:
        covered = set()
        for node in graph.nodes:
            covered.update(c.lower() for c in node.concepts)
        stopwords = {
            "cosa", "sai", "fare", "come", "quando", "dove", "perche", "chi",
            "quali", "qual", "dimmi", "spiega", "informazioni", "conosci",
            "what", "how", "when", "where", "why", "who", "which", "tell",
            "know", "about", "can", "do", "you", "neuroni", "neurone",
            "quanti", "quante", "quanto", "molto", "poco", "tutto",
            "hanno", "fatto", "stato", "essere", "avere",
        }
        gaps = [
            c for c in query_concepts
            if c.lower() not in covered
            and c.lower() not in stopwords
            and len(c) > 5
        ]
        if not gaps:
            return []
        return [Inference(
            type="knowledge_gap",
            conclusion=f"Mancano informazioni su: {', '.join(gaps[:5])}",
            confidence=0.0,
            basis=[],
            strength=0,
            metadata={"gaps": gaps},
        )]

    def _detect_conflicts(self, graph: EvidenceGraph) -> List[Conflict]:
        conflicts = []
        seen_pairs = set()
        for edge in graph.edges:
            if edge.relation != EdgeRelation.CONTRADICTS.value:
                continue
            pair = tuple(sorted([edge.source_id, edge.target_id]))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            n1 = graph.get_node(edge.source_id)
            n2 = graph.get_node(edge.target_id)
            if not n1 or not n2:
                continue

            w1 = n1._activation * (1 + len(n1.neuron_ids) * 0.1)
            w2 = n2._activation * (1 + len(n2.neuron_ids) * 0.1)
            conf_gap = abs(w1 - w2)

            if conf_gap > 0.3:
                resolution = "strong_precedence"
            elif conf_gap > 0.1:
                resolution = "weak_precedence"
            else:
                resolution = "unresolved"

            winner = n1 if w1 >= w2 else n2
            loser = n2 if w1 >= w2 else n1

            conflicts.append(Conflict(
                claim_a=n1.content[:200],
                claim_b=n2.content[:200],
                source_a=n1.source_origin,
                source_b=n2.source_origin,
                confidence_a=n1._activation,
                confidence_b=n2._activation,
                resolution=resolution,
                winner=winner.content[:200] if resolution != "unresolved" else None,
                loser=loser.content[:200] if resolution != "unresolved" else None,
                explanation=(
                    f"Fonte '{winner.source_origin}' ({winner._activation:.0%}) "
                    f"prevalsa su '{loser.source_origin}' ({loser._activation:.0%})"
                    if resolution != "unresolved"
                    else f"Fonti contraddittorie con simile affidabilita ({n1._activation:.0%} vs {n2._activation:.0%})"
                ),
            ))
        return conflicts

    @staticmethod
    def classify_certainty(node: EvidenceNode, graph: EvidenceGraph) -> CertaintyLevel:
        supporters = set()
        has_conflict = False
        for edge in graph.edges:
            if edge.relation == EdgeRelation.CONTRADICTS.value:
                if edge.source_id == node.id or edge.target_id == node.id:
                    has_conflict = True
            if edge.relation == EdgeRelation.SUPPORTS.value:
                other = edge.target_id if edge.source_id == node.id else edge.source_id
                if other == node.id:
                    continue
                other_node = graph.get_node(other)
                if other_node:
                    supporters.add(other_node.source_origin)

        conf = node._activation
        source_count = len(supporters)

        if conf >= 0.8 and source_count >= 2 and not has_conflict:
            return CertaintyLevel.CONFIRMED
        elif conf >= 0.6 and source_count >= 1:
            return CertaintyLevel.PROBABLE
        elif conf >= 0.35 and (node.source_type == "reasoning" or source_count >= 1):
            return CertaintyLevel.POSSIBLE
        elif conf >= 0.15:
            return CertaintyLevel.UNCERTAIN
        else:
            return CertaintyLevel.UNKNOWN

    @staticmethod
    def resolve_conflicts(conflicts: List[Conflict]) -> List[Conflict]:
        for c in conflicts:
            if c.resolution == "unresolved":
                auth_a = _SOURCE_AUTHORITY.get(c.source_a, 0.3)
                auth_b = _SOURCE_AUTHORITY.get(c.source_b, 0.3)
                gap = abs(auth_a - auth_b)
                if gap > 0.2:
                    c.resolution = "authority_precedence"
                    if auth_a >= auth_b:
                        c.winner = c.claim_a
                        c.loser = c.claim_b
                    else:
                        c.winner = c.claim_b
                        c.loser = c.claim_a
                    c.explanation = (
                        f"Risolto per autorita della fonte: "
                        f"'{c.source_a}' ({auth_a:.0%}) vs '{c.source_b}' ({auth_b:.0%})"
                    )
        return conflicts

    @staticmethod
    def _geometric_mean(values: List[float]) -> float:
        positive = [max(v, 1e-10) for v in values if v > 0]
        if not positive:
            return 0.0
        log_sum = sum(math.log(v) for v in positive)
        return math.exp(log_sum / len(positive))

    @staticmethod
    def _compose_conclusion(nodes: List[EvidenceNode], concept: str) -> str:
        contents = []
        seen = set()
        for n in sorted(nodes, key=lambda x: x._activation, reverse=True):
            short = n.content[:150].strip()
            if short not in seen and short:
                seen.add(short)
                contents.append(short)
            if len(contents) >= 3:
                break
        return "; ".join(contents) if contents else f"Informazioni disponibili su {concept}"
