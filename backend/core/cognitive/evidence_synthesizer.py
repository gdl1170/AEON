"""Evidence Synthesizer: groups, deduplicates, and ranks evidence.

Takes the EvidenceGraph + Inferences + Conflicts and produces
a structured SynthesizedEvidence ready for NarrativeBuilder.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List

from .evidence_graph import CertaintyLevel, EvidenceGraph, EvidenceNode, _text_similarity
from .inference_engine import Conflict, Inference


@dataclass
class PrimaryClaim:
    concept: str
    content: str
    confidence: float
    certainty: CertaintyLevel
    supporting_count: int
    sources: List[str]


@dataclass
class DerivedClaim:
    conclusion: str
    confidence: float
    basis_count: int
    inference_type: str


@dataclass
class SynthesizedEvidence:
    primary_claims: List[PrimaryClaim] = field(default_factory=list)
    derived_claims: List[DerivedClaim] = field(default_factory=list)
    conflicts: List[Conflict] = field(default_factory=list)
    total_evidence: int = 0
    total_inferences: int = 0
    knowledge_gaps: List[str] = field(default_factory=list)


class EvidenceSynthesizer:

    def synthesize(
        self,
        graph: EvidenceGraph,
        inferences: List[Inference],
        conflicts: List[Conflict],
    ) -> SynthesizedEvidence:
        groups = self._group_by_concept(graph)
        groups = {k: self._deduplicate_group(v) for k, v in groups.items()}
        ranked = sorted(groups.items(), key=lambda kv: sum(n.weight for n in kv[1]), reverse=True)

        primary = self._extract_primary_claims(ranked)
        derived = self._extract_derived_claims(inferences)
        gaps = self._extract_gaps(inferences)

        return SynthesizedEvidence(
            primary_claims=primary[:5],
            derived_claims=derived[:3],
            conflicts=conflicts,
            total_evidence=len(graph.nodes),
            total_inferences=len(inferences),
            knowledge_gaps=gaps,
        )

    def _group_by_concept(self, graph: EvidenceGraph) -> Dict[str, List[EvidenceNode]]:
        groups: Dict[str, List[EvidenceNode]] = defaultdict(list)
        assigned = set()
        for node in graph.nodes:
            if node.concepts:
                for concept in node.concepts:
                    groups[concept].append(node)
                    assigned.add(node.id)
            else:
                groups.setdefault("_ungrouped", []).append(node)
        if "_ungrouped" in groups and len(groups) > 1:
            del groups["_ungrouped"]
        return dict(groups)

    def _deduplicate_group(self, nodes: List[EvidenceNode]) -> List[EvidenceNode]:
        if len(nodes) <= 1:
            return nodes
        sorted_nodes = sorted(nodes, key=lambda n: n.weight, reverse=True)
        kept = [sorted_nodes[0]]
        for n in sorted_nodes[1:]:
            if all(_text_similarity(n.content, k.content) < 0.8 for k in kept):
                kept.append(n)
        return kept

    def _extract_primary_claims(self, ranked_groups) -> List[PrimaryClaim]:
        claims = []
        for concept, nodes in ranked_groups:
            if not nodes:
                continue
            best = max(nodes, key=lambda n: n.weight)
            sources = list(dict.fromkeys(n.source_origin for n in nodes))
            claims.append(PrimaryClaim(
                concept=concept,
                content=best.content[:300],
                confidence=best._activation,
                certainty=best.certainty_label,
                supporting_count=len(nodes),
                sources=sources,
            ))
        return claims

    def _extract_derived_claims(self, inferences: List[Inference]) -> List[DerivedClaim]:
        claims = []
        for inf in inferences:
            if inf.type == "knowledge_gap":
                continue
            claims.append(DerivedClaim(
                conclusion=inf.conclusion[:300],
                confidence=inf.confidence,
                basis_count=inf.strength,
                inference_type=inf.type,
            ))
        return claims

    def _extract_gaps(self, inferences: List[Inference]) -> List[str]:
        gaps = []
        for inf in inferences:
            if inf.type == "knowledge_gap" and "gaps" in inf.metadata:
                gaps.extend(inf.metadata["gaps"])
            elif inf.type == "knowledge_gap":
                gaps.append(inf.conclusion)
        return gaps[:5]
