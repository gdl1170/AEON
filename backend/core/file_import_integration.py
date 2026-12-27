from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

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
    from aeon_core.import_engine.cognitive_event import CognitiveEvent
    from aeon_core.import_engine.concept_extractor import (
        ExtractedConcept,
        ExtractedRelation,
    )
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


# Predicates the extractor emits are free text ("è", "causa", "parte di").
# Mapping is closed-class on purpose: an unknown predicate becomes RELATED,
# which records co-occurrence without asserting a causal or taxonomic claim.
_PREDICATE_TO_RELATION = {
    "is_a": "is_a", "is a": "is_a", "è": "is_a", "e'": "is_a",
    "sono": "is_a", "tipo di": "is_a", "specie di": "is_a",
    "part_of": "part_of", "parte di": "part_of", "fa parte di": "part_of",
    "causes": "causes", "causa": "causes", "provoca": "causes",
    "produce": "produces", "produces": "produces", "genera": "produces",
    "affects": "affects", "influenza": "affects", "riguarda": "affects",
    "depends_on": "depends_on", "dipende da": "depends_on",
    "requires": "requires", "richiede": "requires", "necessita": "requires",
    "contains": "contains", "contiene": "contains",
    "precedes": "precedes", "precede": "precedes",
    "follows": "follows", "segue": "follows",
    "has_property": "has_property", "ha proprietà": "has_property",
    "associated_with": "associated_with", "associato a": "associated_with",
    "related": "related", "correlato a": "related", "relativo a": "related",
    "specializes": "specializes", "specializza": "specializes",
    "generalizes": "generalizes", "generalizza": "generalizes",
}


def _relation_type_for(predicate: str) -> str:
    """Map an extracted predicate to a closed ontology relation type."""
    from core.ontology_engine import RelationType

    key = (predicate or "").strip().lower()
    value = _PREDICATE_TO_RELATION.get(key, RelationType.RELATED.value)
    try:
        return RelationType(value).value
    except ValueError:
        return RelationType.RELATED.value


def _resolve_ontology_node(ontology_engine: Any, label: str):
    """Resolve exactly, never by substring: "Roma" must not match "Romano".

    ``OntologyEngine.find_node`` falls back to a substring scan, which is
    useful for free-form queries but wrong for ingestion, where the extractor
    already produced two exact labels.
    """
    wanted = (label or "").strip().lower()
    if not wanted:
        return None
    index = getattr(ontology_engine, "_label_index", None)
    if isinstance(index, dict):
        nid = index.get(wanted)
        if nid:
            return ontology_engine.nodes.get(nid)
    node = ontology_engine.find_node(label)
    if node is None:
        return None
    names = [getattr(node, "name", "")]
    names.extend(getattr(node, "aliases", []) or [])
    if any(str(n).strip().lower() == wanted for n in names):
        return node
    return None


def _feed_relations_to_ontology(
    relations: List,
    ontology_engine: Any,
) -> int:
    """Write extracted relations into the ontology (FASE 4 origin fix).

    ``_feed_concepts_to_ontology`` created the ontology nodes but nothing ever
    linked them: the canonical ontology holds 730 nodes and 0 relations, so
    every ``get_relations``/``find_path``/``get_hierarchy`` read is empty.
    Relations from the import pipeline now create ontology edges, exactly as
    ``KACFEngine.build_ontology`` already does for its own phase.
    """
    from core.ontology_engine import RelationType

    linked = 0
    for r in relations or []:
        try:
            subject = r.subject if hasattr(r, 'subject') else r.get('subject', '')
            predicate = r.predicate if hasattr(r, 'predicate') else r.get('predicate', '')
            obj = r.object if hasattr(r, 'object') else r.get('object', '')
            confidence = (
                r.confidence if hasattr(r, 'confidence')
                else (r.get('confidence', 0.5) if isinstance(r, dict) else 0.5)
            )
            sentence = (
                r.source_sentence if hasattr(r, 'source_sentence')
                else (r.get('source_sentence', '') if isinstance(r, dict) else '')
            )
        except Exception:
            continue
        subject = (subject or "").strip()
        obj = (obj or "").strip()
        if not subject or not obj:
            continue
        if subject.lower() == obj.lower():
            continue
        src = _resolve_ontology_node(ontology_engine, subject)
        dst = _resolve_ontology_node(ontology_engine, obj)
        if src is None or dst is None:
            continue
        rel_id = ontology_engine.relate(
            src.id, dst.id, RelationType(_relation_type_for(predicate)),
            weight=float(confidence),
            confidence=float(confidence),
            source="file_import_pipeline",
            evidence=[str(sentence)[:200]] if sentence else [],
        )
        if rel_id:
            linked += 1
    return linked


def _feed_concepts_to_ontology(
    concepts: List,
    ontology_engine: Any,
    embed_fn: Callable,
) -> int:
    from core.concept_validation_layer import ConceptValidationLayer
    from core.ontology_engine import EntityType

    validator = ConceptValidationLayer()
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
        # Same admission gate as the KG: a fragment of the sentence is not a
        # concept. Without this the ontology receives every extractor label,
        # which is how the stored 730 nodes accumulated 356 gate-rejected
        # fragments ("che non", "della lingua", "Come").
        if not validator.is_valid(label):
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


def _as_knowledge_extraction_result(
    concepts: List,
    relations: List,
    source: str = "",
    paragraphs: Optional[List[str]] = None,
) -> Any:
    """Adapt aeon_core import output to the canonical KAE extraction contract.

    Same object contract as ``core.knowledge_extraction.extract_knowledge``
    (used by ``submit_extracted_knowledge`` / ``process_file_into_knowledge``):
    concepts/relations become pending candidates validated by the
    CandidateKnowledgeStore instead of being written directly to the KG.
    Grammar/entity filter applied (function words never reach the store).
    """
    from core.knowledge_extraction import (
        ExtractedConcept,
        ExtractedRelation,
        ExtractionResult,
    )
    from core.semantic_learning_layer import _is_function_label

    norm_concepts: List[ExtractedConcept] = []
    for c in concepts or []:
        try:
            label = c.label if hasattr(c, 'label') else (c.get('label') if isinstance(c, dict) else str(c))
            confidence = c.confidence if hasattr(c, 'confidence') else (c.get('confidence', 0.5) if isinstance(c, dict) else 0.5)
        except Exception:
            continue
        if not label or not label.strip() or _is_function_label(label):
            continue
        norm_concepts.append(ExtractedConcept(
            label=label, category=(getattr(c, 'domain', '') or 'concept'),
            confidence=min(0.95, float(confidence) + 0.2),
            evidence=[getattr(c, 'sentences', [])[0] if getattr(c, 'sentences', []) else ""],
        ))

    norm_relations: List[ExtractedRelation] = []
    for r in relations or []:
        try:
            subject = r.subject if hasattr(r, 'subject') else r.get('subject', '')
            predicate = r.predicate if hasattr(r, 'predicate') else r.get('predicate', '')
            obj = r.object if hasattr(r, 'object') else r.get('object', '')
            confidence = r.confidence if hasattr(r, 'confidence') else (r.get('confidence', 0.5) if isinstance(r, dict) else 0.5)
            source_sentence = (
                r.source_sentence if hasattr(r, 'source_sentence')
                else r.get('source_sentence', '')
            )
        except Exception:
            continue
        if _is_function_label(subject) or _is_function_label(obj):
            continue
        norm_relations.append(ExtractedRelation(
            subject=subject, predicate=predicate, object=obj,
            confidence=min(0.95, float(confidence) + 0.2),
            source_sentence=source_sentence,
        ))

    return ExtractionResult(
        concepts=norm_concepts,
        entities=[],
        relations=norm_relations,
        paragraphs=paragraphs or [],
        source=source or "file_import_pipeline",
    )


def _feed_to_knowledge_graph(
    concepts: List,
    relations: List,
    knowledge_graph: Any,
    embed_fn: Callable,
    acquisition: Any = None,
    source: str = "file_import_pipeline",
) -> Tuple[int, int]:
    """Feed import output through the KAE candidate store (never direct KG).

    Cognitive invariant (INV-11): nothing enters the Knowledge Graph before
    the CandidateKnowledgeStore and the ValidationPipeline. A missing
    acquisition fails closed: no ``safe_add_node``/``safe_add_edge`` write.
    Returns (candidates_submitted, candidates_validated).
    """
    if acquisition is None:
        log.warning(
            "file_import_pipeline: cannot feed %d concepts / %d relations "
            "without an acquisition (INV-11: no direct KG write)",
            len(concepts or []), len(relations or []),
        )
        return 0, 0

    from core.knowledge_extraction import submit_extracted_knowledge

    extraction = _as_knowledge_extraction_result(
        concepts, relations, source=source,
        paragraphs=[getattr(r, 'source_sentence', '') for r in relations or []
                    if getattr(r, 'source_sentence', None)],
    )
    summary = submit_extracted_knowledge(
        acquisition=acquisition,
        result=extraction,
        source=source,
        context=f"Documento elaborato da file_import_pipeline: {source}",
        confidence_bonus=0.0,  # already applied in the adapter
    )

    submitted = summary.get("candidates_submitted", 0)
    validated = 0
    if submitted > 0 and hasattr(acquisition, "validate_candidate"):
        for cid in summary.get("candidate_ids", []):
            if not cid:
                continue
            try:
                if acquisition.validate_candidate(cid) == "validated":
                    validated += 1
            except Exception:
                log.debug("validate_candidate(%s) failed", cid, exc_info=True)
    log.info(
        "file_import_pipeline → candidates: %d submitted, %d validated "
        "(duplicates: %d)",
        submitted, validated, summary.get("candidates_duplicated", 0),
    )
    return submitted, validated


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
    relations_onto = _feed_relations_to_ontology(
        result.relations, ontology_engine,
    )

    kg_nodes, kg_edges = _feed_to_knowledge_graph(
        result.concepts, result.relations,
        knowledge_graph, embed_fn, acquisition=acquisition,
        source=filename,
    )

    concepts_formed = _feed_events_to_concept_formation(
        result.cognitive_events,
        concept_formation, embed_fn,
    )

    _lang_result = language_acquisition.learn_from_context(
        text, embed_fn(text), language="it",
    ) if hasattr(language_acquisition, 'learn_from_context') else {"words_learned": []}

    error_value = max(0.05, min(0.5, 1.0 - result.coherence))
    coherence_penalty = (result.contradiction_count * 0.05) / max(len(text), 1)
    doubt_value = max(0.05, min(0.5, 0.3 - (result.new_concepts / max(len(result.concepts), 1) * 0.1) + coherence_penalty))

    log.info(
        "Pipeline '%s': %d concepts→onto, %d relations→onto, "
        "%d kg_nodes, %d kg_edges, %d concepts_formed, "
        "coherence=%.3f, error=%.3f, doubt=%.3f",
        filename, concepts_onto, relations_onto,
        kg_nodes, kg_edges, concepts_formed,
        result.coherence, error_value, doubt_value,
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
        "relations_onto_added": relations_onto,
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
