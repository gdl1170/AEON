from __future__ import annotations

import functools
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from core.knowledge_facts import KnowledgeFact
from core.stable_dict import StableDict

# Module level, not per graph: a graph is copied and serialised, a lock cannot be.
_WRITE_LOCK = threading.RLock()


def _one_writer(method: Callable) -> Callable:
    """"Does it exist?" and the write that follows must not be interleaved."""
    @functools.wraps(method)
    def locked(*args, **kwargs):
        with _WRITE_LOCK:
            return method(*args, **kwargs)
    return locked


class RelationCategory(str, Enum):
    HIERARCHICAL = "hierarchical"
    CAUSAL = "causal"
    TEMPORAL = "temporal"
    MERONYMIC = "meronymic"
    ASSOCIATIVE = "associative"
    LOGICAL = "logical"
    EVIDENTIAL = "evidential"


def _rel(category: RelationCategory, inverse: Optional[str], transitive: bool,
          symmetric: bool) -> Dict[str, Any]:
    """One taxonomy entry. The builder keeps every relation on a single
    short line: the aligned inline-dict form exceeded the 120 column limit
    once the taxonomy grew, and the produced value is unchanged."""
    return {"category": category, "inverse": inverse,
            "transitive": transitive, "symmetric": symmetric}


RELATION_TAXONOMY = {
    "is_a": _rel(RelationCategory.HIERARCHICAL, "specializes", True, False),
    "specializes": _rel(RelationCategory.HIERARCHICAL, "is_a", True, False),
    "part_of": _rel(RelationCategory.MERONYMIC, "contains", True, False),
    "contains": _rel(RelationCategory.MERONYMIC, "part_of", True, False),
    "causes": _rel(RelationCategory.CAUSAL, "caused_by", True, False),
    "caused_by": _rel(RelationCategory.CAUSAL, "causes", True, False),
    "affects": _rel(RelationCategory.CAUSAL, "affected_by", False, False),
    "depends_on": _rel(RelationCategory.CAUSAL, "required_by", True, False),
    "requires": _rel(RelationCategory.CAUSAL, "required_by", False, False),
    "precedes": _rel(RelationCategory.TEMPORAL, "follows", True, False),
    "follows": _rel(RelationCategory.TEMPORAL, "precedes", True, False),
    "same_as": _rel(RelationCategory.LOGICAL, "same_as", True, True),
    "opposes": _rel(RelationCategory.LOGICAL, "opposes", False, True),
    # "Nessun pesce è un mammifero": no member of one class is a member of the other.
    "disjoint_with": _rel(RelationCategory.LOGICAL, "disjoint_with", False, True),
    "has_property": _rel(RelationCategory.ASSOCIATIVE, "property_of", False, False),
    "has": _rel(RelationCategory.ASSOCIATIVE, "property_of", False, False),
    "associated_with": _rel(RelationCategory.ASSOCIATIVE, "associated_with", False, True),
    "evidence_for": _rel(RelationCategory.EVIDENTIAL, "supported_by", False, False),
    "evidence_against": _rel(RelationCategory.EVIDENTIAL, "contradicted_by", False, False),
    "contradicts": _rel(RelationCategory.LOGICAL, "contradicted_by", False, True),
    "produces": _rel(RelationCategory.CAUSAL, "produced_by", False, False),
    "produced_by": _rel(RelationCategory.CAUSAL, "produces", False, False),
    "related": _rel(RelationCategory.ASSOCIATIVE, "related", False, True),
    "supports": _rel(RelationCategory.ASSOCIATIVE, "supported_by", False, False),
    "supported_by": _rel(RelationCategory.ASSOCIATIVE, "supports", False, False),
    "uses": _rel(RelationCategory.ASSOCIATIVE, "used_by", False, False),
    "used_by": _rel(RelationCategory.ASSOCIATIVE, "uses", False, False),
    "improves": _rel(RelationCategory.CAUSAL, "improved_by", False, False),
    "improved_by": _rel(RelationCategory.CAUSAL, "improves", False, False),
    "enables": _rel(RelationCategory.CAUSAL, "enabled_by", False, False),
    "enabled_by": _rel(RelationCategory.CAUSAL, "enables", False, False),
    "co_occurring": _rel(RelationCategory.ASSOCIATIVE, "co_occurring", False, True),
    "written_in": _rel(RelationCategory.ASSOCIATIVE, "written_with", False, False),
    "written_with": _rel(RelationCategory.ASSOCIATIVE, "written_in", False, False),
    "implemented_in": _rel(RelationCategory.ASSOCIATIVE, "implemented_with", False, False),
    "implemented_with": _rel(RelationCategory.ASSOCIATIVE, "implemented_in", False, False),
    "based_on": _rel(RelationCategory.CAUSAL, "basis_for", True, False),
    "basis_for": _rel(RelationCategory.CAUSAL, "based_on", True, False),
    "derived_from": _rel(RelationCategory.LOGICAL, "derives", True, False),
    "derives": _rel(RelationCategory.LOGICAL, "derived_from", True, False),
    "superset_of": _rel(RelationCategory.MERONYMIC, "subset_of", True, False),
    "subset_of": _rel(RelationCategory.MERONYMIC, "superset_of", True, False),
    # ── RC-10 / FASE 1.1 batch L — spatial inventory ──────────────────────
    # Declared explicitly so RelationValidator accepts them (its
    # ``valid_predicates`` defaults to this mapping's keys). These are the
    # predicates the locative frames in ``core/knowledge_extraction`` emit;
    # ``inverse=None`` because the taxonomy has no natural annotated inverse
    # for them (nothing in the runtime reads ``inverse`` for traversal).
    "located_in": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "crosses": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "flows_into": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "capital_of": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "hosts": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "held_in": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "works_at": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # Purpose of use ("Il Velmora è utilizzato per l'irrigazione", "X serve a
    # Y"), 2026-12-04: without it the fact had no predicate and was lost.
    "used_for": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # ── RC-10 / FASE 1.1 batch 2 — creation inventory ─────────────────────
    # The maker relation asserted by the Italian verbs of making
    # (dipinse/scrisse/scolpì/compose/inventò/costruì/fondò/creò/progettò/
    # realizzò/disegnò/firmò) and by the passive construction
    # ("fu dipinta da X"). One predicate on purpose: M1 (the capacity metric)
    # is predicate-independent, and a single predicate keeps the inventory
    # small enough that it can never dominate the emitted edges.
    # ``inverse=None``: the passive direction is resolved in the frame itself,
    # not by an inverse traversal (nothing in the runtime reads ``inverse``).
    "created": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # ── RC-10 / FASE 1.1 batch 3a — composition inventory ─────────────────
    # "L'acqua è composta da idrogeno e ossigeno": the parts of a whole. Kept
    # distinct from ``part_of`` on purpose — ``part_of`` is the part→whole
    # direction of a meronymy, this is the whole→parts enumeration of a
    # composition, and the two must never be conflated in the graph.
    # ``inverse=None`` for the same reason as the spatial/creation entries.
    "composed_of": _rel(RelationCategory.MERONYMIC, None, False, False),
    # ── RC-10 / FASE 1.1 batch 3b — general action inventory ──────────────
    # A general verb that states an operation on its object without naming a
    # causal or creative relation ("il parser elabora il documento"). The
    # neutral predicate is declared here instead of leaving the edge
    # unlabelled: an unknown label would be a fabricated predicate, and
    # dropping the fact would lose knowledge that the sentence asserts.
    "operates_on": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "orbits": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "participates_in": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # ``pumps`` is a mechanical transport (``il cuore pompa il sangue``): an
    # associative relation, neither causal nor positional.
    "pumps": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # ``protects`` is causal: the subject keeps the object from being
    # damaged, which is the same direction as ``causes`` but a distinct
    # statement (``previene``/``protegge`` are not causations).
    "protects": _rel(RelationCategory.CAUSAL, None, False, False),
    "reads": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "writes": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "controls": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    # Read by ALIE (core.linguistic): the statement of the sentence, not its nearest neighbour.
    "manages": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "implements": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "runs_on": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "connects_to": _rel(RelationCategory.ASSOCIATIVE, "connects_to", False, True),
    "prevents": _rel(RelationCategory.CAUSAL, None, False, False),
    "analyzes": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "near": _rel(RelationCategory.ASSOCIATIVE, "near", False, True),
    "born_in": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "died_in": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "used_to_program": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "developed_for": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
    "has_execution_model": _rel(RelationCategory.ASSOCIATIVE, None, False, False),
}
#: Used only with AEON_LINGUISTIC_ENGINE on: without it no table and no text brings them in.
LINGUISTIC_RELATIONS = frozenset(("manages", "implements", "runs_on", "connects_to", "prevents", "analyzes", "near", "born_in", "died_in",
                                  "used_to_program", "developed_for", "has_execution_model"))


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
    # R3 — canonical identity: surface variants that collapse onto this
    # canonical node ("Python" <- "python", "Python language", "linguaggio
    # python") whenever the equivalence is sufficiently demonstrated. Used by
    # add_node/find_node alias resolution; never allowed to merge two
    # distinct canonical nodes silently.
    aliases: List[str] = field(default_factory=list)
    # R3 — canonical identity: stable, deduplication-safe identity shared by
    # every surface variant ("concept.python"). Distinct from `id` (unique
    # record). Two nodes with the same canonical_id are the same entity by
    # construction and any two nodes resolving to the same entity must share
    # it. Set by add_node and preserved across persistence round-trips.
    canonical_id: str = ""
    # R2/R6 — provenance: evidence/document identifiers that gave rise to this
    # canonical entity (source urls, file hashes, document ids). Preserved
    # through lifecycle transitions, alias re-resolution and merges.
    evidence_ids: List[str] = field(default_factory=list)

    def add_alias(self, alias: str) -> bool:
        """Register a surface variant, if it differs from the canonical label."""
        alias = (alias or "").strip()
        low = alias.lower()
        if not alias or low == self.label.lower():
            return False
        existing = [a for a in self.aliases if a.lower() == low]
        if existing:
            return False
        self.aliases.append(alias[:80])
        self.updated_at = time.time()
        return True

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
            "aliases": list(self.aliases)[-10:],
            "sources": list(self.sources)[-10:],
            "canonical_id": self.canonical_id or self.label.lower(),
            "evidence_ids": list(self.evidence_ids)[-25:],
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
    obsolete: bool = False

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
        self.nodes: Dict[str, GraphNode] = StableDict()
        self.edges: List[GraphEdge] = []
        self._node_index: Dict[str, str] = {}  # label.lower() -> id
        self._alias_index: Dict[str, str] = {}  # alias.lower() -> canonical id
        self._canonical_index: Dict[str, str] = {}  # canonical_id -> node id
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

    def get_facts(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return graph facts in the read-only format used by explainers."""
        facts: List[Dict[str, Any]] = []
        for node in self.nodes.values():
            for fact in node.get_facts(kind):
                item = fact.to_dict()
                item.update({"subject": node.label, "predicate": "", "object": ""})
                facts.append(item)
        return facts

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

    @_one_writer
    def add_node(self, label: str, node_type: str = "concept",
                 embedding: Optional[np.ndarray] = None,
                 description: str = "", confidence: float = 0.5,
                 source: str = "derived", properties: Dict = None,
                 aliases: Optional[List[str]] = None,
                 evidence_ids: Optional[List[str]] = None,
                 canonical_id: Optional[str] = None) -> str:
        self._check_write("add_node")
        existing = self.find_node(label)
        if existing is not None:
            node_id = existing.id
            node = self.nodes[node_id]
            node.access_count += 1
            node.confidence = min(1.0, node.confidence + 0.02)
            node.updated_at = time.time()
            for alias in aliases or []:
                if node.add_alias(alias):
                    self._alias_index[alias.lower().strip()] = node_id
            if evidence_ids:
                for eid in evidence_ids:
                    if eid and eid not in node.evidence_ids:
                        node.evidence_ids.append(eid)
            return node_id
        nid = str(uuid.uuid4())[:8]
        emb = embedding if embedding is not None else np.zeros(384)
        node = GraphNode(
            id=nid, label=label, node_type=node_type,
            embedding=emb, description=description,
            confidence=confidence, source=source,
            properties=properties or {},
            canonical_id=canonical_id or self._default_canonical_id(label),
            evidence_ids=list(evidence_ids or []),
        )
        self.nodes[nid] = node
        self._node_index[label.lower().strip()] = nid
        if node.canonical_id:
            self._canonical_index.setdefault(node.canonical_id, nid)
        self._type_index.setdefault(node_type, []).append(nid)
        for alias in aliases or []:
            if node.add_alias(alias):
                self._alias_index[alias.lower().strip()] = nid
        return nid

    @staticmethod
    def _default_canonical_id(label: str) -> str:
        """Deterministic, collision-safe canonical identity for an entity
        label: `concept.<normalized-label>`. Every surface variant that
        resolves onto this node inherits the same canonical_id, so
        deduplication and provenance queries are stable across restarts."""
        norm = "".join(c for c in label.lower() if c.isalnum()).strip()
        if not norm:
            norm = "entita"
        return f"concept.{norm}"

    @_one_writer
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
        info = RELATION_TAXONOMY.get(
            relation_type,
            {"category": "associative", "transitive": False, "symmetric": False})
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
            # Validated knowledge is never dropped to make room.
            stale = sorted((e for e in self.edges
                            if not any(str(r).startswith("validated:") for r in e.rules)),
                           key=lambda e: e.last_used)[:2000]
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
        low = label.lower().strip()
        nid = self._node_index.get(low)
        if nid is None:
            nid = self._alias_index.get(low)
        if nid is None:
            nid = self._canonical_index.get(low)
        return self.nodes.get(nid) if nid else None

    def find_by_canonical(self, canonical_id: str) -> Optional[GraphNode]:
        """R3 — resolve a node by its stable canonical identity (label,
        alias or canonical_id). Sharing the canonical_id is the strongest
        identity evidence: two nodes with the same canonical_id are the
        same entity by construction."""
        low = (canonical_id or "").lower().strip()
        nid = self._canonical_index.get(low)
        if nid is not None:
            return self.nodes.get(nid)
        return self.find_node(low)

    def add_alias_to_node(self, node_id: str, alias: str) -> bool:
        """Record a surface variant of an existing canonical node (R3).
        Alias resolution is read-scoped: it never merges two distinct
        canonical nodes, it only widens the lookup surface that collapses
        onto an existing one."""
        self._check_write("add_alias_to_node")
        node = self.nodes.get(node_id)
        if node is None:
            return False
        if node.add_alias(alias):
            self._alias_index[alias.lower().strip()] = node_id
            return True
        return False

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
        removed = self.nodes.pop(node_id)
        self._node_index = {k: v for k, v in self._node_index.items() if v != node_id}
        self._alias_index = {k: v for k, v in self._alias_index.items() if v != node_id}
        self._canonical_index = {k: v for k, v in self._canonical_index.items()
                                 if v != node_id}
        if removed.canonical_id and removed.canonical_id in self._canonical_index:
            nid = self._canonical_index.get(removed.canonical_id)
            if nid is node_id:
                self._canonical_index.pop(removed.canonical_id, None)
        self._type_index = {k: [v for v in vs if v != node_id]
                           for k, vs in self._type_index.items()}
        self.edges = [e for e in self.edges
                      if e.source_id != node_id and e.target_id != node_id]
        self._rebuild_edge_index()
        return True

    def merge_into(self, target_id: str, source_id: str) -> bool:
        """R2/R3/R6 — merge `source` into `target`, preserving provenance.

        Target is the canonical survivor. Facts, sources, examples,
        evidence_ids, aliases and confidence are unioned; every edge that
        pointed at the removed source is rewired to the target so no
        relation is lost. Never merges two distinct canonical entities:
        targets must share the same canonical_id (checked by callers).
        """
        self._check_write("merge_into")
        target = self.nodes.get(target_id)
        source = self.nodes.get(source_id)
        if target is None or source is None or target_id == source_id:
            return False
        if target.canonical_id and source.canonical_id \
                and target.canonical_id != source.canonical_id:
            return False
        for f in source.facts:
            target.add_fact(f.content, kind=f.kind, confidence=f.confidence,
                            sources=list(f.sources), premises=list(f.premises),
                            rules=list(f.rules))
        for ex in source.examples:
            if ex not in target.examples:
                target.examples.append(ex)
        for s in source.sources:
            if s not in target.sources:
                target.sources.append(s)
        for eid in source.evidence_ids:
            if eid and eid not in target.evidence_ids:
                target.evidence_ids.append(eid)
        for a in source.aliases:
            if target.add_alias(a):
                self._alias_index[a.lower().strip()] = target_id
        target.confidence = max(target.confidence, source.confidence)
        target.conversation_uses = max(target.conversation_uses,
                                       source.conversation_uses)
        target.verified = target.verified or source.verified
        target.updated_at = time.time()
        # Rewire all edges touching the removed source.
        for e in self.edges:
            if e.source_id == source_id:
                e.source_id = target_id
            if e.target_id == source_id:
                e.target_id = target_id
        self._rebuild_edge_index()
        self.remove_node(source_id)
        return True

    def remove_edge(self, edge_id: str) -> bool:
        self._check_write("remove_edge")
        before = len(self.edges)
        self.edges = [e for e in self.edges if e.id != edge_id]
        if len(self.edges) < before:
            self._rebuild_edge_index()
            return True
        return False

    def mark_edge_obsolete(self, edge_id: str, reason: str,
                           superseded_by: Optional[str] = None) -> bool:
        """First-class edge obsolescence, guarded by the same write invariant
        as every other KG mutation. Idempotent: an already-obsolete edge is
        returned as True without double-recording. Lineage is appended to the
        edge metadata so the old->new transition survives restart."""
        self._check_write("mark_edge_obsolete")
        edge = next((e for e in self.edges if e.id == edge_id), None)
        if edge is None:
            return False
        if edge.obsolete:
            return True
        edge.obsolete = True
        edge.metadata["knowledge_state"] = "obsolete"
        edge.metadata["obsoleted_at"] = time.time()
        edge.metadata["superseded_by"] = superseded_by
        lineage = edge.metadata.setdefault("lineage", [])
        lineage.append({
            "type": "obsoleted",
            "reason": reason,
            "superseded_by": superseded_by,
            "timestamp": time.time(),
        })
        return True

    def is_edge_obsolete(self, edge_id: str) -> bool:
        edge = next((e for e in self.edges if e.id == edge_id), None)
        return bool(edge and edge.obsolete)

    def obsolete_edges(self) -> List[GraphEdge]:
        return [e for e in self.edges if e.obsolete]

    def active_edges(self) -> List[GraphEdge]:
        return [e for e in self.edges if not e.obsolete]

    def edge_lineage(self, edge_id: str) -> List[Dict[str, Any]]:
        edge = next((e for e in self.edges if e.id == edge_id), None)
        if edge is None:
            return []
        return list(edge.metadata.get("lineage", []))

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
            "avg_node_confidence": round(
                float(np.mean([n.confidence for n in self.nodes.values()])), 3
            ) if self.nodes else 0,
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
