"""Semantic Query Understanding (SQU).

Pipeline: Query -> Intent Recognition -> Concept Resolution -> Entity
Linking -> Knowledge Retrieval.

The Knowledge Graph is queried exclusively on semantically resolved
concepts (canonical node labels), never on the raw query string. A query
term that cannot be resolved to an existing node becomes an unresolved
term (a candidate Knowledge Gap), never a new concept in the graph.

The query path is strictly read-only: this module never creates nodes,
edges or relations.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.squ")


@dataclass
class ResolvedConcept:
    """A query term linked to its canonical Knowledge Graph node."""

    query_term: str
    label: str
    node_id: str
    match_quality: str  # exact | substring | token
    score: float
    confidence: float
    consolidation_score: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query_term": self.query_term,
            "label": self.label,
            "node_id": self.node_id,
            "match_quality": self.match_quality,
            "score": round(self.score, 4),
            "confidence": round(self.confidence, 4),
            "consolidation_score": round(self.consolidation_score, 4),
        }


@dataclass
class SemanticResolution:
    """Output of the SQU phase for one query."""

    query: str
    resolved: List[ResolvedConcept] = field(default_factory=list)
    unresolved_terms: List[str] = field(default_factory=list)
    linked_relations: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def canonical_concepts(self) -> List[str]:
        """Canonical node labels, in resolution order."""
        return [r.label for r in self.resolved]

    def has_any_resolved(self) -> bool:
        return bool(self.resolved)

    def relation_exists(self, concept_a: str, concept_b: str) -> bool:
        for rel in self.linked_relations:
            if (rel.get("source") == concept_a and rel.get("target") == concept_b) or (
                rel.get("source") == concept_b and rel.get("target") == concept_a
            ):
                return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query[:120],
            "resolved_concepts": [r.to_dict() for r in self.resolved],
            "unresolved_terms": self.unresolved_terms[:10],
            "linked_relations": self.linked_relations[:10],
        }


_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
    "dei", "degli", "delle", "un", "uno", "una", "con", "su",
    "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
    "perche", "perché", "quale", "quali", "the", "a", "an", "is",
    "are", "was", "were", "do", "does", "did", "what", "which",
    "how", "where", "when", "why", "di", "da", "in", "e",
    "è", "non", "se", "mi", "ti", "si", "ci", "vi",
}


def _tokenize(term: str) -> List[str]:
    tokens = re.findall(r"[a-zA-ZÀ-ù][a-zA-ZÀ-ù0-9_\-'.]*", term)
    return [t for t in tokens if t != "usa" and t.lower() not in _STOPWORDS]


class SemanticQueryUnderstanding:
    """Resolves query terms to canonical Knowledge Graph concepts."""

    EXACT = 1.0
    SUBSTRING = 0.8
    TOKEN = 0.6
    MIN_SCORE = 0.45

    def __init__(self, knowledge_graph: Optional[Any] = None,
                 ontology: Optional[Any] = None):
        self._kg = knowledge_graph
        self._ontology = ontology

    def set_knowledge_graph(self, knowledge_graph: Any) -> None:
        self._kg = knowledge_graph

    def set_ontology(self, ontology: Any) -> None:
        self._ontology = ontology

    # ── Public API ──

    def resolve(self, query: str, terms: Optional[List[str]] = None,
                entities: Optional[List[str]] = None,
                concepts: Optional[List[str]] = None,
                max_results: int = 8) -> SemanticResolution:
        """Resolve a query to canonical concepts.

        `terms` are the raw query terms (fallback: entities + concepts).
        Returns resolved concepts and unresolved terms. Read-only.
        """
        query = (query or "").strip()
        candidates = self._collect_terms(terms, entities, concepts)
        resolution = SemanticResolution(query=query)

        if self._kg is None:
            resolution.unresolved_terms = candidates
            return resolution

        matched_labels: set = set()
        for term in candidates:
            best = self._best_match(term)
            if best is None:
                if term not in resolution.unresolved_terms:
                    resolution.unresolved_terms.append(term)
                continue
            label, node, quality, score = best
            if label in matched_labels:
                continue
            matched_labels.add(label)
            resolution.resolved.append(ResolvedConcept(
                query_term=term,
                label=label,
                node_id=getattr(node, "id", ""),
                match_quality=quality,
                score=score,
                confidence=float(getattr(node, "confidence", 0.5)),
                consolidation_score=float(getattr(node, "consolidation_score", 0.0)),
            ))

        resolution.resolved.sort(key=lambda r: self._rank_key(r, query))
        resolution.resolved = resolution.resolved[:max_results]
        resolution.linked_relations = self._link_relations(resolution)
        return resolution

    @staticmethod
    def _rank_key(concept: ResolvedConcept, query: str) -> Tuple:
        """Concepts the query names come first, in the order it names them.

        The first one is the subject the answer is credited to: in "Perché
        Ultimate Raspberry usa Linux?" that is Ultimate Raspberry, whichever node
        scores higher. Concepts found only by similarity follow, by score.
        """
        named = re.search(rf"(?<!\w){re.escape(concept.label)}(?!\w)", query, re.IGNORECASE)
        if named:
            return (0, named.start(), -len(concept.label), concept.label)
        return (1, -round(concept.score, 4), 0, concept.label)

    # ── Term collection ──

    def _collect_terms(self, terms, entities, concepts) -> List[str]:
        collected: List[str] = []
        for source in (terms, entities, concepts):
            for t in (source or []):
                t = (t or "").strip()
                if not t or t == "usa" or t.lower() in _STOPWORDS:  # the verb, not the USA
                    continue
                if t not in collected:
                    collected.append(t)
        if not collected:
            return []
        return collected[:15]

    # ── Matching ──

    def _best_match(self, term: str) -> Optional[Tuple[str, Any, str, float]]:
        """Return (label, node, quality, score) for the best KG node match."""
        exact = self._find_node(term)
        if exact is not None:
            return self._exact_result(exact, term)

        best: Optional[Tuple[str, Any, str, float]] = None
        best_key: Optional[Tuple[float, str]] = None
        nodes = self._all_nodes()
        for node in nodes:
            label = str(getattr(node, "label", "") or "")
            if not label:
                continue
            quality, raw_score = self._match_quality(term, label)
            if raw_score < self.MIN_SCORE:
                continue
            score = self._blend(raw_score, node)
            # Compare at the granularity this result is published with
            # (``round(score, 4)``) and break ties on the label.  Without it
            # the winner is "the first node that reached the top score", i.e.
            # a function of the graph's iteration order *and* of sub-quantum
            # noise in ``node.confidence`` (which carries a wall-clock
            # recency offset, ~1e-12).  Measured on the RC-10 FASE 0
            # benchmark: "Quanto fa due più due?" resolved to a different
            # equipotent node under different PYTHONHASHSEED values, so the
            # answer text was not reproducible.  A strictly better score at
            # the certified granularity still wins.
            key = (round(score, 4), label)
            if best_key is None or key[0] > best_key[0] or (
                key[0] == best_key[0] and key[1] < best_key[1]
            ):
                best = (label, node, quality, score)
                best_key = key
        return best

    def _exact_result(self, node: Any, term: str) -> Tuple[str, Any, str, float]:
        label = str(getattr(node, "label", "") or "")
        return label, node, "exact", self._blend(self.EXACT, node)

    def _find_node(self, term: str):
        if self._kg is None:
            return None
        try:
            node = self._kg.find_node(term)
            if node is not None:
                return node
        except Exception as exc:
            log_silent_error("semantic_query_understanding", "internal", exc=exc)
        nodes = self._all_nodes()
        for node in nodes:
            label = str(getattr(node, "label", "") or "")
            if label.lower() == term.lower():
                return node
        return None

    def _all_nodes(self) -> List[Any]:
        nodes = getattr(self._kg, "nodes", None)
        if isinstance(nodes, dict):
            return list(nodes.values())
        if isinstance(nodes, list):
            return nodes
        return []

    def _match_quality(self, term: str, label: str) -> Tuple[str, float]:
        t = re.sub(r"\s+", " ", re.sub(r"\busa\b", "", term)).lower().strip()  # the verb, not the USA
        l = label.lower().strip()
        if not t:
            return "none", 0.0
        if t == l:
            return "exact", self.EXACT
        if t in l or l in t:
            return "substring", self.SUBSTRING
        t_tokens = _tokenize(term)
        l_tokens = _tokenize(label)
        if not t_tokens or not l_tokens:
            return "none", 0.0
        overlap = len(set(t_tokens) & set(l_tokens))
        if overlap == 0:
            return "none", 0.0
        jac = overlap / max(len(set(t_tokens) | set(l_tokens)), 1)
        return "token", self.TOKEN * jac

    def _blend(self, quality_score: float, node: Any) -> float:
        conf = float(getattr(node, "confidence", 0.5))
        consolidation = float(getattr(node, "consolidation_score", 0.0))
        return quality_score * (0.6 + 0.2 * conf + 0.2 * min(consolidation, 1.0))

    # ── Entity linking (relations between resolved concepts) ──

    def _link_relations(self, resolution: SemanticResolution) -> List[Dict[str, Any]]:
        relations: List[Dict[str, Any]] = []
        if self._kg is None or len(resolution.resolved) < 2:
            return relations
        ids = {r.node_id: r.label for r in resolution.resolved}
        edges = getattr(self._kg, "edges", None) or []
        for edge in edges:
            src = str(getattr(edge, "source_id", ""))
            tgt = str(getattr(edge, "target_id", ""))
            if src in ids and tgt in ids:
                relations.append({
                    "source": ids[src],
                    "relation": str(getattr(edge, "relation_type", "related")),
                    "target": ids[tgt],
                    "confidence": round(float(getattr(edge, "confidence", 0.5)), 4),
                })
        return relations[:10]

    # ── Documentary evidence of a resolved concept ──

    def concept_evidence(self, label: str, limit: int = 6) -> List[Dict[str, Any]]:
        """Documentary evidence attached to a canonical concept node.

        Only document-like sources qualify (documents, books, articles,
        PEPs, manuals, repositories, datasets, official documentation).
        """
        if self._kg is None:
            return []
        node = None
        for n in self._all_nodes():
            if str(getattr(n, "label", "") or "").lower() == label.lower():
                node = n
                break
        if node is None:
            return []
        evidence: List[Dict[str, Any]] = []
        seen: set = set()
        for src in getattr(node, "sources", []) or []:
            if isinstance(src, dict):
                name = (src.get("source") or src.get("url")
                        or src.get("author") or src.get("name") or "")
            else:
                name = str(src)
            name = str(name).strip()
            if not name or name.lower() in seen:
                continue
            if not _is_documentary(name):
                continue
            seen.add(name.lower())
            evidence.append({
                "source": name,
                "source_type": "evidence",
                "confidence": round(float(getattr(node, "confidence", 0.5)), 3),
            })
            if len(evidence) >= limit:
                break
        return evidence


_DOCUMENTARY_KEYWORDS = (
    "document", "libro", "book", "articolo", "article", "paper", "pep",
    "manuale", "manual", "guida", "guide", "repository", "repo", "dataset",
    "database", "doc", "pdf", "report", "sito", "site", "documentation",
    "documentazione", "specifica", "spec", "tutorial", "mancuale", "handbook",
    "testo", "sorgente", "source_code", "github", "wiki", "enciclopedia",
    "rivista", "journal", "tecnico", "technical", "ufficiale", "official",
    "rfc", "standard", "white paper", "whitepaper", "libreoffice",
)


def _is_documentary(source: str) -> bool:
    s = source.lower()
    if any(kw in s for kw in _DOCUMENTARY_KEYWORDS):
        return True
    if re.match(r"^[a-z0-9]+\.(pdf|txt|md|docx?|rst|epub|djvu)$", s):
        return True
    return False
