from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from core.stable_dict import StableDict

# ──────────────────────────────────────────────
# Ontology type hierarchies
# ──────────────────────────────────────────────

class EntityType(str, Enum):
    PERSON = "person"
    COMPANY = "company"
    PRODUCT = "product"
    EVENT = "event"
    PROCESS = "process"
    SYSTEM = "system"
    ORGANIZATION = "organization"
    DOCUMENT = "document"
    LOCATION = "location"
    PROJECT = "project"
    TOOL = "tool"
    DATA = "data"
    CUSTOM = "custom"


class ConceptType(str, Enum):
    RISK = "risk"
    STRATEGY = "strategy"
    INNOVATION = "innovation"
    CAUSE = "cause"
    EFFECT = "effect"
    GOAL = "goal"
    CONSTRAINT = "constraint"
    METRIC = "metric"
    PATTERN = "pattern"
    PRINCIPLE = "principle"
    CATEGORY = "category"
    PROPERTY = "property"
    CUSTOM = "custom"


class RelationType(str, Enum):
    IS_A = "is_a"
    PART_OF = "part_of"
    CAUSES = "causes"
    PRODUCES = "produces"
    AFFECTS = "affects"
    DEPENDS_ON = "depends_on"
    REQUIRES = "requires"
    HAS_PROPERTY = "has_property"
    SAME_AS = "same_as"
    OPPOSES = "opposes"
    CONTAINS = "contains"
    PRECEDES = "precedes"
    FOLLOWS = "follows"
    ASSOCIATED_WITH = "associated_with"
    EVIDENCE_FOR = "evidence_for"
    EVIDENCE_AGAINST = "evidence_against"
    SPECIALIZES = "specializes"
    GENERALIZES = "generalizes"
    RELATED = "related"
    CUSTOM = "custom"

    @classmethod
    def transitive_types(cls) -> Set[str]:
        return {cls.IS_A.value, cls.PART_OF.value, cls.CONTAINS.value,
                cls.PRECEDES.value, cls.CAUSES.value, cls.DEPENDS_ON.value,
                cls.REQUIRES.value, cls.SPECIALIZES.value, cls.GENERALIZES.value}

    @classmethod
    def symmetric_types(cls) -> Set[str]:
        return {cls.SAME_AS.value, cls.ASSOCIATED_WITH.value, cls.OPPOSES.value}


# ──────────────────────────────────────────────
# Ontology nodes and relations
# ──────────────────────────────────────────────

@dataclass
class OntologyNode:
    id: str
    name: str
    node_type: str
    kind: str
    embedding: np.ndarray
    description: str = ""
    confidence: float = 0.5
    source: str = "derived"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: int = 1
    properties: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)

    def record_change(self, field: str, old: Any, new: Any, reason: str = "") -> None:
        self.history.append({
            "timestamp": time.time(),
            "field": field,
            "old": str(old)[:100],
            "new": str(new)[:100],
            "reason": reason,
            "version": self.version,
        })
        self.version += 1
        self.updated_at = time.time()
        if len(self.history) > 100:
            self.history = self.history[-50:]

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "node_type": self.node_type,
            "kind": self.kind,
            "description": self.description[:100],
            "confidence": round(self.confidence, 3),
            "source": self.source,
            "version": self.version,
            "aliases": self.aliases[:5],
            "properties": dict(list(self.properties.items())[:10]),
            "age": round(time.time() - self.created_at, 1),
            "history_count": len(self.history),
        }


@dataclass
class OntologyRelation:
    id: str
    source_id: str
    target_id: str
    relation_type: str
    weight: float
    confidence: float = 0.5
    source: str = "derived"
    evidence: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "source": self.source_id[:8],
            "target": self.target_id[:8],
            "type": self.relation_type,
            "weight": round(self.weight, 3),
            "confidence": round(self.confidence, 3),
            "evidence": self.evidence[:3],
        }


# ──────────────────────────────────────────────
# Ontology Engine
# ──────────────────────────────────────────────

class OntologyEngine:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.nodes: Dict[str, OntologyNode] = StableDict()
        self.relations: Dict[str, OntologyRelation] = StableDict()
        self._relation_index: Dict[str, List[str]] = {}  # node_id -> rel_ids
        self._type_index: Dict[str, List[str]] = {}  # type_kind -> node_ids
        self._label_index: Dict[str, str] = {}  # name -> node_id

    # ── Node management ──

    def add_entity(self, name: str, entity_type: EntityType,
                   embedding: Optional[np.ndarray] = None,
                   description: str = "", confidence: float = 0.5,
                   source: str = "manual", properties: Dict = None,
                   aliases: List[str] = None) -> str:
        return self._add_node(name, "entity", entity_type.value, embedding,
                              description, confidence, source, properties, aliases)

    def add_concept(self, name: str, concept_type: ConceptType,
                    embedding: Optional[np.ndarray] = None,
                    description: str = "", confidence: float = 0.5,
                    source: str = "manual", properties: Dict = None,
                    aliases: List[str] = None) -> str:
        return self._add_node(name, "concept", concept_type.value, embedding,
                              description, confidence, source, properties, aliases)

    def _add_node(self, name: str, node_type: str, kind: str,
                  embedding: Optional[np.ndarray], description: str,
                  confidence: float, source: str, properties: Dict = None,
                  aliases: List[str] = None) -> str:
        existing = self._label_index.get(name.lower())
        if existing:
            node = self.nodes[existing]
            old_conf = node.confidence
            node.confidence = min(1.0, node.confidence + 0.05)
            node.record_change("confidence", old_conf, node.confidence, "reinforced")
            if description and description != node.description:
                node.record_change("description", node.description, description)
                node.description = description
            return existing

        nid = str(uuid.uuid4())[:12]
        emb = embedding if embedding is not None else self.embed_fn(name)
        node = OntologyNode(
            id=nid, name=name, node_type=node_type, kind=kind,
            embedding=emb, description=description, confidence=confidence,
            source=source, properties=properties or {},
            aliases=aliases or [],
        )
        self.nodes[nid] = node
        self._label_index[name.lower()] = nid
        for alias in (aliases or []):
            self._label_index[alias.lower()] = nid
        key = f"{node_type}:{kind}"
        self._type_index.setdefault(key, []).append(nid)
        return nid

    def get_node(self, node_id: str) -> Optional[OntologyNode]:
        return self.nodes.get(node_id)

    def find_node(self, name: str) -> Optional[OntologyNode]:
        nid = self._label_index.get(name.lower())
        if nid:
            return self.nodes.get(nid)
        for n in self.nodes.values():
            if name.lower() in n.name.lower():
                return n
        return None

    def find_nodes_by_type(self, node_type: str, kind: Optional[str] = None) -> List[OntologyNode]:
        if kind:
            return [self.nodes[nid] for nid in self._type_index.get(f"{node_type}:{kind}", [])
                    if nid in self.nodes]
        return [n for n in self.nodes.values() if n.node_type == node_type]

    def update_node(self, node_id: str, **kwargs) -> bool:
        node = self.nodes.get(node_id)
        if not node:
            return False
        for key, value in kwargs.items():
            if hasattr(node, key) and key not in ("id", "created_at"):
                old = getattr(node, key)
                setattr(node, key, value)
                node.record_change(key, old, value)
        return True

    def remove_node(self, node_id: str) -> bool:
        if node_id not in self.nodes:
            return False
        self.nodes.pop(node_id)
        self._label_index = {k: v for k, v in self._label_index.items() if v != node_id}
        self._type_index = {k: [v for v in vs if v != node_id]
                           for k, vs in self._type_index.items()}
        dead_rels = [rid for rid, r in self.relations.items()
                     if r.source_id == node_id or r.target_id == node_id]
        for rid in dead_rels:
            self.relations.pop(rid, None)
        self._rebuild_relation_index()
        return True

    # ── Relation management ──

    def relate(self, source_id: str, target_id: str,
               relation_type: RelationType,
               weight: float = 0.5, confidence: float = 0.5,
               source: str = "derived", evidence: List[str] = None) -> Optional[str]:
        if source_id not in self.nodes or target_id not in self.nodes:
            return None
        existing = self._find_relation(source_id, target_id, relation_type.value)
        if existing:
            existing.weight = min(1.0, existing.weight + 0.1)
            existing.confidence = min(1.0, existing.confidence + 0.05)
            existing.updated_at = time.time()
            if evidence:
                existing.evidence.extend(evidence)
                existing.evidence = existing.evidence[-20:]
            return existing.id
        rid = str(uuid.uuid4())[:12]
        rel = OntologyRelation(
            id=rid, source_id=source_id, target_id=target_id,
            relation_type=relation_type.value, weight=weight,
            confidence=confidence, source=source,
            evidence=evidence or [],
        )
        self.relations[rid] = rel
        self._relation_index.setdefault(source_id, []).append(rid)
        self._relation_index.setdefault(target_id, []).append(rid)

        if relation_type.value in RelationType.symmetric_types():
            self._relation_index.setdefault(target_id, []).append(rid)
        return rid

    def _find_relation(self, source_id: str, target_id: str,
                       rel_type: str) -> Optional[OntologyRelation]:
        for r in self.relations.values():
            if r.source_id == source_id and r.target_id == target_id and r.relation_type == rel_type:
                return r
            if rel_type in RelationType.symmetric_types():
                if r.source_id == target_id and r.target_id == source_id and r.relation_type == rel_type:
                    return r
        return None

    def get_relations(self, node_id: str, relation_type: Optional[str] = None) -> List[OntologyRelation]:
        rel_ids = self._relation_index.get(node_id, [])
        result = []
        for rid in rel_ids:
            r = self.relations.get(rid)
            if r and (relation_type is None or r.relation_type == relation_type):
                result.append(r)
        return result

    def _rebuild_relation_index(self) -> None:
        self._relation_index = {}
        for r in self.relations.values():
            self._relation_index.setdefault(r.source_id, []).append(r.id)
            self._relation_index.setdefault(r.target_id, []).append(r.id)

    # ── Graph traversal ──

    def find_path(self, source_id: str, target_id: str,
                  max_depth: int = 4) -> List[OntologyRelation]:
        if source_id not in self.nodes or target_id not in self.nodes:
            return []
        visited = {source_id}
        queue: List[Tuple[str, List[OntologyRelation]]] = [(source_id, [])]
        while queue:
            current, path = queue.pop(0)
            if len(path) >= max_depth:
                continue
            for r in self.get_relations(current):
                neighbor = r.target_id if r.source_id == current else r.source_id
                if neighbor == target_id:
                    return path + [r]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [r]))
        return []

    def get_neighbors(self, node_id: str, max_depth: int = 1) -> Dict[str, List[Dict]]:
        result = {}
        visited = {node_id}
        queue = [(node_id, 0)]
        while queue:
            current, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            for r in self.get_relations(current):
                neighbor = r.target_id if r.source_id == current else r.source_id
                if neighbor not in visited:
                    visited.add(neighbor)
                    result.setdefault(neighbor, []).append(r.to_dict())
                    queue.append((neighbor, depth + 1))
        return result

    def get_hierarchy(self, root_id: str, relation_type: str = RelationType.IS_A.value) -> Dict:
        result = {"node": self.nodes.get(root_id).to_dict() if root_id in self.nodes else None,
                  "children": []}
        if root_id not in self.nodes:
            return result
        for r in self.relations.values():
            if r.source_id == root_id and r.relation_type == relation_type:
                child = self.get_hierarchy(r.target_id, relation_type)
                if child["node"]:
                    result["children"].append(child)
        return result

    # ── Inference ──

    def infer_relations(self, node_id: str) -> List[OntologyRelation]:
        inferred = []
        node = self.nodes.get(node_id)
        if not node:
            return inferred
        source_rels = self.get_relations(node_id)
        for r in source_rels:
            if r.relation_type == RelationType.IS_A.value:
                parent = self.nodes.get(r.target_id if r.source_id == node_id else r.source_id)
                if parent:
                    for pr in self.get_relations(parent.id):
                        if pr.id != r.id and pr.relation_type in RelationType.transitive_types():
                            target = self.nodes.get(pr.target_id if pr.source_id == parent.id else pr.source_id)
                            if target and target.id != node_id:
                                if not self._find_relation(node_id, target.id, pr.relation_type):
                                    inferred.append(pr)
        return inferred

    # ── Search ──

    def search(self, embedding: np.ndarray, top_k: int = 10,
               node_type: Optional[str] = None) -> List[OntologyNode]:
        scored = []
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return []
        for n in self.nodes.values():
            if node_type and n.node_type != node_type:
                continue
            sim = float(np.dot(embedding, n.embedding) / (
                emb_norm * np.linalg.norm(n.embedding) + 1e-8
            ))
            scored.append((sim * n.confidence, n))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [n for _, n in scored[:top_k]]

    def search_by_name(self, query: str) -> List[OntologyNode]:
        q = query.lower()
        results = []
        for n in self.nodes.values():
            if q in n.name.lower():
                results.append(n)
            elif any(q in a.lower() for a in n.aliases):
                results.append(n)
        return results[:10]

    # ── Evolution ──

    def evolve_from_experience(self, embedding: np.ndarray,
                               content: str, confidence: float,
                               source: str = "experience") -> List[str]:
        created = []
        existing = self.search(embedding, top_k=3)
        if not existing or max(n.confidence for n in existing) < 0.3:
            nid = self.add_concept(
                name=content[:50],
                concept_type=ConceptType.PATTERN,
                embedding=embedding,
                description=content[:200],
                confidence=confidence * 0.7,
                source=source,
            )
            created.append(nid)
        return created

    def get_evolution_summary(self) -> Dict:
        return {
            "total_nodes": len(self.nodes),
            "total_relations": len(self.relations),
            "entities": len([n for n in self.nodes.values() if n.node_type == "entity"]),
            "concepts": len([n for n in self.nodes.values() if n.node_type == "concept"]),
            "avg_confidence": round(
                float(np.mean([n.confidence for n in self.nodes.values()])), 3
            ) if self.nodes else 0,
            "relation_types": list(set(r.relation_type for r in self.relations.values())),
            "node_types": list(set(f"{n.node_type}:{n.kind}" for n in self.nodes.values())),
            "total_changes": sum(len(n.history) for n in self.nodes.values()),
            "recent": [n.to_dict() for n in sorted(
                self.nodes.values(), key=lambda x: x.created_at, reverse=True,
            )[:10]],
        }

    def get_state(self) -> Dict:
        return self.get_evolution_summary()
