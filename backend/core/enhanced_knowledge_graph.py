"""Enhanced Knowledge Graph — step of the Knowledge Pipeline (FASE 5.2–5.18).

Stores knowledge facts with categorized relations, hierarchical/subgraph
queries and statistics. All writes into the graph are gated by the
``kg_authority_router`` (flag ``KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED``,
default OFF). This module contains no runtime change from FASE 5.18: it is
documented here as part of the Knowledge Pipeline reference."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from core.knowledge_facts import KnowledgeFact


class RelationCategory(str, Enum):
    HIERARCHICAL = "hierarchical"
    CAUSAL = "causal"
    TEMPORAL = "temporal"
    MERONYMIC = "meronymic"
    ASSOCIATIVE = "associative"
    LOGICAL = "logical"
    EVIDENTIAL = "evidential"


RELATION_TAXONOMY = {
    "is_a":           {"category": RelationCategory.HIERARCHICAL, "inverse": "specializes",    "transitive": True,  "symmetric": False},
    "specializes":    {"category": RelationCategory.HIERARCHICAL, "inverse": "is_a",           "transitive": True,  "symmetric": False},
    "part_of":        {"category": RelationCategory.MERONYMIC,    "inverse": "contains",        "transitive": True,  "symmetric": False},
    "contains":       {"category": RelationCategory.MERONYMIC,    "inverse": "part_of",         "transitive": True,  "symmetric": False},
    "causes":         {"category": RelationCategory.CAUSAL,       "inverse": "caused_by",       "transitive": True,  "symmetric": False},
    "caused_by":      {"category": RelationCategory.CAUSAL,       "inverse": "causes",          "transitive": True,  "symmetric": False},
    "affects":        {"category": RelationCategory.CAUSAL,       "inverse": "affected_by",     "transitive": False, "symmetric": False},
    "depends_on":     {"category": RelationCategory.CAUSAL,       "inverse": "required_by",     "transitive": True,  "symmetric": False},
    "requires":       {"category": RelationCategory.CAUSAL,       "inverse": "required_by",     "transitive": False, "symmetric": False},
    "precedes":       {"category": RelationCategory.TEMPORAL,     "inverse": "follows",         "transitive": True,  "symmetric": False},
    "follows":        {"category": RelationCategory.TEMPORAL,     "inverse": "precedes",        "transitive": True,  "symmetric": False},
    "same_as":        {"category": RelationCategory.LOGICAL,      "inverse": "same_as",         "transitive": True,  "symmetric": True},
    "opposes":        {"category": RelationCategory.LOGICAL,      "inverse": "opposes",         "transitive": False, "symmetric": True},
    "has_property":   {"category": RelationCategory.ASSOCIATIVE,  "inverse": "property_of",     "transitive": False, "symmetric": False},
    "has":            {"category": RelationCategory.ASSOCIATIVE,  "inverse": "property_of",     "transitive": False, "symmetric": False},
    "associated_with": {"category": RelationCategory.ASSOCIATIVE, "inverse": "associated_with", "transitive": False, "symmetric": True},
    "evidence_for":   {"category": RelationCategory.EVIDENTIAL,   "inverse": "supported_by",    "transitive": False, "symmetric": False},
    "evidence_against": {"category": RelationCategory.EVIDENTIAL, "inverse": "contradicted_by", "transitive": False, "symmetric": False},
    "contradicts":    {"category": RelationCategory.LOGICAL,      "inverse": "contradicted_by", "transitive": False, "symmetric": True},
    "produces":       {"category": RelationCategory.CAUSAL,       "inverse": "produced_by",     "transitive": False, "symmetric": False},
    "produced_by":    {"category": RelationCategory.CAUSAL,       "inverse": "produces",        "transitive": False, "symmetric": False},
    "related":        {"category": RelationCategory.ASSOCIATIVE,  "inverse": "related",         "transitive": False, "symmetric": True},
    "supports":       {"category": RelationCategory.ASSOCIATIVE,  "inverse": "supported_by",    "transitive": False, "symmetric": False},
    "supported_by":   {"category": RelationCategory.ASSOCIATIVE,  "inverse": "supports",        "transitive": False, "symmetric": False},
    "uses":           {"category": RelationCategory.ASSOCIATIVE,  "inverse": "used_by",         "transitive": False, "symmetric": False},
    "used_by":        {"category": RelationCategory.ASSOCIATIVE,  "inverse": "uses",            "transitive": False, "symmetric": False},
    "improves":       {"category": RelationCategory.CAUSAL,       "inverse": "improved_by",     "transitive": False, "symmetric": False},
    "improved_by":    {"category": RelationCategory.CAUSAL,       "inverse": "improves",        "transitive": False, "symmetric": False},
    "enables":        {"category": RelationCategory.CAUSAL,       "inverse": "enabled_by",      "transitive": False, "symmetric": False},
    "enabled_by":     {"category": RelationCategory.CAUSAL,       "inverse": "enables",         "transitive": False, "symmetric": False},
    "co_occurring":   {"category": RelationCategory.ASSOCIATIVE,  "inverse": "co_occurring",    "transitive": False, "symmetric": True},
}


@dataclass
class GraphNode:
    id: str
    label: str
    node_type: str
    embedding: np.ndarray
    description: str = ""
    confidence: float = 0.5
    source: str = "derived"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    access_count: int = 0
    properties: Dict[str, Any] = field(default_factory=dict)
    examples: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    consolidation_score: float = 0.0
    conversation_uses: int = 0
    verified: bool = False
    facts: List[KnowledgeFact] = field(default_factory=list)

    def add_fact(self, content: str, kind: str = "fact",
                 confidence: float = 0.5,
                 sources: List = None, premises: List[str] = None,
                 rules: List[str] = None) -> bool:
        """Attach a knowledge fact (fact/inference/hypothesis) to this node."""
        content = (content or "").strip()
        if not content:
            return False
        fact = KnowledgeFact(
            content=content,
            kind=kind,
            confidence=float(confidence),
            sources=list(sources or []),
            premises=list(premises or []),
            rules=list(rules or []),
        )
        self.facts.append(fact)
        self.updated_at = time.time()
        if kind == "fact" and not self.description:
            self.description = content[:200]
        return True

    def get_facts(self, kind: Optional[str] = None) -> List[KnowledgeFact]:
        if kind is None:
            return list(self.facts)
        return [f for f in self.facts if f.kind == kind]

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label[:50],
            "type": self.node_type,
            "confidence": round(self.confidence, 3),
            "source": self.source,
            "access_count": self.access_count,
            "age": round(time.time() - self.created_at, 1),
            "consolidation_score": round(self.consolidation_score, 3),
            "conversation_uses": self.conversation_uses,
            "verified": self.verified,
            "sources": list(self.sources)[-10:],
        }


@dataclass
class GraphEdge:
    id: str
    source_id: str
    target_id: str
    relation_type: str
    category: str
    weight: float
    confidence: float = 0.5
    source: str = "derived"
    evidence: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)
    kind: str = "fact"
    premises: List[str] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "source": self.source_id[:8],
            "target": self.target_id[:8],
            "type": self.relation_type,
            "category": self.category,
            "weight": round(self.weight, 3),
            "confidence": round(self.confidence, 3),
        }


class EnhancedKnowledgeGraph:
    def __init__(self):
        self.nodes: Dict[str, GraphNode] = {}
        self.edges: List[GraphEdge] = []
        self._node_index: Dict[str, str] = {}  # label.lower() -> id
        self._type_index: Dict[str, List[str]] = {}  # node_type -> [ids]
        self._edge_index: Dict[str, List[int]] = {}  # node_id -> edge indices
        # Cognitive invariant: the shared Knowledge Graph is written only
        # through the Knowledge Acquisition Engine. Every mutating call is
        # checked against the write guard. Any standalone instance is
        # protected by the same default guard: a mutation is allowed only
        # while the KAE write authorization context is active (i.e. inside
        # `authorized_write()`).
        self._write_guard: Optional[Callable[[str], bool]] = None
        self._guard_violations: List[Dict[str, Any]] = []
        self._has_explicit_guard = False

    def _resolve_guard(self) -> Optional[Callable[[str], bool]]:
        """Return the effective write guard. A standalone instance (no
        explicit guard installed) falls back to the canonical KAE
        authorization callback, so its mutations are denied unless the
        caller runs inside `authorized_write()`."""
        if self._has_explicit_guard:
            return self._write_guard
        # Lazy import avoids any import-order cycle: the KAE registers the
        # same `is_write_authorized` callback on the runtime KG instance.
        try:
            from core.knowledge_acquisition_engine import is_write_authorized
            return is_write_authorized
        except Exception:
            return self._write_guard

    def set_write_guard(self, guard: Callable[[str], bool]) -> None:
        """Install the invariant guard. `guard(op)` returns True when the
        caller is authorized (i.e. the KAE write context is active)."""
        self._write_guard = guard
        self._has_explicit_guard = True

    def write_guard_violations(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self._guard_violations[-limit:]

    def _check_write(self, op: str) -> None:
        guard = self._write_guard
        if not guard and not self._has_explicit_guard:
            guard = self._resolve_guard()
        if guard is None:
            return
        try:
            authorized = bool(guard())
        except TypeError:
            authorized = bool(guard(op))
        if authorized:
            return
        self._guard_violations.append({
            "op": op,
            "timestamp": time.time(),
            "message": "KG write outside Knowledge Acquisition Engine",
        })
        raise PermissionError(
            f"KG write '{op}' denied: the Knowledge Graph is shared semantic "
            "memory; only the Knowledge Acquisition Engine may modify it "
            "(cognitive invariant)."
        )

    def add_node(self, label: str, node_type: str = "concept",
                 embedding: Optional[np.ndarray] = None,
                 description: str = "", confidence: float = 0.5,
                 source: str = "derived", properties: Dict = None) -> str:
        self._check_write("add_node")
        existing = self._node_index.get(label.lower().strip())
        if existing:
            node = self.nodes[existing]
            node.access_count += 1
            node.confidence = min(1.0, node.confidence + 0.02)
            node.updated_at = time.time()
            return existing
        nid = str(uuid.uuid4())[:8]
        emb = embedding if embedding is not None else np.zeros(384)
        node = GraphNode(
            id=nid, label=label, node_type=node_type,
            embedding=emb, description=description,
            confidence=confidence, source=source,
            properties=properties or {},
        )
        self.nodes[nid] = node
        self._node_index[label.lower().strip()] = nid
        self._type_index.setdefault(node_type, []).append(nid)
        return nid

    def add_edge(self, source_id: str, target_id: str,
                 relation_type: str = "related",
                 weight: float = 0.5, confidence: float = 0.5,
                 source: str = "derived", evidence: List[str] = None,
                 kind: str = "fact", premises: List[str] = None,
                 rules: List[str] = None,
                 sources: List[Dict[str, Any]] = None) -> Optional[str]:
        self._check_write("add_edge")
        if source_id not in self.nodes or target_id not in self.nodes:
            return None
        info = RELATION_TAXONOMY.get(relation_type, {"category": "associative", "transitive": False, "symmetric": False})
        if info["symmetric"]:
            existing_sym = self._find_existing_edge(target_id, source_id, relation_type)
            if existing_sym is not None:
                self.edges[existing_sym].weight = min(1.0, self.edges[existing_sym].weight + 0.1)
                self.edges[existing_sym].last_used = time.time()
                return self.edges[existing_sym].id
        existing = self._find_existing_edge(source_id, target_id, relation_type)
        if existing is not None:
            edge = self.edges[existing]
            edge.weight = min(1.0, edge.weight + 0.1)
            edge.last_used = time.time()
            if evidence:
                edge.evidence.extend(evidence)
                edge.evidence = edge.evidence[-30:]
            if sources:
                edge.sources.extend(sources)
                edge.sources = edge.sources[-30:]
            return edge.id
        eid = str(uuid.uuid4())[:8]
        edge = GraphEdge(
            id=eid, source_id=source_id, target_id=target_id,
            relation_type=relation_type,
            category=info["category"],
            weight=weight, confidence=confidence,
            source=source, evidence=evidence or [],
            kind=kind, premises=list(premises or []),
            rules=list(rules or []), sources=list(sources or []),
        )
        self.edges.append(edge)
        idx = len(self.edges) - 1
        self._edge_index.setdefault(source_id, []).append(idx)
        self._edge_index.setdefault(target_id, []).append(idx)
        if len(self.edges) > 10000:
            stale = sorted(self.edges, key=lambda e: e.last_used)[:2000]
            stale_ids = {e.id for e in stale}
            self.edges = [e for e in self.edges if e.id not in stale_ids]
            self._rebuild_edge_index()
        return eid

    def _find_existing_edge(self, source_id: str, target_id: str,
                            relation_type: str) -> Optional[int]:
        for idx in self._edge_index.get(source_id, []):
            if idx < len(self.edges):
                e = self.edges[idx]
                if e.source_id == source_id and e.target_id == target_id and e.relation_type == relation_type:
                    return idx
        return None

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        node = self.nodes.get(node_id)
        if node:
            node.access_count += 1
        return node

    def find_node(self, label: str) -> Optional[GraphNode]:
        nid = self._node_index.get(label.lower().strip())
        return self.nodes.get(nid) if nid else None

    def add_example(self, node_id: str, example: str) -> bool:
        self._check_write("add_example")
        node = self.nodes.get(node_id)
        if node is None or not example:
            return False
        if example not in node.examples:
            node.examples.append(example)
            node.examples = node.examples[-20:]
            node.updated_at = time.time()
        return True

    def register_source(self, node_id: str, source: str) -> bool:
        self._check_write("register_source")
        node = self.nodes.get(node_id)
        if node is None or not source:
            return False
        if source not in node.sources:
            node.sources.append(source)
            node.sources = node.sources[-50:]
            node.updated_at = time.time()
        return True

    def record_usage(self, node_id: str) -> bool:
        self._check_write("record_usage")
        node = self.nodes.get(node_id)
        if node is None:
            return False
        node.conversation_uses += 1
        node.access_count += 1
        node.updated_at = time.time()
        return True

    def mark_verified(self, node_id: str) -> bool:
        self._check_write("mark_verified")
        node = self.nodes.get(node_id)
        if node is None:
            return False
        node.verified = True
        node.updated_at = time.time()
        return True

    def set_consolidation(self, node_id: str, score: float) -> bool:
        self._check_write("set_consolidation")
        node = self.nodes.get(node_id)
        if node is None:
            return False
        node.consolidation_score = round(float(score), 4)
        node.updated_at = time.time()
        return True

    def find_nodes_by_type(self, node_type: str) -> List[GraphNode]:
        return [self.nodes[nid] for nid in self._type_index.get(node_type, []) if nid in self.nodes]

    def get_edges(self, node_id: str, relation_type: Optional[str] = None) -> List[GraphEdge]:
        result = []
        for idx in self._edge_index.get(node_id, []):
            if idx < len(self.edges):
                e = self.edges[idx]
                if relation_type is None or e.relation_type == relation_type:
                    result.append(e)
        return result

    def get_neighbors(self, node_id: str, relation_type: Optional[str] = None,
                      max_depth: int = 1) -> Dict[str, Dict]:
        result = {}
        visited = {node_id}
        queue: List[Tuple[str, int]] = [(node_id, 0)]
        while queue:
            current, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            for e in self.get_edges(current, relation_type):
                neighbor = e.target_id if e.source_id == current else e.source_id
                if neighbor not in visited:
                    visited.add(neighbor)
                    node = self.nodes.get(neighbor)
                    if node:
                        result[neighbor] = {"node": node.to_dict(), "edge": e.to_dict(),
                                            "depth": depth + 1}
                    queue.append((neighbor, depth + 1))
        return result

    def find_path(self, source_id: str, target_id: str,
                  max_depth: int = 5) -> List[GraphEdge]:
        if source_id not in self.nodes or target_id not in self.nodes:
            return []
        visited = {source_id}
        queue: List[Tuple[str, List[GraphEdge]]] = [(source_id, [])]
        while queue:
            current, path = queue.pop(0)
            if len(path) >= max_depth:
                continue
            for e in self.get_edges(current):
                neighbor = e.target_id if e.source_id == current else e.source_id
                if neighbor == target_id:
                    return path + [e]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [e]))
        return []

    def get_subgraph(self, root_id: str, relation_types: Optional[List[str]] = None,
                     max_depth: int = 3) -> Dict:
        nodes_dict = {}
        edges_list = []
        if root_id not in self.nodes:
            return {"nodes": [], "edges": []}
        visited = {root_id}
        queue: List[Tuple[str, int]] = [(root_id, 0)]
        while queue:
            current, depth = queue.pop(0)
            if depth > max_depth:
                continue
            node = self.nodes.get(current)
            if node:
                nodes_dict[current] = node.to_dict()
            for e in self.get_edges(current):
                if relation_types and e.relation_type not in relation_types:
                    continue
                neighbor = e.target_id if e.source_id == current else e.source_id
                edges_list.append(e.to_dict())
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, depth + 1))
        return {"nodes": list(nodes_dict.values()), "edges": edges_list}

    def get_hierarchy(self, root_id: str) -> Dict:
        root = self.nodes.get(root_id)
        if not root:
            return {}
        children = []
        for idx in self._edge_index.get(root_id, []):
            if idx < len(self.edges):
                e = self.edges[idx]
                if e.source_id == root_id and e.relation_type in ("is_a", "contains", "part_of"):
                    child_tree = self.get_hierarchy(e.target_id)
                    if child_tree:
                        children.append(child_tree)
        return {"node": root.to_dict(), "children": children}

    def search(self, embedding: np.ndarray, top_k: int = 10,
               node_type: Optional[str] = None) -> List[GraphNode]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return []
        scored = []
        for n in self.nodes.values():
            if node_type and n.node_type != node_type:
                continue
            sim = float(np.dot(embedding, n.embedding) / (
                emb_norm * np.linalg.norm(n.embedding) + 1e-8
            ))
            scored.append((sim * n.confidence, n))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [n for _, n in scored[:top_k]]

    def query(self, query_type: str, params: Dict = None) -> Dict:
        params = params or {}
        if query_type == "paths_between":
            return {"paths": [self.find_path(params.get("source"), params.get("target"))]}
        elif query_type == "neighbors_of":
            return {"neighbors": self.get_neighbors(params.get("node_id"),
                                                     params.get("relation_type"),
                                                     params.get("max_depth", 1))}
        elif query_type == "subgraph_of":
            return self.get_subgraph(params.get("node_id"),
                                      params.get("relation_types"),
                                      params.get("max_depth", 3))
        elif query_type == "hierarchy_of":
            return self.get_hierarchy(params.get("node_id"))
        elif query_type == "search":
            return {"results": [n.to_dict() for n in self.search(
                params.get("embedding", np.zeros(384)), params.get("top_k", 10))]}
        return {}

    def remove_node(self, node_id: str) -> bool:
        self._check_write("remove_node")
        if node_id not in self.nodes:
            return False
        self.nodes.pop(node_id)
        self._node_index = {k: v for k, v in self._node_index.items() if v != node_id}
        self._type_index = {k: [v for v in vs if v != node_id]
                           for k, vs in self._type_index.items()}
        self.edges = [e for e in self.edges
                      if e.source_id != node_id and e.target_id != node_id]
        self._rebuild_edge_index()
        return True

    def remove_edge(self, edge_id: str) -> bool:
        self._check_write("remove_edge")
        before = len(self.edges)
        self.edges = [e for e in self.edges if e.id != edge_id]
        if len(self.edges) < before:
            self._rebuild_edge_index()
            return True
        return False

    def _rebuild_edge_index(self) -> None:
        self._edge_index = {}
        for idx, e in enumerate(self.edges):
            self._edge_index.setdefault(e.source_id, []).append(idx)
            self._edge_index.setdefault(e.target_id, []).append(idx)

    def get_statistics(self) -> Dict:
        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "node_types": {t: len(ids) for t, ids in self._type_index.items()},
            "relation_categories": {},
            "avg_node_confidence": round(float(np.mean([n.confidence for n in self.nodes.values()])), 3) if self.nodes else 0,
            "hierarchy_depth": self._max_hierarchy_depth(),
        }

    def _max_hierarchy_depth(self) -> int:
        if not self.nodes:
            return 0
        roots = set(self.nodes.keys())
        for e in self.edges:
            if e.relation_type in ("is_a", "contains"):
                roots.discard(e.target_id)
        max_depth = 0
        for root in roots:
            depth = self._depth_from(root)
            if depth > max_depth:
                max_depth = depth
        return max_depth

    def _depth_from(self, node_id: str, visited: Optional[Set[str]] = None) -> int:
        visited = visited or set()
        if node_id in visited:
            return 0
        visited.add(node_id)
        max_child_depth = 0
        for idx in self._edge_index.get(node_id, []):
            if idx < len(self.edges):
                e = self.edges[idx]
                if e.source_id == node_id and e.relation_type in ("is_a", "contains"):
                    child_depth = self._depth_from(e.target_id, visited.copy())
                    if child_depth > max_child_depth:
                        max_child_depth = child_depth
        return 1 + max_child_depth

    def get_state(self) -> Dict:
        return self.get_statistics()
