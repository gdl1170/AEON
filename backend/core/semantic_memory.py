from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.error_handling import log_silent_error
from core.knowledge_consolidation import (
    KnowledgeConsolidationSystem,
    MemoryTier,
)

log = logging.getLogger("aeon.semantic_memory")


@dataclass
class SelfMemoryView:
    """Navigable per-concept memory (spec sections 4 and 7)."""

    name: str
    exists: bool = False
    knowledge_level: float = 0.0
    tier: str = MemoryTier.CANDIDATE.value
    definition: str = ""
    category: str = "concept"
    connected_concepts: List[str] = field(default_factory=list)
    relations: List[Dict[str, str]] = field(default_factory=list)
    code_examples: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    documents: List[str] = field(default_factory=list)
    conversations: int = 0
    experiences: int = 0
    reasonings: List[str] = field(default_factory=list)
    procedures: List[str] = field(default_factory=list)
    first_learned: float = 0.0
    last_updated: float = 0.0
    consolidation: float = 0.0
    connections: int = 0
    uses: int = 0
    verified: bool = False
    known_facts: List[Dict[str, Any]] = field(default_factory=list)
    derived_knowledge: List[Dict[str, Any]] = field(default_factory=list)
    open_hypotheses: List[Dict[str, Any]] = field(default_factory=list)
    concept_confidence: float = 0.0
    source_confidence: float = 0.0
    inference_confidence: float = 0.0
    overall_confidence: float = 0.0
    sources_detail: List[Dict[str, Any]] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)
    common_errors: List[str] = field(default_factory=list)
    best_practices: List[str] = field(default_factory=list)
    links: List[str] = field(default_factory=list)
    history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "exists": self.exists,
            "knowledge_level": round(self.knowledge_level, 1),
            "tier": self.tier,
            "definition": self.definition,
            "category": self.category,
            "connected_concepts": list(self.connected_concepts),
            "relations": list(self.relations),
            "code_examples": list(self.code_examples),
            "examples": list(self.examples),
            "documents": list(self.documents),
            "conversations": self.conversations,
            "experiences": self.experiences,
            "reasonings": list(self.reasonings),
            "procedures": list(self.procedures),
            "first_learned": self.first_learned,
            "last_updated": self.last_updated,
            "consolidation": round(self.consolidation, 1),
            "connections": self.connections,
            "uses": self.uses,
            "verified": self.verified,
            "known_facts": list(self.known_facts),
            "derived_knowledge": list(self.derived_knowledge),
            "open_hypotheses": list(self.open_hypotheses),
            "concept_confidence": round(self.concept_confidence, 3),
            "source_confidence": round(self.source_confidence, 3),
            "inference_confidence": round(self.inference_confidence, 3),
            "overall_confidence": round(self.overall_confidence, 3),
            "sources_detail": list(self.sources_detail),
            "categories": list(self.categories),
            "properties": dict(self.properties),
            "common_errors": list(self.common_errors),
            "best_practices": list(self.best_practices),
            "links": list(self.links),
            "history": list(self.history),
        }


class SemanticMemorySystem:
    """Separation of memories (spec section 8) + per-concept navigation.

    - Episodic memory: conversations, events, experiences.
    - Semantic memory: concepts, definitions, relations, consolidated knowledge.
    - Document memory: pages, PDFs, original sources.

    Semantic memory is the memory used to answer.
    """

    def __init__(
        self,
        knowledge_graph: Any = None,
        memory: Any = None,
        ontology: Any = None,
        file_parser: Any = None,
        experience_engine: Any = None,
        consolidation: Optional[KnowledgeConsolidationSystem] = None,
        reasoning_memory: Any = None,
    ):
        self._kg = knowledge_graph
        self._memory = memory
        self._ontology = ontology
        self._file_parser = file_parser
        self._experience_engine = experience_engine
        self._consolidation = consolidation or KnowledgeConsolidationSystem()
        self._reasoning_memory = reasoning_memory

    # ── Memory separation ──

    def episodic_stats(self) -> Dict[str, int]:
        stats: Dict[str, int] = {"conversations": 0, "events": 0, "experiences": 0}
        mem = self._memory
        if mem is not None:
            try:
                stats["conversations"] = len(getattr(mem, "conversations", []) or [])
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
            try:
                stats["events"] = len(getattr(mem, "historical", None) and
                                      getattr(mem.historical, "records", []) or [])
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
        ee = self._experience_engine
        if ee is not None:
            try:
                stats["experiences"] = len(self._ee_items(ee))
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
        return stats

    def semantic_stats(self) -> Dict[str, Any]:
        kg = self._kg
        counts = {"concepts": 0, "relations": 0, "definitions": 0}
        if kg is None:
            return counts
        counts["concepts"] = len(getattr(kg, "nodes", {}) or {})
        counts["relations"] = len(getattr(kg, "edges", []) or [])
        counts["definitions"] = sum(
            1 for n in getattr(kg, "nodes", {}).values() if getattr(n, "description", ""))
        return counts

    def document_stats(self) -> Dict[str, int]:
        stats: Dict[str, int] = {"documents": 0, "pages": 0}
        fp = self._file_parser
        if fp is not None:
            try:
                stats["documents"] = len(getattr(fp, "files", {}) or {})
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
        sc = getattr(self._memory, "web_scanner", None)
        if sc is not None:
            try:
                stats["pages"] = len(getattr(sc, "scan_history", []) or [])
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
        return stats

    def reasoning_stats(self) -> Dict[str, Any]:
        if self._reasoning_memory is None:
            return {"total": 0, "kinds": {}, "verified": 0, "concepts": 0, "top_concepts": []}
        try:
            return self._reasoning_memory.stats()
        except Exception:
            return {"total": 0}

    def separation_report(self) -> Dict[str, Any]:
        return {
            "episodic": self.episodic_stats(),
            "semantic": self.semantic_stats(),
            "reasoning": self.reasoning_stats(),
            "document": self.document_stats(),
            "tiers": self._consolidation.tier_stats(self._kg) if self._kg else {},
        }

    # ── Self Memory Explorer (data side) ──

    def get(self, name: str) -> SelfMemoryView:
        """Build the navigable per-concept memory view."""
        view = SelfMemoryView(name=name)
        if self._kg is None:
            return view
        node = self._kg.find_node(name)
        if node is None:
            return view
        view.exists = True
        view.definition = getattr(node, "description", "") or ""
        view.category = getattr(node, "node_type", "concept")
        view.first_learned = getattr(node, "created_at", 0.0)
        view.last_updated = getattr(node, "updated_at", 0.0)
        view.uses = getattr(node, "conversation_uses", 0)
        view.verified = getattr(node, "verified", False)
        view.consolidation = getattr(node, "consolidation_score", 0.0) * 100.0
        view.knowledge_level = view.consolidation
        view.tier = self._consolidation.tier_for(
            getattr(node, "consolidation_score", 0.0)).value

        edges = self._kg.get_edges(node.id)
        view.connections = len(edges)
        # The evidence class travels WITH each relation (RC-8 / FASE F), read
        # from the SINGLE census classifier so an answer path can DECLARE it
        # instead of asserting a generated or evidence-less relation as if it
        # were extracted. There is no local classifier here: the callable IS
        # ``core.evidence_census.edge_evidence_class``. On any failure the
        # class is ``unclassified`` (not a census class), which every consumer
        # must treat as "not proven extracted" — never as evidence.
        try:
            from core import evidence_census as _evidence
            _edge_class = _evidence.edge_evidence_class
        except Exception:
            _edge_class = None
        seen: List[str] = []
        for e in edges:
            other_id = e.target_id if e.source_id == node.id else e.source_id
            other = self._kg.nodes.get(other_id)
            label = other.label if other else "?"
            rel = {
                "target": label,
                "relation_type": e.relation_type,
                "direction": "out" if e.source_id == node.id else "in",
                "evidence": next(iter(getattr(e, "evidence", None) or []), ""),
                "evidences": [str(s) for s in getattr(e, "evidence", None) or []],
                "confidence": round(e.confidence, 2),
                "evidence_class": (
                    _edge_class(e)[0] if _edge_class is not None
                    else "unclassified"
                ),
            }
            view.relations.append(rel)
            if label not in seen:
                seen.append(label)
        view.connected_concepts = seen

        view.examples = list(getattr(node, "examples", []) or [])
        view.code_examples = [
            e for e in view.examples if self._looks_like_code(e)
        ]
        view.documents = list(getattr(node, "sources", []) or [])

        facts = list(getattr(node, "facts", []) or [])
        for f in facts:
            entry = {
                "id": f.id,
                "content": f.content,
                "kind": f.kind,
                "confidence": round(f.confidence, 3),
                "sources": [s.to_dict() for s in f.sources],
                "premises": list(f.premises),
                "rules": list(f.rules),
            }
            if f.kind == "inference":
                view.derived_knowledge.append(entry)
            elif f.kind == "hypothesis":
                view.open_hypotheses.append(entry)
            else:
                view.known_facts.append(entry)
            for s in f.sources:
                d = s.to_dict()
                if d not in view.sources_detail:
                    view.sources_detail.append(d)

        self._compute_confidences(view, node, facts)

        view.conversations = view.uses
        view.experiences = self._count_experiences(name)
        view.reasonings = self._find_reasonings(name)
        view.procedures = self._find_procedures(name)
        return view

    def _compute_confidences(self, view: SelfMemoryView, node: Any,
                             facts: List[Any]) -> None:
        """Four distinct confidence metrics (Problem 4):
        concept, source, inference and overall.
        """
        concept_confidence = float(getattr(node, "confidence", 0.5))
        consolidation = float(getattr(node, "consolidation_score", 0.0))
        view.concept_confidence = round(
            min(1.0, 0.5 * concept_confidence + 0.5 * max(consolidation, 0.0)),
            3,
        )

        fact_confs = [f.confidence for f in facts if f.kind == "fact"]
        inf_confs = [f.confidence for f in facts if f.kind == "inference"]
        hyp_confs = [f.confidence for f in facts if f.kind == "hypothesis"]

        def _source_adjusted(confs: List[float]) -> float:
            if not confs:
                return 0.0
            return float(sum(confs) / len(confs))

        view.source_confidence = round(_source_adjusted(fact_confs), 3)
        view.inference_confidence = round(_source_adjusted(inf_confs), 3)

        if fact_confs:
            base = view.source_confidence
        else:
            base = view.concept_confidence
        if inf_confs:
            overall = 0.45 * base + 0.30 * view.inference_confidence \
                + 0.25 * view.concept_confidence
        else:
            overall = 0.6 * base + 0.4 * view.concept_confidence
        if hyp_confs:
            overall = min(overall, 0.55 * view.concept_confidence + 0.45 * base)
        view.overall_confidence = round(max(0.05, min(1.0, overall)), 3)
        view.knowledge_level = view.overall_confidence * 100.0

    def search(self, query: str, limit: int = 20, embedding: Optional[np.ndarray] = None) -> List[Dict[str, Any]]:
        """Ranked search over semantic memory (concepts in the graph).

        When ``embedding`` is provided, vector similarity is merged with the
        keyword score so semantically related nodes rank higher even without
        literal string matches.
        """
        if self._kg is None:
            return []
        q = query.strip().lower()
        results = []
        nodes = getattr(self._kg, "nodes", {}).values()
        emb = embedding
        emb_norm = float(np.linalg.norm(emb)) if emb is not None else 0.0
        for node in nodes:
            score = 0.0
            label = getattr(node, "label", "").lower()
            if not label:
                continue
            if q and q in label:
                score += 1.0
            if q and any(q in c.lower() for c in
                         getattr(node, "connected_concepts", []) if isinstance(c, str)):
                score += 0.3
            if q and q in getattr(node, "description", "").lower():
                score += 0.2
            if score <= 0 and not q:
                score = 0.5
            if q and not score and emb_norm < 1e-8:
                continue
            node_vec = getattr(node, "embedding", None)
            if emb_norm > 1e-8 and node_vec is not None:
                node_norm = float(np.linalg.norm(node_vec))
                if node_norm > 1e-8:
                    sim = float(np.dot(emb, node_vec) / (emb_norm * node_norm + 1e-8))
                    score += 0.5 * max(0.0, sim)
            results.append((score + 0.01 * getattr(node, "consolidation_score", 0.0),
                            node.label, getattr(node, "node_type", "concept")))
        results.sort(reverse=True, key=lambda x: x[0])
        return [{"name": r[1], "type": r[2], "score": round(r[0], 3)}
                for r in results[:limit]]

    # ── Helpers ──

    @staticmethod
    def _looks_like_code(text: str) -> bool:
        if "```" in text or "\n    " in text:
            return True
        return any(text.strip().startswith(k) for k in
                   ("def ", "class ", "import ", "from ", "function ", "const "))

    def _count_experiences(self, name: str) -> int:
        ee = self._experience_engine
        if ee is None:
            return 0
        items = self._ee_items(ee)
        if not items:
            return 0
        q = name.lower()
        return sum(1 for it in items
                   if q in str(getattr(it, "content", "")).lower()
                   or q in str(getattr(it, "description", "")).lower())

    @staticmethod
    def _ee_items(ee: Any) -> List[Any]:
        for attr in ("experiences", "items", "records", "all"):
            try:
                items = getattr(ee, attr, None)
                if isinstance(items, list):
                    return items
                if isinstance(items, dict):
                    return list(items.values())
            except Exception:
                continue
        return []

    def _find_reasonings(self, name: str, limit: int = 5) -> List[str]:
        rm = self._reasoning_memory
        if rm is not None:
            try:
                entries = rm.get(name, limit=limit)
                if entries:
                    return [f"[{e.kind}] {e.content[:300]}" for e in entries]
            except Exception as exc:
                log_silent_error("semantic_memory", "internal", exc=exc)
        mem = self._memory
        if mem is None:
            return []
        q = name.lower()
        out: List[str] = []
        try:
            for store in ("consolidated", "ephemeral"):
                s = getattr(mem, store, None)
                if s is None:
                    continue
                items = list(getattr(s, "items", {}).values()) if isinstance(
                    getattr(s, "items", {}), dict) else list(getattr(s, "items", []))
                for it in items:
                    content = getattr(it, "content", "") or ""
                    source = getattr(it, "source", "") or ""
                    if q in content.lower() and (
                            "ragion" in source.lower()
                            or "reason" in source.lower()
                            or "perché" in content.lower()
                            or "quindi" in content.lower()):
                        out.append(content[:300])
                    if len(out) >= limit:
                        return out
        except Exception as exc:
            log_silent_error("semantic_memory", "internal", exc=exc)
        return out

    def _find_procedures(self, name: str, limit: int = 5) -> List[str]:
        mem = self._memory
        if mem is None:
            return []
        q = name.lower()
        out: List[str] = []
        try:
            for store in ("consolidated", "ephemeral"):
                s = getattr(mem, store, None)
                if s is None:
                    continue
                items = list(getattr(s, "items", {}).values()) if isinstance(
                    getattr(s, "items", {}), dict) else list(getattr(s, "items", []))
                for it in items:
                    content = getattr(it, "content", "") or ""
                    source = getattr(it, "source", "") or ""
                    if q in content.lower() and (
                            "procedur" in source.lower()
                            or "procedur" in content.lower()
                            or "per creare" in content.lower()
                            or "passaggi" in content.lower()):
                        out.append(content[:300])
                    if len(out) >= limit:
                        return out
        except Exception as exc:
            log_silent_error("semantic_memory", "internal", exc=exc)
        return out
