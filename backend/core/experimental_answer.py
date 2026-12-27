"""Experimental evidence-grounded answer mode (EPIC G.1).

Flag-gated (default OFF) read-only layer over the R12 Answer Intelligence
Engine (`core.answer`). It does NOT alter the certified `/ask` path and it
does NOT modify any protected R12 module.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from core.state_manager import get_state

log = logging.getLogger(__name__)

_FLAG = "AEON_EXPERIMENTAL_ANSWER"
_MODE_NAME = "evidence_grounded_validated"


def is_enabled() -> bool:
    return (os.environ.get(_FLAG) or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _sha8(*parts: Any) -> str:
    try:
        joined = "|".join(str(p) for p in parts)
    except Exception:
        joined = "|".join(str(parts))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:8]


def _get_kg():
    try:
        return getattr(get_state(), "knowledge_graph", None)
    except Exception as e:  # noqa: BLE001
        log.warning("experimental_answer: cannot resolve kg: %s", e)
        return None


def _validated_rule_prefix() -> str:
    try:
        from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX
        return VALIDATED_RULE_PREFIX
    except Exception:
        return "validated:"


def _is_consolidated_edge(edge, prefix: str) -> bool:
    rules = getattr(edge, "rules", None) or []
    for r in rules:
        if str(r).startswith(prefix):
            return True
    return False


def _evidence_sentence_relations(text: str) -> List[str]:
    if not text:
        return []
    try:
        from core.answer import query_understanding as _qu
        ql = (text or "").lower().strip()
        seen, found = set(), []
        aliases = sorted(_qu.RELATION_ALIASES, key=len, reverse=True)
        for alias in aliases:
            if re.search(r"\b" + re.escape(alias) + r"\b", ql):
                rel = _qu.RELATION_ALIASES[alias]
                if rel not in seen:
                    seen.add(rel)
                    found.append(rel)
        return found
    except Exception:
        return []


class _DerivedViewEdge:
    def __init__(self, base, relation_type: str, premise: str):
        self.id = "evd:" + _sha8(getattr(base, "id", ""), relation_type, premise)
        self.source_id = getattr(base, "source_id", None)
        self.target_id = getattr(base, "target_id", None)
        self.relation_type = relation_type
        self.category = getattr(base, "category", "")
        self.confidence = float(getattr(base, "confidence", 0.5))
        self.weight = float(getattr(base, "weight", 0.0))
        self.evidence = [premise]
        self.obsolete = bool(getattr(base, "obsolete", False))
        self.created_at = getattr(base, "created_at", None)
        self.rules = list(getattr(base, "rules", []) or []) + [
            "evidence_derived:" + str(getattr(base, "id", ""))
        ]
        self.premises = [premise]


def _evidence_derived_edges(
    eligible_edges: List[Any],
    node_by_id: Dict[str, Any],
    eligible_set: set,
) -> Tuple[List[Any], List[str]]:
    derived: List[Any] = []
    seen_pairs: set = set()
    for e in eligible_edges:
        src = node_by_id.get(e.source_id)
        if not src:
            continue
        src_label = src.label or ""
        premises = getattr(e, "evidence", []) or getattr(e, "premises", []) or []
        for prem in premises:
            parts = re.split(r"[.!?\n\r]+", str(prem))
            for s in parts:
                s = s.strip()
                if not s or not src_label:
                    continue
                if src_label.lower() not in s.lower():
                    continue
                for rel in _evidence_sentence_relations(s):
                    if rel == getattr(e, "relation_type", ""):
                        continue
                    sid = getattr(e, "source_id", None)
                    tid = getattr(e, "target_id", None)
                    if sid not in eligible_set or tid not in eligible_set:
                        continue
                    k = (sid, rel, tid)
                    if k in seen_pairs:
                        continue
                    seen_pairs.add(k)
                    derived.append(_DerivedViewEdge(e, rel, s))
    derived.sort(key=lambda x: (x.source_id or "", x.relation_type, x.target_id or ""))
    return derived, [x.relation_type for x in derived]


class ValidatedKGView:
    """Read-only projection of an EnhancedKnowledgeGraph restricted to
    consolidated knowledge, optionally augmented with evidence-derived edges.
    Exposes the read surface the R12 retrieval uses.
    """

    def __init__(self, kg, node_ids: List[str], edges: List[Any], derived: List[Any] = None):
        self._kg = kg
        self.nodes = {nid: kg.nodes[nid] for nid in node_ids if nid in kg.nodes}
        self._by_node: Dict[str, List[Any]] = {}
        for e in (list(edges) + list(derived or [])):
            sid = getattr(e, "source_id", None)
            tid = getattr(e, "target_id", None)
            if sid:
                self._by_node.setdefault(sid, []).append(e)
            if tid:
                self._by_node.setdefault(tid, []).append(e)

    def find_node(self, label: str):
        node = self._kg.find_node(label)
        if node is None:
            return None
        return node if node.id in self.nodes else None

    def get_edges(self, node_id: str, relation_type: Optional[str] = None):
        out = []
        for e in self._by_node.get(node_id, ()):
            if relation_type is None or e.relation_type == relation_type:
                out.append(e)
        return out


def build_validated_view(kg) -> tuple:
    """Return (view, stats) for the consolidated subgraph, optionally
    augmented with evidence-derived read-only edges."""
    if kg is None:
        return None, {
            "nodes_total": 0,
            "nodes_eligible": 0,
            "edges_total": 0,
            "edges_eligible": 0,
            "edges_evidence_derived": 0,
            "derived_relation_types": [],
        }

    node_map = getattr(kg, "nodes", None) or {}
    all_edges = list(getattr(kg, "edges", None) or [])

    eligible_ids = [
        nid for nid, node in node_map.items() if bool(getattr(node, "verified", False))
    ]
    eligible_set = set(eligible_ids)
    prefix = _validated_rule_prefix()
    eligible_edges = [
        e
        for e in all_edges
        if _is_consolidated_edge(e, prefix)
        and getattr(e, "source_id", None) in eligible_set
        and getattr(e, "target_id", None) in eligible_set
    ]

    derived_edges, derived_rel_types = _evidence_derived_edges(
        eligible_edges, node_map, eligible_set
    )

    view = ValidatedKGView(kg, eligible_ids, eligible_edges, derived_edges)
    stats = {
        "nodes_total": len(node_map),
        "nodes_eligible": len(eligible_ids),
        "edges_total": len(all_edges),
        "edges_eligible": len(eligible_edges),
        "edges_evidence_derived": len(derived_edges),
        "derived_relation_types": sorted(set(derived_rel_types)),
    }
    return view, stats


def answer_grounded(
    question: str,
    context=None,
    limit_overrides: Optional[Dict[str, int]] = None,
    trust: Optional[Dict[str, float]] = None,
    kg=None,
) -> Dict[str, Any]:
    """Run the R12 evidence-grounded pipeline on the *consolidated* KG view."""
    from core.answer.orchestrator import answer_sync

    if kg is None:
        kg = _get_kg()

    view, stats = build_validated_view(kg)

    r12 = answer_sync(
        question=question,
        context=context,
        kg=view,
        limit_overrides=limit_overrides,
        trust=trust,
    )
    out = r12.to_dict()
    out["mode_experimental"] = _MODE_NAME
    out["eligibility"] = {
        "node_policy": "verified == True (consolidated flag)",
        "edge_policy": "KAE validated rule AND both endpoints consolidated",
        **stats,
    }
    return out
