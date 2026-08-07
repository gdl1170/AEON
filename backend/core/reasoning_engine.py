from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np


class ReasoningType(str, Enum):
    DEDUCTIVE = "deductive"
    INDUCTIVE = "inductive"
    ABDUCTIVE = "abductive"
    ANALOGICAL = "analogical"
    CAUSAL = "causal"
    TEMPORAL = "temporal"
    HIERARCHICAL = "hierarchical"
    COUNTERFACTUAL = "counterfactual"


class JustificationLevel(str, Enum):
    SPECULATIVE = "speculative"
    PLAUSIBLE = "plausible"
    LIKELY = "likely"
    CONFIRMED = "confirmed"
    CERTAIN = "certain"


@dataclass
class Inference:
    id: str
    conclusion: str
    reasoning_type: str
    premises: List[str]
    confidence: float
    justification_level: str
    source_ids: List[str]
    timestamp: float = field(default_factory=time.time)
    explanation: str = ""

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "conclusion": self.conclusion[:100],
            "type": self.reasoning_type,
            "premises": self.premises[:3],
            "confidence": round(self.confidence, 3),
            "level": self.justification_level,
            "explanation": self.explanation[:100],
        }


@dataclass
class ReasoningTrace:
    id: str
    query: str
    inferences: List[Inference]
    final_conclusion: Optional[str] = None
    overall_confidence: float = 0.0
    duration: float = 0.0
    timestamp: float = field(default_factory=time.time)
    inference_available: bool = False
    status: str = "completed"

    @property
    def conclusion(self) -> Optional[str]:
        return self.final_conclusion

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "query": self.query[:100],
            "inferences": len(self.inferences),
            "conclusion": (self.final_conclusion or "")[:100],
            "confidence": round(self.overall_confidence, 3),
            "duration": round(self.duration, 2),
            "inference_available": self.inference_available,
            "status": self.status,
        }


class ReasoningEngine:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.traces: List[ReasoningTrace] = []
        self.inference_cache: Dict[str, Inference] = {}

    def reason(self, query: str, context: Dict = None,
               ontology=None, knowledge_graph=None,
               procedural_memory=None) -> ReasoningTrace:
        context = context or {}
        start = time.time()
        tid = str(uuid.uuid4())[:8]
        inferences = []
        q_emb = self.embed_fn(query)

        if ontology:
            inferences.extend(self._deductive_reasoning(query, ontology, q_emb))
            inferences.extend(self._inductive_reasoning(query, ontology, q_emb))

        if knowledge_graph:
            inferences.extend(self._analogical_reasoning(query, knowledge_graph, q_emb))
            inferences.extend(self._causal_reasoning(query, knowledge_graph))

        if procedural_memory:
            inferences.extend(self._temporal_reasoning(query, procedural_memory, q_emb))

        inferences = sorted(inferences, key=lambda i: i.confidence, reverse=True)
        top = inferences[:10]

        final = None
        overall_conf = 0.0
        if top:
            final = top[0].conclusion
            overall_conf = float(np.mean([i.confidence for i in top[:3]]))

        source_count = sum(1 for s in (ontology, knowledge_graph, procedural_memory) if s)
        if top:
            status = "completed"
        elif source_count == 0:
            status = "insufficient_sources"
        else:
            status = "no_inference_found"

        trace = ReasoningTrace(
            id=tid, query=query, inferences=top,
            final_conclusion=final, overall_confidence=overall_conf,
            duration=time.time() - start,
            inference_available=bool(top), status=status,
        )
        self.traces.append(trace)
        for inf in top:
            self.inference_cache[inf.id] = inf
        if len(self.traces) > 500:
            self.traces = self.traces[-200:]
        return trace

    def _deductive_reasoning(self, query: str, ontology,
                             q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        results = ontology.search(q_emb, top_k=5)
        for node in results:
            rels = ontology.get_relations(node.id)
            for r in rels[:5]:
                target = ontology.get_node(r.target_id if r.source_id == node.id else r.source_id)
                if not target:
                    continue
                conf = r.confidence * node.confidence * 0.9
                level = JustificationLevel.LIKELY if conf > 0.6 else JustificationLevel.PLAUSIBLE
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"{node.name} {r.relation_type} {target.name}",
                    reasoning_type=ReasoningType.DEDUCTIVE.value,
                    premises=[f"{node.name} ({node.node_type})",
                              f"relation: {r.relation_type}",
                              f"{target.name} ({target.node_type})"],
                    confidence=conf, justification_level=level.value,
                    source_ids=[node.id, target.id],
                    explanation=f"From ontology: {node.name} → {r.relation_type} → {target.name}",
                )
                inferences.append(inf)

        transitive = ontology.infer_relations(results[0].id) if results else []
        for r in transitive[:3]:
            target = ontology.get_node(r.target_id if r.source_id == results[0].id else r.source_id)
            if not target:
                continue
            inf = Inference(
                id=str(uuid.uuid4())[:8],
                conclusion=f"Transitive: {results[0].name} → {r.relation_type} → {target.name}",
                reasoning_type=ReasoningType.DEDUCTIVE.value,
                premises=["transitive inference", r.relation_type],
                confidence=r.confidence * 0.7,
                justification_level=JustificationLevel.PLAUSIBLE.value,
                source_ids=[results[0].id, target.id],
                explanation="Inferred via transitive relation propagation",
            )
            inferences.append(inf)
        return inferences

    def _inductive_reasoning(self, query: str, ontology,
                             q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        results = ontology.search(q_emb, top_k=8)
        if len(results) < 3:
            return inferences
        types = {}
        for n in results:
            key = f"{n.node_type}:{n.kind}"
            types.setdefault(key, []).append(n)
        for kind, nodes in types.items():
            if len(nodes) >= 2:
                avg_conf = float(np.mean([n.confidence for n in nodes]))
                names = [n.name for n in nodes[:3]]
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"Pattern: {kind} includes {', '.join(names)}",
                    reasoning_type=ReasoningType.INDUCTIVE.value,
                    premises=[f"{n.name} is {kind}" for n in nodes[:3]],
                    confidence=avg_conf * 0.6,
                    justification_level=JustificationLevel.SPECULATIVE.value,
                    source_ids=[n.id for n in nodes[:3]],
                    explanation=f"Induced pattern from {len(nodes)} nodes of type {kind}",
                )
                inferences.append(inf)
        return inferences

    def _analogical_reasoning(self, query: str, kg,
                               q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        results = kg.search(q_emb, top_k=5)
        for i, source in enumerate(results):
            for target in results[i + 1:]:
                sim = float(np.dot(source.embedding, target.embedding) / (
                    np.linalg.norm(source.embedding) * np.linalg.norm(target.embedding) + 1e-8
                ))
                if sim > 0.7:
                    inf = Inference(
                        id=str(uuid.uuid4())[:8],
                        conclusion=f"Analogy: {source.label} ∝ {target.label}",
                        reasoning_type=ReasoningType.ANALOGICAL.value,
                        premises=[f"{source.label} ({source.node_type})",
                                  f"semantic similarity: {sim:.2f}",
                                  f"{target.label} ({target.node_type})"],
                        confidence=sim * 0.8,
                        justification_level=JustificationLevel.PLAUSIBLE.value,
                        source_ids=[source.id, target.id],
                        explanation=f"Analogical mapping based on {sim:.2f} semantic similarity",
                    )
                    inferences.append(inf)
        return inferences

    def _causal_reasoning(self, query: str, kg) -> List[Inference]:
        inferences = []
        for nid, node in list(kg.nodes.items())[:20]:
            edges = kg.get_edges(nid)
            causal = [e for e in edges if e.category in ("causal", "temporal")]
            for e in causal[:3]:
                target = kg.nodes.get(e.target_id if e.source_id == nid else e.source_id)
                if not target:
                    continue
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"{node.label} {e.relation_type} {target.label}",
                    reasoning_type=ReasoningType.CAUSAL.value,
                    premises=[f"{node.label}", f"relation: {e.relation_type}",
                              f"{target.label}", f"category: {e.category}"],
                    confidence=e.confidence * e.weight,
                    justification_level=(
                        JustificationLevel.LIKELY.value if e.confidence > 0.6
                        else JustificationLevel.PLAUSIBLE.value
                    ),
                    source_ids=[node.id, target.id],
                    explanation=f"Causal: {node.label} {e.relation_type} {target.label} (cat: {e.category})",
                )
                inferences.append(inf)
        return inferences

    def _temporal_reasoning(self, query: str, pm,
                            q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        procedures = pm.search_semantic(q_emb, top_k=5)
        for p in procedures:
            if len(p.steps) < 2:
                continue
            ordered = sorted(p.steps, key=lambda s: s.order)
            for i in range(len(ordered) - 1):
                curr, nxt = ordered[i], ordered[i + 1]
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"Step {curr.order} ('{curr.description[:30]}') → Step {nxt.order} ('{nxt.description[:30]}')",
                    reasoning_type=ReasoningType.TEMPORAL.value,
                    premises=[f"Procedure: {p.name}", f"Step {curr.order}",
                              f"Step {nxt.order}"],
                    confidence=p.confidence * 0.8,
                    justification_level=JustificationLevel.LIKELY.value,
                    source_ids=[p.id],
                    explanation=f"Temporal sequence in procedure '{p.name}': step {curr.order} precedes step {nxt.order}",
                )
                inferences.append(inf)
        return inferences

    def explain(self, inference_id: str) -> Optional[str]:
        inf = self.inference_cache.get(inference_id)
        if not inf:
            return None
        lines = [
            f"Inference: {inf.conclusion}",
            f"Type: {inf.reasoning_type}",
            f"Confidence: {inf.confidence:.2f} ({inf.justification_level})",
            "Premises:",
        ]
        for p in inf.premises:
            lines.append(f"  - {p}")
        lines.append(f"Explanation: {inf.explanation}")
        return "\n".join(lines)

    def get_statistics(self) -> Dict:
        return {
            "total_traces": len(self.traces),
            "total_inferences": len(self.inference_cache),
            "avg_confidence": round(
                float(np.mean([i.confidence for i in self.inference_cache.values()])), 3
            ) if self.inference_cache else 0,
            "reasoning_types": list(set(
                i.reasoning_type for i in self.inference_cache.values()
            )),
            "avg_duration": round(
                float(np.mean([t.duration for t in self.traces])), 3
            ) if self.traces else 0,
            "recent_traces": [t.to_dict() for t in
                              sorted(self.traces, key=lambda x: x.timestamp, reverse=True)[:10]],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
