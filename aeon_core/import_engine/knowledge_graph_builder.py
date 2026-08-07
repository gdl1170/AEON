from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .concept_extractor import ExtractedConcept, ExtractedRelation


@dataclass
class GraphNode:
    label: str = ""
    node_type: str = "concept"
    domain: str = "general"
    confidence: float = 0.5
    properties: Dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "node_type": self.node_type,
            "domain": self.domain,
            "confidence": self.confidence,
            "properties": self.properties,
        }


@dataclass
class GraphEdge:
    subject: str = ""
    predicate: str = ""
    object: str = ""
    confidence: float = 0.5

    def to_dict(self) -> dict:
        return {
            "subject": self.subject,
            "predicate": self.predicate,
            "object": self.object,
            "confidence": self.confidence,
        }


@dataclass
class KnowledgeGraphBuildResult:
    nodes: Dict[str, GraphNode] = field(default_factory=dict)
    edges: List[GraphEdge] = field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0


class KnowledgeGraphBuilder:
    def build(self, concepts: List[ExtractedConcept],
              relations: List[ExtractedRelation]) -> KnowledgeGraphBuildResult:
        result = KnowledgeGraphBuildResult()

        for c in concepts:
            label_key = c.label.strip().lower()
            if label_key and label_key not in result.nodes:
                result.nodes[label_key] = GraphNode(
                    label=c.label,
                    domain=c.domain,
                    confidence=c.confidence,
                    properties={"frequency": c.frequency},
                )

        for r in relations:
            subj_key = r.subject.strip().lower()
            obj_key = r.object.strip().lower()

            if subj_key and subj_key not in result.nodes:
                result.nodes[subj_key] = GraphNode(
                    label=r.subject,
                    confidence=r.confidence * 0.8,
                )
            if obj_key and obj_key not in result.nodes:
                result.nodes[obj_key] = GraphNode(
                    label=r.object,
                    confidence=r.confidence * 0.8,
                )

            result.edges.append(GraphEdge(
                subject=r.subject,
                predicate=r.predicate,
                object=r.object,
                confidence=r.confidence,
            ))

        result.node_count = len(result.nodes)
        result.edge_count = len(result.edges)

        return result

    def to_dict(self, result: KnowledgeGraphBuildResult) -> dict:
        return {
            "nodes": {k: v.to_dict() for k, v in result.nodes.items()},
            "edges": [e.to_dict() for e in result.edges],
            "node_count": result.node_count,
            "edge_count": result.edge_count,
        }
