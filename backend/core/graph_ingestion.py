"""Safe Knowledge Graph ingestion (Quality Gate, Problems 2 and 8).

Every concept and every RDF triple that enters the Knowledge Graph goes
through this module so that validation rules are applied uniformly,
regardless of which pipeline (file import, concept learning, KACF,
semantic learning layer, API routes, cognitive learning controller)
produces the candidate.

Returns None (or False) when the candidate is rejected; callers must not
invent knowledge on rejection.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

from core.concept_validation_layer import ConceptValidationLayer
from core.knowledge_acquisition_engine import is_write_authorized
from core.knowledge_facts import KIND_FACT, Provenance
from core.quality_contract import (
    get_quality_contract_layer,
)
from core.relation_validator import RelationValidator

log = logging.getLogger("aeon")

DEFAULT_CONCEPT_VALIDATOR = None
DEFAULT_RELATION_VALIDATOR = None


def _default_concept_validator() -> ConceptValidationLayer:
    global DEFAULT_CONCEPT_VALIDATOR
    if DEFAULT_CONCEPT_VALIDATOR is None:
        DEFAULT_CONCEPT_VALIDATOR = ConceptValidationLayer()
    return DEFAULT_CONCEPT_VALIDATOR


def _default_relation_validator() -> RelationValidator:
    global DEFAULT_RELATION_VALIDATOR
    if DEFAULT_RELATION_VALIDATOR is None:
        DEFAULT_RELATION_VALIDATOR = RelationValidator()
    return DEFAULT_RELATION_VALIDATOR


def safe_add_node(
    kg: Any,
    label: str,
    embed_fn: Optional[Callable] = None,
    context: Optional[str] = None,
    node_type: str = "concept",
    confidence: float = 0.5,
    source: str = "derived",
    description: str = "",
    properties: Optional[Dict] = None,
    concept_validator: Optional[ConceptValidationLayer] = None,
) -> Optional[str]:
    """Validate and add a node. Returns node id or None when rejected."""
    label = (label or "").strip()
    if not label:
        return None
    # Quality Contract Layer (front gate): pure UI/menu/boilerplate labels
    # ("La", "Live", "Programma", "Class", "App") and HTML/breadcrumb
    # fragments are rejected here, before the semantic gates, regardless of
    # which pipeline produced the candidate. Fail-open: a non-REJECT decision
    # (PENDING/ACCEPT) lets the existing pipeline proceed.
    qcl = get_quality_contract_layer()
    if not qcl.concept_allowed(
        label,
        confidence=confidence,
        source_document=source,
        category=node_type,
    ):
        log.debug(
            "KG ingest: rifiutato nodo '%s' (source=%s): contratto di qualità non rispettato",
            label[:40], source)
        return None
    validator = concept_validator or _default_concept_validator()
    if not validator.is_valid(label, context):
        log.debug(
            "KG ingest: rifiutato nodo '%s' (source=%s): non valido",
            label[:40], source,
        )
        return None
    existing = kg.find_node(label)
    if existing is not None:
        # Re-encountered concept: register this document as node-level
        # provenance even when the node already exists, so aggregate() never
        # mislabels a sourced concept as an unprovenanced "signal".
        try:
            if source and source != "derived":
                kg.register_source(existing.id, source)
        except Exception as exc:
            log.warning(
                "KG ingest: register_source fallito per nodo esistente '%s' "
                "(source=%s): %s", label[:40], source, exc,
            )
        return existing.id
    emb = embed_fn(label) if embed_fn else np.zeros(384)
    nid = kg.add_node(
        label=label,
        node_type=node_type,
        embedding=emb,
        description=description or "",
        confidence=confidence,
        source=source,
        properties=properties,
    )
    if nid is not None and source and source != "derived":
        try:
            kg.register_source(nid, source)
        except Exception as exc:
            log.warning(
                "KG ingest: register_source fallito per nodo '%s' "
                "(source=%s): %s", label[:40], source, exc,
            )
    return nid


def _provenance_sources(provenance: Any) -> Optional[List[Dict[str, Any]]]:
    """Normalize provenance into a list of dicts. Accepts a single
    Provenance, a list of Provenances, or None (M3 multi-provenance)."""
    if provenance is None:
        return None
    items = provenance if isinstance(provenance, (list, tuple)) else [provenance]
    out: List[Dict[str, Any]] = []
    for p in items:
        if hasattr(p, "to_dict"):
            out.append(p.to_dict())
        elif isinstance(p, dict):
            out.append(dict(p))
        else:
            out.append({"source": str(p)})
    return out or None


def safe_add_edge(
    kg: Any,
    source_label: str,
    target_label: str,
    predicate: Any,
    embed_fn: Optional[Callable] = None,
    context: Optional[str] = None,
    confidence: float = 0.5,
    source: str = "derived",
    evidence: Optional[List[str]] = None,
    kind: str = KIND_FACT,
    premises: Optional[List[str]] = None,
    rules: Optional[List[str]] = None,
    provenance: Optional[Sequence[Provenance]] = None,
    concept_validator: Optional[ConceptValidationLayer] = None,
    relation_validator: Optional[RelationValidator] = None,
) -> Optional[str]:
    """Validate an RDF triple and add the edge. Returns edge id or None.

    subject/target labels must be valid concepts; the predicate must be a
    known relation type (canonical or alias). Rejected triples are logged
    and never enter the graph.
    """
    rv = relation_validator or _default_relation_validator()
    # Quality Contract Layer (front gate): the full triple must respect its
    # contract (no UI/menu/boilerplate subjects or objects, canonical
    # predicate). Fail-open: a non-REJECT decision lets the pipeline proceed.
    qcl = get_quality_contract_layer()
    if not qcl.relation_allowed(
        source_label, predicate, target_label,
        confidence=confidence, source_document=source,
    ):
        log.debug(
            "KG ingest: rifiutata tripla ('%s', %s, '%s') (source=%s): "
            "contratto di qualità non rispettato",
            str(source_label)[:40], str(predicate)[:40],
            str(target_label)[:40], source)
        return None
    ok, reason, canonical = rv.validate_triple(
        source_label, predicate, target_label, context
    )
    if not ok:
        log.debug(
            "KG ingest: rifiutata tripla ('%s', %s, '%s') (source=%s): %s",
            str(source_label)[:40], str(predicate)[:40],
            str(target_label)[:40], source, reason)
        return None
    src_id = safe_add_node(
        kg, source_label, embed_fn=embed_fn, context=context,
        confidence=confidence * 0.8, source=source,
        concept_validator=concept_validator,
    )
    if src_id is None:
        return None
    tgt_id = safe_add_node(
        kg, target_label, embed_fn=embed_fn, context=context,
        confidence=confidence * 0.8, source=source,
        concept_validator=concept_validator,
    )
    if tgt_id is None:
        return None
    weight = confidence
    return kg.add_edge(
        source_id=src_id,
        target_id=tgt_id,
        relation_type=canonical,
        weight=weight,
        confidence=confidence,
        source=source,
        evidence=evidence,
        kind=kind,
        premises=premises,
        rules=rules,
        sources=_provenance_sources(provenance),
    )


def safe_add_fact(
    kg: Any,
    node_id: str,
    content: str,
    kind: str = KIND_FACT,
    confidence: float = 0.5,
    sources: Optional[List[Provenance]] = None,
    premises: Optional[List[str]] = None,
    rules: Optional[List[str]] = None,
) -> bool:
    """Attach a KnowledgeFact to an existing node (Problem 3/5).

    Fact mutation is a Knowledge Graph write and therefore respects the
    single cognitive write authority (INV-10/INV-11): it must run inside
    ``authorized_write()`` (i.e. via the KAE). Outside that context the
    mutation is rejected (fail-closed), exactly like node/edge mutations.
    """
    if not is_write_authorized():
        if hasattr(kg, "_guard_violations"):
            kg._guard_violations.append({
                "op": "add_fact",
                "timestamp": __import__("time").time(),
                "message": "KG write outside Knowledge Acquisition Engine",
            })
        raise PermissionError(
            "KG write 'add_fact' denied: the Knowledge Graph is shared "
            "semantic memory; only the Knowledge Acquisition Engine may "
            "modify it (cognitive invariant)."
        )
    node = kg.nodes.get(node_id)
    if node is None or not (content or "").strip():
        return False
    return node.add_fact(
        content=content,
        kind=kind,
        confidence=confidence,
        sources=sources or [],
        premises=premises or [],
        rules=rules or [],
    )


def safe_mark_edge_obsolete(
    kg: Any,
    edge_id: str,
    reason: str,
    superseded_by: Optional[str] = None,
) -> bool:
    """Mark a Knowledge Graph edge obsolete (F3 guided obsolescence).

    Obsolescence is a Knowledge Graph write and therefore respects the
    single cognitive write authority (INV-10/INV-11): it must run inside
    ``authorized_write()`` (i.e. via the KAE). Outside that context the
    mutation is rejected (fail-closed), exactly like node/edge mutations.
    """
    if not is_write_authorized():
        if hasattr(kg, "_guard_violations"):
            kg._guard_violations.append({
                "op": "mark_edge_obsolete",
                "timestamp": __import__("time").time(),
                "message": "KG write outside Knowledge Acquisition Engine",
            })
        raise PermissionError(
            "KG write 'mark_edge_obsolete' denied: the Knowledge Graph is "
            "shared semantic memory; only the Knowledge Acquisition Engine "
            "may modify it (cognitive invariant)."
        )
    return kg.mark_edge_obsolete(edge_id, reason, superseded_by=superseded_by)
