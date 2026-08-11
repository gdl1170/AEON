from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

log = logging.getLogger("aeon")

_ImportPipeline = None
_PipelineConfig = None
_PipelineResult = None
_ExtractedConcept = None
_ExtractedRelation = None
_CognitiveEvent = None


def _lazy_import():
    global _ImportPipeline, _PipelineConfig, _PipelineResult
    global _ExtractedConcept, _ExtractedRelation, _CognitiveEvent
    if _ImportPipeline is not None:
        return
    from aeon_core.import_engine import (
        ImportPipeline,
        PipelineConfig,
        PipelineResult,
    )
    from aeon_core.import_engine.concept_extractor import (
        ExtractedConcept,
        ExtractedRelation,
    )
    from aeon_core.import_engine.cognitive_event import CognitiveEvent
    _ImportPipeline = ImportPipeline
    _PipelineConfig = PipelineConfig
    _PipelineResult = PipelineResult
    _ExtractedConcept = ExtractedConcept
    _ExtractedRelation = ExtractedRelation
    _CognitiveEvent = CognitiveEvent


def _detect_entity_type(domain: str) -> str:
    domain_lower = domain.lower().strip()
    if domain_lower in ("person", "people", "persona", "nome"):
        return "person"
    if domain_lower in ("company", "azienda", "organization", "organizzazione"):
        return "organization"
    if domain_lower in ("location", "luogo", "place", "città", "paese"):
        return "location"
    if domain_lower in ("product", "prodotto", "tool", "strumento"):
        return "product"
    if domain_lower in ("event", "evento"):
        return "event"
    if domain_lower in ("system", "sistema"):
        return "system"
    if domain_lower in ("document", "documento"):
        return "document"
    if domain_lower in ("data", "dato"):
        return "data"
    return "custom"


def _feed_concepts_to_ontology(
    concepts: List,
    ontology_engine: Any,
    embed_fn: Callable,
) -> int:
    from core.ontology_engine import ConceptType, EntityType
    count = 0
    for c in concepts:
        try:
            label = c.label if hasattr(c, 'label') else (c.get('label') if isinstance(c, dict) else str(c))
            confidence = c.confidence if hasattr(c, 'confidence') else 0.5
            domain = c.domain if hasattr(c, 'domain') else 'general'
        except Exception:
            continue
        if not label or not label.strip():
            continue
        emb = embed_fn(label)
        entity_type_str = _detect_entity_type(domain)
        try:
            et = EntityType(entity_type_str)
        except ValueError:
            et = EntityType.CUSTOM
        ontology_engine.add_entity(
            name=label,
            entity_type=et,
            embedding=emb,
            description=f"Extracted from document import (domain: {domain})",
            confidence=min(0.9, confidence + 0.2),
            source="file_import_pipeline",
            properties={"domain": domain, "extracted": True},
        )
        count += 1
    return count


def _feed_to_knowledge_graph(
    concepts: List,
    relations: List,
    knowledge_graph: Any,
    embed_fn: Callable,
    acquisition: Any = None,
) -> Tuple[int, int]:
    from core.graph_ingestion import safe_add_edge, safe_add_node
    from core.knowledge_facts import make_provenance

    node_map: Dict[str, str] = {}
    for c in concepts:
        try:
            label = c.label if hasattr(c, 'label') else (c.get('label') if isinstance(c, dict) else str(c))
        except Exception:
            continue
        if acquisition is not None:
            nid = acquisition.ingest_node(
                label=label,
                node_type="concept",
                confidence=0.7,
                source="file_import_pipeline",
            )
        else:
            from core.knowledge_acquisition_engine import authorized_write

            with authorized_write():
                nid = safe_add_node(
                    knowledge_graph,
                    label=label,
                    embed_fn=embed_fn,
                    node_type="concept",
                    confidence=0.7,
                    source="file_import_pipeline",
                )
        if nid is not None:
            node_map[label.lower()] = nid
    accepted = 0
    for r in relations:
        try:
            subject = r.subject if hasattr(r, 'subject') else r.get('subject', '')
            predicate = r.predicate if hasattr(r, 'predicate') else r.get('predicate', '')
            obj = r.object if hasattr(r, 'object') else r.get('object', '')
            confidence = r.confidence if hasattr(r, 'confidence') else r.get('confidence', 0.5)
            source_sentence = (
                r.source_sentence if hasattr(r, 'source_sentence')
                else r.get('source_sentence', '')
            )
        except Exception:
            continue
        prov = make_provenance(
            source="file_import_pipeline",
            excerpt=source_sentence[:300],
        )
        if acquisition is not None:
            eid = acquisition.ingest_edge(
                subject, predicate, obj,
                confidence=confidence,
                source="file_import_pipeline",
                evidence=[source_sentence[:300]] if source_sentence else None,
                provenance=prov,
            )
        else:
            from core.knowledge_acquisition_engine import authorized_write

            with authorized_write():
                eid = safe_add_edge(
                    knowledge_graph,
                    source_label=subject,
                    target_label=obj,
                    predicate=predicate,
                    embed_fn=embed_fn,
                    confidence=confidence,
                    source="file_import_pipeline",
                    evidence=[source_sentence[:300]] if source_sentence else None,
                    provenance=prov,
                )
        if eid is not None:
            accepted += 1
    return len(node_map), accepted


def _feed_events_to_concept_formation(
    events: List,
    concept_formation: Any,
    embed_fn: Callable,
) -> int:
    count = 0
    for event in events:
        try:
            text = getattr(event, 'fragment', '') or ''
            if not text:
                continue
            embedding = embed_fn(text)
            cid = concept_formation.observe_experience(
                embedding=embedding,
                source_id=getattr(event, 'id', ''),
                context=text[:200],
                metadata={"source": "file_import_pipeline"},
            )
            if cid:
                count += 1
        except Exception:
            continue
    return count


def process_file_through_pipeline(
    text: str,
    filename: str,
    engine: Any,
    memory: Any,
    ontology_engine: Any,
    knowledge_graph: Any,
    concept_formation: Any,
    language_acquisition: Any,
    embed_fn: Callable,
    pipeline_config_kwargs: Optional[Dict] = None,
    acquisition: Any = None,
) -> Dict[str, Any]:
    _lazy_import()

    config_kwargs = pipeline_config_kwargs or {}
    config = _PipelineConfig(
        enable_ethics=config_kwargs.get("enable_ethics", True),
        enable_inference=config_kwargs.get("enable_inference", True),
        enable_metacognition=config_kwargs.get("enable_metacognition", True),
        enable_evolution=config_kwargs.get("enable_evolution", True),
    )
    pipeline = _ImportPipeline(config=config)
    result = pipeline.import_text(text, document_name=filename)

    if not result.success:
        log.warning("Pipeline failed for '%s': %s", filename, result.error)
        return {
            "success": False,
            "error": result.error,
            "new_concepts": 0,
            "new_relations": 0,
            "total_events": 0,
            "coherence": 1.0,
            "error_value": 0.2,
            "doubt_value": 0.2,
        }

    concepts_onto = _feed_concepts_to_ontology(
        result.concepts, ontology_engine, embed_fn,
    )

    kg_nodes, kg_edges = _feed_to_knowledge_graph(
        result.concepts, result.relations,
        knowledge_graph, embed_fn, acquisition=acquisition,
    )

    concepts_formed = _feed_events_to_concept_formation(
        result.cognitive_events,
        concept_formation, embed_fn,
    )

    lang_result = language_acquisition.learn_from_context(
        text, embed_fn(text), language="it",
    ) if hasattr(language_acquisition, 'learn_from_context') else {"words_learned": []}

    error_value = max(0.05, min(0.5, 1.0 - result.coherence))
    coherence_penalty = (result.contradiction_count * 0.05) / max(len(text), 1)
    doubt_value = max(0.05, min(0.5, 0.3 - (result.new_concepts / max(len(result.concepts), 1) * 0.1) + coherence_penalty))

    log.info(
        "Pipeline '%s': %d concepts→onto, %d kg_nodes, %d kg_edges, "
        "%d concepts_formed, coherence=%.3f, error=%.3f, doubt=%.3f",
        filename, concepts_onto, kg_nodes, kg_edges,
        concepts_formed, result.coherence, error_value, doubt_value,
    )

    return {
        "success": True,
        "new_concepts": result.new_concepts,
        "new_relations": result.new_relations,
        "total_events": result.total_events,
        "coherence": result.coherence,
        "contradictions": result.contradiction_count,
        "deductions": result.deductions,
        "concepts_onto_added": concepts_onto,
        "kg_nodes": kg_nodes,
        "kg_edges": kg_edges,
        "concepts_formed": concepts_formed,
        "error_value": error_value,
        "doubt_value": doubt_value,
    }


def process_file_through_concept_learning(
    text: str,
    filename: str,
    concept_formation: Any,
    ontology_engine: Any,
    grammar_engine: Any,
    concept_emergence: Any,
    knowledge_graph: Any,
    memory: Any,
    embed_fn: Callable,
    acquisition: Any = None,
) -> Dict[str, Any]:
    try:
        from core.concept_learning_engine import ConceptLearningEngine
        from core.concept_merger import ConceptMerger
        from core.concept_validator import ConceptValidator

        merger = ConceptMerger(embed_fn=embed_fn)
        validator = ConceptValidator()
        cle = ConceptLearningEngine(
            concept_formation=concept_formation,
            ontology_engine=ontology_engine,
            grammar_engine=grammar_engine,
            concept_emergence=concept_emergence,
            embed_fn=embed_fn,
            merger=merger,
            validator=validator,
            acquisition=acquisition,
        )
        result = cle.process_text(
            text=text,
            source_id=filename,
            language="it",
            knowledge_graph=knowledge_graph,
            memory=memory,
        )
        log.info(
            "ConceptLearning '%s': %d concepts, %d relations, "
            "%d merges, %d validated, coherence=%.3f",
            filename, result.concepts_extracted, result.relations_extracted,
            result.concepts_merged, len(result.validation_results),
            result.coherence,
        )
        return {
            "success": result.success,
            "concepts_extracted": result.concepts_extracted,
            "relations_extracted": result.relations_extracted,
            "concepts_merged": result.concepts_merged,
            "concepts_to_ontology": result.concepts_to_ontology,
            "kg_nodes": result.kg_nodes,
            "kg_edges": result.kg_edges,
            "concepts_formed": result.concepts_formed,
            "validated": len(result.validation_results),
            "coherence": result.coherence,
            "error": result.error,
        }
    except Exception as exc:
        log.warning("ConceptLearning failed for '%s': %s", filename, exc)
        return {
            "success": False,
            "error": str(exc),
            "concepts_extracted": 0,
            "relations_extracted": 0,
            "concepts_merged": 0,
            "concepts_to_ontology": 0,
            "kg_nodes": 0,
            "kg_edges": 0,
            "concepts_formed": 0,
            "coherence": 1.0,
        }
