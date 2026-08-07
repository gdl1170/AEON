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
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.concept_validation_layer import ConceptValidationLayer
from core.knowledge_facts import KIND_FACT, KnowledgeFact, Provenance
from core.quality_contract import (
    ConceptCandidate,
    RelationCandidate,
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
            label[:40], source,
        )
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
        return existing.id
    emb = embed_fn(label) if embed_fn else np.zeros(384)
    return kg.add_node(
        label=label,
        node_type=node_type,
        embedding=emb,
        description=description or f"Concetto: {label}",
        confidence=confidence,
        source=source,
        properties=properties,
    )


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
    provenance: Optional[Provenance] = None,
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
            str(target_label)[:40], source,
        )
        return None
    ok, reason, canonical = rv.validate_triple(
        source_label, predicate, target_label, context
    )
    if not ok:
        log.debug(
            "KG ingest: rifiutata tripla ('%s', %s, '%s') (source=%s): %s",
            str(source_label)[:40], str(predicate)[:40],
            str(target_label)[:40], source, reason,
        )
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
    edge_id = kg.add_edge(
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
        sources=[provenance.to_dict()] if provenance is not None else None,
    )
    return edge_id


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
    """Attach a KnowledgeFact to an existing node (Problem 3/5)."""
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
