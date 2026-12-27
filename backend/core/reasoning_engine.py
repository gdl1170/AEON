from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from core.reasoning_module import _meaningful_tokens
from core.relation_verbalizer import is_affirmed, normalize_relation


class ReasoningType(str, Enum):
    DEDUCTIVE = "deductive"
    INDUCTIVE = "inductive"
    ABDUCTIVE = "abductive"
    ANALOGICAL = "analogical"
    CAUSAL = "causal"
    TEMPORAL = "temporal"
    HIERARCHICAL = "hierarchical"
    COUNTERFACTUAL = "counterfactual"
    TRANSITIVE = "transitive"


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
    # Derived chains, reported next to the selection and not part of it: they
    # state something no single source said, so they never pick the conclusion.
    transitive: List[Inference] = field(default_factory=list)

    @property
    def conclusion(self) -> Optional[str]:
        return self.final_conclusion

    @property
    def confidence(self) -> float:
        return self.overall_confidence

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
            "transitive": [i.to_dict() for i in self.transitive[:5]],
        }


#: Predicates that name what brings something about, by which end is the cause.
_CAUSE_FIRST = frozenset({"causes", "enables"})
_EFFECT_FIRST = frozenset({"caused_by", "enabled_by"})


class ReasoningEngine:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.traces: List[ReasoningTrace] = []
        self.inference_cache: Dict[str, Inference] = {}

    def reason(self, query: str, context: Dict = None,
               ontology=None, knowledge_graph=None,
               procedural_memory=None,
               target_concepts: Optional[List[str]] = None) -> ReasoningTrace:
        context = context or {}
        start = time.time()
        tid = str(uuid.uuid4())[:8]
        inferences = []
        q_emb = self.embed_fn(query)

        if ontology:
            inferences.extend(self._deductive_reasoning(query, ontology, q_emb, target_concepts=target_concepts, knowledge_graph=knowledge_graph))
            inferences.extend(self._inductive_reasoning(query, ontology, q_emb))

        if knowledge_graph:
            inferences.extend(self._analogical_reasoning(query, knowledge_graph, q_emb))
            inferences.extend(self._causal_reasoning(query, knowledge_graph))
            inferences.extend(self._abductive_reasoning(query, knowledge_graph, q_emb))
            inferences.extend(self._hierarchical_reasoning(query, knowledge_graph, q_emb))
            inferences.extend(self._counterfactual_reasoning(query, knowledge_graph, q_emb))

        if procedural_memory:
            inferences.extend(self._temporal_reasoning(query, procedural_memory, q_emb))

        inferences = sorted(inferences, key=lambda i: i.confidence, reverse=True)
        top = self._select_diverse(inferences, k=10)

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
            transitive=self._transitive_reasoning(knowledge_graph, q_emb) if knowledge_graph else [],
        )
        self.traces.append(trace)
        for inf in top:
            self.inference_cache[inf.id] = inf
        if len(self.traces) > 500:
            self.traces = self.traces[-200:]
        return trace

    def _deductive_reasoning(self, query: str, ontology,
                             q_emb: np.ndarray,
                             target_concepts: Optional[List[str]] = None,
                             knowledge_graph=None) -> List[Inference]:
        inferences = []
        results: List = []
        seen_ids: Set[str] = set()

        def _node_label(node):
            return getattr(node, "name", None) or getattr(node, "label", None) or node.id

        def _node_type(node):
            return getattr(node, "node_type", None) or getattr(node, "type", None) or "concept"

        def _node_conf(node):
            return float(getattr(node, "confidence", 0.5) or 0.5)

        def _get_edges(node_id):
            edges = []
            if hasattr(ontology, "get_relations"):
                edges = ontology.get_relations(node_id)
            if not edges and knowledge_graph is not None and hasattr(knowledge_graph, "get_edges"):
                edges = knowledge_graph.get_edges(node_id)
            return edges

        def _get_target(edge, source_id):
            target = None
            if hasattr(ontology, "get_node"):
                target = ontology.get_node(edge.target_id if edge.source_id == source_id else edge.source_id)
            if target is None and knowledge_graph is not None:
                tid = edge.target_id if edge.source_id == source_id else edge.source_id
                target = knowledge_graph.nodes.get(tid)
            return target

        def _edge_endpoints(edge):
            """The edge's own endpoints, never the seed's point of view."""
            src = dst = None
            if hasattr(ontology, "get_node"):
                src = ontology.get_node(getattr(edge, "source_id", ""))
                dst = ontology.get_node(getattr(edge, "target_id", ""))
            if knowledge_graph is not None:
                nodes = getattr(knowledge_graph, "nodes", {}) or {}
                if src is None:
                    src = nodes.get(getattr(edge, "source_id", ""))
                if dst is None:
                    dst = nodes.get(getattr(edge, "target_id", ""))
            return src, dst

        def _edge_conf(edge):
            return float(getattr(edge, "confidence", None) or getattr(edge, "weight", None) or 0.7)

        def _edge_type(edge):
            return getattr(edge, "relation_type", "related")

        if target_concepts:
            for tc in target_concepts:
                if not tc:
                    continue
                try:
                    hits = []
                    if hasattr(ontology, "search_by_name"):
                        hits = ontology.search_by_name(tc) or []
                    if not hits and knowledge_graph is not None and hasattr(knowledge_graph, "find_node"):
                        kg_node = knowledge_graph.find_node(tc)
                        if kg_node:
                            hits = [kg_node]
                    for node in (hits or []):
                        if node.id not in seen_ids:
                            seen_ids.add(node.id)
                            results.append(node)
                except Exception as exc:
                    from core.error_handling import log_silent_error
                    log_silent_error("reasoning_engine", "retrieval", exc=exc)
            results = results[:5]
        else:
            results = ontology.search(q_emb, top_k=5)

        for node in results:
            edges = _get_edges(node.id)
            visited = {(node.id, e.target_id if e.source_id == node.id else e.source_id): e for e in edges[:5]}
            for r in edges[:5]:
                target = _get_target(r, node.id)
                if not target:
                    continue
                src_node, dst_node = _edge_endpoints(r)
                src_node = src_node or node
                dst_node = dst_node or target
                conf = _edge_conf(r) * _node_conf(node) * _node_conf(target) * 0.9
                level = JustificationLevel.LIKELY if conf > 0.6 else JustificationLevel.PLAUSIBLE
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"{_node_label(src_node)} {_edge_type(r)} {_node_label(dst_node)}",
                    reasoning_type=ReasoningType.DEDUCTIVE.value,
                    premises=[f"{_node_label(src_node)} ({_node_type(src_node)})",
                              f"relation: {_edge_type(r)}",
                              f"{_node_label(dst_node)} ({_node_type(dst_node)})"],
                    confidence=conf, justification_level=level.value,
                    source_ids=[src_node.id, dst_node.id],
                    explanation=f"From {'ontology' if hasattr(ontology, 'get_relations') else 'kg'}: {_node_label(src_node)} → {_edge_type(r)} → {_node_label(dst_node)}",
                )
                inferences.append(inf)

                # 2-hop: follow relations from the target node
                edges2 = _get_edges(target.id)
                for r2 in edges2[:3]:
                    target2 = _get_target(r2, target.id)
                    if not target2 or target2.id == node.id:
                        continue
                    pair = (target.id, target2.id)
                    if pair in visited:
                        continue
                    visited[pair] = r2
                    src2, dst2 = _edge_endpoints(r2)
                    src2 = src2 or target
                    dst2 = dst2 or target2
                    conf2 = _edge_conf(r) * _edge_conf(r2) * _node_conf(node) * _node_conf(target) * _node_conf(target2) * 0.7
                    level2 = JustificationLevel.LIKELY if conf2 > 0.6 else JustificationLevel.PLAUSIBLE
                    inf2 = Inference(
                        id=str(uuid.uuid4())[:8],
                        conclusion=f"{_node_label(src2)} {_edge_type(r2)} {_node_label(dst2)}",
                        reasoning_type=ReasoningType.DEDUCTIVE.value,
                        premises=[f"{_node_label(src2)} ({_node_type(src2)})",
                                  f"via {_node_label(target)} ({_node_type(target)})",
                                  f"relation: {_edge_type(r2)}",
                                  f"{_node_label(dst2)} ({_node_type(dst2)})"],
                        confidence=conf2, justification_level=level2.value,
                        source_ids=[node.id, target.id, target2.id],
                        explanation=f"From {'ontology' if hasattr(ontology, 'get_relations') else 'kg'}: {_node_label(node)} → ... → {_node_label(target)} → {_edge_type(r2)} → {_node_label(dst2)}",
                    )
                    inferences.append(inf2)

        if results:
            first_node = results[0]
            try:
                if hasattr(ontology, "infer_relations"):
                    transitive = ontology.infer_relations(first_node.id)
                else:
                    transitive = []
                for r in transitive[:3]:
                    target = ontology.get_node(r.target_id if r.source_id == first_node.id else r.source_id)
                    if not target:
                        continue
                    src = ontology.get_node(getattr(r, "source_id", "")) or first_node
                    dst = ontology.get_node(getattr(r, "target_id", "")) or target
                    inf = Inference(
                        id=str(uuid.uuid4())[:8],
                        conclusion=f"Transitive: {_node_label(src)} → {r.relation_type} → {_node_label(dst)}",
                        reasoning_type=ReasoningType.DEDUCTIVE.value,
                        premises=["transitive inference", r.relation_type],
                        confidence=float(getattr(r, "confidence", 0.5) or 0.5) * 0.7,
                        justification_level=JustificationLevel.PLAUSIBLE.value,
                        source_ids=[src.id, dst.id],
                        explanation="Inferred via transitive relation propagation",
                    )
                    inferences.append(inf)
            except Exception as exc:
                from core.error_handling import log_silent_error
                log_silent_error("reasoning_engine", "transitive", exc=exc)
        return inferences

    def _inductive_reasoning(self, query: str, ontology,
                             q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        results = ontology.search(q_emb, top_k=8)
        # An induced pattern is shown to the user as a claim about what the
        # ontology contains ("Pattern: entity:custom includes …"). Ingestion
        # stored function-word fragments ("che non", "che cosa", "quello che")
        # as entity:custom nodes, so grouping the top hits by node_type:kind
        # alone produced "Pattern: entity:custom includes che cosa, Che cosa
        # noti, che non" on "che cosa conosci" (2026-12-13). Only labels the
        # concept validation layer accepts can witness a pattern.
        from core.concept_validation_layer import ConceptValidationLayer
        gate = ConceptValidationLayer()
        results = [n for n in results
                   if gate.is_valid(str(getattr(n, "name", "") or ""))]
        if len(results) < 3:
            return inferences
        types = {}
        for n in results:
            # "custom" is the type given when nothing classified the node:
            # sharing it says nothing ("entity:custom includes Python, fai clic").
            if str(getattr(n, "kind", "") or "") == "custom":
                continue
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
        for nid in list(kg.nodes)[:20]:
            edges = kg.get_edges(nid)
            causal = [e for e in edges if e.category in ("causal", "temporal")]
            for e in causal[:3]:
                source_node = kg.nodes.get(e.source_id)
                target_node = kg.nodes.get(e.target_id)
                if source_node is None or target_node is None:
                    continue
                # The edge, not the node being scanned, decides the direction.
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"{source_node.label} {e.relation_type} {target_node.label}",
                    reasoning_type=ReasoningType.CAUSAL.value,
                    premises=[f"{source_node.label}", f"relation: {e.relation_type}",
                              f"{target_node.label}", f"category: {e.category}"],
                    confidence=e.confidence * e.weight,
                    justification_level=(
                        JustificationLevel.LIKELY.value if e.confidence > 0.6
                        else JustificationLevel.PLAUSIBLE.value
                    ),
                    source_ids=[source_node.id, target_node.id],
                    explanation=f"Causal: {source_node.label} {e.relation_type} {target_node.label} (cat: {e.category})",
                )
                inferences.append(inf)
        return inferences

    def _temporal_reasoning(self, query: str, pm,
                            q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        from core.procedural_memory import ANSWER_PROCEDURE_CATEGORY
        procedures = pm.search_semantic(q_emb, top_k=5)
        for p in procedures:
            # How AEON answered before is a record of itself, not a premise
            # about the world (it gave "Step 0 → Step 1" as a conclusion).
            if getattr(p, "category", "") == ANSWER_PROCEDURE_CATEGORY:
                continue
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

    def _abductive_reasoning(self, query: str, kg,
                             q_emb: np.ndarray) -> List[Inference]:
        """A possible cause of something the question names.

        The observation must be in the question and the edge must be causal:
        "Perché il cielo è blu?" was answered with "Proprietà di un verbo (via
        requires)", the nearest node by embedding (2026-12-22).
        """
        inferences = []
        if kg is None:
            return inferences
        asked = _meaningful_tokens(query)
        results = [n for n in kg.search(q_emb, top_k=8)
                   if (words := _meaningful_tokens(n.label)) and words <= asked]
        seen_result = set()
        for result in results:
            if result.id in seen_result:
                continue
            seen_result.add(result.id)
            edges = kg.get_edges(result.id)
            causes = [
                (e, e.source_id if e.target_id == result.id else e.target_id)
                for e in edges
                if (e.target_id == result.id and e.relation_type in _CAUSE_FIRST)
                or (e.source_id == result.id and e.relation_type in _EFFECT_FIRST)]
            for e, cause_id in causes[:3]:
                cause_node = kg.nodes.get(cause_id)
                if not cause_node:
                    continue
                source, target = kg.nodes.get(e.source_id), kg.nodes.get(e.target_id)
                evidence = list(getattr(e, "evidence", None) or [])
                stated = normalize_relation(
                    {"relation_type": e.relation_type, "direction": "out",
                     "target": target.label, "evidences": evidence,
                     "evidence": evidence[0] if evidence else ""}, source.label)
                if not is_affirmed(stated, source.label):
                    continue
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    # Never quotes the question: that made any guess look on topic.
                    conclusion=f"Possibile spiegazione: {result.label} potrebbe dipendere da {cause_node.label}",
                    reasoning_type=ReasoningType.ABDUCTIVE.value,
                    premises=[f"observed: {result.label}",
                              f"relation: {e.relation_type}",
                              f"candidate cause: {cause_node.label}"],
                    confidence=e.confidence * float(getattr(result, "confidence", 0.5) or 0.5) * 0.6,
                    justification_level=JustificationLevel.SPECULATIVE.value,
                    source_ids=[cause_node.id, result.id],
                    explanation=f"Abduction: {e.relation_type} relationship suggests {cause_node.label} explains {result.label}",
                )
                inferences.append(inf)
        return inferences

    def _hierarchical_reasoning(self, query: str, kg,
                                q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        if kg is None:
            return inferences
        results = kg.search(q_emb, top_k=8)
        if not results:
            return inferences
        seen = set()
        for node in results:
            edges = kg.get_edges(node.id)
            hierarchical = [
                e for e in edges
                if getattr(e, "category", None) in ("hierarchical", "meronymic")
            ]
            for e in hierarchical[:3]:
                other_id = e.target_id if e.source_id == node.id else e.source_id
                if other_id in seen:
                    continue
                source_node = kg.nodes.get(e.source_id)
                target_node = kg.nodes.get(e.target_id)
                if source_node is None or target_node is None:
                    continue
                seen.add(other_id)
                # Direction belongs to the edge, never to the node the retrieval
                # happened to pick: printing seed -> other turned
                # "Norvalia part_of Europa" into "Europa part_of Norvalia".
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"{source_node.label} {e.relation_type} {target_node.label}",
                    reasoning_type=ReasoningType.HIERARCHICAL.value,
                    premises=[f"{source_node.label} ({source_node.node_type})",
                              f"relation: {e.relation_type} (category: {e.category})",
                              f"{target_node.label} ({target_node.node_type})"],
                    confidence=e.confidence * float(getattr(node, "confidence", 0.5) or 0.5) * 0.75,
                    justification_level=(
                        JustificationLevel.LIKELY.value if e.confidence > 0.6
                        else JustificationLevel.PLAUSIBLE.value
                    ),
                    source_ids=[source_node.id, target_node.id],
                    explanation=f"Hierarchical/compositional: {source_node.label} {e.relation_type} {target_node.label} (cat: {e.category})",
                )
                inferences.append(inf)
        return inferences

    def _counterfactual_reasoning(self, query: str, kg,
                                  q_emb: np.ndarray) -> List[Inference]:
        inferences = []
        if kg is None:
            return inferences
        results = kg.search(q_emb, top_k=8)
        if len(results) < 2:
            results = list(kg.nodes.values())[:8]
        causal_nodes = []
        for node in results:
            edges = kg.get_edges(node.id)
            if any(getattr(e, "category", None) == "causal" for e in edges):
                causal_nodes.append(node)
        if not causal_nodes:
            return inferences
        for node in causal_nodes[:3]:
            causal = [e for e in kg.get_edges(node.id)
                      if getattr(e, "category", None) == "causal"]
            for e in causal[:2]:
                other_id = e.target_id if e.source_id == node.id else e.source_id
                other = kg.nodes.get(other_id)
                if not other:
                    continue
                inf = Inference(
                    id=str(uuid.uuid4())[:8],
                    conclusion=f"Se '{node.label}' non avesse relazione {e.relation_type} con '{other.label}', il risultato sarebbe probabilmente diverso",
                    reasoning_type=ReasoningType.COUNTERFACTUAL.value,
                    premises=[f"antecedent: {node.label} {e.relation_type} {other.label}",
                              f"causal relation: {e.relation_type} (cat: causal)"],
                    confidence=e.confidence * 0.55,
                    justification_level=JustificationLevel.SPECULATIVE.value,
                    source_ids=[node.id, other.id],
                    explanation=f"Counterfactual analysis of causal edge {e.relation_type} between {node.label} and {other.label}",
                )
                inferences.append(inf)
        return inferences

    def _transitive_reasoning(self, kg, q_emb: np.ndarray, limit: int = 5) -> List[Inference]:
        """A -r-> B and B -r-> C give A -r-> C, for relations the taxonomy marks transitive.

        Both premises must carry extracted evidence: a chain through generated
        prose would present an invented link as a deduction.
        """
        from core.enhanced_knowledge_graph import RELATION_TAXONOMY
        from core.evidence_census import EXTRACTED, edge_evidence_class

        def usable(edge) -> bool:
            spec = RELATION_TAXONOMY.get(getattr(edge, "relation_type", ""))
            return bool(
                spec and spec.get("transitive")
                and not getattr(edge, "obsolete", False)
                and edge_evidence_class(edge)[0] == EXTRACTED
            )

        results: List[Inference] = []
        seen: Set[Tuple[str, str, str]] = set()
        for node in kg.search(q_emb, top_k=8):
            for first in kg.get_edges(node.id):
                if first.source_id != node.id or not usable(first):
                    continue
                for second in kg.get_edges(first.target_id):
                    if (second.source_id != first.target_id
                            or second.relation_type != first.relation_type
                            or second.target_id == node.id
                            or not usable(second)):
                        continue
                    key = (node.id, first.relation_type, second.target_id)
                    if key in seen:
                        continue
                    seen.add(key)
                    middle = kg.nodes.get(first.target_id)
                    end = kg.nodes.get(second.target_id)
                    if middle is None or end is None:
                        continue
                    results.append(Inference(
                        id=str(uuid.uuid4())[:8],
                        conclusion=f"{node.label} {first.relation_type} {end.label}",
                        reasoning_type=ReasoningType.TRANSITIVE.value,
                        premises=[
                            f"{node.label} {first.relation_type} {middle.label}",
                            f"{middle.label} {second.relation_type} {end.label}",
                        ],
                        confidence=float(first.confidence) * float(second.confidence) * 0.7,
                        justification_level=JustificationLevel.PLAUSIBLE.value,
                        source_ids=[node.id, middle.id, end.id],
                        explanation=f"Derived through {middle.label}, not stated by a source",
                    ))
        results.sort(key=lambda i: (-round(i.confidence, 4), i.conclusion))
        return results[:limit]

    def capabilities(self, knowledge_graph=None, procedural_memory=None) -> Dict[str, Dict[str, Any]]:
        """What each reasoning type can do on the current data, stated plainly."""
        categories: Dict[str, int] = {}
        if knowledge_graph is not None:
            for edge in list(getattr(knowledge_graph, "edges", []) or []):
                key = str(getattr(edge, "category", "") or "")
                categories[key] = categories.get(key, 0) + 1
        procedures = 0
        if procedural_memory is not None:
            procedures = sum(
                1 for p in list(getattr(procedural_memory, "procedures", {}).values())
                if len(getattr(p, "steps", [])) >= 2
            )
        fired: Dict[str, int] = {}
        for trace in self.traces:
            for inf in trace.inferences:
                fired[inf.reasoning_type] = fired.get(inf.reasoning_type, 0) + 1
            if trace.transitive:
                fired["transitive"] = fired.get("transitive", 0) + len(trace.transitive)
        return {
            "deductive": {"status": "live", "fired": fired.get("deductive", 0),
                          "note": "follows graph edges up to two hops"},
            "inductive": {"status": "live", "fired": fired.get("inductive", 0),
                          "note": "needs 3+ ontology matches of one type"},
            "analogical": {"status": "live", "fired": fired.get("analogical", 0),
                           "note": "embedding similarity above 0.7 between graph nodes"},
            "transitive": {"status": "live, not used to answer", "fired": fired.get("transitive", 0),
                           "note": "chains of extracted edges of one transitive relation, reported on the trace"},
            "causal": {"status": "limited", "fired": fired.get("causal", 0),
                       "edges_available": categories.get("causal", 0),
                       "note": "reads edges already tagged causal or temporal, in the first 20 graph nodes, "
                               "not chosen by the question. It does not discover causes."},
            "temporal": {"status": "limited", "fired": fired.get("temporal", 0),
                         "edges_available": categories.get("temporal", 0),
                         "procedures_available": procedures,
                         "note": "orders the steps of stored procedures only; needs a procedure with 2+ steps. "
                                 "Temporal graph edges are reported by the causal reader."},
        }

    def _select_diverse(self, inferences: List[Inference], k: int = 10) -> List[Inference]:
        if not inferences:
            return []
        per_type: Dict[str, List[Inference]] = {}
        for inf in inferences:
            per_type.setdefault(inf.reasoning_type, []).append(inf)
        selected: List[Inference] = []
        selected_ids: Set[str] = set()
        for infs in sorted(per_type.values(), key=lambda v: v[0].confidence, reverse=True):
            if len(selected) >= k:
                break
            best = max(infs, key=lambda i: i.confidence)
            if best.id not in selected_ids:
                selected.append(best)
                selected_ids.add(best.id)
        if len(selected) < k:
            for inf in sorted(inferences, key=lambda i: i.confidence, reverse=True):
                if len(selected) >= k:
                    break
                if inf.id not in selected_ids:
                    selected.append(inf)
                    selected_ids.add(inf.id)
        selected.sort(key=lambda i: i.confidence, reverse=True)
        return selected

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
            "reasoning_types": list(dict.fromkeys(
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
