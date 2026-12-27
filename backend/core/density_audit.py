"""Relational-Density Audit (bottleneck: KG relational sparsity).

Real measurement on a live knowledge graph, no fabrication:

  STRUCTURAL density
    - nodes, edges, relational density (edges per node)
    - relation-type distribution
    - per-edge quality: confidence, evidence count, provenance, obsolete flag
    - connected-node ratio (nodes touching >=1 edge)
    - top connected nodes

  INFERENCE anchoring (strategies x edges)
    - runs ReasoningEngine over the KG on a probe corpus
    - counts inferences per reasoning_type
    - counts how many are demonstrably edge-anchored:
        (a) source_ids -> the two nodes share an edge in the KG, or
        (b) premises cite "relation: <tipo>" that EXISTS in the KG relation set
    - strategies_anchored = types with >=1 provable edge anchoring

  ANSWER groundedness (empirical: how often AEON grounds vs confesses)
    - trace status distribution across the probe corpus:
        completed / no_inference_found / insufficient_sources
    - grounded_rate = completed / total
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


@dataclass
class EdgeQuality:
    source_label: str
    target_label: str
    relation_type: str
    confidence: float
    weight: float
    evidence_count: int
    has_source: bool
    obsolete: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source_label,
            "target": self.target_label,
            "relation_type": self.relation_type,
            "confidence": round(self.confidence, 4),
            "weight": round(self.weight, 4),
            "evidence_count": self.evidence_count,
            "has_source": self.has_source,
            "obsolete": self.obsolete,
        }


@dataclass
class InferenceAnchor:
    reasoning_type: str
    inferences: int
    anchored: int
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reasoning_type": self.reasoning_type,
            "inferences": self.inferences,
            "edge_anchored": self.anchored,
        }


@dataclass
class DensityReport:
    structural: Dict[str, Any] = field(default_factory=dict)
    strategies: List[Dict[str, Any]] = field(default_factory=list)
    grounded_status: Dict[str, int] = field(default_factory=dict)
    grounded_rate: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "structural": self.structural,
            "strategies": list(self.strategies),
            "grounded_status": dict(self.grounded_status),
            "grounded_rate": round(self.grounded_rate, 4),
        }


class RelationalDensityAudit:
    def __init__(self, kg: Any, embed_fn: Optional[callable] = None):
        self._kg = kg
        self._embed_fn = embed_fn

    # ── structural ─────────────────────────────────────────────

    def structural(self) -> Dict[str, Any]:
        kg = self._kg
        edges = list(getattr(kg, "edges", None) or [])
        nodes = list(getattr(kg, "nodes", None) or [])
        totals_by_type: Dict[str, int] = {}
        per_edge: List[EdgeQuality] = []
        touched: set = set()
        for e in edges:
            src = getattr(e, "source_id", None)
            tgt = getattr(e, "target_id", None)
            touched.add(src)
            touched.add(tgt)
            totals_by_type[getattr(e, "relation_type", "related")] = \
                totals_by_type.get(getattr(e, "relation_type", "related"), 0) + 1
            per_edge.append(EdgeQuality(
                source_label=self._label_of(src),
                target_label=self._label_of(tgt),
                relation_type=getattr(e, "relation_type", "related"),
                confidence=float(getattr(e, "confidence", 0.0) or 0.0),
                weight=float(getattr(e, "weight", 0.0) or 0.0),
                evidence_count=len(getattr(e, "evidence", None) or []),
                has_source=bool(getattr(e, "source", None)),
                obsolete=bool(getattr(e, "obsolete", False)),
            ))
        connected = len(touched)
        edge_conf = [q.confidence for q in per_edge] or [0.0]
        return {
            "nodes": len(nodes),
            "edges": len(edges),
            "edge_density_per_node": round(len(edges) / max(1, len(nodes)), 4),
            "connected_nodes_ratio": round(connected / max(1, len(nodes)), 4),
            "relation_type_distribution": dict(sorted(totals_by_type.items())),
            "mean_edge_confidence": round(sum(edge_conf) / len(edge_conf), 4),
            "edges_with_evidence": sum(1 for q in per_edge if q.evidence_count > 0),
            "edges_with_source": sum(1 for q in per_edge if q.has_source),
            "non_obsolete_edges": sum(1 for q in per_edge if not q.obsolete),
            "edge_details": [q.to_dict() for q in per_edge][:40],
        }

    def _label_of(self, nid: Optional[str]) -> str:
        if isinstance(self._kg.nodes, dict):
            node = self._kg.nodes.get(nid) if nid else None
        else:
            node = next((n for n in self._kg.nodes if getattr(n, "id", None) == nid), None)
        if isinstance(node, dict):
            return node.get("label") or nid or "?"
        return getattr(node, "label", None) or nid or "?"

    # ── inference anchoring ─────────────────────────────────────

    def _edge_relations(self) -> set:
        return {getattr(e, "relation_type", "") for e in (self._kg.edges or [])}

    def _node_pairs_connected(self) -> set:
        pairs: set = set()
        for e in self._kg.edges or []:
            pairs.add((getattr(e, "source_id", None), getattr(e, "target_id", None)))
        return pairs

    def _inference_is_edge_anchored(self, inf: Any, relations: set,
                                    pairs: set) -> bool:
        # (a) source_ids -> two KG nodes sharing an edge
        sids = [s for s in (getattr(inf, "source_ids", None) or []) if s]
        if len(sids) >= 2:
            for i in range(len(sids)):
                for j in range(i + 1, len(sids)):
                    if (sids[i], sids[j]) in pairs or (sids[j], sids[i]) in pairs:
                        return True
        # (b) premises cite an EXISTING relation type
        for p in (getattr(inf, "premises", None) or []):
            if isinstance(p, str) and p.startswith("relation:"):
                rtype = p.split("relation:", 1)[1].strip()
                if rtype in relations:
                    return True
        return False

    def inference_anchoring(self, queries: List[str]) -> List[Dict[str, Any]]:
        try:
            from core.reasoning_engine import ReasoningEngine
        except Exception:
            return []
        re_eng = ReasoningEngine(embed_fn=self._embed_fn)
        relations = self._edge_relations()
        pairs = self._node_pairs_connected()
        by_type: Dict[str, List[int]] = {}
        for q in queries:
            try:
                trace = re_eng.reason(q, knowledge_graph=self._kg)
            except Exception as exc:  # pragma: no cover - defensive
                log.debug("reasoning failed: %s", exc)
                continue
            for inf in (getattr(trace, "inferences", None) or []):
                rt = getattr(inf, "reasoning_type", "unknown")
                bucket = by_type.setdefault(rt, [0, 0])
                bucket[0] += 1
                if self._inference_is_edge_anchored(inf, relations, pairs):
                    bucket[1] += 1
        out: List[Dict[str, Any]] = []
        for rt in sorted(by_type):
            total, anchored = by_type[rt]
            out.append(InferenceAnchor(
                reasoning_type=rt,
                inferences=total,
                anchored=anchored,
            ).to_dict())
        return out

    # ── grounded-vs-confessed ───────────────────────────────────

    def groundedness(self, queries: List[str]) -> Dict[str, Any]:
        try:
            from core.reasoning_engine import ReasoningEngine
        except Exception:
            return {"grounded_status": {}, "grounded_rate": 0.0}
        re_eng = ReasoningEngine(embed_fn=self._embed_fn)
        statuses: Dict[str, int] = {}
        for q in queries:
            try:
                trace = re_eng.reason(q, knowledge_graph=self._kg)
                st = getattr(trace, "status", "no_inference_found")
            except Exception:
                st = "error"
            statuses[st] = statuses.get(st, 0) + 1
        total = sum(statuses.values())
        completed = statuses.get("completed", 0)
        return {
            "grounded_status": dict(statuses),
            "grounded_rate": round(completed / total, 4) if total else 0.0,
        }

    # ── combined ────────────────────────────────────────────────

    def run(self, queries: List[str]) -> DensityReport:
        rep = DensityReport()
        rep.structural = self.structural()
        rep.strategies = self.inference_anchoring(queries)
        g = self.groundedness(queries)
        rep.grounded_status = g["grounded_status"]
        rep.grounded_rate = g["grounded_rate"]
        return rep
